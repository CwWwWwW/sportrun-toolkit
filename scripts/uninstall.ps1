param(
    [switch]$KeepWork
)
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Write-Output '== 删除两个计划任务 =='
& 'E:\python\python.exe' -m sportrun.cli opsec --purge --remove-tasks --all
if (-not $KeepWork) {
    $work = Join-Path $Root 'work'
    if (Test-Path $work) { Remove-Item -Recurse -Force $work }
}
Write-Output '== 已清理：计划任务 / work 运行时目录（config 保留，便于以后恢复）=='
