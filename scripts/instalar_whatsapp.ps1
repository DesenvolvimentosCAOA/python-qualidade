# Instala SEM INTERNET a ponte WhatsApp do QAPP (Configurações › WhatsApp). Ver docs/whatsapp.md.
#   1. Node.js: se não houver, instala wheelhouse\node\node-v26.14.0-x64.msi (exige administrador do Windows).
#   2. Dependências: npm ci --offline a partir do cache wheelhouse\npm-cache (versões fixas do package-lock.json).
# Não reinicia o serviço QAPP: a ponte só sobe no próximo início do servidor (combine a janela).
param([switch]$SemNode)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$msi = Join-Path $root 'wheelhouse\node\node-v26.14.0-x64.msi'
$cache = Join-Path $root 'wheelhouse\npm-cache'
$ponte = Join-Path $root 'whatsapp'

function Find-NodeDir {
    $cmd = Get-Command node -ErrorAction SilentlyContinue
    if ($cmd) { return (Split-Path -Parent $cmd.Source) }
    if (Test-Path 'C:\Program Files\nodejs\node.exe') { return 'C:\Program Files\nodejs' }
    return $null
}

$nodeDir = Find-NodeDir
if (-not $nodeDir -and -not $SemNode) {
    if (-not (Test-Path $msi)) { throw "Instalador do Node não encontrado: $msi" }
    Write-Host "Instalando Node.js a partir de $msi ..."
    $proc = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart' -Wait -PassThru
    if ($proc.ExitCode -ne 0) { throw "msiexec terminou com código $($proc.ExitCode) (rode como administrador)." }
    $nodeDir = Find-NodeDir
}
if (-not $nodeDir) { throw 'Node.js não encontrado. Instale wheelhouse\node\*.msi ou defina QAPP_NODE_EXE.' }
$env:Path = "$nodeDir;$env:Path"
Write-Host "Node: $(& (Join-Path $nodeDir 'node.exe') -v)"

Push-Location $ponte
try {
    & (Join-Path $nodeDir 'npm.cmd') ci --offline --cache "$cache" --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "npm ci falhou (código $LASTEXITCODE)." }
} finally { Pop-Location }
Write-Host 'Ponte WhatsApp instalada. Ela inicia junto com o QAPP (run.py) no próximo início do servidor.'
