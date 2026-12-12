# Windows용 hanview 원클릭 설치 스크립트
# - 바탕화면 바로가기 생성
# - 시작 메뉴 바로가기 생성
# - 보내기(SendTo) 메뉴 바로가기 생성 (txt 우클릭 > 보내기 > hanview)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pywPath   = Join-Path $scriptDir "hanview.pyw"
$icoPath   = Join-Path $scriptDir "hanview.ico"

if (-not (Test-Path $pywPath)) {
    Write-Error "hanview.pyw 파일을 찾을 수 없습니다: $pywPath"
}

# pythonw.exe 경로 탐색
$pythonw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
if (-not $pythonw) {
    # py 런처 확인
    $py = (Get-Command py.exe -ErrorAction SilentlyContinue).Source
    if ($py) {
        $pythonw = $py
    } else {
        # 기본 설치 경로 탐색
        $candidates = @(
            "$env:LocalAppData\Programs\Python\Python3*\pythonw.exe",
            "$env:ProgramFiles\Python3*\pythonw.exe",
            "C:\Python3*\pythonw.exe"
        )
        foreach ($c in $candidates) {
            $found = Get-Item $c -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($found) {
                $pythonw = $found.FullName
                break
            }
        }
    }
}

if (-not $pythonw) {
    Write-Host "[오류] Python이 설치되어 있지 않거나 PATH에 등록되지 않았습니다." -ForegroundColor Red
    Write-Host "https://www.python.org/ 에서 Python을 설치해 주세요. (설치 시 'Add python.exe to PATH' 체크)"
    exit 1
}

Write-Host "Python 인터프리터: $pythonw" -ForegroundColor Cyan

# WScript.Shell COM 객체로 바로가기 생성
$ws = New-Object -ComObject WScript.Shell

function Create-HanviewShortcut {
    param (
        [string]$DestinationPath,
        [string]$Description
    )
    $shortcut = $ws.CreateShortcut($DestinationPath)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = "`"$pywPath`""
    $shortcut.WorkingDirectory = $scriptDir
    if (Test-Path $icoPath) {
        $shortcut.IconLocation = "$icoPath,0"
    }
    $shortcut.Description = $Description
    $shortcut.Save()
    Write-Host "  [OK] $DestinationPath" -ForegroundColor Green
}

Write-Host "`n=== hanview 바로가기 등록 ===" -ForegroundColor Yellow

# 1. 바탕화면
$desktopDir = [Environment]::GetFolderPath("Desktop")
if ($desktopDir -and (Test-Path $desktopDir)) {
    Create-HanviewShortcut -DestinationPath (Join-Path $desktopDir "hanview.lnk") -Description "한글 텍스트 뷰어 (hanview)"
}

# 2. 시작 메뉴 (사용자 프로그램 목록)
$programsDir = [Environment]::GetFolderPath("Programs")
if ($programsDir -and (Test-Path $programsDir)) {
    Create-HanviewShortcut -DestinationPath (Join-Path $programsDir "hanview.lnk") -Description "한글 텍스트 뷰어 (hanview)"
}

# 3. 보내기(SendTo) 메뉴 -> 파일 우클릭 > 보내기 > hanview
$sendToDir = [Environment]::GetFolderPath("SendTo")
if ($sendToDir -and (Test-Path $sendToDir)) {
    Create-HanviewShortcut -DestinationPath (Join-Path $sendToDir "hanview.lnk") -Description "hanview로 열기"
}

Write-Host "`n=== 설치 완료 ===" -ForegroundColor Cyan
Write-Host "1. 바탕화면의 [hanview] 아이콘을 더블클릭하면 바로 실행됩니다."
Write-Host "2. 텍스트 파일(.txt)을 마우스 우클릭 -> [보내기] -> [hanview]로도 열 수 있습니다."
Write-Host "3. 시작 메뉴 검색창에서 'hanview'를 검색해 실행할 수도 있습니다."
