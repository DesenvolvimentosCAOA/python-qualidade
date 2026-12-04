param(
    [string]$Baseline = (Join-Path (Split-Path -Parent $PSScriptRoot) 'artifacts\operations\releases\release_20261008T104929_867042Z'),
    [string]$BaseUrl = 'http://172.16.43.34:8000',
    [ValidatePattern('^([01][0-9]|2[0-3]):[0-5][0-9]$')][string]$BackupTime = '02:00',
    [switch]$Manual
)
$ErrorActionPreference = 'Stop'
$appRoot = Split-Path -Parent $PSScriptRoot
if ((Test-Path -LiteralPath (Join-Path $appRoot 'artifacts\operations\activation-cancelled.flag')) -and -not $Manual) { throw 'Solicitacao automatica cancelada. Execute manualmente com -Manual em uma janela aprovada.' }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Execute este script em PowerShell como Administrador' }
$log = Join-Path $appRoot 'logs\stage1-activation.log'
Start-Transcript -LiteralPath $log -Append | Out-Null
try {
    & (Join-Path $PSScriptRoot 'activate_qapp_stage1.ps1') -Baseline $Baseline -BaseUrl $BaseUrl
    if (-not (Get-ScheduledTask -TaskName 'QAPP - Backup diario' -ErrorAction SilentlyContinue)) {
        & (Join-Path $PSScriptRoot 'register_qapp_backup_task.ps1') -Time $BackupTime
    }
    if (-not (Get-ScheduledTask -TaskName 'QAPP - Saude do servico' -ErrorAction SilentlyContinue)) {
        & (Join-Path $PSScriptRoot 'register_qapp_health_task.ps1') -BaseUrl $BaseUrl
    }
    & (Join-Path $PSScriptRoot 'inventory_qapp_service.ps1')
    & (Join-Path $PSScriptRoot 'check_qapp_health.ps1') -BaseUrl $BaseUrl
    Write-Output 'CONTROLES LOCAIS ATIVADOS. Segunda copia externa ainda requer destino e credenciais da conta do backup.'
} finally { Stop-Transcript | Out-Null }
