#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview 자동 저장 로직 테스트
should_autosave() 판단과 format_save_hint() 피드백 문구를 검증합니다.
(Tk/디스플레이 없이 실행 가능)
"""

import unittest
from datetime import datetime

from hanview import should_autosave, format_save_hint


class TestShouldAutosave(unittest.TestCase):
    def test_saves_when_enabled_and_modified(self):
        self.assertTrue(should_autosave(True, False, "C:/novel.txt", True))

    def test_disabled(self):
        self.assertFalse(should_autosave(False, False, "C:/novel.txt", True))

    def test_paused_after_error(self):
        self.assertFalse(should_autosave(True, True, "C:/novel.txt", True))

    def test_no_file_open(self):
        self.assertFalse(should_autosave(True, False, None, True))

    def test_not_modified(self):
        self.assertFalse(should_autosave(True, False, "C:/novel.txt", False))

    def test_all_conditions_met_only(self):
        # 4가지 조건이 모두 충족될 때만 True
        self.assertFalse(should_autosave(False, True, None, False))
        self.assertFalse(should_autosave(False, True, "C:/a.txt", True))


class TestFormatSaveHint(unittest.TestCase):
    def test_manual_with_time(self):
        now = datetime(2026, 12, 18, 14, 23, 5)
        self.assertEqual(format_save_hint("manual", now), "저장됨 14:23:05")

    def test_auto(self):
        now = datetime(2026, 12, 18, 14, 23, 5)
        self.assertEqual(format_save_hint("auto", now), "자동 저장됨")

    def test_manual_default_uses_current_time(self):
        hint = format_save_hint("manual")
        self.assertTrue(hint.startswith("저장됨 "))


if __name__ == "__main__":
    unittest.main()
