
Write-Output "==== plugin version info bytes ===="
$f = "$env:APPDATA\Tencent\xwechat\xplugin\info\plugin_version_info_RadiumWMPF"
$b = [System.IO.File]::ReadAllBytes($f)
Write-Output ("len=" + $b.Length + " head=" + (($b[0..63] | ForEach-Object { $_.ToString('x2') }) -join ' '))
Write-Output ("ascii=" + ([System.Text.Encoding]::ASCII.GetString($b[0..63]) -replace '[^\x20-\x7E]','.'))
$f2 = "$env:APPDATA\Tencent\xwechat\xplugin\info\plugin_schedule_info_RadiumWMPF"
$b2 = [System.IO.File]::ReadAllBytes($f2)
Write-Output ("sched head=" + (($b2[0..63] | ForEach-Object { $_.ToString('x2') }) -join ' '))
Write-Output "==== 19921 folder ===="
$rt = "$env:APPDATA\Tencent\xwechat\xplugin\plugins\RadiumWMPF\19921"
Get-ChildItem $rt -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 15 @{n='Rel';e={$_.FullName.Substring($rt.Length+1)}},Length | Format-Table -AutoSize -Out-String
Get-ChildItem "$rt\extracted\runtime" -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'flue|WeChatAppEx' } | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== search sessions for hermes wechat db program ===="
$hit = Get-ChildItem "C:\Users\PC\.dsh\sessions" -Recurse -File -ErrorAction SilentlyContinue | Select-String -Pattern "sqlcipher|wechat.?db|微信数据库|数据库解密|decrypt.*wechat" -CaseSensitive:$false -List -ErrorAction SilentlyContinue
$hit | Select-Object -First 20 Path | Format-Table -AutoSize -Wrap | Out-String -Width 220
Write-Output "==== session dirs with recent mtime ===="
Get-ChildItem "C:\Users\PC\.dsh\sessions" -Directory -Recurse -Depth 1 -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 12 FullName,LastWriteTime | Format-Table -AutoSize -Wrap | Out-String -Width 220
