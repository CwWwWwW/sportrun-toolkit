param(
    [string]$HealthTime = "09:05",
    [string]$MorningTime = "06:58",
    [switch]$DryRun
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
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 3)
$healthAction = New-ScheduledTaskAction -Execute $HealthCmd
$morningAction = New-ScheduledTaskAction -Execute $MorningCmd
$healthTrigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $HealthTime
$morningTrigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday,Wednesday,Thursday,Friday -At $MorningTime
if ($DryRun) {
    Write-Output "DRYRUN health: $HealthCmd @ $HealthTime (WakeToRun/StartWhenAvailable)"
    Write-Output "DRYRUN morning: $MorningCmd @ $MorningTime (WakeToRun/StartWhenAvailable)"
    exit 0
}
Register-ScheduledTask -TaskName "SportRunAutoHealthRun" -Action $healthAction -Trigger $healthTrigger -Settings $settings -Force | Out-Null
Register-ScheduledTask -TaskName "SportRunAutoMorningRun" -Action $morningAction -Trigger $morningTrigger -Settings $settings -Force | Out-Null
$tasks = Get-ScheduledTask -TaskName "SportRunAuto*" -ErrorAction SilentlyContinue
$tasks | Select-Object TaskName,State | Format-Table -AutoSize
if (-not $tasks) { Write-Error "计划任务注册失败"; exit 1 }
Write-Output "已注册计划任务（启用唤醒/错过补跑）: SportRunAutoHealthRun / SportRunAutoMorningRun"
exit 0
