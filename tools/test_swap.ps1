
$rt = "$env:APPDATA\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF"
Write-Output "==== stop wechat ===="
Get-Process WeChatAppEx -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
Get-Process Weixin -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Write-Output "==== before swap ===="
Get-ChildItem $rt | Select-Object Name,LastWriteTime | Format-Table -AutoSize | Out-String
Rename-Item "$rt\26073" "26073.real"
Rename-Item "$rt\19921" "26073"
Write-Output "==== after swap ===="
Get-ChildItem $rt | Select-Object Name,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "flue size in 26073 now: " + (Get-Item "$rt\26073\extracted\runtime\flue.dll").Length
Start-Process "E:\Weixin\Weixin.exe"
Start-Sleep -Seconds 14
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action click -X 1198 -Y 727 2>&1 | Out-String
Start-Sleep -Seconds 10
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action click -X 161 -Y 75 2>&1 | Out-String
Start-Sleep -Milliseconds 900
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action type -Text "SportRun" 2>&1 | Out-String
Start-Sleep -Seconds 2
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action type -Text "{ENTER}" 2>&1 | Out-String
Start-Sleep -Seconds 3
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action click -X 296 -Y 172 2>&1 | Out-String
Start-Sleep -Seconds 25
Write-Output "==== RadiumWMPF dirs ===="
Get-ChildItem $rt | Select-Object Name,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== flue module paths ===="
$procs = Get-CimInstance Win32_Process -Filter "Name='WeChatAppEx.exe'"
foreach ($p in $procs) { try { $m = (Get-Process -Id $p.ProcessId -ErrorAction Stop).Modules | Where-Object { $_.ModuleName -eq 'flue.dll' } | Select-Object -First 1; if ($m) { Write-Output ("PID " + $p.ProcessId + " flue -> " + $m.FileName + " size=" + (Get-Item $m.FileName).Length) } } catch {} }
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action list 2>&1 | Out-String
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action shot -Out "work\swap_test.png" 2>&1 | Out-String
