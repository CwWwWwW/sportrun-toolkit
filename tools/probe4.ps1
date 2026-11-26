
$rt = "$env:APPDATA\Tencent\xwechat\XPlugin\Plugins\RadiumWMPF"
Write-Output "==== RadiumWMPF root ===="
Get-ChildItem $rt -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== 26073 top ===="
Get-ChildItem "$rt\26073" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== 26073 extracted top ===="
Get-ChildItem "$rt\26073\extracted" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== xml/json manifests in 26073 ===="
Get-ChildItem "$rt\26073" -Recurse -File -Include *.xml,*.json -ErrorAction SilentlyContinue | Select-Object FullName,Length | Format-Table -AutoSize -Wrap | Out-String -Width 220
Write-Output "==== 19921 top ===="
Get-ChildItem "$rt\19921" -Force -ErrorAction SilentlyContinue | Select-Object Name,Mode,Length,LastWriteTime | Format-Table -AutoSize | Out-String
Write-Output "==== read locked plugin version info with share ===="
$f = "$env:APPDATA\Tencent\xwechat\XPlugin\info\plugin_version_info_RadiumWMPF"
try {
  $fs = [System.IO.File]::Open($f, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
  $buf = New-Object byte[] 512
  $n = $fs.Read($buf, 0, 512)
  $fs.Close()
  Write-Output ("read " + $n + " bytes")
  Write-Output (($buf[0..([Math]::Min(127,$n-1))] | ForEach-Object { $_.ToString('x2') }) -join ' ')
  Write-Output ([System.Text.Encoding]::ASCII.GetString($buf, 0, $n) -replace '[^\x20-\x7E]','.')
} catch { Write-Output ("open failed: " + $_.Exception.Message) }
