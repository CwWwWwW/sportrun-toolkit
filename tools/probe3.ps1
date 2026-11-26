
$ws = "C:\Users\PC\Documents\deepseek-harness\default-workspace\scan"
Write-Output "==== elevated log ===="
Get-Content "$ws\elevated_log.txt" -ErrorAction SilentlyContinue | Out-String
Write-Output "==== elevated status ===="
Get-Content "$ws\elevated_status.json" -ErrorAction SilentlyContinue | Out-String
Write-Output "==== elevated_done ===="
Get-Content "$ws\elevated_done.json" -ErrorAction SilentlyContinue | Out-String
Write-Output "==== grep hermes in scan json files ===="
Get-ChildItem $ws -File -Filter *.json | ForEach-Object {
  $hits = Select-String -Path $_.FullName -Pattern "hermes" -SimpleMatch -ErrorAction SilentlyContinue
  if ($hits) { Write-Output ("--- " + $_.Name); $hits | Select-Object -First 8 Line | ForEach-Object { $_.Line.Substring(0,[Math]::Min(400,$_.Line.Length)) } }
}
Write-Output "==== grep hermes in md report ===="
Select-String -Path "$ws\电脑扫描报告.md" -Pattern "hermes" -SimpleMatch -ErrorAction SilentlyContinue | Select-Object -First 10 LineNumber,Line | Format-Table -AutoSize -Wrap | Out-String -Width 200
Write-Output "==== top_files sample ===="
$tf = "$ws\top_files.json"
if (Test-Path $tf) { (Get-Item $tf).Length; Get-Content $tf -Raw | Select-Object -First 1 | ForEach-Object { $_.Substring(0, [Math]::Min(800, $_.Length)) } }
