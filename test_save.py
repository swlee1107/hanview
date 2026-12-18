#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview 데이터 안전 로직 테스트
원자적 저장(atomic_write_bytes), 외부 변경 감지(is_file_changed_externally),
positions.json 정리(prune_positions), 위치 변경 판정(is_position_changed)을 검증합니다.
(Tk/디스플레이 없이 실행 가능)
"""

import os
import tempfile
import unittest
from unittest import mock

from hanview import (
    atomic_write_bytes,
    is_file_changed_externally,
    is_position_changed,
    prune_positions,
)


class TestAtomicWriteBytes(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.path = os.path.join(self.dir, "novel.txt")

    def tearDown(self):
        self._tmp.cleanup()

    def test_writes_content(self):
        atomic_write_bytes(self.path, "가나다".encode("utf-8"))
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), "가나다".encode("utf-8"))

    def test_overwrites_existing_file(self):
        with open(self.path, "wb") as f:
            f.write(b"old")
        atomic_write_bytes(self.path, b"new content")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"new content")

    def test_no_temp_files_left_on_success(self):
        atomic_write_bytes(self.path, b"data")
        leftovers = [n for n in os.listdir(self.dir) if n != "novel.txt"]
        self.assertEqual(leftovers, [])

    def test_original_intact_when_replace_fails(self):
        # 디스크 오류 등으로 교체(os.replace)가 실패해도 기존 파일은
        # 온전히 남아야 합니다(반쪽 파일 방지가 이 함수의 존재 이유).
        with open(self.path, "wb") as f:
            f.write(b"precious")
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                atomic_write_bytes(self.path, b"broken")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"precious")
        # 실패한 임시 파일도 남아 있으면 안 됩니다.
        leftovers = [n for n in os.listdir(self.dir) if n != "novel.txt"]
        self.assertEqual(leftovers, [])


class TestIsFileChangedExternally(unittest.TestCase):
    def test_unknown_stored_mtime(self):
        self.assertFalse(is_file_changed_externally(None, 1234.5))

    def test_unknown_current_mtime(self):
        self.assertFalse(is_file_changed_externally(1234.5, None))

    def test_same_mtime(self):
        self.assertFalse(is_file_changed_externally(1234.5, 1234.5))

    def test_changed_mtime(self):
        self.assertTrue(is_file_changed_externally(1234.5, 9999.0))


class TestPrunePositions(unittest.TestCase):
    def test_keeps_most_recent_entries(self):
        positions = {
            "a.txt": {"saved_at": 100},
            "b.txt": {"saved_at": 300},
            "c.txt": {"saved_at": 200},
        }
        pruned = prune_positions(positions, keep=2)
        self.assertEqual(sorted(pruned.keys()), ["b.txt", "c.txt"])

    def test_missing_saved_at_treated_as_oldest(self):
        positions = {
            "old.txt": {"line": 1},
            "new.txt": {"line": 2, "saved_at": 500},
        }
        pruned = prune_positions(positions, keep=1)
        self.assertEqual(list(pruned.keys()), ["new.txt"])

    def test_keep_larger_than_size(self):
        positions = {"a.txt": {"saved_at": 1}, "b.txt": {"saved_at": 2}}
        pruned = prune_positions(positions, keep=10)
        self.assertEqual(sorted(pruned.keys()), ["a.txt", "b.txt"])

    def test_keep_zero(self):
        positions = {"a.txt": {"saved_at": 1}}
        self.assertEqual(prune_positions(positions, keep=0), {})

    def test_empty_positions(self):
        self.assertEqual(prune_positions({}, keep=5), {})

    def test_does_not_mutate_input(self):
        positions = {"a.txt": {"saved_at": 1}, "b.txt": {"saved_at": 2}}
        prune_positions(positions, keep=1)
        self.assertEqual(sorted(positions.keys()), ["a.txt", "b.txt"])


class TestIsPositionChanged(unittest.TestCase):
    def test_no_stored_record(self):
        self.assertTrue(is_position_changed(None, 12, "12.5"))

    def test_unchanged_position(self):
        stored = {"line": 12, "index": "12.5", "mtime": 100}
        self.assertFalse(is_position_changed(stored, 12, "12.5", file_mtime=100))

    def test_line_changed(self):
        stored = {"line": 12, "index": "12.5", "mtime": 100}
        self.assertTrue(is_position_changed(stored, 13, "13.0", file_mtime=100))

    def test_column_changed_same_line(self):
        stored = {"line": 12, "index": "12.5", "mtime": 100}
        self.assertTrue(is_position_changed(stored, 12, "12.9", file_mtime=100))

    def test_file_resaved_updates_mtime(self):
        # 파일을 다시 저장하면(위치가 같아도) 기록의 mtime을 갱신해야 합니다.
        stored = {"line": 12, "index": "12.5", "mtime": 100}
        self.assertTrue(is_position_changed(stored, 12, "12.5", file_mtime=200))


if __name__ == "__main__":
    unittest.main()
