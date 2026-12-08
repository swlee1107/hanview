#!/bin/bash
set -e

APP_NAME="hanview"
DISPLAY_NAME="한글 텍스트 뷰어 (hanview)"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== $DISPLAY_NAME 설치를 시작합니다 ==="

# Python3 및 python3-tk 점검
if ! command -v python3 &> /dev/null; then
    echo "오류: python3가 설치되어 있지 않습니다."
    echo "ubuntu/debian 계열: sudo apt install python3 python3-tk fonts-nanum"
    exit 1
fi

if ! python3 -c "import tkinter" &> /dev/null; then
    echo "경고: python3-tk 패키지가 필요합니다."
    echo "설치 명령: sudo apt install python3-tk fonts-nanum"
fi

# 디렉터리 생성
mkdir -p "$BIN_DIR"
mkdir -p "$APP_DIR"
mkdir -p "$ICON_DIR"

# 1. 실행 파일 복사 및 권한 부여
cp "$SCRIPT_DIR/hanview.py" "$BIN_DIR/$APP_NAME"
chmod +x "$BIN_DIR/$APP_NAME"
echo "[✓] 실행 파일 설치 완료: $BIN_DIR/$APP_NAME"

# 2. .desktop 파일 생성
DESKTOP_FILE="$APP_DIR/$APP_NAME.desktop"
cat <<EOF > "$DESKTOP_FILE"
[Desktop Entry]
Name=hanview
Name[ko]=한글 텍스트 뷰어
Comment=한글 구형 인코딩 완벽 지원 소설 독서기
Exec=$BIN_DIR/$APP_NAME %f
Terminal=false
Type=Application
Categories=Utility;TextEditor;Viewer;
MimeType=text/plain;
Keywords=text;viewer;korean;novel;cp949;johab;
EOF
chmod +x "$DESKTOP_FILE"
echo "[✓] 데스크톱 메뉴 등록 완료: $DESKTOP_FILE"

# PATH 안내
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    echo ""
    echo "참고: ~/.local/bin 경로가 PATH에 포함되어 있는지 확인해주세요."
    echo "export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
echo "=== 설치가 완료되었습니다! ==="
echo "터미널에서 'hanview 소설.txt' 로 실행하거나 애플리케이션 메뉴에서 선택하세요."
