
$pi = "E:\Weixin\4.2.0.13\plugin_info.ini"
Copy-Item $pi "$pi.bak" -Force
$content = Get-Content $pi -Raw
Write-Output "==== original ===="
$content
$new = $content -replace 'RadiumWMPF = \d+', 'RadiumWMPF = 19921'
Set-Content -Path $pi -Value $new -Encoding utf8
Write-Output "==== new ===="
Get-Content $pi -Raw
Write-Output "==== stop wechat ===="
Get-Process WeChatAppEx -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
Get-Process Weixin -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Start-Process "E:\Weixin\Weixin.exe"
Start-Sleep -Seconds 14
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action list 2>&1 | Out-String
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action shot -Out "work\ini_test1.png" 2>&1 | Out-String
