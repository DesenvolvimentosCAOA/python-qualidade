# Certificado HTTPS do QAPP: gera (no servidor) e instala como confiavel neste Windows.
# Vale pelo nome do computador: serve para desenvolvimento (5000), homologacao (5032) e producao (8000).
#   Servidor ........: .\scripts\instalar_certificado_qapp.ps1
#   Outro computador : .\instalar_certificado_qapp.ps1 -Arquivo .\qapp.crt
# Instalar exige PowerShell como Administrador. Copie para outros PCs SOMENTE o .crt, nunca o .key.
param(
    [string]$Arquivo = '',
    [switch]$SomenteGerar
)
$ErrorActionPreference = 'Stop'

if (-not $Arquivo) {
    $root = Split-Path -Parent $PSScriptRoot
    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw "Ambiente virtual nao encontrado: $python" }
    Push-Location $root
    try { $Arquivo = & $python -B -c 'from app.services.https_local import certificado; print(certificado()[0])' }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0 -or -not $Arquivo) { throw 'Falha ao gerar o certificado (pip install -r requirements.txt).' }
    Write-Output "Certificado: $Arquivo"
}
if ($SomenteGerar) { return }

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'Abra o PowerShell como Administrador.' }
$cert = Import-Certificate -FilePath $Arquivo -CertStoreLocation Cert:\LocalMachine\Root
Write-Output "Instalado como confiavel (valido ate $($cert.NotAfter.ToString('dd/MM/yyyy'))). Feche e abra o navegador."
