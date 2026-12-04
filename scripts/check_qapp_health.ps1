param([Parameter(Mandatory=$true)][string]$BaseUrl, [string]$Log = (Join-Path (Split-Path -Parent $PSScriptRoot) 'logs\health.jsonl'))
$ErrorActionPreference = 'Stop'
$uri = [Uri]$BaseUrl
if ($uri.Scheme -notin @('http','https') -or $uri.UserInfo -or $uri.Query) { throw 'URL de saude invalida' }
$result = @{ timestamp=[DateTime]::UtcNow.ToString('o'); event='health_check'; ready=$false }
try {
    $live = Invoke-RestMethod -Uri ($BaseUrl.TrimEnd('/') + '/health/live') -TimeoutSec 10
    $ready = Invoke-RestMethod -Uri ($BaseUrl.TrimEnd('/') + '/health/ready') -TimeoutSec 10
    $result.ready = ($live.status -eq 'ok' -and $ready.status -eq 'ok')
} catch { $result.error_type = $_.Exception.GetType().Name }
New-Item -ItemType Directory -Path (Split-Path -Parent $Log) -Force | Out-Null
if ((Test-Path -LiteralPath $Log) -and (Get-Item -LiteralPath $Log).Length -gt 10MB) {
    Move-Item -LiteralPath $Log -Destination ($Log + '.' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ'))
}
$result | ConvertTo-Json -Compress | Add-Content -LiteralPath $Log -Encoding utf8
if (-not $result.ready) { Write-Error 'QAPP indisponivel; evento registrado sem reiniciar servico automaticamente.' }
Write-Output 'QAPP live/ready OK'
