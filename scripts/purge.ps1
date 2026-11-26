param(
    [switch]$All,
    [switch]$Tasks
)
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$cmd = @('-m','sportrun.cli','opsec','--purge')
if ($All) { $cmd += '--all' }
if ($Tasks) { $cmd += '--remove-tasks' }
& 'E:\python\python.exe' @cmd
