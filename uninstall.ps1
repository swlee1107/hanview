# Windows용 hanview 바로가기 제거 스크립트

$ErrorActionPreference = "SilentlyContinue"

$targets = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "hanview.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "hanview.lnk"),
    (Join-Path ([Environment]::GetFolderPath("SendTo")) "hanview.lnk")
)

Write-Host "=== hanview 바로가기 제거 ===" -ForegroundColor Yellow

foreach ($t in $targets) {
    if (Test-Path $t) {
        Remove-Item -Force $t
        Write-Host "  [삭제됨] $t" -ForegroundColor Green
    }
}

Write-Host "`n제거가 완료되었습니다." -ForegroundColor Cyan
