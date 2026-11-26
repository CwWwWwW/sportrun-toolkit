
Write-Output "==== .dsh tree ===="
Get-ChildItem "C:\Users\PC\.dsh" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== .dsh depth2 dirs ===="
Get-ChildItem "C:\Users\PC\.dsh" -Directory -Recurse -Depth 2 -Force -ErrorAction SilentlyContinue | Select-Object -First 40 FullName | Format-Table -AutoSize -Wrap | Out-String -Width 200
Write-Output "==== Windows Recent matching files ===="
$recent = "$env:APPDATA\Microsoft\Windows\Recent"
Get-ChildItem $recent -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match "hermes" -or $_.Name -match "wechat" -or $_.Name -match "weixin" -or $_.Name -match "decrypt" -or $_.Name -match "sqlcipher" } | Select-Object -First 40 Name,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== VSCode storage keywords ===="
$vsc = "$env:APPDATA\Code\User\globalStorage\storage.json"
if (Test-Path $vsc) {
  $txt = Get-Content $vsc -Raw
  $hits = [regex]::Matches($txt, '[^"]{0,120}(hermes|wechat|weixin|sqlcipher)[^"]{0,120}')
  foreach ($h in $hits | Select-Object -First 10) { Write-Output $h.Value }
}
Write-Output "==== E root ===="
Get-ChildItem "E:\" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== Documents root ===="
Get-ChildItem "C:\Users\PC\Documents" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,LastWriteTime | Format-Table -AutoSize | Out-String
