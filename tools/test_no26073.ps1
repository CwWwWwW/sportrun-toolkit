
$rt = "$env:APPDATA\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF"
Write-Output "==== stop wechat ===="
Get-Process WeChatAppEx -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
Get-Process Weixin -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
if (Test-Path "$rt\26073") { Rename-Item "$rt\26073" "26073.off.$(Get-Date -Format HHmmss)" ; Write-Output "renamed 26073" }
Get-ChildItem $rt | Select-Object Name | Format-Table -AutoSize | Out-String
Start-Process "E:\Weixin\Weixin.exe"
Start-Sleep -Seconds 14
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action list 2>&1 | Out-String
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action click -X 1198 -Y 727 2>&1 | Out-String
Start-Sleep -Seconds 10
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action click -X 161 -Y 75 2>&1 | Out-String
Start-Sleep -Milliseconds 900
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action type -Text "SportRun" 2>&1 | Out-String
Start-Sleep -Seconds 2
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action type -Text "{ENTER}" 2>&1 | Out-String
Start-Sleep -Seconds 3
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action shot -Out "work\no26073_search.png" 2>&1 | Out-String
