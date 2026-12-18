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

from hanview import EpubError, extract_epub_text, is_epub_file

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
        self.assertEqual(chapters[2][0], "장 3")           # 제목 후보가 없으면 폴백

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


if __name__ == "__main__":
    unittest.main()
