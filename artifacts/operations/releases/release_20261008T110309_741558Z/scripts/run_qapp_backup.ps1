param([string]$Config = 'C:\QAPP\scripts\backup_qapp_config.json')
$ErrorActionPreference = 'Stop'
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
    Write-Output "Backup concluido. Log: $log"
} finally {
    if ($held) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
