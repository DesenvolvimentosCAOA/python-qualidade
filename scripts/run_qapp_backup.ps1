param([string]$Config = (Join-Path $PSScriptRoot 'backup_qapp_config.json'))
$ErrorActionPreference = 'Stop'
# BLOQUEIO (27/11/2026, a pedido do usuario): backup QAPP desativado.
# Para reativar, mude para $false aqui e BACKUP_BLOCKED = False em backup_qapp.py.
$BackupBlocked = $true
if ($BackupBlocked) { Write-Output 'Backup QAPP bloqueado: nenhuma copia foi feita.'; exit 0 }
$root = Split-Path -Parent $PSScriptRoot
$settings = Get-Content -Raw -LiteralPath $Config | ConvertFrom-Json
$destination = [IO.Path]::GetFullPath($settings.destination)
if ($destination -ne 'D:\Backup_QAPP') { throw 'Destino deve ser D:\Backup_QAPP' }
$mutex = [Threading.Mutex]::new($false, 'Global\QAPP_Backup_Exclusive')
$held = $false
try {
    $held = $mutex.WaitOne(0)
    if (-not $held) { throw 'Outro backup QAPP esta em execucao' }
    New-Item -ItemType Directory -Path (Join-Path $destination 'logs') -Force | Out-Null
    $log = Join-Path $destination ('logs\backup_' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '.log')
    & (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'backup_qapp.py') --config $Config *> $log
    if ($LASTEXITCODE -ne 0) { throw "Backup falhou. Consulte $log" }
    if ($settings.secondary_destination) {
        $latest = Get-ChildItem -LiteralPath $destination -Directory | Where-Object { $_.Name -match '^QAPP_\d{8}T\d{6}_\d{6}Z$' } | Sort-Object Name -Descending | Select-Object -First 1
        if (-not $latest) { throw 'Backup concluido nao encontrado para segunda copia' }
        & (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'secondary_qapp_backup.py') --backup $latest.FullName --destination $settings.secondary_destination *>> $log
        if ($LASTEXITCODE -ne 0) { throw "Segunda copia falhou; backup local preservado. Consulte $log" }
    }
    & (Join-Path $root '.venv\Scripts\python.exe') (Join-Path $PSScriptRoot 'backup_retention.py') --root $destination --keep 14 *>> $log
    if ($LASTEXITCODE -ne 0) { throw "Previa de retencao falhou. Consulte $log" }
    Write-Output "Backup concluido. Log: $log"
} finally {
    if ($held) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
