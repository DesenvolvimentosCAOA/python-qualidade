"""
Recria o servico Windows "QAPP" (NSSM) que sobe o app ao ligar o computador.
USO: PowerShell ADM
 .\scripts\recreate_qapp_service.ps1 -NssmExe C:\nssm\win64\nssm.exe
Se servico = True, o script para (-Replace para recriar).
"""
param(
    [string]$NssmExe = 'C:\nssm\win64\nssm.exe',
    [string]$ServiceName = 'QAPP',
    [int]$Port = 8000,
    [string]$RunAsUser = '',
    [switch]$Replace
)
$ErrorActionPreference = 'Stop'
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw 'Abra o PowerShell como Administrador.' }
if (-not (Test-Path -LiteralPath $NssmExe)) { throw "nssm.exe nao encontrado em $NssmExe (baixe em nssm.cc e informe -NssmExe)." }

$root   = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw "Ambiente virtual nao existe: $python. Crie com: python -m venv .venv ; .\.venv\Scripts\pip install -r requirements.txt" }
& $python -c "import flask, waitress, cheroot, cryptography" 2>$null
if ($LASTEXITCODE -ne 0) { throw 'Flask/Waitress/cheroot/cryptography nao instalados no .venv (pip install -r requirements.txt).' }

if (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue) {
    if (-not $Replace) { throw "Servico $ServiceName ja existe. Use -Replace para recria-lo." }
    Stop-Service -Name $ServiceName -ErrorAction SilentlyContinue
    & $NssmExe remove $ServiceName confirm | Out-Null
}

$logs = Join-Path $root 'logs'
New-Item -ItemType Directory -Path $logs -Force | Out-Null

& $NssmExe install $ServiceName $python (Join-Path $root 'run.py')
& $NssmExe set $ServiceName AppDirectory $root
& $NssmExe set $ServiceName DisplayName 'QAPP'
& $NssmExe set $ServiceName Start SERVICE_AUTO_START          # liga com o Windows
& $NssmExe set $ServiceName AppExit Default Restart           # reinicia se cair
& $NssmExe set $ServiceName AppRestartDelay 5000
& $NssmExe set $ServiceName AppStdout (Join-Path $logs 'service_stdout.log')
& $NssmExe set $ServiceName AppStderr (Join-Path $logs 'service_stderr.log')
& $NssmExe set $ServiceName AppRotateFiles 1
& $NssmExe set $ServiceName AppRotateOnline 1
& $NssmExe set $ServiceName AppRotateBytes 10485760
# QAPP_SERVER_MONITOR=0: o servico roda na sessao 0 e nao mostra a janela do monitor.
$envLines = @("QAPP_ENV=production", "QAPP_PORT=$Port", "QAPP_SERVER_MONITOR=0")
# $envLines += "QAPP_SQE_EVIDENCE_DIR=D:\Evidências\SQE"
& $NssmExe set $ServiceName AppEnvironmentExtra @envLines

if ($RunAsUser) {
    $cred = Get-Credential -UserName $RunAsUser -Message 'Senha da conta que executara o servico QAPP'
    & $NssmExe set $ServiceName ObjectName $cred.UserName $cred.GetNetworkCredential().Password
}
Start-Service -Name $ServiceName
Start-Sleep -Seconds 5
Write-Output "Status: $((Get-Service -Name $ServiceName).Status)"
Write-Output "Servico $ServiceName criado (inicio automatico). Endereco: https://$($env:COMPUTERNAME):$Port"
Write-Output "Para confiar no certificado, rode: .\scripts\instalar_certificado_qapp.ps1"
