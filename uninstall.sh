#!/bin/bash

APP_NAME="hanview"
BIN_FILE="$HOME/.local/bin/$APP_NAME"
APP_FILE="$HOME/.local/share/applications/$APP_NAME.desktop"
ICON_FILE="$HOME/.local/share/icons/hicolor/256x256/apps/$APP_NAME.png"
DESKTOP_ENTRY="$HOME/Desktop/$APP_NAME.desktop"

echo "=== $APP_NAME 제거를 시작합니다 ==="

if [ -f "$BIN_FILE" ]; then
    rm -f "$BIN_FILE"
    echo "[✓] $BIN_FILE 삭제 완료"
fi

if [ -f "$APP_FILE" ]; then
    rm -f "$APP_FILE"
    echo "[✓] $APP_FILE 삭제 완료"
fi

if [ -f "$ICON_FILE" ]; then
    rm -f "$ICON_FILE"
    echo "[✓] $ICON_FILE 삭제 완료"
fi

if [ -f "$DESKTOP_ENTRY" ]; then
    rm -f "$DESKTOP_ENTRY"
    echo "[✓] $DESKTOP_ENTRY 삭제 완료"
fi

gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "제거가 완료되었습니다."
