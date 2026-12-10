param([switch]$All, [switch]$Tasks)
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$cmd = @("-m", "sportrun.cli", "opsec", "--purge","--yes")
if ($All) { $cmd += "--all" }
if ($Tasks) { $cmd += "--remove-tasks" }
$py = "python"; $pyArgs = @()
try { & $py --version *> $null } catch { $py = $null }
if (-not $py -or $LASTEXITCODE -ne 0) { $py = "py"; $pyArgs = @("-3") }
Set-Location $Root
& $py @pyArgs @cmd
if ($LASTEXITCODE -ne 0) { Write-Error "清理失败 (exit=$LASTEXITCODE)"; exit $LASTEXITCODE }
Write-Output "清理完成"
exit 0


