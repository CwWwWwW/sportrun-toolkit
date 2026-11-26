
$rt = "$env:APPDATA\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF"
Get-Process WeChatAppEx -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
Get-Process Weixin -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
Write-Output "==== current ===="
Get-ChildItem $rt -Force | Select-Object Name,LastWriteTime | Format-Table -AutoSize | Out-String
if (Test-Path "$rt\26073.real") { if (Test-Path "$rt\26073") { Remove-Item "$rt\26073" -Recurse -Force }; Rename-Item "$rt\26073.real" "26073" }
Get-ChildItem $rt -Force | Select-Object Name,LastWriteTime | Format-Table -AutoSize | Out-String
# clean up the duplicate .off folder to free space? keep for now but report size
if (Test-Path "$rt\26073.off.021327") { Write-Output ("off folder MB=" + [math]::Round((Get-ChildItem "$rt\26073.off.021327" -Recurse -File | Measure-Object Length -Sum).Sum/1MB,1)) }
Write-Output "==== dir sizes ===="
Get-PSDrive C,E | Select-Object Name,Used,Free | Format-Table -AutoSize | Out-String
