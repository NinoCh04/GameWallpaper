param([switch]$DesktopShortcut, [switch]$ExternalMsvcRuntime, [switch]$NativeQtTls)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw "Ambiente .venv non trovato." }
& $python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Installazione delle dipendenze fallita." }
& $python -m unittest discover -s tests -q
if ($LASTEXITCODE -ne 0) { throw "Test falliti: build interrotta." }
& $python build_icon.py
if ($LASTEXITCODE -ne 0) { throw "Creazione icona fallita." }
& $python -m PyInstaller --noconfirm --clean --onedir --windowed --name GameWallpaper --icon assets-generated/gamewallpaper.ico --add-data "assets-generated/gamewallpaper.ico:assets-generated" --add-data "locales:locales" --hidden-import keyring.backends.Windows --exclude-module PIL.ImageMath --exclude-module PIL._imagingmath launcher.py
if ($LASTEXITCODE -ne 0) { throw "Build fallita." }
$exe = Join-Path $PSScriptRoot 'dist\GameWallpaper\GameWallpaper.exe'
if (-not (Test-Path $exe)) { throw "Eseguibile non trovato." }

# Inspect the actual bundle and collect full notices from installed wheels.
$complianceArgs = @('scripts/release_compliance.py', (Join-Path $PSScriptRoot 'dist\GameWallpaper'))
if ($ExternalMsvcRuntime) { $complianceArgs += '--external-msvc-runtime' }
if ($NativeQtTls) { $complianceArgs += '--native-qt-tls' }
& $python @complianceArgs
if ($LASTEXITCODE -ne 0) { throw "Verifica compliance fallita." }
$licenseReport = Join-Path $PSScriptRoot 'dist\GameWallpaper\THIRD_PARTY_LICENSES.md'
# Exercise the packaged executable without touching Steam, user data or wallpapers.
$smoke = Start-Process -FilePath $exe -ArgumentList '--smoke-test' -PassThru
if (-not $smoke.WaitForExit(60000)) {
    $smoke.Kill()
    throw "Timeout del test dell'eseguibile."
}
if ($smoke.ExitCode -ne 0) { throw "Test dell'eseguibile fallito." }

if ($DesktopShortcut) {
    $shell = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shortcut = $shell.CreateShortcut((Join-Path $desktop 'GameWallpaper.lnk'))
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = Split-Path $exe
    $shortcut.IconLocation = "$exe,0"
    $shortcut.Save()
}
Write-Host "Build pronta: $exe"
Write-Host "Inventario dipendenze: $licenseReport"
Write-Host "Mantieni insieme tutti i file della cartella dist\GameWallpaper."
