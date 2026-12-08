#!/bin/bash

APP_NAME="hanview"
BIN_FILE="$HOME/.local/bin/$APP_NAME"
APP_FILE="$HOME/.local/share/applications/$APP_NAME.desktop"

echo "=== hanview 제거를 시작합니다 ==="

if [ -f "$BIN_FILE" ]; then
    rm -f "$BIN_FILE"
    echo "[✓] $BIN_FILE 삭제 완료"
fi

if [ -f "$APP_FILE" ]; then
    rm -f "$APP_FILE"
    echo "[✓] $APP_FILE 삭제 완료"
fi

echo "제거가 완료되었습니다."
