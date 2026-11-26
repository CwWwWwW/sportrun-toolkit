
Write-Output "==== .dsh tree ===="
Get-ChildItem "C:\Users\PC\.dsh" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== .dsh subdirs depth2 ===="
Get-ChildItem "C:\Users\PC\.dsh" -Directory -Recurse -Depth 2 -Force -ErrorAction SilentlyContinue | Select-Object -First 40 FullName | Format-Table -AutoSize -Wrap | Out-String -Width 200
Write-Output "==== Windows Recent (hermes/wechat/db) ===="
Get-ChildItem "$env:APPDATA\Microsoft\Windows\Recent" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'hermes|wechat|weixin|sqlcipher|decrypt|db|微信|数据库' } | Select-Object -First 40 Name,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== VSCode recent ===="
$vsc = "$env:APPDATA\Code\User\globalStorage\storage.json"
if (Test-Path $vsc) { (Get-Content $vsc -Raw) -split ',' | Where-Object { $_ -match 'hermes|wechat|weixin|sqlcipher|decrypt' } | Select-Object -First 20 }
Get-ChildItem "$env:APPDATA\Code\User\workspaceStorage" -Directory -ErrorAction SilentlyContinue | Select-Object -First 20 Name,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== E: root ===="
Get-ChildItem "E:\" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== Documents root ===="
Get-ChildItem "C:\Users\PC\Documents" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,LastWriteTime | Format-Table -AutoSize | Out-String
