param([switch]$KeepWork)
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$py = "python"; $pyArgs = @()
try { & $py --version *> $null } catch { $py = $null }
if (-not $py -or $LASTEXITCODE -ne 0) { $py = "py"; $pyArgs = @("-3") }
Set-Location $Root
Write-Output "== 删除两个计划任务 =="
& $py @pyArgs -m sportrun.cli opsec --purge --yes --remove-tasks --all
if ($LASTEXITCODE -ne 0) { Write-Error "删除计划任务失败 (exit=$LASTEXITCODE)"; exit $LASTEXITCODE }
if (-not $KeepWork) {
    $work = Join-Path $Root "work"
    if (Test-Path $work) { Remove-Item -Recurse -Force $work }
}
Write-Output "== 已清理：计划任务 / work 运行时目录（config 保留） =="
exit 0

