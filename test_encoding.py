#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview 자동 테스트 스크립트
다양한 한글 인코딩 샘플 파일을 생성하고 detect_encoding()의 감지 정확도를 검증합니다.
"""

import os
import sys
import tempfile
import unittest

# hanview 모듈 임포트
from hanview import detect_encoding, score_text

# 콘솔/파이프 인코딩이 cp1252 등인 환경(GitHub Actions Windows 러너 등)에서도
# 아래의 한글 print가 UnicodeEncodeError로 테스트를 죽이지 않게 합니다.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")

SAMPLE_KOREAN_TEXT = """무협 소설 제1장: 강호의 아침
화산파의 36대 제자 청명은 아침 이슬을 받으며 검을 다듬고 있었다.
"스승님, 이 검으로 정말 마교를 물리칠 수 있습니까?"
동쪽 하늘에서 해가 오르며 화산의 암봉을 붉게 물들였다.
옛 텍본 인코딩 테스트: 가나다라마바사 아자차카타파하 뽈뽈뽈 쀍 똠방각하
"""

class TestEncodingDetection(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="hanview_test_")

    def tearDown(self):
        # 임시 파일 삭제
        for f in os.listdir(self.test_dir):
            os.remove(os.path.join(self.test_dir, f))
        os.rmdir(self.test_dir)

    def _test_encoding(self, encoding_name: str, expected_code: str):
        filepath = os.path.join(self.test_dir, f"sample_{encoding_name}.txt")
        
        # 인코딩 변환하여 쓰기
        try:
            encoded_bytes = SAMPLE_KOREAN_TEXT.encode(encoding_name)
        except Exception as e:
            self.skipTest(f"시스템 파이썬이 {encoding_name} 인코딩을 지원하지 않음: {e}")
            return

        with open(filepath, "wb") as f:
            f.write(encoded_bytes)

        # 감지 테스트
        detected = detect_encoding(encoded_bytes)
        print(f"[{encoding_name}] -> 감지결과: {detected}")
        
        # CP949 / EUC-KR은 동일 그룹으로 허용
        allowed = [expected_code]
        if expected_code == "cp949":
            allowed.append("euc-kr")
        elif expected_code == "utf-8":
            allowed.append("utf-8-sig")

        self.assertIn(detected.lower(), allowed, f"Expected {expected_code}, got {detected}")

        # 디코딩 결과에 한글이 깨지지 않는지 검증
        decoded_text = encoded_bytes.decode(detected, errors='replace')
        self.assertIn("화산파", decoded_text)
        self.assertIn("청명", decoded_text)

    def test_utf8(self):
        self._test_encoding("utf-8", "utf-8")

    def test_utf8_sig(self):
        self._test_encoding("utf-8-sig", "utf-8-sig")

    def test_cp949(self):
        self._test_encoding("cp949", "cp949")

    def test_euc_kr(self):
        self._test_encoding("euc_kr", "cp949")

    def test_johab(self):
        self._test_encoding("johab", "johab")

    def test_iso2022_kr(self):
        self._test_encoding("iso2022_kr", "iso2022_kr")

    def test_utf16_le(self):
        self._test_encoding("utf-16-le", "utf-16-le")

    def test_utf16_be(self):
        self._test_encoding("utf-16-be", "utf-16-be")

if __name__ == "__main__":
    print("=== hanview 한글 인코딩 감지 유닛 테스트 시작 ===")
    unittest.main()
