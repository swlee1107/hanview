#!/bin/bash
set -e

APP_NAME="hanview"
DISPLAY_NAME="한글 텍스트 뷰어 (hanview)"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"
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

# 0. 선택 기능: 파일 드래그&드롭 지원 (tkinterdnd2)
#    설치에 실패해도 프로그램은 정상 동작하며 드래그&드롭만 비활성화됩니다.
echo "--- 선택 기능 설치: 파일 드래그&드롭 (tkinterdnd2) ---"
if python3 -m pip install --user --quiet "tkinterdnd2>=0.6.4" 2>/dev/null \
   || python3 -m pip install --user --quiet --break-system-packages "tkinterdnd2>=0.6.4" 2>/dev/null; then
    echo "[✓] tkinterdnd2 설치 완료: 파일을 창으로 끌어다 놓아 열 수 있습니다."
else
    echo "[경고] tkinterdnd2 설치 실패 - 드래그&드롭 기능 없이 설치됩니다. (필수 아님)"
    echo "       수동 설치: python3 -m pip install --user tkinterdnd2"
fi

# 디렉터리 생성
mkdir -p "$BIN_DIR"
mkdir -p "$APP_DIR"
mkdir -p "$ICON_DIR"

# 1. 실행 파일 복사 및 권한 부여
cp "$SCRIPT_DIR/hanview.py" "$BIN_DIR/$APP_NAME"
chmod +x "$BIN_DIR/$APP_NAME"
echo "[✓] 실행 파일 설치 완료: $BIN_DIR/$APP_NAME"

# 2. 아이콘 복사
if [ -f "$SCRIPT_DIR/hanview.png" ]; then
    cp "$SCRIPT_DIR/hanview.png" "$ICON_DIR/$APP_NAME.png"
    echo "[✓] 아이콘 설치 완료: $ICON_DIR/$APP_NAME.png"
fi

# 3. .desktop 파일 생성 (아이콘 및 더블클릭 연결 포함)
DESKTOP_FILE="$APP_DIR/$APP_NAME.desktop"
cat <<EOF > "$DESKTOP_FILE"
[Desktop Entry]
Name=hanview
Name[ko]=한글 텍스트 뷰어
Comment=한글 구형 인코딩 완벽 지원 소설 독서기
Exec=$BIN_DIR/$APP_NAME %f
Icon=hanview
Terminal=false
Type=Application
Categories=Utility;TextEditor;Viewer;
MimeType=text/plain;
Keywords=text;viewer;korean;novel;cp949;johab;
EOF
chmod +x "$DESKTOP_FILE"
echo "[✓] 데스크톱 메뉴 등록 완료: $DESKTOP_FILE"

# 바탕화면에도 바로가기 복사 (존재하는 경우)
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESKTOP_DIR" ]; then
    cp "$DESKTOP_FILE" "$DESKTOP_DIR/"
    chmod +x "$DESKTOP_DIR/$APP_NAME.desktop"
    # GNOME 등에서 "실행 허용" 플래그 설정 시도
    gio set "$DESKTOP_DIR/$APP_NAME.desktop" metadata::trusted true 2>/dev/null || true
    echo "[✓] 바탕화면 바로가기 등록 완료: $DESKTOP_DIR/$APP_NAME.desktop"
fi

# 아이콘 캐시 업데이트 시도
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
update-desktop-database "$APP_DIR" 2>/dev/null || true

# PATH 안내
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    echo ""
    echo "참고: ~/.local/bin 경로가 PATH에 포함되어 있는지 확인해주세요."
    echo "export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
echo "=== 설치가 완료되었습니다! ==="
echo "1. 바탕화면 또는 애플리케이션 메뉴에서 [한글 텍스트 뷰어]를 더블클릭해 실행하세요."
echo "2. 터미널에서 'hanview 소설.txt' 로도 바로 실행할 수 있습니다."
echo "3. 파일 관리자에서 파일을 프로그램 창으로 끌어다 놓아도 열 수 있습니다. (tkinterdnd2 설치 시)"
