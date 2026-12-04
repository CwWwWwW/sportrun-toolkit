param(
    [string]$HealthTime = "09:05",
    [string]$MorningTime = "06:58"
)
$ErrorActionPreference = "Stop"
if ($HealthTime -notmatch "^\d{2}:\d{2}$" -or $MorningTime -notmatch "^\d{2}:\d{2}$") {
    Write-Error "时间格式应为 HH:MM"; exit 1
}
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$HealthCmd = Join-Path $Root "scripts\run_health.cmd"
$MorningCmd = Join-Path $Root "scripts\run_morning.cmd"
if (-not (Test-Path $HealthCmd) -or -not (Test-Path $MorningCmd)) {
    Write-Error "缺少 scripts/run_health.cmd 或 run_morning.cmd"; exit 1
}
New-Item -ItemType Directory -Force -Path (Join-Path $Root "work") | Out-Null
$health = [char]34 + $HealthCmd + [char]34
$morning = [char]34 + $MorningCmd + [char]34
schtasks /Create /TN "SportRunAutoHealthRun" /TR $health /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST $HealthTime /F | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "注册 SportRunAutoHealthRun 失败（可能需要管理员权限）"; exit 1 }
schtasks /Create /TN "SportRunAutoMorningRun" /TR $morning /SC WEEKLY /D TUE,WED,THU,FRI /ST $MorningTime /F | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "注册 SportRunAutoMorningRun 失败（可能需要管理员权限）"; exit 1 }
schtasks /Query /TN "SportRunAutoHealthRun" /FO LIST | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Error "计划任务校验失败"; exit 1 }
Get-ScheduledTask -TaskName "SportRunAuto*" -ErrorAction SilentlyContinue | Select-Object TaskName,State | Format-Table -AutoSize
Write-Output "已注册计划任务: SportRunAutoHealthRun / SportRunAutoMorningRun"
exit 0
