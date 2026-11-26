
$ws = "C:\Users\PC\Documents\deepseek-harness\default-workspace"
Write-Output "==== cleanup manifest / logs mention ===="
$files = @("$ws\scan\cleanup_manifest.json", "$ws\scan\cleanup_log.txt", "$ws\scan\清理执行结果报告.md", "$ws\scan\elevated_cleanup.ps1", "$ws\scan\elevated_log.txt")
foreach ($f in $files) {
  if (Test-Path $f) {
    Write-Output ("--- " + $f + " size=" + (Get-Item $f).Length)
    Select-String -Path $f -Pattern "hermes|wechat|weixin|sqlcipher|decrypt|数据库|解密" -ErrorAction SilentlyContinue | Select-Object -First 15 LineNumber,Line | Format-Table -AutoSize -Wrap | Out-String -Width 200
  }
}
Write-Output "==== candidate dirs ===="
$roots = @("C:\Users\PC\Documents","C:\Users\PC\Desktop","C:\Users\PC\Downloads","C:\Users\PC","E:\")
foreach ($root in $roots) {
  if (Test-Path $root) {
    Get-ChildItem $root -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'hermes|wechat|weixin|decrypt|sqlcipher|wcdb' } | Select-Object FullName,LastWriteTime | Format-Table -AutoSize -Wrap | Out-String -Width 200
  }
}
Write-Output "==== candidate files ===="
$roots2 = @("C:\Users\PC\Documents","C:\Users\PC\Desktop","C:\Users\PC\Downloads")
foreach ($root in $roots2) {
  Get-ChildItem $root -Recurse -File -Depth 4 -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'wechat|weixin|sqlcipher|decrypt|wcdb|db_key|getkey|get_key|解密' } | Select-Object -First 40 FullName,Length,LastWriteTime | Format-Table -AutoSize -Wrap | Out-String -Width 220
}
Write-Output "==== recycle bin ===="
$rb = "C:\" + [char]36 + "Recycle.Bin"
Get-ChildItem $rb -Recurse -File -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'wechat|weixin|sqlcipher|decrypt|db|hermes' } | Select-Object -First 30 FullName,Length | Format-Table -AutoSize -Wrap | Out-String -Width 220
Write-Output "==== recent files in workspace (top 40 by mtime) ===="
Get-ChildItem "$ws" -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 40 FullName,LastWriteTime | Format-Table -AutoSize -Wrap | Out-String -Width 240
