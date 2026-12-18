#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview 드래그&드롭 파서 테스트
tkdnd Drop 이벤트 데이터(event.data)를 경로 리스트로 분리하는
parse_dropped_paths()의 동작을 검증합니다.
"""

import unittest

from hanview import parse_dropped_paths


class TestParseDroppedPaths(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(parse_dropped_paths(""), [])

    def test_whitespace_only(self):
        self.assertEqual(parse_dropped_paths("   \t\n  "), [])

    def test_single_path(self):
        self.assertEqual(parse_dropped_paths("C:/a.txt"), ["C:/a.txt"])

    def test_multiple_paths(self):
        self.assertEqual(
            parse_dropped_paths("C:/a.txt C:/b.txt"),
            ["C:/a.txt", "C:/b.txt"],
        )

    def test_path_with_spaces_braced(self):
        self.assertEqual(
            parse_dropped_paths("{C:/my folder/a.txt}"),
            ["C:/my folder/a.txt"],
        )

    def test_mixed_braced_and_plain(self):
        self.assertEqual(
            parse_dropped_paths("C:/a.txt {C:/my folder/b.txt} C:/c.txt"),
            ["C:/a.txt", "C:/my folder/b.txt", "C:/c.txt"],
        )

    def test_multiple_braced_paths(self):
        self.assertEqual(
            parse_dropped_paths("{C:/my doc/1.txt} {C:/my doc/2.txt}"),
            ["C:/my doc/1.txt", "C:/my doc/2.txt"],
        )

    def test_linux_style(self):
        self.assertEqual(
            parse_dropped_paths("/home/user/novel.txt /home/user/소설.txt"),
            ["/home/user/novel.txt", "/home/user/소설.txt"],
        )

    def test_braces_inside_path_preserved(self):
        self.assertEqual(
            parse_dropped_paths("{/data/chapter {1}.txt}"),
            ["/data/chapter {1}.txt"],
        )

    def test_trailing_spaces(self):
        self.assertEqual(
            parse_dropped_paths("  C:/a.txt   "),
            ["C:/a.txt"],
        )


class TestSplitlistParity(unittest.TestCase):
    """순수 파서와 실제 Tk splitlist 결과의 일치성 검증.

    디스플레이가 없는 환경(CI 등)에서는 건너뜁니다.
    """

    def test_matches_tk_splitlist(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception:
            self.skipTest("디스플레이를 사용할 수 없어 Tk 초기화를 건너뜁니다")

        samples = [
            "C:/a.txt",
            "C:/a.txt C:/b.txt",
            "{C:/my folder/a.txt} C:/b.txt",
            "{C:/my doc/1.txt} {C:/my doc/2.txt}",
            "{/home/user/내 문서/소설.txt} /home/user/other.txt",
            "",
        ]
        try:
            for s in samples:
                self.assertEqual(
                    parse_dropped_paths(s),
                    list(root.tk.splitlist(s)),
                    f"입력: {s!r}",
                )
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
