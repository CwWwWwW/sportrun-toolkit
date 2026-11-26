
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
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action click -X 296 -Y 172 2>&1 | Out-String
Start-Sleep -Seconds 22
$pkg = "$env:APPDATA\Tencent\xwechat\radium\users\0494ce1849e82459a576fffef245ba21\applet\packages\wx38e861eeabefe867\58\__APP__.wxapkg"
Write-Output ("pkg md5 now: " + (Get-FileHash $pkg -Algorithm MD5).Hash + " size " + (Get-Item $pkg).Length + " mtime " + (Get-Item $pkg).LastWriteTime)
Write-Output "==== windows ===="
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action list 2>&1 | Out-String
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ui.ps1 -Action shot -Title "SportRun" -Out "work\samesize_test.png" 2>&1 | Out-String
