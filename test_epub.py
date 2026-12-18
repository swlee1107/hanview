#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview EPUB 추출 엔진 테스트
zipfile로 최소 EPUB을 만들어 extract_epub_text()의 동작을 검증합니다.
(Tk/디스플레이 없이 실행 가능)
"""

import os
import tempfile
import unittest
import zipfile

from hanview import (EpubError, _chapter_title_from_body, _decode_xml_bytes,
                     _is_bad_title, _looks_like_filename, _looks_like_page_label,
                     _parse_nav_titles, _parse_ncx_titles,
                     extract_epub_text, is_epub_file)

CONTAINER_XML = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

OPF_XML = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>테스트 무협 소설</dc:title>
    <dc:identifier id="uid">urn:uuid:test-hanview</dc:identifier>
    <dc:language>ko</dc:language>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="c1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="c2" href="text/ch2.xhtml" media-type="application/xhtml+xml"/>
    <item id="c3" href="text/ch3.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="nav" linear="no"/>
    <itemref idref="c1"/>
    <itemref idref="c2"/>
    <itemref idref="c3"/>
  </spine>
</package>
"""

NAV_XHTML = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>목차</title></head>
<body><nav><ol><li>제1장</li><li>제2장</li></ol></nav></body></html>
"""

# 제1장: title 태그 있음 + 엔티티 + br + img/style/script 무시 확인
CH1_XHTML = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>제1장 강호의 아침</title>
<style>p { color: red; } 노출되면 안 되는 CSS</style></head>
<body>
<h1>제1장 강호의 아침</h1>
<p>청명은 &amp; 그 검을 &lt;들어&gt; 올렸다.</p>
<p>첫째 문장.<br/>둘째 문장.</p>
<img src="../img/cover.jpg" alt="표지"/>
<script>노출되면 안 되는 스크립트</script>
<p>마지막 문단.</p>
</body></html>
"""

# 제2장: title 태그 없음 → 첫 h2가 제목이 됨
CH2_XHTML = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body>
<h2>제2장 귀갓길</h2>
<p>산길이 어두워졌다.</p>
</body></html>
"""

# 제3장: 제목 후보가 전혀 없음 → "장 N" 폴백
CH3_XHTML = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body>
<p>종장. 이야기는 계속된다.</p>
</body></html>
"""


def make_epub(path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", CONTAINER_XML)
        zf.writestr("OEBPS/content.opf", OPF_XML)
        zf.writestr("OEBPS/nav.xhtml", NAV_XHTML)
        zf.writestr("OEBPS/text/ch1.xhtml", CH1_XHTML)
        zf.writestr("OEBPS/text/ch2.xhtml", CH2_XHTML)
        zf.writestr("OEBPS/text/ch3.xhtml", CH3_XHTML)


class TestIsEpubFile(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="hanview_epub_")

    def test_real_epub(self):
        path = os.path.join(self.dir, "book.epub")
        make_epub(path)
        self.assertTrue(is_epub_file(path))

    def test_extension_without_zip_magic(self):
        path = os.path.join(self.dir, "fake.epub")
        with open(path, "w", encoding="utf-8") as f:
            f.write("이건 ZIP이 아니에요")
        self.assertFalse(is_epub_file(path))

    def test_other_extension(self):
        path = os.path.join(self.dir, "novel.txt")
        make_epub(path)  # 내용이 ZIP이어도 확장자가 .txt
        self.assertFalse(is_epub_file(path))

    def test_missing_file(self):
        self.assertFalse(is_epub_file(os.path.join(self.dir, "없는파일.epub")))

    def test_none(self):
        self.assertFalse(is_epub_file(None))


class TestExtractEpubText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="hanview_epub_")
        cls.path = os.path.join(cls.dir, "book.epub")
        make_epub(cls.path)
        cls.result = extract_epub_text(cls.path)

    def test_spine_order_preserved(self):
        text = self.result["text"]
        ch1 = text.index("강호의 아침")
        ch2 = text.index("귀갓길")
        ch3 = text.index("이야기는 계속된다")
        self.assertLess(ch1, ch2)
        self.assertLess(ch2, ch3)

    def test_korean_text_preserved(self):
        self.assertIn("청명은", self.result["text"])
        self.assertIn("산길이 어두워졌다", self.result["text"])

    def test_entities_decoded(self):
        self.assertIn("청명은 & 그 검을 <들어> 올렸다.", self.result["text"])
        self.assertNotIn("&amp;", self.result["text"])

    def test_tags_removed(self):
        text = self.result["text"]
        for frag in ("<p>", "</p>", "<h1>", "xhtml", "img src"):
            self.assertNotIn(frag, text)

    def test_br_makes_new_line(self):
        lines = self.result["text"].splitlines()
        self.assertIn("첫째 문장.", lines)
        self.assertIn("둘째 문장.", lines)
        self.assertLess(lines.index("첫째 문장."), lines.index("둘째 문장."))

    def test_style_and_script_ignored(self):
        text = self.result["text"]
        self.assertNotIn("노출되면 안 되는 CSS", text)
        self.assertNotIn("노출되면 안 되는 스크립트", text)

    def test_nav_excluded_by_linear_no(self):
        # spine에서 linear="no"인 목차 페이지는 본문에 등장하면 안 됩니다.
        self.assertNotIn("제1장</li>", self.result["text"])
        nav_only_frag = "<ol>"  # 목차 태그 흔적이 남으면 안 됨
        self.assertNotIn(nav_only_frag, self.result["text"])

    def test_chapter_titles(self):
        chapters = self.result["chapters"]
        self.assertEqual(len(chapters), 3)
        self.assertEqual(chapters[0][0], "제1장 강호의 아침")
        self.assertEqual(chapters[1][0], "제2장 귀갓길")  # title 태그 없어도 h2로
        # 제목 후보(목차/타이틀/제목 태그)가 없으면 본문 첫 줄을 제목으로 씁니다.
        self.assertEqual(chapters[2][0], "종장. 이야기는 계속된다.")

    def test_chapter_start_lines_point_at_content(self):
        lines = self.result["text"].splitlines()
        for title, start in self.result["chapters"]:
            self.assertGreaterEqual(start, 1)
            self.assertLessEqual(start, len(lines))
            # 시작 줄부터 몇 줄 안에 장 본문(제목 또는 첫 문단)이 있어야 합니다.
            window = "\n".join(lines[start - 1:start + 2])
            self.assertTrue(window.strip(), f"장 '{title}' 시작 줄이 비어 있습니다")


class TestExtractErrors(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="hanview_epub_err_")

    def test_not_a_zip(self):
        path = os.path.join(self.dir, "broken.epub")
        with open(path, "w", encoding="utf-8") as f:
            f.write("ZIP 아님")
        with self.assertRaises(EpubError):
            extract_epub_text(path)

    def test_zip_without_container(self):
        path = os.path.join(self.dir, "nocontainer.epub")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("some.txt", "내용")
        with self.assertRaises(EpubError):
            extract_epub_text(path)

    def test_epub_without_readable_body(self):
        path = os.path.join(self.dir, "empty.epub")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("META-INF/container.xml", CONTAINER_XML)
            zf.writestr("OEBPS/content.opf", OPF_XML.replace('idref="c1"', 'idref="none1"')
                        .replace('idref="c2"', 'idref="none2"').replace('idref="c3"', 'idref="none3"'))
        with self.assertRaises(EpubError):
            extract_epub_text(path)


# ----------------------------------------------------------------------
# 목차(NCX/nav) 기반 장 제목 — 구형 EPUB의 파일명 <title> 문제 회귀 테스트
# ----------------------------------------------------------------------
NCX_OPF_XML = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>구형 EPUB 소설</dc:title>
    <dc:identifier id="uid">urn:uuid:test-ncx</dc:identifier>
    <dc:language>ko</dc:language>
  </metadata>
  <manifest>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="c1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="c2" href="text/ch2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="c1"/>
    <itemref idref="c2"/>
  </spine>
</package>
"""

NCX_XML = """<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head/>
  <docTitle><text>구형 EPUB 소설</text></docTitle>
  <navMap>
    <navPoint id="n1" playOrder="1">
      <navLabel><text>제1장 서막</text></navLabel>
      <content src="text/ch1.xhtml"/>
    </navPoint>
    <navPoint id="n2" playOrder="2">
      <navLabel><text>제2장 격돌 (상)</text></navLabel>
      <content src="text/ch2.xhtml#p1"/>
    </navPoint>
  </navMap>
</ncx>
"""

# 구형 전자책에서 흔한 사례: <title>에 파일명이 들어간 문서
FILENAME_TITLE_CH1 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>tst2.html</title></head>
<body><p>첫 장의 내용입니다.</p></body></html>
"""

FILENAME_TITLE_CH2 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>tst2.html</title></head>
<body><h2>제2장 격돌</h2><p>둘째 장의 내용입니다.</p></body></html>
"""


def make_ncx_epub(path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", CONTAINER_XML)
        zf.writestr("OEBPS/content.opf", NCX_OPF_XML)
        zf.writestr("OEBPS/toc.ncx", NCX_XML)
        zf.writestr("OEBPS/text/ch1.xhtml", FILENAME_TITLE_CH1)
        zf.writestr("OEBPS/text/ch2.xhtml", FILENAME_TITLE_CH2)


class TestLooksLikePageLabel(unittest.TestCase):
    def test_page_labels_rejected(self):
        for label in ("page-3", "Page 5", "PAGE_9", "p.17", "P 2", "page-119"):
            self.assertTrue(_looks_like_page_label(label), label)

    def test_normal_titles_kept(self):
        for title in ("제1장 서막", "page", "3", "page-3b", "화폐전쟁", "p 소개", ""):
            self.assertFalse(_looks_like_page_label(title), title)


class TestIsBadTitle(unittest.TestCase):
    def test_filename_and_page_label_both_rejected(self):
        self.assertTrue(_is_bad_title("tst2.html"))
        self.assertTrue(_is_bad_title("page-3"))
        self.assertFalse(_is_bad_title("제1장 서막"))


class TestLooksLikeFilename(unittest.TestCase):
    def test_filenames_rejected(self):
        for name in ("tst2.html", "CHAPTER.XHTML", "index.htm", "toc.ncx",
                     "cover.png", "photo.jpeg", "style.css"):
            self.assertTrue(_looks_like_filename(name), name)

    def test_normal_titles_kept(self):
        for title in ("제1장 서막", "목차", "1판 2쇄", "화폐전쟁", "감수자의 글", ""):
            self.assertFalse(_looks_like_filename(title), title)


class TestParseNcxTitles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="hanview_ncx_")
        cls.path = os.path.join(cls.dir, "book.epub")
        make_ncx_epub(cls.path)
        with zipfile.ZipFile(cls.path) as zf:
            cls.map_ = _parse_ncx_titles(zf, "OEBPS/toc.ncx", "OEBPS")

    def test_full_path_map(self):
        self.assertEqual(self.map_["full"].get("OEBPS/text/ch1.xhtml"), "제1장 서막")

    def test_fragment_stripped(self):
        self.assertEqual(self.map_["full"].get("OEBPS/text/ch2.xhtml"), "제2장 격돌 (상)")

    def test_basename_map(self):
        self.assertEqual(self.map_["base"].get("ch2.xhtml"), "제2장 격돌 (상)")

    def test_broken_ncx_returns_empty(self):
        path = os.path.join(self.dir, "broken.epub")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("OEBPS/toc.ncx", "<ncx><navMap>깨진 XML")
        with zipfile.ZipFile(path) as zf:
            self.assertEqual(_parse_ncx_titles(zf, "OEBPS/toc.ncx", "OEBPS"),
                             {"full": {}, "base": {}})


NAV_TITLES_XHTML = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>목차</title></head>
<body>
  <nav epub:type="toc"><ol>
    <li><a href="text/ch1.xhtml">제1장 서막</a></li>
    <li><a href="text/ch2.xhtml#s2">제2장 격돌 (상)</a></li>
  </ol></nav>
  <nav epub:type="landmarks"><ol><li><a href="text/ch1.xhtml">본문 시작</a></li></ol></nav>
</body></html>
"""

def make_nav_epub(path):
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", CONTAINER_XML)
        zf.writestr("OEBPS/content.opf", OPF_XML)
        zf.writestr("OEBPS/nav.xhtml", NAV_TITLES_XHTML)
        zf.writestr("OEBPS/text/ch1.xhtml", FILENAME_TITLE_CH1)
        zf.writestr("OEBPS/text/ch2.xhtml", FILENAME_TITLE_CH2)


class TestParseNavTitles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="hanview_nav_")
        cls.path = os.path.join(cls.dir, "book.epub")
        make_nav_epub(cls.path)
        with zipfile.ZipFile(cls.path) as zf:
            cls.map_ = _parse_nav_titles(zf, "OEBPS/nav.xhtml", "OEBPS")

    def test_toc_nav_wins(self):
        # epub:type="toc"의 링크만 사용하고 landmarks는 무시합니다.
        self.assertEqual(self.map_["full"].get("OEBPS/text/ch1.xhtml"), "제1장 서막")

    def test_fragment_stripped(self):
        self.assertEqual(self.map_["full"].get("OEBPS/text/ch2.xhtml"), "제2장 격돌 (상)")

    def test_basename_map(self):
        self.assertEqual(self.map_["base"].get("ch1.xhtml"), "제1장 서막")


class TestChapterTitlesFromToc(unittest.TestCase):
    """책 자체 목차(NCX/nav)의 제목이 파일명 <title>보다 우선해야 합니다."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="hanview_toctitle_")

    def _titles(self, path):
        return [t for t, _start in extract_epub_text(path)["chapters"]]

    def test_ncx_titles_beat_filename_doc_title(self):
        path = os.path.join(self.dir, "ncx.epub")
        make_ncx_epub(path)
        titles = self._titles(path)
        self.assertEqual(titles, ["제1장 서막", "제2장 격돌 (상)"])

    def test_ncx_titles_beat_first_heading(self):
        # ch2에는 h2("제2장 격돌")가 있지만 NCX 제목이 우선합니다.
        path = os.path.join(self.dir, "ncx2.epub")
        make_ncx_epub(path)
        self.assertIn("제2장 격돌 (상)", self._titles(path))

    def test_nav_titles_beat_filename_doc_title(self):
        path = os.path.join(self.dir, "nav.epub")
        make_nav_epub(path)
        self.assertEqual(self._titles(path), ["제1장 서막", "제2장 격돌 (상)"])

    def test_no_filename_titles_remain(self):
        for name in ("ncx.epub", "nav.epub"):
            path = os.path.join(self.dir, name)
            if name == "nav.epub":
                make_nav_epub(path)
            else:
                make_ncx_epub(path)
            for title in self._titles(path):
                self.assertFalse(_looks_like_filename(title), f"{name}: {title}")


class TestChapterTitleFromBodyFallback(unittest.TestCase):
    """목차/타이틀/제목 태그가 모두 없으면 본문 첫 줄을 제목으로 씁니다."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="hanview_firstline_")

    def test_short_line_used(self):
        self.assertEqual(_chapter_title_from_body("화폐전쟁\n1판 11쇄 발행"), "화폐전쟁")

    def test_blank_lines_skipped(self):
        self.assertEqual(_chapter_title_from_body("\n\n  \n실제 첫 줄\n다음"), "실제 첫 줄")

    def test_whitespace_stripped(self):
        self.assertEqual(_chapter_title_from_body("   앞뒤 공백   "), "앞뒤 공백")

    def test_empty_body(self):
        self.assertIsNone(_chapter_title_from_body(""))
        self.assertIsNone(_chapter_title_from_body("\n \n"))

    def test_long_line_rejected(self):
        self.assertIsNone(_chapter_title_from_body("아주" * 30 + "\n다음 줄"))

    def test_page_number_rejected(self):
        self.assertIsNone(_chapter_title_from_body("1\n본문 내용"))

    def test_separator_line_rejected(self):
        self.assertIsNone(_chapter_title_from_body("* * *\n본문 내용"))

    def test_filename_line_rejected(self):
        self.assertIsNone(_chapter_title_from_body("index.html\n본문 내용"))

    def test_page_label_line_rejected(self):
        self.assertIsNone(_chapter_title_from_body("page-3\n본문 내용"))

    def test_long_title_line_allowed(self):
        # 50자 이하의 긴(길지만 문장 아닌) 제목은 그대로 씁니다.
        line = "RULES : A Short History of What We Live by"
        self.assertEqual(_chapter_title_from_body(line + "\n다음"), line)

    def test_extract_uses_first_line(self):
        # 목차도, 정상 <title>도, 제목 태그도 없는 문서 → 첫 줄이 제목
        path = os.path.join(self.dir, "firstline.epub")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("mimetype", "application/epub+zip")
            zf.writestr("META-INF/container.xml", CONTAINER_XML)
            opf = OPF_XML.replace('idref="c2"', 'idref="none2"').replace('idref="c3"', 'idref="none3"')
            zf.writestr("OEBPS/content.opf", opf)
            zf.writestr("OEBPS/nav.xhtml", NAV_XHTML)
            zf.writestr("OEBPS/text/ch1.xhtml", FILENAME_TITLE_CH1)  # 첫 줄: 첫 장의 내용입니다.
        chapters = extract_epub_text(path)["chapters"]
        self.assertEqual(chapters[0][0], "첫 장의 내용입니다.")


class TestPageLabelTitleFallback(unittest.TestCase):
    """<title>이 'page-3' 같은 변환 도구의 페이지 이름이면 제목으로 쓰지 않습니다."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="hanview_pagelabel_")
        path = os.path.join(cls.dir, "book.epub")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("mimetype", "application/epub+zip")
            zf.writestr("META-INF/container.xml", CONTAINER_XML)
            opf = OPF_XML.replace('<itemref idref="c3"/>', '')  # c1, c2 두 장만
            zf.writestr("OEBPS/content.opf", opf)
            zf.writestr("OEBPS/nav.xhtml", NAV_XHTML)
            zf.writestr("OEBPS/text/ch1.xhtml",
                        '<html xmlns="http://www.w3.org/1999/xhtml">'
                        '<head><title>page-3</title></head>'
                        '<body><p>저자 로레인 대스턴(Lorraine Daston)</p>'
                        '<p>미국의 과학사학자.</p></body></html>')
            zf.writestr("OEBPS/text/ch2.xhtml",
                        '<html xmlns="http://www.w3.org/1999/xhtml">'
                        '<head><title>page-9</title></head>'
                        '<body><h2>이 책에 쏟아진 찬사</h2>'
                        '<p>사치 금지법부터 자연법에 이르기까지.</p></body></html>')
        cls.chapters = extract_epub_text(path)["chapters"]

    def test_page_label_doc_title_rejected_for_first_line(self):
        self.assertEqual(self.chapters[0][0], "저자 로레인 대스턴(Lorraine Daston)")

    def test_page_label_doc_title_loses_to_heading(self):
        self.assertEqual(self.chapters[1][0], "이 책에 쏟아진 찬사")


EUCKR_OPF = """<?xml version="1.0" encoding="euc-kr"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>구형 한국 전자책</dc:title>
    <dc:identifier id="uid">urn:uuid:test-hanview-euckr</dc:identifier>
    <dc:language>ko</dc:language>
  </metadata>
  <manifest>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="c1"/>
  </spine>
</package>
"""

EUCKR_NCX = """<?xml version="1.0" encoding="euc-kr"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head><meta name="dtb:uid" content="urn:uuid:test-hanview-euckr"/></head>
  <docTitle><text>구형 한국 전자책</text></docTitle>
  <navMap>
    <navPoint id="n1" playOrder="1"><navLabel><text>제1장 팔사의 노래</text></navLabel>
      <content src="ch1.xhtml"/></navPoint>
  </navMap>
</ncx>
"""

EUCKR_CH1 = """<?xml version="1.0" encoding="euc-kr"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>제1장 팔사의 노래</title></head>
<body><p>산속 바람이 울려 퍼졌다.</p></body></html>
"""


def make_euckr_epub(path):
    """XML 선언이 euc-kr인 오래된 한국 전자책 (본문·OPF·NCX 모두 EUC-KR 바이트)."""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", CONTAINER_XML)
        zf.writestr("OEBPS/content.opf", EUCKR_OPF.encode("euc-kr"))
        zf.writestr("OEBPS/toc.ncx", EUCKR_NCX.encode("euc-kr"))
        zf.writestr("OEBPS/ch1.xhtml", EUCKR_CH1.encode("euc-kr"))


class TestDecodeXmlBytes(unittest.TestCase):
    """ZIP에서 읽은 XML/XHTML 바이트의 인코딩 판정을 검증합니다."""

    def test_declared_euckr_wins(self):
        self.assertEqual(_decode_xml_bytes(EUCKR_CH1.encode("euc-kr")), EUCKR_CH1)

    def test_utf8_no_bom(self):
        self.assertEqual(_decode_xml_bytes(CH1_XHTML.encode("utf-8")), CH1_XHTML)

    def test_utf8_bom(self):
        self.assertEqual(_decode_xml_bytes(CH1_XHTML.encode("utf-8-sig")), CH1_XHTML)

    def test_no_declaration_hangul_utf8(self):
        xml = "<html><body><p>한글 본문</p></body></html>"
        self.assertEqual(_decode_xml_bytes(xml.encode("utf-8")), xml)

    def test_wrong_declaration_falls_back_to_detection(self):
        # utf-8이라 선언했지만 실제로는 cp949 바이트 — 자동 감지로 살려야 합니다.
        data = ("<html><body><p>산속 바람이 울린다</p></body></html>".encode("cp949")
                .replace(b"<html>", b"<?xml version=\"1.0\" encoding=\"utf-8\"?><html>", 1))
        self.assertIn("산속 바람이", _decode_xml_bytes(data))

    def test_empty_bytes(self):
        self.assertEqual(_decode_xml_bytes(b""), "")


class TestLegacyEuckrEpub(unittest.TestCase):
    """XML 선언이 euc-kr인 구형 한국 전자책의 본문·목차가 깨지지 않아야 합니다."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="hanview_epub_euckr_")
        self.path = os.path.join(self.dir, "legacy.epub")
        make_euckr_epub(self.path)

    def test_body_text_not_mojibake(self):
        result = extract_epub_text(self.path)
        self.assertIn("산속 바람이 울려 퍼졌다.", result["text"])

    def test_ncx_title_not_mojibake(self):
        result = extract_epub_text(self.path)
        titles = [t for t, _ in result["chapters"]]
        self.assertIn("제1장 팔사의 노래", titles)


if __name__ == "__main__":
    unittest.main()
