#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
hanview.pyw - Windows 더블클릭 실행용 래퍼

확장자가 .pyw이면 Windows에서 pythonw.exe로 실행되어
콘솔(검은 창) 없이 바로 GUI가 열립니다.

이 파일은 실제 본체인 hanview.py를 그대로 실행해 주는 얇은 래퍼이며,
"연결 프로그램 > hanview"로 .txt 파일을 열 때 인자도 전달합니다.
"""

import os
import sys
import runpy

TARGET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hanview.py")

# 본체(hanview.py)가 sys.argv[1]로 열 파일을 읽으므로 argv를 그대로 전달
sys.argv = [TARGET] + sys.argv[1:]

try:
    runpy.run_path(TARGET, run_name="__main__")
except SystemExit:
    raise
except Exception:
    # pythonw는 콘솔이 없어 오류가 보이지 않으므로 다이얼로그로 표시
    import traceback

    try:
        import tkinter.messagebox as mb

        mb.showerror("hanview 실행 오류", traceback.format_exc())
    except Exception:
        pass
