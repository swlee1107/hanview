#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview 목차 탐색 로직 테스트
현재 장 판정(current_chapter_index), 다음/이전 장 찾기(next_chapter_line,
prev_chapter_line)를 검증합니다. (Tk/디스플레이 없이 실행 가능)
"""

import unittest

from hanview import current_chapter_index, next_chapter_line, prev_chapter_line

# (제목, 시작 줄) — extract_epub_text의 chapters와 같은 형태(오름차순)
CHAPTERS = [
    ("서문", 1),
    ("제1장", 45),
    ("제2장", 120),
    ("종장", 300),
]


class TestCurrentChapterIndex(unittest.TestCase):
    def test_empty_chapters(self):
        self.assertIsNone(current_chapter_index([], 10))

    def test_before_first_chapter(self):
        self.assertIsNone(current_chapter_index(CHAPTERS, 0))

    def test_at_first_chapter_start(self):
        self.assertEqual(current_chapter_index(CHAPTERS, 1), 0)

    def test_inside_chapter(self):
        # 120~299줄은 제2장(인덱스 2) 안입니다.
        self.assertEqual(current_chapter_index(CHAPTERS, 150), 2)

    def test_line_at_next_chapter_start_belongs_to_next(self):
        self.assertEqual(current_chapter_index(CHAPTERS, 120), 2)

    def test_last_chapter(self):
        self.assertEqual(current_chapter_index(CHAPTERS, 9999), 3)


class TestNextChapterLine(unittest.TestCase):
    def test_next_from_first_chapter(self):
        self.assertEqual(next_chapter_line(CHAPTERS, 10), 45)

    def test_line_at_chapter_start_moves_to_following(self):
        self.assertEqual(next_chapter_line(CHAPTERS, 45), 120)

    def test_none_after_last_chapter(self):
        self.assertIsNone(next_chapter_line(CHAPTERS, 300))
        self.assertIsNone(next_chapter_line(CHAPTERS, 500))

    def test_empty_chapters(self):
        self.assertIsNone(next_chapter_line([], 10))


class TestPrevChapterLine(unittest.TestCase):
    def test_prev_from_middle(self):
        self.assertEqual(prev_chapter_line(CHAPTERS, 150), 120)

    def test_line_at_chapter_start_goes_to_previous(self):
        self.assertEqual(prev_chapter_line(CHAPTERS, 120), 45)

    def test_none_before_first_chapter(self):
        self.assertIsNone(prev_chapter_line(CHAPTERS, 1))
        self.assertIsNone(prev_chapter_line(CHAPTERS, 44))

    def test_empty_chapters(self):
        self.assertIsNone(prev_chapter_line([], 10))


if __name__ == "__main__":
    unittest.main()
