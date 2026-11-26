$base = "$env:USERPROFILE\AppData\Roaming\Tencent\xwechat"
Write-Output "==== WeChatAppEx cmdlines ===="
Get-CimInstance Win32_Process -Filter "Name='WeChatAppEx.exe'" | ForEach-Object { "PID=$($_.ProcessId) PPID=$($_.ParentProcessId)"; "  " + $_.CommandLine } | Select-Object -First 60 | Out-String
Write-Output "==== Weixin cmdline ===="
Get-CimInstance Win32_Process -Filter "Name='Weixin.exe'" | ForEach-Object { "PID=$($_.ProcessId)"; "  " + $_.CommandLine } | Select-Object -First 10 | Out-String
Write-Output "==== listening ports for wechat pids ===="
$pids = (Get-Process | Where-Object { $_.ProcessName -match 'WeChat|Weixin' }).Id
Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $pids -contains $_.OwningProcess } | Select-Object LocalAddress,LocalPort,OwningProcess | Format-Table -AutoSize | Out-String
Write-Output "==== applet/data tree ===="
Get-ChildItem "$base\radium\users\0494ce1849e82459a576fffef245ba21\applet\data" -Recurse -Force -ErrorAction SilentlyContinue | Select-Object -First 80 FullName,Length | Format-Table -AutoSize -Wrap | Out-String -Width 250
Write-Output "==== applet/codecache tree ===="
Get-ChildItem "$base\radium\users\0494ce1849e82459a576fffef245ba21\applet\codecache" -Recurse -Force -ErrorAction SilentlyContinue | Select-Object -First 40 FullName,Length | Format-Table -AutoSize -Wrap | Out-String -Width 250
