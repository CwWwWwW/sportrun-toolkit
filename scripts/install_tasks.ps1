param(
    [string]$HealthTime = "09:05",
    [string]$MorningTime = "06:58"
)
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$HealthCmd = Join-Path $Root "scripts\run_health.cmd"
$MorningCmd = Join-Path $Root "scripts\run_morning.cmd"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "work") | Out-Null
$health = [char]34 + $HealthCmd + [char]34
$morning = [char]34 + $MorningCmd + [char]34
schtasks /Create /TN "SportRunAutoHealthRun" /TR $health /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST $HealthTime /F | Out-String
schtasks /Create /TN "SportRunAutoMorningRun" /TR $morning /SC WEEKLY /D TUE,WED,THU,FRI /ST $MorningTime /F | Out-String
Get-ScheduledTask -TaskName "SportRunAuto*" -ErrorAction SilentlyContinue |
    Select-Object TaskName,State |
    Format-Table -AutoSize | Out-String
Write-Output "已注册计划任务: SportRunAutoHealthRun (健康跑兜底), SportRunAutoMorningRun (晨跑值守)"
