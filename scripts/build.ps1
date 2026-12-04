param([switch]$SkipFrontend, [switch]$Incremental)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$TaskPython = Join-Path (Get-Location) '.venv/Scripts/python.exe'
$TaskClean = @('--clean')
if ($Incremental) { $TaskClean = @() }
if (-not (Test-Path $TaskPython)) { throw 'Create .venv using Python 3.12 and install requirements.lock first.' }
function Invoke-Checked([scriptblock]$Command) { & $Command; if ($LASTEXITCODE -ne 0) { throw 'Build command failed' } }
if (-not $SkipFrontend) {
Push-Location frontend
Invoke-Checked { npm.cmd ci }
Invoke-Checked { npm.cmd run build }
Pop-Location
Push-Location extension
Invoke-Checked { npm.cmd ci }
Invoke-Checked { npm.cmd run build }
Pop-Location
}
Invoke-Checked { & $TaskPython -m pytest -q }
Invoke-Checked { & $TaskPython scripts/licenses.py }
Invoke-Checked { & $TaskPython -m PyInstaller --noconfirm @TaskClean --onedir --name LocalVoice.Host --paths . --collect-all onnxruntime --collect-all soundfile --collect-all sentencepiece --collect-all imageio_ffmpeg --hidden-import uvicorn.protocols.websockets.wsproto_impl --collect-all wsproto --hidden-import wave --hidden-import httpx --hidden-import winreg --hidden-import backend.app.main --hidden-import updater.main --add-data 'brand.json;.' --add-data 'VERSION;.' --add-data 'models.lock.json;.' --add-data 'vendor/moss;vendor/moss' --add-data 'frontend/dist;frontend/dist' --add-data 'native-host;native-host' --add-data 'scripts/register_host.py;scripts' scripts/entry.py }
$TaskDist = Join-Path (Get-Location) 'dist/LocalVoice.Host'
foreach ($TaskName in @('Backend','Register')) { Copy-Item -LiteralPath (Join-Path $TaskDist 'LocalVoice.Host.exe') -Destination (Join-Path $TaskDist "LocalVoice.$TaskName.exe") -Force }
Copy-Item -LiteralPath (Join-Path $TaskDist 'LocalVoice.Host.exe') -Destination (Join-Path $TaskDist 'Lovox.exe') -Force
Invoke-Checked { & $TaskPython scripts/make_launcher.py }
Invoke-Checked { & $TaskPython -m PyInstaller --noconfirm --onedir --name LocalVoice.Updater --paths . --add-data 'brand.json;.' --add-data 'VERSION;.' updater/main.py }
New-Item -ItemType Directory -Force dist/portable/app,dist/portable/extension | Out-Null
Copy-Item "$TaskDist/*" dist/portable/app -Recurse -Force
if (Test-Path -LiteralPath 'dist/portable/app/native-host.json') { Remove-Item -LiteralPath 'dist/portable/app/native-host.json' }
# Public artifacts fetch this optional third-party executable directly from its distributor.
$TaskAudioBinaries = Join-Path (Get-Location) 'dist/portable/app/_internal/imageio_ffmpeg/binaries'
if (Test-Path -LiteralPath $TaskAudioBinaries) {
    Get-ChildItem -LiteralPath $TaskAudioBinaries -Filter 'ffmpeg*.exe' | ForEach-Object { Remove-Item -LiteralPath $_.FullName }
}
if (Test-Path -LiteralPath 'dist/portable/app/LocalVoice.Updater.exe') { Remove-Item -LiteralPath 'dist/portable/app/LocalVoice.Updater.exe' }
New-Item -ItemType Directory -Force dist/portable/updater | Out-Null
Copy-Item 'dist/LocalVoice.Updater/*' dist/portable/updater -Recurse -Force
Copy-Item 'extension/dist/*' dist/portable/extension -Recurse -Force
Compress-Archive -Path 'extension/dist/*' -DestinationPath 'dist/LocalVoice-Extension.zip' -Force
Copy-Item 'dist/LocalVoice-Extension.zip' dist/portable -Force
Copy-Item 'installer/guide/*' dist/portable -Force
Invoke-Checked { & $TaskPython scripts/smoke_frozen.py }
Copy-Item README.md,README_EN.md,DEVELOPMENT_STATUS.md,CHANGELOG.md,SECURITY.md,THIRD_PARTY_NOTICES.md,LICENSE dist/portable -Force
Copy-Item docs dist/portable/docs -Recurse -Force
Copy-Item 'assets/licenses' dist/portable/licenses -Recurse -Force
Compress-Archive -Path 'dist/portable/*' -DestinationPath 'dist/LocalVoice-Portable-x64.zip' -Force
Write-Output 'Portable build complete. Run ISCC.exe installer/LocalVoice.iss to create the installer.'
