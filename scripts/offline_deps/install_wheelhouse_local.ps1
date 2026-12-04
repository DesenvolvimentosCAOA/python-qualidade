param(
    [Parameter(Mandatory = $false)]
    [string]$RequirementsPath = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "requirements.txt"),

    [Parameter(Mandatory = $false)]
    [string]$WheelhouseDir = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "wheelhouse"),

    [Parameter(Mandatory = $false)]
    [string]$PythonExe = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) ".venv\Scripts\python.exe")
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $RequirementsPath)) {
    throw "Requirements file not found: $RequirementsPath"
}

if (-not (Test-Path -LiteralPath $WheelhouseDir)) {
    throw "Wheelhouse directory not found: $WheelhouseDir"
}

if (-not (Test-Path -LiteralPath $PythonExe)) {
    throw "Python executable not found: $PythonExe"
}

Write-Host "Using local Python: $PythonExe"
& $PythonExe -c "import sys,platform; print('Python', platform.python_version(), platform.architecture()[0]); print(sys.executable)"
if ($LASTEXITCODE -ne 0) { throw "Could not run Python executable: $PythonExe" }

$wheelFiles = Get-ChildItem -LiteralPath $WheelhouseDir -File | Where-Object { $_.Extension -in '.whl', '.gz', '.zip' }
if (-not $wheelFiles -or $wheelFiles.Count -eq 0) {
    throw "No wheel/source files were found in $WheelhouseDir"
}

Write-Host "Installing dependencies from local wheelhouse..."
& $PythonExe -m pip install --no-index --find-links $WheelhouseDir -r $RequirementsPath
if ($LASTEXITCODE -ne 0) {
    throw "Offline install failed. Verify wheelhouse was generated with matching Python version and architecture."
}

Write-Host "Running post-install checks..."
& $PythonExe -c "import importlib.util; mods=['flask','openpyxl','pillow','waitress','imageio_ffmpeg']; print({m: bool(importlib.util.find_spec(m)) for m in mods})"
if ($LASTEXITCODE -ne 0) {
    throw "Post-install validation failed."
}

Write-Host "Offline installation completed successfully."
