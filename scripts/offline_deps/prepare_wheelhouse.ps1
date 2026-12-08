param(
    [Parameter(Mandatory = $false)]
    [string]$RequirementsPath = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "requirements.txt"),

    [Parameter(Mandatory = $false)]
    [string]$OutputDir = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "wheelhouse"),

    [Parameter(Mandatory = $false)]
    [string]$PythonExe = "python",

    [Parameter(Mandatory = $false)]
    [string]$TargetPythonVersion = "3.14",

    [Parameter(Mandatory = $false)]
    [string]$TargetPlatform = "win_amd64",

    [Parameter(Mandatory = $false)]
    [string]$TargetAbi = "cp314"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $RequirementsPath)) {
    throw "Requirements file not found: $RequirementsPath"
}

New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

Write-Host "Using Python: $PythonExe"
& $PythonExe -c "import sys,platform; print('Python', platform.python_version(), platform.architecture()[0]); print(sys.executable)"
if ($LASTEXITCODE -ne 0) { throw "Could not run Python executable: $PythonExe" }

Write-Host "Upgrading build tooling..."
& $PythonExe -m pip install --upgrade pip wheel setuptools
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip/wheel/setuptools." }

Write-Host "Downloading wheels from requirements..."
& $PythonExe -m pip download --dest $OutputDir -r $RequirementsPath --only-binary=:all: --platform $TargetPlatform --python-version $TargetPythonVersion --abi $TargetAbi
if ($LASTEXITCODE -ne 0) { throw "Failed to download dependency wheels." }

$metaPath = Join-Path $OutputDir "WHEELHOUSE_INFO.txt"
$pythonVersion = (& $PythonExe -c 'import platform; print(platform.python_version())' | Select-Object -First 1)
$pythonArch = (& $PythonExe -c 'import platform; print(platform.architecture()[0])' | Select-Object -First 1)
$meta = @()
$meta += "GeneratedAt=$(Get-Date -Format o)"
$meta += "RequirementsPath=$RequirementsPath"
$meta += "PythonExe=$PythonExe"
$meta += "TargetPythonVersion=$TargetPythonVersion"
$meta += "TargetPlatform=$TargetPlatform"
$meta += "TargetAbi=$TargetAbi"
$meta += "PythonVersion=$pythonVersion"
$meta += "PythonArch=$pythonArch"
$meta += "Platform=$([System.Environment]::OSVersion.VersionString)"
$meta += "WheelCount=$((Get-ChildItem -LiteralPath $OutputDir -File | Measure-Object).Count)"
Set-Content -LiteralPath $metaPath -Value $meta -Encoding UTF8

# WhatsApp (Configuracoes): cache npm da ponte (whatsapp/package-lock.json) e instalador do Node, para
# scripts/instalar_whatsapp.ps1 funcionar sem internet. Ver docs/whatsapp.md.
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$nodeVersion = 'v26.14.0'
$nodeDir = Join-Path $OutputDir 'node'
New-Item -ItemType Directory -Force -Path $nodeDir | Out-Null
$nodeMsi = Join-Path $nodeDir "node-$nodeVersion-x64.msi"
if (-not (Test-Path $nodeMsi)) {
    Write-Host "Downloading Node.js $nodeVersion installer..."
    Invoke-WebRequest -Uri "https://nodejs.org/dist/$nodeVersion/node-$nodeVersion-x64.msi" -OutFile $nodeMsi
}
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Write-Host "Filling npm cache for the WhatsApp bridge..."
    Push-Location (Join-Path $root 'whatsapp')
    try { & npm ci --cache (Join-Path $OutputDir 'npm-cache') --no-audit --no-fund } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw "Failed to fill npm cache for whatsapp/." }
} else {
    Write-Warning "npm not found: wheelhouse/npm-cache (WhatsApp) was not refreshed."
}

Write-Host "Wheelhouse ready at: $OutputDir"
Write-Host "Metadata: $metaPath"
