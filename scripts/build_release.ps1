param([switch]$SkipBuild)
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root
$args = @()
if ($SkipBuild) { $args += '--skip-build' }
python tools\build_release.py @args
exit $LASTEXITCODE
