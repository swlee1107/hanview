#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview - 한글 텍스트 뷰어 및 소설 독서기
Linux / Windows 크로스 플랫폼 지원
"""

import os
import sys
import json
import re
import platform
import zipfile
import posixpath
import tempfile
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
import xml.etree.ElementTree as ET
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font, colorchooser

# 선택적 의존성: tkinterdnd2 (OS 수준 드래그&드롭 지원)
# 미설치/로드 실패 환경에서도 프로그램은 기존처럼 정상 동작합니다 (드래그&드롭만 비활성화).
try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    from tkinterdnd2.TkinterDnD import DnDWrapper

    # tkinterdnd2는 DnD 메서드를 tkinter.BaseWidget에만 부여하므로,
    # 루트 창(tk.Tk)에는 TkinterDnD.Tk와 동일하게 DnDWrapper를 믹스인해야 합니다.
    class _HanViewTkBase(tk.Tk, DnDWrapper):
        """tk.Tk + 드래그&드롭 메서드 기반 클래스 (tkinterdnd2 설치 시 사용)"""
    HAS_DND = True
except ImportError:
    class _HanViewTkBase(tk.Tk):
        """일반 tk.Tk 기반 클래스 (tkinterdnd2 미설치 시 폴백)"""
    DND_FILES = None
    TkinterDnD = None
    HAS_DND = False

APP_NAME = "hanview"
APP_TITLE = "한글 텍스트 뷰어 (hanview)"
VERSION = "1.6.2"

# 지원하는 한글 인코딩 목록
ENCODINGS = [
    ("자동 감지 (Auto)", "auto"),
    ("UTF-8", "utf-8"),
    ("CP949 / EUC-KR (확장완성형)", "cp949"),
    ("조합형 (Johab)", "johab"),
    ("ISO-2022-KR", "iso2022_kr"),
    ("UTF-16 LE", "utf-16-le"),
    ("UTF-16 BE", "utf-16-be"),
    ("ASCII", "ascii")
]

# ----------------------------------------------------------------------
# 1. 설정 및 위치 데이터 관리 경로
# ----------------------------------------------------------------------
def get_config_dir():
    """OS에 적합한 설정 저장 디렉터리 경로 반환"""
    if platform.system() == "Windows":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    path = os.path.join(base, "hanview")
    os.makedirs(path, exist_ok=True)
    return path

CONFIG_FILE = os.path.join(get_config_dir(), "config.json")
POSITIONS_FILE = os.path.join(get_config_dir(), "positions.json")

# ----------------------------------------------------------------------
# 2. 인코딩 자동 감지 엔진
# ----------------------------------------------------------------------
def detect_encoding(raw_bytes: bytes) -> str:
    """
    바이트 데이터에서 한글 텍스트 인코딩을 자동 감지합니다.
    BOM 검사 -> ISO-2022-KR 시그니처 -> UTF-8 엄격 검증 -> 완성형/조합형 한글 점수 채점
    """
    if not raw_bytes:
        return "utf-8"

    # 1. BOM (Byte Order Mark) 검사
    if raw_bytes.startswith(b'\xef\xbb\xbf'):
        return "utf-8-sig"
    if raw_bytes.startswith(b'\xff\xfe\x00\x00'):
        return "utf-32-le"
    if raw_bytes.startswith(b'\x00\x00\xfe\xff'):
        return "utf-32-be"
    if raw_bytes.startswith(b'\xff\xfe'):
        return "utf-16-le"
    if raw_bytes.startswith(b'\xfe\xff'):
        return "utf-16-be"

    # 2. ISO-2022-KR 이스케이프 시그니처 (ESC $ ) C)
    if b'\x1b$)C' in raw_bytes[:1024] or b'\x1b$)C' in raw_bytes:
        return "iso2022_kr"

    # 3. 순수 ASCII 검사
    if all(b <= 0x7F for b in raw_bytes[:4096]):
        return "utf-8"

    # 4. UTF-8 엄격 검증
    # UTF-8 바이트 시퀀스 구조는 매우 엄격함. 무작위 CP949/조합형은 디코딩 에러 발생.
    is_valid_utf8 = False
    try:
        decoded_utf8 = raw_bytes.decode('utf-8')
        is_valid_utf8 = True
        # UTF-8 성공 시, 한글 완성형이나 한글 깨짐이 없는지 확인
        score_utf8 = score_text(decoded_utf8[:8192])
        if score_utf8 > 0:
            return "utf-8"
    except UnicodeDecodeError:
        is_valid_utf8 = False

    # 5. 후보 인코딩별 디코딩 점수 계산
    candidates = ["cp949", "johab", "iso2022_kr", "utf-16-le", "utf-16-be"]
    if is_valid_utf8:
        candidates.insert(0, "utf-8")

    best_encoding = "cp949"
    best_score = -999999

    # 샘플링 (파일 전체 중 앞부분 32KB로 테스트)
    sample_bytes = raw_bytes[:32768]

    for enc in candidates:
        try:
            text = sample_bytes.decode(enc, errors='ignore')
            score = score_text(text)
            if score > best_score:
                best_score = score
                best_encoding = enc
        except Exception:
            continue

    return best_encoding

def score_text(text: str) -> int:
    """
    디코딩된 텍스트가 정상적인 한글/한국어 문장인지 채점합니다.
    """
    score = 0
    sample = text[:4096]
    if not sample:
        return -1000

    for ch in sample:
        code = ord(ch)
        # 완성형 한글 (가 ~ 힣): 최고 점수
        if 0xAC00 <= code <= 0xD7A3:
            score += 10
        # 한글 자모 및 호환 자모 (ㄱ ~ ㅣ)
        elif 0x1100 <= code <= 0x11FF or 0x3130 <= code <= 0x318F:
            score += 3
        # 일반 ASCII 출력 가능한 문자, 공백, 줄바꿈
        elif code in (9, 10, 13) or (0x20 <= code <= 0x7E):
            score += 1
        # 한자 (CJK Unified Ideographs)
        elif 0x4E00 <= code <= 0x9FFF:
            score += 2
        # 사용자 정의 영역(PUA)이나 이상한 제어문자는 큰 감점 (잘못된 인코딩 시 자주 나타남)
        elif 0xE000 <= code <= 0xF8FF or code < 0x20:
            score -= 10
        # 대체 문자 (FFFD)
        elif code == 0xFFFD:
            score -= 20
        else:
            score -= 1

    return score


# ----------------------------------------------------------------------
# 3. 드래그&드롭 파일 경로 파싱 (순수 로직 - Tk 없이 유닛 테스트 가능)
# ----------------------------------------------------------------------
def parse_dropped_paths(data: str) -> list:
    """
    tkdnd Drop 이벤트의 event.data를 파일 경로 리스트로 분리합니다.

    - 공백이 없는 경로는 그대로 나열됩니다.      예) C:/a.txt C:/b.txt
    - 공백이 포함된 경로는 중괄호로 감싸집니다.  예) {C:/my folder/a.txt} C:/b.txt
    - 경로 내부의 중괄호(Linux 파일명에 가능)는 균형 검사로 보존합니다.

    Tk의 splitlist() 대신 순수 파서를 사용해 테스트 환경(디스플레이 없음)에서도
    검증할 수 있습니다.
    """
    if not data:
        return []

    paths = []
    buf = []
    depth = 0

    for ch in data:
        if ch == '{':
            if depth == 0:
                if buf:  # 비정상 데이터 방어: 진행 중 토큰을 먼저 완성
                    paths.append(''.join(buf))
                buf = []          # 새 경로 그룹 시작
            else:
                buf.append(ch)    # 중첩된 중괄호는 경로 일부로 보존
            depth += 1
        elif ch == '}':
            if depth == 0:
                buf.append(ch)    # 짝이 없는 닫는 중괄호는 경로 일부로 취급
            else:
                depth -= 1
                if depth == 0:
                    if buf:
                        paths.append(''.join(buf))
                    buf = []      # 그룹 종료 → 경로 하나 완성
                else:
                    buf.append(ch)
        elif ch in ' \t\n\r' and depth == 0:
            if buf:
                paths.append(''.join(buf))
                buf = []
        else:
            buf.append(ch)

    if buf:
        paths.append(''.join(buf))  # 마지막 토큰 (닫는 중괄호 없이 끝난 경우 포함)

    return paths


# ----------------------------------------------------------------------
# 4. 자동 저장 판단 및 저장 피드백 문구 (순수 로직 - Tk 없이 유닛 테스트 가능)
# ----------------------------------------------------------------------
def should_autosave(enabled: bool, paused: bool, filepath, is_modified: bool) -> bool:
    """
    자동 저장을 실행할지 판단합니다.

    - enabled: 설정에서 자동 저장이 켜져 있는지
    - paused:  이전 자동 저장 실패로 일시 중지 상태인지 (수동 저장 성공 시 해제)
    - filepath: 열려 있는 파일 경로 (새 메모는 대상 아님)
    - is_modified: 편집 후 저장되지 않은 변경이 있는지
    """
    if not enabled:
        return False
    if paused:
        return False
    if not filepath or not is_modified:
        return False
    return True


def format_save_hint(feedback: str, now: datetime = None) -> str:
    """
    저장 피드백 문구를 만듭니다. 성공 팝업 대신 상태바에 잠깐 표시됩니다.

    - "manual": "저장됨 14:23:05"
    - "auto":   "자동 저장됨"
    """
    if feedback == "auto":
        return "자동 저장됨"
    stamp = (now or datetime.now()).strftime("%H:%M:%S")
    return f"저장됨 {stamp}"


# ----------------------------------------------------------------------
# 5. 데이터 안전 (순수 로직 - Tk 없이 유닛 테스트 가능)
#    소설 원고를 다루는 프로그램의 최우선 과제는 "파일을 깨뜨리지 않는 것"입니다.
#    - 원자적 저장: 쓰다가 정전돼도 기존 파일이 온전히 남습니다.
#    - 외부 변경 감지: 다른 프로그램이 고친 파일을 조용히 덮어쓰지 않습니다.
#    - positions.json 정리: 매 10초 무조건 기록하지 않고, 오래된 기록을 정리합니다.
# ----------------------------------------------------------------------
POSITIONS_KEEP = 200  # positions.json에 보관할 최대 이어읽기 기록 수


def atomic_write_bytes(filepath: str, data: bytes) -> None:
    """임시 파일에 쓴 뒤 os.replace로 원자적으로 교체합니다.

    파일에 직접 쓰면 저장 도중 정전·강제 종료 시 원본이 반쪽으로 깨질 수
    있습니다. 임시 파일은 반드시 대상과 같은 폴더에 만듭니다 — 다른 볼륨의
    임시 폴더로는 os.replace가 원자적으로 동작하지 않기 때문입니다.
    """
    directory = os.path.dirname(os.path.abspath(filepath)) or "."
    fd, tmp_path = tempfile.mkstemp(
        prefix=os.path.basename(filepath) + ".", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        # 기존 파일의 권한을 물려받습니다 (POSIX에서 임시 파일은 0600으로 생성됨).
        if os.path.exists(filepath):
            try:
                os.chmod(tmp_path, os.stat(filepath).st_mode & 0o7777)
            except OSError:
                pass
        os.replace(tmp_path, filepath)
    except Exception:
        # 실패 시 기존 파일은 그대로이고, 흘러다니는 임시 파일만 치웁니다.
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def is_file_changed_externally(stored_mtime, current_mtime) -> bool:
    """파일을 열었을 때 기록한 mtime과 현재 mtime이 다른지 판정합니다.

    둘 중 하나라도 모르면(None) 판정할 수 없으므로 변경 아님으로 봅니다 —
    새 파일 저장 등 mtime을 아직 모르는 상황을 막기 위함입니다.
    """
    if stored_mtime is None or current_mtime is None:
        return False
    try:
        return float(stored_mtime) != float(current_mtime)
    except (TypeError, ValueError):
        return False


def prune_positions(positions: dict, keep: int = POSITIONS_KEEP) -> dict:
    """이어읽기 기록을 최근 저장 순(saved_at)으로 keep개만 남깁니다.

    원본 dict는 바꾸지 않고 새 dict를 돌려줍니다. saved_at이 없는 옛 기록은
    가장 오래된 것으로 취급합니다.
    """
    try:
        keep = max(0, int(keep))
    except (TypeError, ValueError):
        keep = POSITIONS_KEEP

    def _recency(item):
        _, rec = item
        saved_at = rec.get("saved_at", 0) if isinstance(rec, dict) else 0
        try:
            return float(saved_at)
        except (TypeError, ValueError):
            return 0.0

    items = sorted(positions.items(), key=_recency, reverse=True)
    return dict(items[:keep])


def is_position_changed(stored, line: int, index: str, file_mtime=None) -> bool:
    """저장된 이어읽기 기록과 현재 위치가 다르면 True입니다.

    file_mtime을 넘기면 위치가 같아도 파일을 다시 저장해 기록의 mtime이
    낡았을 때 True가 되어, 기록을 최신 파일 상태로 갱신할 수 있습니다.
    """
    if not isinstance(stored, dict):
        return True
    if stored.get("line") != line or stored.get("index") != index:
        return True
    if file_mtime is not None and stored.get("mtime") != file_mtime:
        return True
    return False


# ----------------------------------------------------------------------
# 6. EPUB 전자책 추출 엔진 (순수 로직 - Tk 없이 유닛 테스트 가능)
#    EPUB은 ZIP 안에 XHTML 본문이 들어 있는 형식입니다.
#    표준 라이브러리(zipfile + html.parser)만으로 본문 텍스트와
#    장(챕터) 목차 정보를 추출합니다. 이미지/CSS/스크립트는 무시합니다.
# ----------------------------------------------------------------------
class EpubError(Exception):
    """EPUB 파일을 해석할 수 없을 때 발생합니다."""


def is_epub_file(path) -> bool:
    """확장자와 ZIP 매직 넘버(PK..)로 EPUB 파일인지 판별합니다."""
    if not path or not str(path).lower().endswith(".epub"):
        return False
    try:
        with open(path, "rb") as f:
            return f.read(4) == b"PK\x03\x04"
    except Exception:
        return False


_XML_DECL_RE = re.compile(rb"""<\?xml[^>]*?encoding=["']([A-Za-z0-9._-]+)["']""", re.IGNORECASE)


def _decode_xml_bytes(data: bytes) -> str:
    """ZIP에서 읽은 XML/XHTML 바이트를 선언된 인코딩을 존중해 디코딩합니다.

    EPUB 표준은 UTF-8/UTF-16이지만, 오래된 한국 전자책은 XML 선언에
    euc-kr을 쓰면서 본문도 EUC-KR(CP949) 바이트로 담고 있습니다. 이걸
    무조건 UTF-8로 풀면 본문이 다 깨집니다.

    판정 순서: BOM → XML 선언의 encoding → UTF-8 엄격 → 자동 감지 엔진
    (선언이 거짓말이거나 없을 때 cp949 등을 찾아줍니다).
    """
    if not data:
        return ""
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", errors="replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    m = _XML_DECL_RE.search(data[:256])
    if m:
        enc = m.group(1).decode("ascii", errors="replace").strip().lower()
        try:
            return data.decode(enc)
        except (LookupError, UnicodeDecodeError):
            pass  # 엉터리 선언이거나 미지원 인코딩이면 아래 폴백으로
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode(detect_encoding(data), errors="replace")
    except (LookupError, UnicodeDecodeError):
        return data.decode("cp949", errors="replace")


def _local_name(tag: str) -> str:
    """네임스페이스가 붙은 XML 태그에서 로컬 이름만 뽑습니다. '{ns}p' -> 'p'"""
    return tag.rsplit('}', 1)[-1]


def current_chapter_index(chapters, line):
    """현재 줄이 속한 장의 인덱스를 반환합니다 (chapters는 (제목, 시작 줄) 오름차순).

    목록이 비었거나 첫 장 시작 줄 이전이면 None을 반환합니다.
    장 시작 줄에 딱 걸린 줄은 그 장에 속한 것으로 봅니다.
    """
    if not chapters:
        return None
    idx = None
    for i, (_, start_line) in enumerate(chapters):
        if start_line <= line:
            idx = i
        else:
            break
    return idx


def next_chapter_line(chapters, line):
    """현재 줄보다 뒤에 시작하는 첫 번째 장의 시작 줄을 반환합니다. 없으면 None."""
    for _, start_line in chapters:
        if start_line > line:
            return start_line
    return None


def prev_chapter_line(chapters, line):
    """이전 장의 시작 줄을 반환합니다. 돌아갈 앞 장이 없으면 None.

    장 중간에 있으면 현재 장의 시작으로 돌아가고(첫 장은 제외 — 시작이
    곧 문서 처음이므로), 장 시작 줄에 딱 걸려 있으면 바로 앞 장으로 갑니다.
    """
    idx = current_chapter_index(chapters, line)
    if not idx:  # None(첫 장 이전) 또는 0(첫 장) — 돌아갈 앞 장이 없습니다.
        return None
    _, start_line = chapters[idx]
    if start_line < line:
        return start_line
    return chapters[idx - 1][1]


class _EpubTextExtractor(HTMLParser):
    """XHTML 한 문서에서 본문 텍스트를 뽑는 HTML 파서.

    - 문단/제목 등 블록 태그 경계에서 줄바꿈을 넣습니다.
    - script/style 내용은 버리고, <title>과 첫 번째 제목(h1~h3)은 장 제목 후보로 수집합니다.
    - 엔티티(&amp; 등)는 convert_charrefs=True 덕분에 자동으로 실제 문자로 변환됩니다.
    """

    BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6",
                  "li", "tr", "blockquote", "section", "article", "header", "footer"}
    SKIP_TAGS = {"script", "style", "svg"}
    HEADING_TAGS = {"h1", "h2", "h3"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._pieces = []
        self._skip_depth = 0
        self._in_title = False
        self._heading_depth = 0
        self._heading_buf = []
        self.doc_title = None
        self.first_heading = None

    @property
    def text(self) -> str:
        return "".join(self._pieces)

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
            return
        if tag == "title":
            self._in_title = True
            return
        if tag == "br":
            self._pieces.append("\n")
            return
        if tag in self.BLOCK_TAGS:
            self._pieces.append("\n")
        if tag in self.HEADING_TAGS:
            self._heading_depth += 1
            self._heading_buf = []

    def handle_startendtag(self, tag, attrs):
        # <br/> 같은 단독 태그 (기본 구현은 start+end를 모두 호출하므로 br 중복 줄바꿈 방지)
        if tag == "br" and self._skip_depth == 0:
            self._pieces.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if tag == "title":
            self._in_title = False
            return
        if tag in self.HEADING_TAGS:
            if self._heading_depth > 0:
                self._heading_depth -= 1
                candidate = "".join(self._heading_buf).strip()
                if self.first_heading is None and candidate:
                    self.first_heading = candidate
                self._heading_buf = []
        if tag in self.BLOCK_TAGS:
            self._pieces.append("\n")

    def handle_data(self, data):
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.doc_title = (self.doc_title or "") + data.strip()
            return
        if self._heading_depth > 0:
            self._heading_buf.append(data)
        self._pieces.append(data)


def _collapse_blank_lines(raw: str) -> str:
    """연속 빈 줄을 하나로 줄이고 앞뒤 여백을 정리합니다."""
    out = []
    blank_run = 0
    for line in raw.splitlines():
        stripped = line.rstrip()
        if stripped:
            blank_run = 0
            out.append(stripped)
        else:
            if blank_run == 0:
                out.append("")
            blank_run += 1
    return "\n".join(out).strip("\n")


def _looks_like_filename(title: str) -> bool:
    """'tst2.html'처럼 파일명처럼 보이는 제목은 장 제목으로 사용하지 않습니다."""
    t = (title or "").strip().lower()
    return bool(re.search(r"\.(x?html?|xht|xml|svg|ncx|opf|css|js|png|jpe?g|gif|webp|ttf|otf|woff2?)$", t))


_PAGE_LABEL_RE = re.compile(r"^p(?:age)?[\s._-]*\d+$", re.IGNORECASE)


def _looks_like_page_label(title: str) -> bool:
    """'page-3', 'p.17'처럼 변환 도구가 붙인 페이지 이름은 장 제목으로 쓰지 않습니다."""
    return bool(_PAGE_LABEL_RE.match((title or "").strip()))


def _is_bad_title(title: str) -> bool:
    """장 제목으로 쓰면 안 되는 기계적 이름(파일명, 페이지 라벨)인지 판정합니다."""
    return _looks_like_filename(title) or _looks_like_page_label(title)


def _chapter_title_from_body(body: str) -> str | None:
    """목차·타이틀·제목 태그가 모두 없을 때 본문 첫 줄을 장 제목 후보로 뽑습니다.

    페이지 번호('1'), 구분 기호('* * *'), 파일명, 50자가 넘는 문장은
    제목답지 않으므로 None을 돌려줍니다(호출부가 '장 N' 폴백을 씁니다).
    """
    for line in (body or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if len(line) > 50 or line.isdigit():
            return None
        if _is_bad_title(line):
            return None
        if not re.search(r"\w", line, re.UNICODE):
            return None
        return line
    return None


def _parse_ncx_titles(zf, ncx_zip_name: str, ncx_dir: str) -> dict:
    """EPUB 2 NCX(목차)에서 navPoint별 실제 장 제목을 뽑아 경로별 맵으로 반환합니다.

    반환: {"full": {정규화된 zip 경로: 제목}, "base": {베이스네임: 제목}}
    """
    result = {"full": {}, "base": {}}
    try:
        ncx = _decode_xml_bytes(zf.read(ncx_zip_name))
        root = ET.fromstring(ncx)
    except Exception:
        return result

    for el in root.iter():
        if _local_name(el.tag) != "navPoint":
            continue
        label = None
        src = None
        for sub in el.iter():
            if _local_name(sub.tag) == "text" and label is None:
                label = (sub.text or "").strip()
            elif _local_name(sub.tag) == "content" and src is None:
                src = (sub.get("src") or "").split("#")[0].strip()
        if not label or not src:
            continue
        base = posixpath.basename(unquote(src))
        resolved = unquote(posixpath.normpath(posixpath.join(ncx_dir, src)))
        if base and base not in result["base"]:
            result["base"][base] = label
        if resolved and resolved not in result["full"]:
            result["full"][resolved] = label
    return result


def _parse_nav_titles(zf, nav_zip_name: str, nav_dir: str) -> dict:
    """EPUB 3 nav 문서(XHTML)에서 목차 링크의 실제 장 제목을 뽑아 경로별 맵으로 반환합니다.

    반환: {"full": {정규화된 zip 경로: 제목}, "base": {베이스네임: 제목}}
    """
    result = {"full": {}, "base": {}}
    try:
        nav = _decode_xml_bytes(zf.read(nav_zip_name))
        root = ET.fromstring(nav)
    except Exception:
        return result

    # epub:type="toc"인 nav 요소를 우선하고, 없으면 목차 링크가 있는 첫 nav를 사용합니다.
    nav_elems = [el for el in root.iter() if _local_name(el.tag) == "nav"]
    if not nav_elems:
        return result
    chosen = [el for el in nav_elems
              if any(_local_name(k) == "type" and v == "toc" for k, v in el.attrib.items())]
    if not chosen:
        chosen = [el for el in nav_elems if any(_local_name(s.tag) == "a" for s in el.iter())]
    if not chosen:
        return result

    for el in chosen[0].iter():
        if _local_name(el.tag) != "a":
            continue
        href = (el.get("href") or el.get("xlink:href") or "").split("#")[0].strip()
        label = "".join(el.itertext()).strip()
        if not href or not label:
            continue
        base = posixpath.basename(unquote(href))
        resolved = unquote(posixpath.normpath(posixpath.join(nav_dir, href)))
        if base and base not in result["base"]:
            result["base"][base] = label
        if resolved and resolved not in result["full"]:
            result["full"][resolved] = label
    return result


def extract_epub_text(path) -> dict:
    """
    EPUB 파일에서 본문 텍스트와 장(챕터) 목차를 추출합니다.

    반환: {"text": 전체 본문, "chapters": [(장 제목, 시작 줄 번호 1부터), ...]}
    실패 시 EpubError를 발생시킵니다.
    """
    try:
        zf = zipfile.ZipFile(path, "r")
    except Exception as e:
        raise EpubError(f"ZIP 파일을 열 수 없습니다: {e}")

    with zf:
        names = set(zf.namelist())

        # 1) container.xml에서 OPF(책 구조 정보) 경로를 찾습니다.
        opf_path = None
        try:
            container = _decode_xml_bytes(zf.read("META-INF/container.xml"))
            root = ET.fromstring(container)
            for rootfile in root.iter():
                if _local_name(rootfile.tag) == "rootfile":
                    opf_path = rootfile.get("full-path")
                    break
        except KeyError:
            pass
        except ET.ParseError as e:
            raise EpubError(f"container.xml 해석 실패: {e}")
        if not opf_path:
            raise EpubError("책 정보(OPF)를 찾을 수 없습니다. EPUB 파일이 손상되었을 수 있습니다.")
        if opf_path not in names:
            raise EpubError(f"책 정보 파일이 ZIP 안에 없습니다: {opf_path}")

        # 2) OPF에서 매니페스트(id→파일 경로)와 spine(장 순서)을 읽습니다.
        try:
            opf = ET.fromstring(_decode_xml_bytes(zf.read(opf_path)))
        except ET.ParseError as e:
            raise EpubError(f"OPF 해석 실패: {e}")

        manifest = {}
        for item in opf.iter():
            if _local_name(item.tag) != "item":
                continue
            item_id = item.get("id")
            href = item.get("href")
            if item_id and href:
                props = (item.get("properties") or "").split()
                manifest[item_id] = (href, "nav" in props, (item.get("media-type") or "").lower())

        opf_dir = posixpath.dirname(opf_path)

        def _resolve_href(href):
            return unquote(posixpath.normpath(posixpath.join(opf_dir, href))) if opf_dir else unquote(href)

        # 2-1) 책 자체의 목차(EPUB 2 NCX / EPUB 3 nav)에서 장 제목 맵을 만듭니다.
        #       장 문서의 <title>에 파일명이 들어 있는 구형 EPUB에서 실제 제목을
        #       가져오기 위해 이것을 가장 우선으로 씁니다.
        toc_map = {"full": {}, "base": {}}
        ncx_zip = None
        for elem in opf.iter():
            if _local_name(elem.tag) == "spine" and elem.get("toc"):
                if elem.get("toc") in manifest:
                    ncx_zip = _resolve_href(manifest[elem.get("toc")][0])
                break
        if not ncx_zip:
            for _id, (_href, _is_nav, _media) in manifest.items():
                if "dtbncx" in _media:
                    ncx_zip = _resolve_href(_href)
                    break
        if not ncx_zip:
            for n in names:
                if n.lower().endswith(".ncx"):
                    ncx_zip = n
                    break
        if ncx_zip and ncx_zip in names:
            m = _parse_ncx_titles(zf, ncx_zip, posixpath.dirname(ncx_zip))
            toc_map["full"].update(m["full"])
            toc_map["base"].update(m["base"])

        for _id, (_href, _is_nav, _media) in manifest.items():
            if _is_nav and ("xhtml" in _media or _media.endswith("xml")):
                nav_zip = _resolve_href(_href)
                if nav_zip in names:
                    m = _parse_nav_titles(zf, nav_zip, posixpath.dirname(nav_zip))
                    toc_map["full"].update(m["full"])
                    toc_map["base"].update(m["base"])
                break
        spine_ids = []
        for itemref in opf.iter():
            if _local_name(itemref.tag) != "itemref":
                continue
            # linear="no"인 부수 콘텐츠(목차 페이지 등)는 본문에서 제외
            if (itemref.get("linear") or "yes").lower() == "no":
                continue
            if itemref.get("idref"):
                spine_ids.append(itemref.get("idref"))

        # 3) spine 순서대로 XHTML을 읽어 본문을 조립합니다.
        chapter_bodies = []  # (제목 또는 None, 본문 텍스트)
        for idx, idref in enumerate(spine_ids):
            if idref not in manifest:
                continue
            href, is_nav, _media = manifest[idref]
            if is_nav:
                continue
            zip_name = unquote(posixpath.normpath(posixpath.join(opf_dir, href) if opf_dir else href))
            if zip_name not in names:
                continue
            try:
                xhtml = _decode_xml_bytes(zf.read(zip_name))
            except Exception:
                continue
            parser = _EpubTextExtractor()
            try:
                parser.feed(xhtml)
                parser.close()
            except Exception:
                continue  # 깨진 한 장은 건너뛰고 나머지는 계속 읽습니다.
            body = _collapse_blank_lines(parser.text)
            if not body:
                continue
            # 장 제목 결정 우선순위: 책의 정식 목차(NCX/nav) → 문서 <title>(파일명·
            # 페이지 라벨 제외) → 문서의 첫 제목(h1~h3) → 본문 첫 줄 → '장 N' 폴백
            title = None
            toc_title = toc_map["full"].get(zip_name) or toc_map["base"].get(posixpath.basename(zip_name))
            if toc_title and not _is_bad_title(toc_title):
                title = toc_title
            if not title and parser.doc_title and not _is_bad_title(parser.doc_title):
                title = parser.doc_title
            if not title:
                title = (parser.first_heading or _chapter_title_from_body(body)
                         or f"장 {len(chapter_bodies) + 1}")
            chapter_bodies.append((title.strip(), body))

        if not chapter_bodies:
            raise EpubError("읽을 수 있는 본문이 없습니다. EPUB 구조를 인식하지 못했습니다.")

        # 4) 장 사이에 빈 줄을 하나 두고 이어 붙이며 시작 줄 번호를 기록합니다.
        all_lines = []
        chapters = []
        for title, body in chapter_bodies:
            if all_lines:
                all_lines.append("")  # 장 구분 빈 줄
            chapters.append((title, len(all_lines) + 1))
            all_lines.extend(body.splitlines())
        return {"text": "\n".join(all_lines), "chapters": chapters}


# ----------------------------------------------------------------------
# 7. 찾기 / 찾아바꾸기 대화상자
# ----------------------------------------------------------------------
class FindReplaceDialog(tk.Toplevel):
    def __init__(self, parent, editor_text, mode="find"):
        super().__init__(parent)
        self.editor = editor_text
        self.parent = parent
        self.mode = mode
        
        self.title("찾기" if mode == "find" else "찾아 바꾸기")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.setup_ui()
        self.center_window()

    def setup_ui(self):
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="찾을 내용:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.find_entry = ttk.Entry(frame, width=30)
        self.find_entry.grid(row=0, column=1, sticky=tk.EW, padx=(4, 0), pady=2)
        self.find_entry.focus_set()

        if self.mode == "replace":
            ttk.Label(frame, text="바꿀 내용:").grid(row=1, column=0, sticky=tk.W, pady=2)
            self.replace_entry = ttk.Entry(frame, width=30)
            self.replace_entry.grid(row=1, column=1, sticky=tk.EW, padx=(4, 0), pady=2)

        # 옵션
        self.var_case = tk.BooleanVar(value=False)
        self.chk_case = ttk.Checkbutton(frame, text="대소문자 구분", variable=self.var_case)
        row_opt = 2 if self.mode == "replace" else 1
        self.chk_case.grid(row=row_opt, column=0, columnspan=2, sticky=tk.W, pady=(4, 2))

        # 버튼들 (컴팩트하게 우측 정렬)
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=row_opt + 1, column=0, columnspan=2, pady=(8, 0), sticky=tk.E)

        if self.mode == "find":
            ttk.Button(btn_frame, text="다음 찾기", command=self.find_next, width=10).pack(side=tk.LEFT, padx=3)
            ttk.Button(btn_frame, text="이전 찾기", command=self.find_prev, width=10).pack(side=tk.LEFT, padx=3)
        else:
            ttk.Button(btn_frame, text="다음 찾기", command=self.find_next, width=9).pack(side=tk.LEFT, padx=2)
            ttk.Button(btn_frame, text="바꾸기", command=self.replace_one, width=8).pack(side=tk.LEFT, padx=2)
            ttk.Button(btn_frame, text="모두 바꾸기", command=self.replace_all, width=10).pack(side=tk.LEFT, padx=2)

        ttk.Button(btn_frame, text="닫기", command=self.destroy, width=7).pack(side=tk.LEFT, padx=(6, 0))

        self.bind("<Return>", lambda e: self.find_next())
        self.bind("<Escape>", lambda e: self.destroy())

    def center_window(self):
        self.update_idletasks()
        # 부모(메인) 창 기준으로 중앙 배치 (다중모니터/DPI에서 화면 기준 (0,0) 문제 방지)
        try:
            parent = self.parent
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
        except Exception:
            px = py = 0
            pw = self.winfo_screenwidth()
            ph = self.winfo_screenheight()
        w = self.winfo_width()
        h = self.winfo_height()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        self.geometry(f'+{x}+{y}')

    def get_search_text(self):
        return self.find_entry.get()

    def find_next(self):
        target = self.get_search_text()
        if not target:
            return
        nocase = not self.var_case.get()
        idx = self.editor.search(target, tk.INSERT, stopindex=tk.END, nocase=nocase)
        if not idx:
            # 문서 처음부터 재검색 (순환)
            idx = self.editor.search(target, "1.0", stopindex=tk.INSERT, nocase=nocase)
        
        if idx:
            end_idx = f"{idx}+{len(target)}c"
            self.editor.tag_remove("search_highlight", "1.0", tk.END)
            self.editor.tag_add("search_highlight", idx, end_idx)
            self.editor.tag_config("search_highlight", background="#FFE066", foreground="#000000")
            self.editor.mark_set(tk.INSERT, end_idx)
            self.editor.see(idx)
        else:
            messagebox.showinfo("찾기", f"'{target}'을(를) 찾을 수 없습니다.", parent=self)

    def find_prev(self):
        target = self.get_search_text()
        if not target:
            return
        nocase = not self.var_case.get()
        idx = self.editor.search(target, tk.INSERT, stopindex="1.0", backwards=True, nocase=nocase)
        if not idx:
            idx = self.editor.search(target, tk.END, stopindex=tk.INSERT, backwards=True, nocase=nocase)
        
        if idx:
            end_idx = f"{idx}+{len(target)}c"
            self.editor.tag_remove("search_highlight", "1.0", tk.END)
            self.editor.tag_add("search_highlight", idx, end_idx)
            self.editor.tag_config("search_highlight", background="#FFE066", foreground="#000000")
            self.editor.mark_set(tk.INSERT, idx)
            self.editor.see(idx)
        else:
            messagebox.showinfo("찾기", f"'{target}'을(를) 찾을 수 없습니다.", parent=self)

    def replace_one(self):
        target = self.get_search_text()
        replacement = self.replace_entry.get()
        if not target:
            return
        sel = self.editor.tag_ranges(tk.SEL)
        if sel:
            selected_text = self.editor.get(sel[0], sel[1])
            if (self.var_case.get() and selected_text == target) or \
               (not self.var_case.get() and selected_text.lower() == target.lower()):
                self.editor.delete(sel[0], sel[1])
                self.editor.insert(sel[0], replacement)
        self.find_next()

    def replace_all(self):
        target = self.get_search_text()
        replacement = self.replace_entry.get()
        if not target:
            return
        nocase = not self.var_case.get()
        count = 0
        self.editor.tag_remove("search_highlight", "1.0", tk.END)
        
        idx = "1.0"
        while True:
            idx = self.editor.search(target, idx, stopindex=tk.END, nocase=nocase)
            if not idx:
                break
            end_idx = f"{idx}+{len(target)}c"
            self.editor.delete(idx, end_idx)
            self.editor.insert(idx, replacement)
            idx = f"{idx}+{len(replacement)}c"
            count += 1
            
        messagebox.showinfo("찾아 바꾸기", f"총 {count}개의 항목을 바꿨습니다.", parent=self)


# ----------------------------------------------------------------------
# 8. 설정 대화상자
# ----------------------------------------------------------------------
class SettingsDialog(tk.Toplevel):
    def __init__(self, parent, current_config, apply_callback):
        super().__init__(parent)
        self.parent = parent
        self.config = dict(current_config)
        self.apply_callback = apply_callback

        self.title("설정 (Font & Color)")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.setup_ui()
        self.center_window()

    def setup_ui(self):
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        # 폰트 선택
        ttk.Label(frame, text="글꼴 (Font):").grid(row=0, column=0, sticky=tk.W, pady=3)
        available_fonts = sorted(list(set(font.families())))
        # 대표 한글 폰트 상단 배치
        korean_preferred = ["나눔고딕", "NanumGothic", "맑은 고딕", "Malgun Gothic", "Noto Sans CJK KR", "굴림", "Batang"]
        for kf in reversed(korean_preferred):
            if kf in available_fonts:
                available_fonts.remove(kf)
                available_fonts.insert(0, kf)

        self.font_cb = ttk.Combobox(frame, values=available_fonts, width=24, state="readonly")
        curr_font = self.config.get("font_family", "NanumGothic")
        if curr_font in available_fonts:
            self.font_cb.set(curr_font)
        else:
            self.font_cb.set(available_fonts[0] if available_fonts else "Sans")
        self.font_cb.grid(row=0, column=1, columnspan=2, sticky=tk.W, pady=3)

        # 글자 크기
        ttk.Label(frame, text="글자 크기:").grid(row=1, column=0, sticky=tk.W, pady=3)
        self.size_sp = ttk.Spinbox(frame, from_=8, to=72, width=8)
        self.size_sp.set(self.config.get("font_size", 13))
        self.size_sp.grid(row=1, column=1, sticky=tk.W, pady=3)

        # 줄 간격
        ttk.Label(frame, text="줄 간격 (Spacing):").grid(row=2, column=0, sticky=tk.W, pady=3)
        self.spacing_sp = ttk.Spinbox(frame, from_=0, to=30, width=8)
        self.spacing_sp.set(self.config.get("line_spacing", 4))
        self.spacing_sp.grid(row=2, column=1, sticky=tk.W, pady=3)

        # 색상 설정 버튼들
        ttk.Label(frame, text="배경 색상:").grid(row=3, column=0, sticky=tk.W, pady=3)
        self.bg_btn = tk.Button(frame, text="   ", bg=self.config.get("bg_color", "#FAF9F5"), 
                                command=self.choose_bg, width=8, relief="ridge")
        self.bg_btn.grid(row=3, column=1, sticky=tk.W, pady=3)

        ttk.Label(frame, text="글자 색상:").grid(row=4, column=0, sticky=tk.W, pady=3)
        self.fg_btn = tk.Button(frame, text="   ", bg=self.config.get("fg_color", "#1F1F1F"), 
                                command=self.choose_fg, width=8, relief="ridge")
        self.fg_btn.grid(row=4, column=1, sticky=tk.W, pady=3)

        # 하단 버튼
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=5, column=0, columnspan=3, pady=(8, 0), sticky=tk.E)

        ttk.Button(btn_frame, text="확인", command=self.on_ok, width=8).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_frame, text="취소", command=self.destroy, width=8).pack(side=tk.LEFT, padx=3)

    def choose_bg(self):
        color = colorchooser.askcolor(initialcolor=self.config.get("bg_color", "#FAF9F5"), title="배경색 선택")
        if color[1]:
            self.config["bg_color"] = color[1]
            self.bg_btn.config(bg=color[1])

    def choose_fg(self):
        color = colorchooser.askcolor(initialcolor=self.config.get("fg_color", "#1F1F1F"), title="글자색 선택")
        if color[1]:
            self.config["fg_color"] = color[1]
            self.fg_btn.config(bg=color[1])

    def center_window(self):
        self.update_idletasks()
        # 부모(메인) 창 기준으로 중앙 배치 (다중모니터/DPI에서 화면 기준 (0,0) 문제 방지)
        try:
            parent = self.parent
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
        except Exception:
            px = py = 0
            pw = self.winfo_screenwidth()
            ph = self.winfo_screenheight()
        w = self.winfo_width()
        h = self.winfo_height()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        self.geometry(f'+{x}+{y}')

    def on_ok(self):
        try:
            self.config["font_family"] = self.font_cb.get()
            self.config["font_size"] = int(self.size_sp.get())
            self.config["line_spacing"] = int(self.spacing_sp.get())
            self.apply_callback(self.config)
            self.destroy()
        except ValueError:
            messagebox.showerror("오류", "올바른 숫자 값을 입력해주세요.", parent=self)


# ----------------------------------------------------------------------
# 9. 메인 애플리케이션 클래스
# ----------------------------------------------------------------------
class HanViewApp(_HanViewTkBase):
    def __init__(self, initial_file=None):
        super().__init__()
        self.title(APP_TITLE)
        
        # 1. 설정 로드 먼저 수행
        self.positions = self.load_positions()
        self.config_data = self.load_config()

        # 2. 로드된 설정으로 geometry 적용
        saved_geo = self.config_data.get("geometry")
        if saved_geo:
            try:
                self.geometry(saved_geo)
            except Exception:
                self.geometry("900x700")
        else:
            self.geometry("900x700")

        self.current_filepath = None
        self.current_encoding = "utf-8"
        self.is_modified = False
        self.edit_mode = False  # 기본: 읽기 전용 모드
        self.autosave_paused = False   # 자동 저장 실패 시 수동 저장 성공까지 중지
        self.file_mtime = None  # 파일을 열었을 때의 mtime (외부 변경 감지용)
        self._save_hint_after_id = None  # 상태바 저장 피드백 지우는 after 예약 ID
        self.recent_popup = None  # 최근 파일 팝업(열려 있을 때만 생성)
        self.recent_popup_rows = None

        self.setup_icon()
        self.setup_ui()
        self.apply_theme()
        self.setup_dnd()

        # 인자 전달 시 해당 파일 오픈
        if initial_file and os.path.isfile(initial_file):
            self.open_file(initial_file)

        # 위치 자동 저장 타이머 (10초 주기)
        self.after(10000, self.periodic_save_position)

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def setup_icon(self):
        """창 아이콘 설정 (Windows .ico / Linux .png 지원)"""
        script_dir = Path(__file__).resolve().parent
        candidates = [
            script_dir / "hanview.ico",
            script_dir / "hanview.png",
            Path.home() / ".local/share/icons/hicolor/scalable/apps/hanview.png",
            Path("/usr/share/icons/hicolor/scalable/apps/hanview.png"),
        ]

        # 1. Windows iconbitmap (.ico 우선)
        if platform.system() == "Windows":
            for path in candidates:
                if path.suffix == ".ico" and path.is_file():
                    try:
                        self.iconbitmap(default=str(path))
                        return
                    except Exception:
                        pass

        # 2. Tk iconphoto (.png fallback 또는 Linux 기본)
        for path in candidates:
            if path.suffix == ".png" and path.is_file():
                try:
                    self._app_icon = tk.PhotoImage(file=str(path))
                    self.iconphoto(True, self._app_icon)
                    return
                except Exception:
                    pass

    def load_config(self):
        default_config = {
            "font_family": "NanumGothic" if platform.system() != "Windows" else "Malgun Gothic",
            "font_size": 13,
            "line_spacing": 4,
            "bg_color": "#FAF9F5",
            "fg_color": "#1F1F1F",
            "night_mode": False,
            "word_wrap": True,
            "autosave": True,
            "recent_files": []
        }
        if os.path.isfile(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    default_config.update(saved)
            except Exception:
                pass
        return default_config

    def save_config(self):
        try:
            atomic_write_bytes(
                CONFIG_FILE,
                json.dumps(self.config_data, ensure_ascii=False, indent=2).encode("utf-8"),
            )
        except Exception:
            pass

    def load_positions(self):
        if os.path.isfile(POSITIONS_FILE):
            try:
                with open(POSITIONS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_positions(self):
        """이어읽기 기록을 저장합니다.

        저장할 때마다 최근 POSITIONS_KEEP개만 남겨 수백 개 기록이 쌓이는
        것을 막고, 원자적 저장으로 파일이 반쪽이 되지 않게 합니다.
        """
        try:
            self.positions = prune_positions(self.positions)
            atomic_write_bytes(
                POSITIONS_FILE,
                json.dumps(self.positions, ensure_ascii=False, indent=2).encode("utf-8"),
            )
        except Exception:
            pass

    def setup_ui(self):
        # 1. 메뉴바
        self.menubar = tk.Menu(self)
        self.config(menu=self.menubar)

        # 파일 메뉴
        self.file_menu = tk.Menu(self.menubar, tearoff=0)
        self.file_menu.add_command(label="📄 새 파일 (Ctrl+N)", command=self.cmd_new)
        self.file_menu.add_command(label="📂 파일 열기... (Ctrl+O)", command=self.cmd_open)
        
        # 최근 파일은 일반 위젯 팝업으로 표시한다. Windows 네이티브 메뉴는
        # 게시 중 마우스 입력을 자체 소비해 항목 위젯에 우클릭 바인딩을 걸어도
        # 이벤트가 전달되지 않기 때문이다 (show_recent_popup 참고).
        self.file_menu.add_command(label="🕒 최근 파일", command=self.show_recent_popup)
        
        self.file_menu.add_separator()
        self.file_menu.add_command(label="💾 저장 (Ctrl+S)", command=self.cmd_save)
        self.file_menu.add_command(label="📤 다른 이름으로 저장... (Ctrl+Shift+S)", command=self.cmd_save_as)
        self.file_menu.add_separator()
        self.file_menu.add_command(label="🚪 종료 (Alt+F4)", command=self.on_close)
        self.menubar.add_cascade(label="파일", menu=self.file_menu)

        # 편집 메뉴
        self.edit_menu = tk.Menu(self.menubar, tearoff=0)
        self.var_edit_mode = tk.BooleanVar(value=False)
        self.edit_menu.add_checkbutton(label="✏️ 편집 모드 전환 (Ctrl+E)", variable=self.var_edit_mode, command=self.toggle_edit_mode)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="↩️ 실행 취소 (Ctrl+Z)", command=lambda: self.editor.edit_undo() if self.edit_mode else None)
        self.edit_menu.add_command(label="↪️ 다시 실행 (Ctrl+Y)", command=lambda: self.editor.edit_redo() if self.edit_mode else None)
        self.edit_menu.add_separator()
        self.edit_menu.add_command(label="🔍 찾기... (Ctrl+F)", command=self.cmd_find)
        self.edit_menu.add_command(label="🔁 찾아 바꾸기... (Ctrl+H)", command=self.cmd_replace)
        self.edit_menu.add_separator()
        self.var_autosave = tk.BooleanVar(value=self.config_data.get("autosave", True))
        self.edit_menu.add_checkbutton(label="💾 자동 저장 (10초)", variable=self.var_autosave, command=self.toggle_autosave)
        self.menubar.add_cascade(label="편집", menu=self.edit_menu)

        # 보기 메뉴
        self.view_menu = tk.Menu(self.menubar, tearoff=0)
        self.view_menu.add_command(label="🎨 글꼴 및 색상 설정... (Ctrl+,)", command=self.cmd_settings)
        self.var_night = tk.BooleanVar(value=self.config_data.get("night_mode", False))
        self.var_enc = tk.StringVar(value="auto")
        self.view_menu.add_checkbutton(label="🌙 야간 모드 (Ctrl+Shift+N)", variable=self.var_night, command=self.toggle_night_mode)
        
        self.var_wrap = tk.BooleanVar(value=self.config_data.get("word_wrap", True))
        self.view_menu.add_checkbutton(label="🔄 자동 줄바꿈 (Ctrl+W)", variable=self.var_wrap, command=self.toggle_word_wrap)
        
        self.var_fullscreen = tk.BooleanVar(value=False)
        self.view_menu.add_checkbutton(label="🖥️ 전체 화면 (F11)", variable=self.var_fullscreen, command=self.toggle_fullscreen)

        self.view_menu.add_separator()
        self.view_menu.add_command(label="➕ 글자 확대 (Ctrl++)", command=lambda: self.zoom_font(1))
        self.view_menu.add_command(label="➖ 글자 축소 (Ctrl+-)", command=lambda: self.zoom_font(-1))
        self.view_menu.add_command(label="🔄 글자 크기 초기화 (Ctrl+0)", command=self.reset_font_zoom)
        self.view_menu.add_separator()
        self.var_toc = tk.BooleanVar(value=False)
        self.view_menu.add_checkbutton(label="📑 목차 보기", variable=self.var_toc, command=self.toggle_toc)
        self.view_menu.add_separator()
        # 인코딩 재열기 캐스케이드 메뉴 (self.enc_menu 생성)
        self.enc_menu = tk.Menu(self.view_menu, tearoff=0)
        self._build_enc_menu(self.enc_menu)
        self.view_menu.add_cascade(label="🌐 인코딩 변경하여 다시 열기", menu=self.enc_menu)
        self.menubar.add_cascade(label="보기", menu=self.view_menu)

        # 도움말 메뉴
        self.help_menu = tk.Menu(self.menubar, tearoff=0)
        self.help_menu.add_command(label="ℹ️ 정보 (F1)", command=self.show_about)
        self.menubar.add_cascade(label="도움말", menu=self.help_menu)

        # 2. 상태바 (하단) — 확장되는 메인 프레임보다 먼저 pack하여 높이 확보
        self.statusbar = ttk.Frame(self, padding=(8, 4))
        self.statusbar.pack(fill=tk.X, side=tk.BOTTOM)

        self.lbl_mode = ttk.Label(self.statusbar, text="[읽기 전용]", font=("Sans", 9, "bold"))
        self.lbl_mode.pack(side=tk.LEFT, padx=(0, 8))

        self.lbl_filepath = ttk.Label(self.statusbar, text="파일 없음", relief=tk.SUNKEN, anchor=tk.W, padding=(4, 2))
        self.lbl_filepath.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        self.btn_encoding = ttk.Button(self.statusbar, text="인코딩: -", command=self.popup_encoding_menu)
        self.btn_encoding.pack(side=tk.LEFT, padx=(0, 8))

        self.lbl_pos = ttk.Label(self.statusbar, text="1줄, 1열 | 0%")
        self.lbl_pos.pack(side=tk.RIGHT)

        # 저장 피드백 힌트 (팝업 대체: 3초 표시 후 사라짐) — 위치 표시 왼쪽에 배치
        self.lbl_save_hint = ttk.Label(self.statusbar, text="", foreground="#2E7D32")
        self.lbl_save_hint.pack(side=tk.RIGHT, padx=(0, 8))

        # 3. 메인 텍스트 프레임 & 스크롤바 (상태바 위 남은 공간 채움)
        # 3-1. 목차 사이드바 (EPUB 전자책을 열 때만 표시)
        self.toc_frame = ttk.Frame(self, width=190)
        self.toc_frame.pack_propagate(False)  # pack 숨김/표시 시에도 폭 유지
        self.toc_tree = ttk.Treeview(self.toc_frame, show="tree", selectmode="browse")
        toc_scroll = ttk.Scrollbar(self.toc_frame, orient=tk.VERTICAL, command=self.toc_tree.yview)
        self.toc_tree.configure(yscrollcommand=toc_scroll.set)
        self.toc_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        toc_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.toc_tree.bind("<<TreeviewSelect>>", self.on_toc_select)
        self._toc_lines = {}   # Treeview 항목 id -> 시작 줄 번호
        self._chapters = []    # 마지막으로 표시한 (제목, 시작 줄) 목록
        self._toc_iids = []    # 장 순서대로 정렬된 Treeview 항목 id
        self._toc_current_iid = None  # 현재 장 하이라이트 항목

        # 목차 폭을 저장된 값으로 복원하고 조절 그립을 준비합니다.
        try:
            toc_width = max(120, min(520, int(self.config_data.get("toc_width", 190))))
        except (TypeError, ValueError):
            toc_width = 190
        self.toc_frame.config(width=toc_width)
        self.toc_grip = tk.Canvas(self, width=4, cursor="sb_h_double_arrow",
                                  highlightthickness=0, bd=0, background="#C8C8C8")
        self.toc_grip.bind("<ButtonPress-1>", self._on_toc_grip_press)
        self.toc_grip.bind("<B1-Motion>", self._on_toc_grip_drag)
        self.toc_grip.bind("<ButtonRelease-1>", self._on_toc_grip_release)

        # 3-2. 본문 영역
        self.main_frame = ttk.Frame(self)
        self.main_frame.pack(fill=tk.BOTH, expand=True, side=tk.TOP)

        self.scrollbar = ttk.Scrollbar(self.main_frame, orient=tk.VERTICAL)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.editor = tk.Text(
            self.main_frame,
            wrap=tk.WORD,
            undo=True,
            autoseparators=True,
            yscrollcommand=self.on_editor_yview,
            bd=0,
            padx=16,
            pady=16,
            highlightthickness=0
        )
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.scrollbar.config(command=self.editor.yview)

        # 기본 상태: 읽기 전용
        self.set_editor_state(read_only=True)

        # 단축키 및 이벤트 바인딩
        self.bind_events()

    def set_editor_state(self, read_only: bool):
        self.edit_mode = not read_only
        self.var_edit_mode.set(self.edit_mode)
        if read_only:
            self.editor.config(state=tk.DISABLED)
            if hasattr(self, "lbl_mode"):
                self.lbl_mode.config(text="[읽기 전용]", foreground="#555555")
        else:
            self.editor.config(state=tk.NORMAL)
            if hasattr(self, "lbl_mode"):
                self.lbl_mode.config(text="[편집 모드]", foreground="#007ACC")

    def toggle_edit_mode(self):
        new_state = not self.edit_mode
        if new_state and is_epub_file(self.current_filepath):
            messagebox.showinfo(
                "편집 모드",
                "EPUB 전자책은 원본이 HTML 구조라 편집해 저장할 수 없습니다.\n(읽기 전용으로 유지됩니다)"
            )
            return
        self.set_editor_state(read_only=not new_state)

    def bind_events(self):
        self.bind("<Control-o>", lambda e: self.cmd_open())
        self.bind("<Control-O>", lambda e: self.cmd_open())
        self.bind("<Control-s>", lambda e: self.cmd_save())
        self.bind("<Control-S>", lambda e: self.cmd_save_as())
        self.bind("<Control-e>", lambda e: self.toggle_edit_mode())
        self.bind("<Control-E>", lambda e: self.toggle_edit_mode())
        self.bind("<Control-f>", lambda e: self.cmd_find())
        self.bind("<Control-F>", lambda e: self.cmd_find())
        self.bind("<Control-h>", lambda e: self.cmd_replace())
        self.bind("<Control-H>", lambda e: self.cmd_replace())
        self.bind("<Control-n>", lambda e: self.cmd_new())
        self.bind("<Control-N>", lambda e: self.cmd_new())
        self.bind("<Control-Shift-N>", lambda e: self.toggle_night_mode())
        self.bind("<Control-Shift-n>", lambda e: self.toggle_night_mode())

        # 장 이동 (EPUB 목차): Ctrl+PgDn 다음 장, Ctrl+PgUp 이전 장
        self.bind("<Control-Next>", lambda e: self.goto_next_chapter())
        self.bind("<Control-Prior>", lambda e: self.goto_prev_chapter())
        self.bind("<Control-comma>", lambda e: self.cmd_settings())
        self.bind("<F1>", lambda e: self.show_about())

        # 보기 옵션
        self.bind("<Control-w>", lambda e: self.toggle_word_wrap())
        self.bind("<Control-W>", lambda e: self.toggle_word_wrap())
        self.bind("<F11>", self.toggle_fullscreen)
        self.bind("<Escape>", self.on_escape_fullscreen)

        # Zoom
        self.bind("<Control-plus>", lambda e: self.zoom_font(1))
        self.bind("<Control-equal>", lambda e: self.zoom_font(1))
        self.bind("<Control-minus>", lambda e: self.zoom_font(-1))
        self.bind("<Control-0>", lambda e: self.reset_font_zoom())

        # 마우스 휠 줌 (Ctrl + Wheel)
        self.editor.bind("<Control-MouseWheel>", self.on_mousewheel_zoom)
        # Linux 지원 (Button-4 / Button-5)
        self.editor.bind("<Control-Button-4>", lambda e: self.zoom_font(1))
        self.editor.bind("<Control-Button-5>", lambda e: self.zoom_font(-1))

        # 위치 상태바 업데이트 및 변경사항 감지
        self.editor.bind("<KeyRelease>", self.on_editor_activity)
        self.editor.bind("<ButtonRelease>", self.on_editor_activity)
        self.editor.bind("<<Scroll>>", self.on_editor_activity)

    def setup_dnd(self):
        """OS 드래그&드롭 지원 등록 (tkinterdnd2).

        기존 tk.Tk에 tkdnd 확장을 붙여 탐색기 등에서 파일을 끌어다 놓으면
        바로 열리게 합니다. tkinterdnd2 미설치 또는 tkdnd 로드 실패 시
        조용히 건너뛰므로 프로그램은 항상 정상 실행됩니다(폴백).
        """
        self.dnd_version = None
        if not HAS_DND:
            return
        try:
            self.dnd_version = TkinterDnD.require(self)
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self.on_drop_file)
        except Exception:
            self.dnd_version = None

    def on_drop_file(self, event):
        """탐색기 등 외부에서 파일을 끌어다 놓으면 첫 번째 파일을 엽니다."""
        paths = parse_dropped_paths(event.data)
        files = [p for p in paths if os.path.isfile(p)]
        if files and self.check_modified_save_prompt():
            self.open_file(files[0])
        return getattr(event, "action", None)

    def on_mousewheel_zoom(self, event):
        if event.delta > 0:
            self.zoom_font(1)
        else:
            self.zoom_font(-1)
        return "break"

    def apply_theme(self):
        cfg = self.config_data
        font_family = cfg.get("font_family", "NanumGothic")
        font_size = cfg.get("font_size", 13)
        line_spacing = cfg.get("line_spacing", 4)
        is_night = cfg.get("night_mode", False)

        if is_night:
            bg = "#1E1E1E"
            fg = "#D4D4D4"
            select_bg = "#264F78"
            select_fg = "#FFFFFF"
            insert_bg = "#FFFFFF"
        else:
            bg = cfg.get("bg_color", "#FAF9F5")
            fg = cfg.get("fg_color", "#1F1F1F")
            select_bg = "#B5D6FD"
            select_fg = "#000000"
            insert_bg = "#000000"

        editor_font = font.Font(family=font_family, size=font_size)
        wrap_mode = tk.WORD if cfg.get("word_wrap", True) else tk.NONE
        self.editor.config(
            font=editor_font,
            wrap=wrap_mode,
            bg=bg,
            fg=fg,
            selectbackground=select_bg,
            selectforeground=select_fg,
            insertbackground=insert_bg,
            spacing1=line_spacing // 2,
            spacing3=line_spacing // 2
        )

        # 목차 사이드바(EPUB)도 본문 테마에 맞춥니다.
        try:
            style = ttk.Style(self)
            style.configure(
                "Treeview",
                background=bg,
                foreground=fg,
                fieldbackground=bg,
                rowheight=24,
                borderwidth=0,
            )
            style.map(
                "Treeview",
                background=[("selected", select_bg)],
                foreground=[("selected", select_fg)],
            )
            # 목차의 현재 장 하이라이트(항목 태그)도 본문 테마를 따릅니다.
            self.toc_tree.tag_configure("current", background=select_bg, foreground=select_fg)
        except Exception:
            pass

    def toggle_night_mode(self):
        new_mode = not self.config_data.get("night_mode", False)
        self.config_data["night_mode"] = new_mode
        self.var_night.set(new_mode)
        self.apply_theme()
        self.save_config()

    def toggle_word_wrap(self):
        new_wrap = not self.config_data.get("word_wrap", True)
        self.config_data["word_wrap"] = new_wrap
        self.var_wrap.set(new_wrap)
        self.apply_theme()
        self.save_config()

    def toggle_fullscreen(self, event=None):
        is_fs = not self.attributes("-fullscreen")
        self.attributes("-fullscreen", is_fs)
        self.var_fullscreen.set(is_fs)
        return "break"

    def on_escape_fullscreen(self, event=None):
        # 전체 화면 상태에서만 Esc로 해제 (일반 상태에서는 무시)
        if self.attributes("-fullscreen"):
            self.attributes("-fullscreen", False)
            self.var_fullscreen.set(False)
        return "break"

    def zoom_font(self, delta):
        curr_size = self.config_data.get("font_size", 13)
        new_size = max(8, min(72, curr_size + delta))
        self.config_data["font_size"] = new_size
        self.apply_theme()
        self.save_config()

    def reset_font_zoom(self):
        self.config_data["font_size"] = 13
        self.apply_theme()
        self.save_config()

    def cmd_settings(self):
        SettingsDialog(self, self.config_data, self.on_settings_applied)

    def on_settings_applied(self, new_config):
        self.config_data.update(new_config)
        self.apply_theme()
        self.save_config()

    def _build_enc_menu(self, menu):
        """인코딩 목록을 주어진 메뉴에 채우는 헬퍼 (캐스케이드 & 팝업 공용)"""
        for label, enc in ENCODINGS:
            menu.add_command(label=label, command=lambda e=enc: self.change_encoding(e))

    def popup_encoding_menu(self):
        # 캐스케이드 메뉴(self.enc_menu)와 별개의 팝업으로 생성해 post() 시 충돌 방지
        popup = tk.Menu(self, tearoff=0)
        self._build_enc_menu(popup)
        popup.post(self.btn_encoding.winfo_rootx(), self.btn_encoding.winfo_rooty() + self.btn_encoding.winfo_height())

    def add_recent_file(self, filepath):
        recents = self.config_data.get("recent_files", [])
        abspath = os.path.abspath(filepath)
        if abspath in recents:
            recents.remove(abspath)
        recents.insert(0, abspath)
        self.config_data["recent_files"] = recents[:10]  # 최대 10개
        self.save_config()
        self._refresh_recent_popup()

    def show_recent_popup(self):
        """최근 파일 목록을 일반 위젯 팝업으로 표시합니다.

        네이티브 메뉴 대신 일반 위젯을 쓰는 이유는 항목 우클릭을 지원하기
        위해서입니다. Windows에서 게시된 네이티브 메뉴는 마우스 입력을
        자체 소비하므로 메뉴 위젯에 바인딩한 <Button-3>이 전달되지 않지만,
        일반 위젯은 우클릭 이벤트를 정상적으로 받습니다.

        항목 좌클릭: 파일 열기 / 항목 우클릭: 삭제 메뉴 표시.
        """
        self._close_recent_popup()
        is_night = self.config_data.get("night_mode", False)
        bg = "#2B2B2B" if is_night else "#FFFFFF"
        fg = "#D4D4D4" if is_night else "#1F1F1F"
        hover = "#3A3A3A" if is_night else "#E8F0FE"
        muted = "#9E9E9E" if is_night else "#8A8A8A"
        border = "#666666" if is_night else "#B9B9B9"
        self._recent_colors = (bg, fg, hover, muted)

        popup = tk.Toplevel(self)
        self.recent_popup = popup
        popup.overrideredirect(True)
        popup.configure(bg=border, padx=1, pady=1)
        self.recent_popup_rows = tk.Frame(popup, bg=bg)
        self.recent_popup_rows.pack(fill="both", expand=True)
        self._rebuild_recent_rows()

        popup.update_idletasks()
        # 팝업을 메인 창 좌상단(네이티브 메뉴 드롭다운이 열리던 위치) 안에 표시한다.
        # overrideredirect 창은 포인터 기준으로 위치를 지정해도 실제 데스크톱에서
        # (0,0)에 머무르며 메인 창에 가려 보이지 않는 사례가 있어(프로브3 실측)
        # 메인 창 좌표를 기준으로 둔다.
        px, py = self.winfo_rootx() + 8, self.winfo_rooty() + 30
        popup.geometry(f"+{px}+{py}")
        popup.lift()

        # 팝업 바깥 클릭 시 닫기. 메인 창에 바인딩하면 팝업(자식) 클릭도
        # 함께 전달되므로, 핸들러에서 팝업 내부 클릭은 무시합니다.
        popup.bind("<Escape>", lambda e: self._close_recent_popup())
        self._recent_global_click_id = self.bind(
            "<Button-1>", self._on_recent_global_click, add="+")
        popup.bind("<Destroy>", self._on_recent_popup_destroy, add="+")

    def _rebuild_recent_rows(self):
        """팝업 안 항목 행을 현재 최근 목록 기준으로 다시 채웁니다."""
        rows = self.recent_popup_rows
        if rows is None or not rows.winfo_exists():
            return
        for child in rows.winfo_children():
            child.destroy()
        bg, fg, hover, muted = self._recent_colors

        recents = [p for p in self.config_data.get("recent_files", [])
                   if os.path.exists(p)]
        if not recents:
            empty = tk.Label(rows, text="(없음)", bg=bg, fg=muted,
                             anchor="w", padx=14, pady=4)
            empty.pack(fill="x")
        else:
            for path in recents:
                row = tk.Label(rows, text=self._recent_row_label(path),
                               bg=bg, fg=fg, anchor="w", padx=14, pady=4,
                               cursor="hand2")
                row.pack(fill="x")
                row.bind("<Enter>", lambda e, w=row: w.config(bg=hover))
                row.bind("<Leave>", lambda e, w=row: w.config(bg=bg))
                row.bind("<Button-1>",
                         lambda e, p=path: self._on_recent_row_click(p, e))
                row.bind("<Button-3>",
                         lambda e, p=path: self._on_recent_row_right_click(p, e))

        tk.Frame(rows, height=1, bg=muted).pack(fill="x", pady=(2, 0))
        clear_row = tk.Label(rows, text="🗑️ 최근 파일 목록 전체 지우기",
                             bg=bg, fg=fg, anchor="w", padx=14, pady=4,
                             cursor="hand2")
        clear_row.pack(fill="x")
        clear_row.bind("<Enter>", lambda e, w=clear_row: w.config(bg=hover))
        clear_row.bind("<Leave>", lambda e, w=clear_row: w.config(bg=bg))
        clear_row.bind("<Button-1>", lambda e: self.clear_recent_files())

        hint = tk.Label(rows, text="💡 좌클릭: 열기 · 우클릭: 삭제",
                        bg=bg, fg=muted, anchor="w", padx=14, pady=4)
        hint.pack(fill="x")

    @staticmethod
    def _recent_row_label(path):
        """행에 표시할 경로 텍스트. 지나치게 긴 경로는 앞을 줄여 파일명을 보여줍니다."""
        if len(path) <= 90:
            return path
        return "…" + path[-89:]

    def _refresh_recent_popup(self):
        """팝업이 열려 있으면 내용을 현재 목록으로 갱신합니다."""
        popup = getattr(self, "recent_popup", None)
        if popup is not None and popup.winfo_exists():
            self._rebuild_recent_rows()

    def _close_recent_popup(self):
        self._unbind_recent_popup_global_click()
        popup = getattr(self, "recent_popup", None)
        self.recent_popup = None
        self.recent_popup_rows = None
        if popup is not None:
            try:
                if popup.winfo_exists():
                    popup.destroy()
            except tk.TclError:
                pass

    def _unbind_recent_popup_global_click(self):
        funcid = getattr(self, "_recent_global_click_id", None)
        if funcid:
            try:
                self.unbind("<Button-1>", funcid)
            except Exception:
                pass
            self._recent_global_click_id = None

    def _on_recent_global_click(self, event):
        popup = getattr(self, "recent_popup", None)
        if popup is None or not popup.winfo_exists():
            return
        widget = event.widget
        while widget is not None:
            if widget is popup:
                return  # 팝업 내부 클릭은 각 행의 바인딩이 처리
            widget = getattr(widget, "master", None)
        self._close_recent_popup()

    def _on_recent_popup_destroy(self, event):
        # 앱 종료 등으로 팝업이 사라질 때 전역 바인딩만 정리 (재파괴 방지)
        if event.widget is getattr(self, "recent_popup", None):
            self._unbind_recent_popup_global_click()

    def _on_recent_row_click(self, path, event):
        self._close_recent_popup()
        self.open_file(path)

    def _on_recent_row_right_click(self, path, event):
        popup = getattr(self, "recent_popup", None)
        if popup is None or not popup.winfo_exists():
            return
        menu = self._build_recent_context_menu(path)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _build_recent_context_menu(self, path):
        """항목 우클릭에 표시할 삭제 메뉴를 만듭니다."""
        popup = getattr(self, "recent_popup")
        menu = tk.Menu(popup, tearoff=0)
        menu.add_command(label="🗑️ 목록에서 삭제",
                         command=lambda: self.remove_recent_file(path))
        return menu

    def remove_recent_file(self, filepath):
        """최근 파일 목록에서 지정 파일 하나만 제거합니다.

        파일이나 이어읽기 기록은 지우지 않습니다. 목록 정리일 뿐이라 파일을
        다시 열면 목록에 자연스럽게 돌아옵니다.
        """
        recents = self.config_data.get("recent_files", [])
        abspath = os.path.abspath(filepath)
        if abspath in recents:
            recents.remove(abspath)
            self.config_data["recent_files"] = recents
            self.save_config()
        self._refresh_recent_popup()

    def clear_recent_files(self):
        self.config_data["recent_files"] = []
        self.save_config()
        self._refresh_recent_popup()

    # ------------------------------------------------------------------
    # 파일 열기 & 자동 인코딩 감지 & 위치 복원
    # ------------------------------------------------------------------
    def cmd_new(self):
        """새 파일 생성 (메모장 기능)"""
        if not self.check_modified_save_prompt():
            return

        self.set_editor_state(read_only=False)
        self.editor.delete("1.0", tk.END)
        self.editor.edit_reset()
        self.is_modified = False

        self.current_filepath = None
        self.current_encoding = "utf-8"
        self.var_enc.set("utf-8")

        self.hide_toc()
        self.title(f"제목 없음 - {APP_TITLE}")
        self.lbl_filepath.config(text="새 파일 (메모)")
        self.btn_encoding.config(text="인코딩: UTF-8")
        self.update_status_position()

    def cmd_open(self):
        if not self.check_modified_save_prompt():
            return

        filetypes = [
            ("텍스트 파일", "*.txt *.log *.text *.md *.csv"),
            ("EPUB 전자책", "*.epub"),
            ("모든 파일", "*.*")
        ]
        filepath = filedialog.askopenfilename(filetypes=filetypes, title="텍스트 파일 열기")
        if filepath:
            self.open_file(filepath)

    def open_file(self, filepath: str, forced_encoding: str = None):
        if not os.path.isfile(filepath):
            messagebox.showerror("오류", f"파일을 찾을 수 없습니다:\n{filepath}")
            return

        # EPUB 전자책은 ZIP+XML 구조라 일반 인코딩 감지 경로를 타지 않습니다.
        # .epub 확장자인데 ZIP 매직이 없으면 손상된 파일로 안내합니다.
        if str(filepath).lower().endswith(".epub"):
            if not is_epub_file(filepath):
                messagebox.showerror(
                    "전자책 열기 실패",
                    f"올바른 EPUB 파일이 아닙니다 (손상되었을 수 있습니다):\n{filepath}"
                )
                return
            self.open_epub_file(filepath)
            return

        try:
            with open(filepath, "rb") as f:
                raw_bytes = f.read()
        except Exception as e:
            messagebox.showerror("오류", f"파일을 읽는 중 오류가 발생했습니다:\n{e}")
            return

        # 인코딩 결정
        if forced_encoding and forced_encoding != "auto":
            enc = forced_encoding
        else:
            enc = detect_encoding(raw_bytes)

        # 디코딩 시도
        try:
            content = raw_bytes.decode(enc)
        except UnicodeDecodeError:
            # 지정 또는 감지된 인코딩 실패 시 fallback (CP949 -> UTF-8 errors ignore)
            try:
                enc = "cp949"
                content = raw_bytes.decode(enc, errors='replace')
            except Exception:
                enc = "utf-8"
                content = raw_bytes.decode(enc, errors='replace')
            messagebox.showwarning("인코딩 경고", f"인코딩 디코딩에 일부 문자가 손실되었습니다. (적용 인코딩: {enc})")

        # 텍스트 에디터에 로드
        self.set_editor_state(read_only=False)
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", content)
        self.editor.edit_reset()
        self.is_modified = False

        # 일반 텍스트 파일이면 EPUB 목차 사이드바를 정리합니다.
        self.hide_toc()

        # 기본 모드: 읽기 전용 유지
        self.set_editor_state(read_only=True)

        self.current_filepath = os.path.abspath(filepath)
        self.current_encoding = enc
        self._refresh_file_mtime()
        self.var_enc.set(enc if enc in [e[1] for e in ENCODINGS] else "auto")

        self.lbl_filepath.config(text=self.current_filepath)
        self.btn_encoding.config(text=f"인코딩: {enc.upper()}")
        self.title(f"{os.path.basename(filepath)} - {APP_TITLE}")

        self.add_recent_file(self.current_filepath)

        # 위치 복원 (이어읽기)
        self.restore_position(self.current_filepath)

    def open_epub_file(self, filepath: str):
        """EPUB 전자책을 열어 본문을 표시하고 목차 사이드바를 보여줍니다."""
        try:
            result = extract_epub_text(filepath)
        except EpubError as e:
            messagebox.showerror("전자책 열기 실패", f"EPUB 파일을 열 수 없습니다:\n{e}")
            return
        except Exception as e:
            messagebox.showerror("전자책 열기 실패", f"EPUB 파일을 여는 중 오류가 발생했습니다:\n{e}")
            return

        self.set_editor_state(read_only=False)
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", result["text"])
        self.editor.edit_reset()
        self.is_modified = False
        # 전자책은 원본이 HTML 구조라 되돌릴 수 없으므로 항상 읽기 전용으로 유지합니다.
        self.set_editor_state(read_only=True)

        self.current_filepath = os.path.abspath(filepath)
        self.current_encoding = "epub"
        self._refresh_file_mtime()
        self.var_enc.set("auto")

        self.lbl_filepath.config(text=self.current_filepath)
        self.btn_encoding.config(text="인코딩: EPUB")
        self.title(f"{os.path.basename(filepath)} - {APP_TITLE}")

        self.add_recent_file(self.current_filepath)
        self.show_toc(result["chapters"])
        self.restore_position(self.current_filepath)

    # ------------------------------------------------------------------
    # 목차 사이드바 (EPUB)
    # ------------------------------------------------------------------
    def _pack_toc_visible(self):
        """목차를 표시하려면 pack 순서가 본문보다 앞서야 폭이 배정됩니다.

        packer는 pack 호출 순서대로 공간을 배정하기 때문에, 본문 프레임을
        먼저 pack하고 나중에 목차를 pack하면 본문(expand=True)이 공간을
        다 차지해 목차 폭이 0이 됩니다. 그래서 본문->목차->본문 순서로
        다시 pack해 목차가 왼쪽 폭을 먼저 받도록 합니다.
        """
        self.main_frame.pack_forget()
        self.toc_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 2))
        self.toc_grip.pack(side=tk.LEFT, fill=tk.Y)
        self.main_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

    def _pack_toc_hidden(self):
        """목차를 숨기고 본문 프레임을 전체 폭으로 복원합니다."""
        self.main_frame.pack_forget()
        self.toc_frame.pack_forget()
        self.toc_grip.pack_forget()
        self.main_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    def show_toc(self, chapters):
        """목차 사이드바를 장 목록으로 채우고 표시합니다."""
        self._chapters = list(chapters)
        self._toc_lines = {}
        self._toc_iids = []
        self._toc_current_iid = None
        self.toc_tree.delete(*self.toc_tree.get_children())
        for i, (title, start_line) in enumerate(self._chapters):
            label = title if title else f"장 {i + 1}"
            if len(label) > 40:
                label = label[:40] + "…"
            iid = self.toc_tree.insert("", tk.END, text=label)
            self._toc_lines[iid] = start_line
            self._toc_iids.append(iid)
        self.var_toc.set(True)
        self._pack_toc_visible()
        self.update_toc_highlight()

    def hide_toc(self):
        self.var_toc.set(False)
        self._pack_toc_hidden()

    def toggle_toc(self):
        """보기 메뉴의 목차 토글 (EPUB을 연 적이 있을 때만 다시 펼칠 수 있습니다)."""
        if self.toc_frame.winfo_manager():
            self.hide_toc()
        elif self._chapters:
            self.show_toc(self._chapters)
        else:
            self.var_toc.set(False)
            self.show_save_hint("목차는 전자책(EPUB)을 열 때 사용할 수 있습니다")

    def on_toc_select(self, event=None):
        """목차 항목 클릭 시 해당 장의 시작 위치로 이동합니다."""
        selection = self.toc_tree.selection()
        if not selection:
            return
        line = self._toc_lines.get(selection[0])
        if not line:
            return
        index = f"{line}.0"
        # 읽기 전용 상태에서도 커서 이동/화면 스크롤은 가능합니다.
        self.editor.mark_set(tk.INSERT, index)
        # see()는 점프 대상 줄을 화면 '하단' 가장자리에 두므로 화면 대부분이
        # 앞 장의 꼬리로 채워지고 @2,2 기준 하이라이트도 앞 장을 가리켜
        # 클릭한 항목과 두 줄이 밝아집니다. yview로 장의 시작을 화면 상단에
        # 배치해 클릭한 장의 첫 줄부터 보이게 합니다.
        self.editor.yview(index)
        self.update_status_position()
        # 마지막 장처럼 본문이 화면보다 짧아 yview가 상단 배치에 못 미치는
        # 경우를 대비해 클릭한 항목을 곧바로 현재 장으로 지정합니다.
        self._set_toc_current(selection[0])
        self.toc_tree.see(selection[0])
        # 선택 강조를 지워 하이라이트가 "current" 태그 한 줄만 남게 합니다.
        # (선택색과 현재 장 색이 같아 두 줄이 밝아 보이는 문제를 막습니다.)
        self._clear_toc_selection()

    # ------------------------------------------------------------------
    # 목차 탐색: 현재 장 하이라이트 & 장 이동
    # ------------------------------------------------------------------
    def on_editor_yview(self, first, last):
        """본문 스크롤 상태를 스크롤바에 반영하고 현재 장 하이라이트를 갱신합니다."""
        self.scrollbar.set(first, last)
        self.update_toc_highlight()

    def _set_toc_current(self, iid):
        """현재 장 하이라이트를 iid 항목으로 옮깁니다 (태그는 한 줄에만)."""
        if iid == self._toc_current_iid:
            return
        if self._toc_current_iid is not None:
            self.toc_tree.item(self._toc_current_iid, tags=())
        if iid is not None:
            self.toc_tree.item(iid, tags=("current",))
        self._toc_current_iid = iid

    def _clear_toc_selection(self):
        """목차의 선택(selection) 강조를 지웁니다.

        선택 강조와 현재 장 태그 색이 같아 두 줄이 밝아 보이는 것을 막기
        위함입니다. selection_remove는 <<TreeviewSelect>>를 다시 발생시키지만
        on_toc_select는 빈 선택일 때 조용히 반환하므로 재귀하지 않습니다.
        """
        selection = self.toc_tree.selection()
        if selection:
            self.toc_tree.selection_remove(*selection)

    def update_toc_highlight(self):
        """읽고 있는 위치(화면 상단 줄)가 속한 장을 목차에서 밝게 표시합니다."""
        if not self._chapters or not self._toc_iids:
            return
        if not self.toc_frame.winfo_manager():
            return
        try:
            line = int(self.editor.index("@2,2").split(".")[0])
        except Exception:
            return
        idx = current_chapter_index(self._chapters, line)
        iid = self._toc_iids[idx] if idx is not None else None
        if iid == self._toc_current_iid:
            return
        self._set_toc_current(iid)
        if iid is not None:
            self.toc_tree.see(iid)
        # 장이 바뀌었는데 선택 강조가 남아 있으면 두 줄이 밝아지므로 지웁니다.
        self._clear_toc_selection()

    def goto_chapter_line(self, line):
        """지정 줄(장 시작)로 커서와 화면을 이동합니다."""
        index = f"{line}.0"
        self.editor.mark_set(tk.INSERT, index)
        # see() 대신 yview로 장 시작을 화면 상단에 둡니다 — 장 제목부터
        # 읽히고, @2,2 기준 하이라이트가 이동한 장을 바로 가리킵니다.
        self.editor.yview(index)
        self.update_status_position()
        # 화면 배치가 끝난 뒤 하이라이트를 다시 맞춥니다 (창이 아직
        # 매핑되기 전의 이동이라 @2,2가 부정확할 수 있습니다).
        self.after_idle(self.update_toc_highlight)

    def goto_next_chapter(self):
        """다음 장의 시작으로 이동합니다 (Ctrl+PgDn)."""
        if not self._chapters:
            self.show_save_hint("목차는 전자책(EPUB)을 열 때 사용할 수 있습니다")
            return
        line = int(self.editor.index(tk.INSERT).split(".")[0])
        target = next_chapter_line(self._chapters, line)
        if target is None:
            self.show_save_hint("마지막 장입니다")
            return
        self.goto_chapter_line(target)

    def goto_prev_chapter(self):
        """이전 장의 시작으로 이동합니다 (Ctrl+PgUp)."""
        if not self._chapters:
            self.show_save_hint("목차는 전자책(EPUB)을 열 때 사용할 수 있습니다")
            return
        line = int(self.editor.index(tk.INSERT).split(".")[0])
        target = prev_chapter_line(self._chapters, line)
        if target is None:
            self.show_save_hint("첫 장입니다")
            return
        self.goto_chapter_line(target)

    # ------------------------------------------------------------------
    # 목차 폭 조절 (목차와 본문 사이 그립 드래그)
    # ------------------------------------------------------------------
    def _on_toc_grip_press(self, event):
        self._toc_grip_start_x = event.x_root
        width = self.toc_frame.winfo_width()
        if width <= 1:
            # 아직 화면에 매핑되기 전이면 요청 폭으로 대체합니다.
            width = self.toc_frame.winfo_reqwidth()
        self._toc_grip_start_width = width

    def _on_toc_grip_drag(self, event):
        try:
            delta = event.x_root - self._toc_grip_start_x
        except AttributeError:
            return
        new_width = max(120, min(520, self._toc_grip_start_width + delta))
        self.toc_frame.config(width=new_width)

    def _on_toc_grip_release(self, event):
        """드래그가 끝나면 목차 폭을 설정에 저장합니다."""
        width = self.toc_frame.winfo_width()
        if width > 1:
            self.config_data["toc_width"] = width
            self.save_config()

    def restore_position(self, filepath):
        pos_info = self.positions.get(filepath)
        if not pos_info:
            self.editor.see("1.0")
            self.update_status_position()
            return

        saved_index = pos_info.get("index", "1.0")
        line = pos_info.get("line", 1)
        ratio = pos_info.get("ratio", 0.0)

        # 해당 위치로 이동
        try:
            self.editor.mark_set(tk.INSERT, saved_index)
            # 이어읽는 줄을 화면 상단에 배치합니다 (see()는 대상을 하단
            # 가장자리에 두므로 하이라이트가 앞 장을 가리킬 수 있습니다).
            self.editor.yview(saved_index)
            pct = int(ratio * 100)
            self.lbl_pos.config(text=f"{line}줄, 1열 | {pct}% (이어서 읽는 중)")
        except Exception:
            self.editor.see("1.0")
        # 창 매핑·배치가 끝난 뒤 하이라이트를 다시 맞춥니다 (이동 직후의
        # @2,2는 부정확할 수 있습니다).
        self.after_idle(self.update_toc_highlight)

    def save_current_position(self):
        if not self.current_filepath:
            return

        try:
            insert_idx = self.editor.index(tk.INSERT)
            line_str, col_str = insert_idx.split('.')
            line = int(line_str)

            # 전체 줄 수 대비 비율 계산
            total_lines_str = self.editor.index("end-1c").split('.')[0]
            total_lines = max(1, int(total_lines_str))
            ratio = round(line / total_lines, 4)

            # 위치와 파일 mtime이 모두 그대로면(그냥 읽고 있는 10초 주기)
            # 디스크에 다시 쓰지 않습니다 — 이전에는 매 10초마다 무조건 썼습니다.
            file_mtime = int(os.path.getmtime(self.current_filepath)) if os.path.exists(self.current_filepath) else 0
            if not is_position_changed(
                self.positions.get(self.current_filepath), line, insert_idx, file_mtime=file_mtime
            ):
                return

            self.positions[self.current_filepath] = {
                "line": line,
                "index": insert_idx,
                "ratio": ratio,
                "mtime": file_mtime,
                "saved_at": int(time.time())  # 최근 기록만 남기는 정리(prune) 기준
            }
            self.save_positions()
        except Exception:
            pass

    def periodic_save_position(self):
        self.save_current_position()
        self.autosave_tick()  # 10초 주기 내용 자동 저장 (설정에서 끌 수 있음)
        self.after(10000, self.periodic_save_position)

    def change_encoding(self, new_enc):
        if not self.current_filepath:
            return
        if is_epub_file(self.current_filepath):
            messagebox.showinfo("인코딩 변경", "EPUB 전자책은 항상 UTF-8로 표시되므로 인코딩을 변경할 수 없습니다.")
            return
        if self.is_modified:
            if not messagebox.askyesno("인코딩 변경", "수정된 내용이 있습니다. 저장하지 않고 다른 인코딩으로 다시 열겠습니까?"):
                return
        self.open_file(self.current_filepath, forced_encoding=new_enc)

    # ------------------------------------------------------------------
    # 저장 기능 (원래 인코딩 유지)
    # ------------------------------------------------------------------
    def cmd_save(self):
        if not self.current_filepath:
            self.cmd_save_as()
            return
        if is_epub_file(self.current_filepath):
            messagebox.showinfo(
                "저장",
                "EPUB 전자책은 직접 저장할 수 없습니다.\n본문을 텍스트 파일로 내보내려면 '다른 이름으로 저장'을 사용하세요."
            )
            return
        self.save_to_file(self.current_filepath, self.current_encoding, feedback="manual")

    def cmd_save_as(self):
        filepath = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("텍스트 파일", "*.txt"), ("모든 파일", "*.*")],
            title="다른 이름으로 저장"
        )
        if filepath:
            # EPUB 본문은 항상 UTF-8 텍스트로 내보냅니다.
            encoding = "utf-8" if self.current_encoding == "epub" else self.current_encoding
            self.save_to_file(filepath, encoding)

    def _refresh_file_mtime(self):
        """현재 파일의 mtime을 다시 기록합니다 (열기·저장 성공 직후 호출)."""
        filepath = self.current_filepath
        try:
            self.file_mtime = os.path.getmtime(filepath) if filepath and os.path.isfile(filepath) else None
        except OSError:
            self.file_mtime = None

    def save_to_file(self, filepath, encoding, feedback="manual"):
        """
        파일을 저장합니다. 성공 시 팝업 대신 상태바에 잠깐 알려줍니다 (오류는 팝업).

        feedback="manual": 수동 저장 (Ctrl+S 등) — 인코딩 문제 시 사용자에게 묻습니다.
        feedback="auto":   자동 저장 — 사용자 확인이 필요한 상황은 조용히 건너뛰고,
                           저장 실패 시 자동 저장을 일시 중지합니다.
        """
        is_auto = (feedback == "auto")
        content = self.editor.get("1.0", "end-1c")

        try:
            # 원래 인코딩으로 바이트 변환 시도
            encoded_bytes = content.encode(encoding)
        except (UnicodeEncodeError, LookupError):
            if is_auto:
                # 표현 불가 문자(이모지 등)는 사용자 결정이 필요하므로 자동 저장은 건너뜁니다.
                # 수동 저장 시에만 UTF-8 전환을 안내합니다.
                return
            msg = f"현재 인코딩({encoding})으로 저장할 수 없는 문자가 포함되어 있습니다.\nUTF-8 형식으로 저장하시겠습니까?"
            if messagebox.askyesno("인코딩 저장 오류", msg):
                encoding = "utf-8"
                encoded_bytes = content.encode("utf-8")
            else:
                return

        # 외부 변경 감지: 열었을 때의 mtime과 현재 파일이 다르면 다른 프로그램이
        # 고쳤다는 뜻입니다. 모르고 덮어쓰면 그 변경이 사라지므로 저장을 막습니다.
        # (다른 이름으로 저장은 대상이 지금 연 파일과 다를 수 있으므로 검사하지 않습니다.)
        if self.current_filepath and os.path.abspath(filepath) == self.current_filepath:
            try:
                current_mtime = os.path.getmtime(filepath) if os.path.isfile(filepath) else None
            except OSError:
                current_mtime = None
            if is_file_changed_externally(self.file_mtime, current_mtime):
                if is_auto:
                    # 덮어쓸지 여부는 사용자 결정이 필요하므로 자동 저장은
                    # 조용히 건너뛰고, 반복 확인을 막으려 일시 중지합니다.
                    self.autosave_paused = True
                    self.show_save_hint("다른 프로그램에서 파일이 변경되어 자동 저장을 건너뜁니다")
                    return
                if not messagebox.askyesno(
                    "외부 변경 감지",
                    f"파일이 다른 프로그램에서 변경되었습니다:\n{filepath}\n\n"
                    "현재 내용으로 덮어쓰시겠습니까?\n"
                    "('아니요'를 고르면 저장하지 않습니다. 지금 내용을 남기려면 '다른 이름으로 저장'을 사용하세요)"
                ):
                    return

        try:
            atomic_write_bytes(filepath, encoded_bytes)

            self.current_filepath = os.path.abspath(filepath)
            self.current_encoding = encoding
            self._refresh_file_mtime()
            self.is_modified = False
            # Text 위젯 내부 수정 플래그도 해제하지 않으면, 저장 후 마우스/키 이벤트만으로
            # is_modified가 다시 켜져 불필요한 저장 확인 팝업이 떴습니다.
            try:
                self.editor.edit_modified(False)
            except Exception:
                pass
            self.autosave_paused = False  # 수동/자동 저장 성공 시 자동 저장 재개
            self.lbl_filepath.config(text=self.current_filepath)
            self.btn_encoding.config(text=f"인코딩: {encoding.upper()}")
            self.title(f"{os.path.basename(filepath)} - {APP_TITLE}")
            self.save_current_position()
            self.show_save_hint(format_save_hint("auto" if is_auto else "manual"))
        except PermissionError:
            if is_auto:
                self._on_autosave_error("저장 권한이 없거나 파일이 다른 프로그램에서 사용 중입니다.")
            else:
                messagebox.showerror("저장 실패", f"저장 권한이 없거나 파일이 다른 프로그램에서 사용 중입니다:\n{filepath}")
        except FileNotFoundError:
            if is_auto:
                self._on_autosave_error("저장 위치(폴더)를 찾을 수 없습니다. 파일이 이동되거나 삭제되었을 수 있습니다.")
            else:
                messagebox.showerror("저장 실패", f"저장 위치(폴더)를 찾을 수 없습니다. 파일이 이동되거나 삭제되었을 수 있습니다:\n{filepath}")
        except Exception as e:
            if is_auto:
                self._on_autosave_error(str(e))
            else:
                messagebox.showerror("오류", f"파일 저장 중 오류가 발생했습니다:\n{e}")

    def show_save_hint(self, text):
        """하단 상태바에 저장 피드백을 3초간 표시한 뒤 지웁니다 (성공 팝업 대체)."""
        if not hasattr(self, "lbl_save_hint"):
            return
        if self._save_hint_after_id is not None:
            try:
                self.after_cancel(self._save_hint_after_id)
            except Exception:
                pass
        self.lbl_save_hint.config(text=text)
        self._save_hint_after_id = self.after(3000, lambda: self._clear_save_hint())

    def _clear_save_hint(self):
        self._save_hint_after_id = None
        if hasattr(self, "lbl_save_hint"):
            self.lbl_save_hint.config(text="")

    # ------------------------------------------------------------------
    # 자동 저장 (10초 주기, 설정에서 끌 수 있음)
    # ------------------------------------------------------------------
    def toggle_autosave(self):
        enabled = self.var_autosave.get()
        self.config_data["autosave"] = enabled
        self.save_config()
        if enabled:
            self.autosave_paused = False
        self.show_save_hint("자동 저장 켜짐" if enabled else "자동 저장 꺼짐")

    def autosave_tick(self):
        """위치 자동 저장 타이머(10초)에 함께 실행되는 내용 자동 저장입니다."""
        enabled = self.config_data.get("autosave", True)
        if not should_autosave(enabled, self.autosave_paused, self.current_filepath, self.is_modified):
            return
        # 파일이 사라졌다면 조용히 건너뜁니다 (실패 아님).
        if not os.path.isfile(self.current_filepath):
            return
        self.save_to_file(self.current_filepath, self.current_encoding, feedback="auto")

    def _on_autosave_error(self, detail):
        """자동 저장 실패: 경고는 1번만 보여주고 수동 저장 성공까지 중지합니다."""
        if self.autosave_paused:
            return  # 이미 알렸으므로 반복 팝업 없이 조용히 건너뜁니다.
        self.autosave_paused = True
        messagebox.showwarning(
            "자동 저장 일시 중지",
            f"자동 저장에 실패했습니다:\n{detail}\n\n"
            f"파일: {self.current_filepath}\n\n"
            "자동 저장을 잠시 중지합니다. 수동 저장(Ctrl+S)에 성공하면 다시 시작됩니다."
        )

    def check_modified_save_prompt(self):
        if self.is_modified:
            resp = messagebox.askyesnocancel("수정사항 저장", "변경사항이 있습니다. 저장하시겠습니까?")
            if resp is True:
                self.cmd_save()
                return True
            elif resp is False:
                return True
            else:
                return False
        return True

    # ------------------------------------------------------------------
    # 이벤트 핸들러 & UI 상태 갱신
    # ------------------------------------------------------------------
    def on_editor_activity(self, event=None):
        if self.edit_mode and self.editor.edit_modified():
            self.is_modified = True
            if self.current_filepath:
                self.title(f"*{os.path.basename(self.current_filepath)} - {APP_TITLE}")

        self.update_status_position()

    def update_status_position(self):
        try:
            insert_idx = self.editor.index(tk.INSERT)
            line_str, col_str = insert_idx.split('.')
            line = int(line_str)
            col = int(col_str) + 1

            total_lines_str = self.editor.index("end-1c").split('.')[0]
            total_lines = max(1, int(total_lines_str))
            pct = int((line / total_lines) * 100)

            self.lbl_pos.config(text=f"{line}줄, {col}열 | {pct}%")
        except Exception:
            pass

    def cmd_find(self):
        FindReplaceDialog(self, self.editor, mode="find")

    def cmd_replace(self):
        if not self.edit_mode:
            self.set_editor_state(read_only=False)
        FindReplaceDialog(self, self.editor, mode="replace")

    def show_about(self):
        info = f"{APP_TITLE} v{VERSION}\n\n" \
               "리눅스 및 윈도우 환경을 지원하는 한글 텍스트 뷰어입니다.\n" \
               "- CP949 / EUC-KR / 조합형 / UTF-8 / ISO-2022-KR 완벽 지원\n" \
               "- 자동 인코딩 감지 및 이어읽기 위치 저장\n" \
               "- 파일 드래그&드롭으로 바로 열기 (tkinterdnd2 설치 시)\n" \
               "- EPUB 전자책 열기와 목차 이동 지원 (표준 라이브러리만 사용)\n" \
               "- 10초 자동 저장과 조용한 저장 피드백(상태바 표시) 제공\n" \
               "- 새 파일 작성 및 간단한 편집, 찾기/바꾸기, 야간 모드 제공\n\n" \
               "Developer: hanview project"
        messagebox.showinfo("프로그램 정보", info)

    def on_close(self):
        # 종료 시 현재 창 크기와 위치 저장
        try:
            self.config_data["geometry"] = self.geometry()
        except Exception:
            pass
            
        if self.check_modified_save_prompt():
            self.save_current_position()
            self.save_config() # 종료 시 설정 저장
            self.destroy()


# ----------------------------------------------------------------------
# 엔트리 포인트
# ----------------------------------------------------------------------
def main():
    initial_file = sys.argv[1] if len(sys.argv) > 1 else None
    app = HanViewApp(initial_file=initial_file)
    app.mainloop()

if __name__ == "__main__":
    main()

