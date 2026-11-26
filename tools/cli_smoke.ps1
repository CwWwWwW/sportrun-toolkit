$ErrorActionPreference = 'Continue'
$cmds = @(
  @('--help'),
  @('guide'),
  @('--version'),
  @('trace'),
  @('auto','--dry-run'),
  @('status','--offline'),
  @('privacy','--check'),
  @('opsec','--check'),
  @('api','--registry'),
  @('verify','--help'),
  @('bootstrap','--help'),
  @('keys','--help'),
  @('creds','--help'),
  @('run','--help'),
  @('morning','--help'),
  @('init','--help'),
  @('help','extra')
)
foreach ($c in $cmds) {
  $out = & sportrun @c 2>&1 | Out-String
  $code = $LASTEXITCODE
  $first = ($out -split [Environment]::NewLine | Select-Object -First 2) -join ' / '
  Write-Output ('=== sportrun ' + ($c -join ' ') + ' | exit=' + $code + ' ===')
  Write-Output $first
  $bad = $out -split [Environment]::NewLine | Where-Object { $_ -match 'Traceback|unrecognized|invalid choice|AttributeError|TypeError|KeyError|error:' } | Select-Object -First 2
  if ($bad) { Write-Output ('  >> ' + ($bad -join ' | ')) }
}
