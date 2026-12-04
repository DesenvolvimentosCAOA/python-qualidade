param(
    [Parameter(Mandatory=$true)][string]$Release,
    [Parameter(Mandatory=$true)][string]$BaseUrl,
    [switch]$Apply
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
& $python (Join-Path $PSScriptRoot 'release_qapp.py') --verify $Release
if ($LASTEXITCODE -ne 0) { throw 'Release invalido' }
if (-not $Apply) { Write-Output 'Release verificado. Use -Apply somente apos homologacao e backup.'; return }
$journal = Join-Path $root ('artifacts\operations\deployments\deploy_' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ'))
$service = Get-Service -Name QAPP
if ($service.Status -ne 'Running') { throw 'Servico precisa estar funcionando antes da implantacao' }
Stop-Service -Name QAPP
$service.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(60))
try {
    & $python (Join-Path $PSScriptRoot 'deploy_qapp_code.py') --release $Release --target $root --journal $journal
    if ($LASTEXITCODE -ne 0) { throw 'Instalacao de codigo falhou' }
    Start-Service -Name QAPP
    $ok = $false
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 2
        try { $ready = Invoke-RestMethod ($BaseUrl.TrimEnd('/') + '/health/ready') -TimeoutSec 3; if ($ready.status -eq 'ok') { $ok=$true; break } } catch {}
    }
    if (-not $ok) { throw 'Nova versao nao ficou pronta' }
    Write-Output "Implantacao validada. Journal: $journal"
} catch {
    Stop-Service -Name QAPP -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath (Join-Path $journal 'deployment.json')) {
        $state = Get-Content -Raw -LiteralPath (Join-Path $journal 'deployment.json') | ConvertFrom-Json
        if ($state.status -ne 'rolled_back') {
            & $python (Join-Path $PSScriptRoot 'deploy_qapp_code.py') --journal $journal --rollback
            if ($LASTEXITCODE -ne 0) { throw 'Retorno recusado: nao sobrescreva alteracoes posteriores; revise o journal' }
        }
    }
    Start-Service -Name QAPP
    throw 'Implantacao falhou; codigo anterior restaurado. Verifique a saude do servico anterior.'
}
