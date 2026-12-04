param([string]$Version = '0.2.0')
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root
Write-Output '[1/4] 安装 PyInstaller'
python -m pip install pyinstaller --disable-pip-version-check --quiet
Write-Output '[2/4] 打包 sportrun.exe'
python -m PyInstaller --noconfirm --clean --onefile --noconsole --name sportrun --paths src --collect-submodules sportrun --hidden-import sportrun.gui_page --runtime-tmpdir . release_entry.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 失败' }
Write-Output '[3/4] 组装发布目录'
$Rel = Join-Path $Root ('dist\sportrun-win-x64-v' + $Version)
if (Test-Path $Rel) { Remove-Item $Rel -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Join-Path $Rel 'config') | Out-Null
Copy-Item (Join-Path $Root 'dist\sportrun.exe') $Rel
Copy-Item (Join-Path $Root 'config\sportrun.example.json') (Join-Path $Rel 'config\sportrun.example.json')
Copy-Item (Join-Path $Root 'data') (Join-Path $Rel 'data') -Recurse
New-Item -ItemType Directory -Force -Path (Join-Path $Rel 'tools') | Out-Null
Copy-Item (Join-Path $Root 'tools\cdp_wxlogin.js') (Join-Path $Rel 'tools\cdp_wxlogin.js')
Copy-Item (Join-Path $Root 'tools\WMPFDEBUGGER_PIN.json') (Join-Path $Rel 'tools\WMPFDEBUGGER_PIN.json')
Copy-Item (Join-Path $Root 'release_readme.txt') (Join-Path $Rel 'README.txt')
Write-Output '[4/4] 压缩'
$Zip = Join-Path $Root ('dist\sportrun-win-x64-v' + $Version + '.zip')
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path (Join-Path $Rel '*') -DestinationPath $Zip -CompressionLevel Optimal
Get-Item $Zip | Select-Object FullName,Length | Format-List | Out-String