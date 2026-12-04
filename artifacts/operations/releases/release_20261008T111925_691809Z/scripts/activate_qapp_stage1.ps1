param(
    [Parameter(Mandatory=$true)][string]$Baseline,
    [Parameter(Mandatory=$true)][string]$BaseUrl
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$nssm = 'C:\nssm\win64\nssm.exe'
& $python (Join-Path $PSScriptRoot 'release_qapp.py') --verify $Baseline
if ($LASTEXITCODE -ne 0) { throw 'Baseline invalido; nao reiniciar' }
$changed = @('app\__init__.py','app\routes\__init__.py','app\routes\sqe\reclamacoes\id.py',
    'app\routes\logistica\reclamacoes\id.py','app\routes\sqe\subpartes.py','run.py')
$candidateHashes = @{}
foreach ($relative in $changed) { $candidateHashes[$relative] = (Get-FileHash -LiteralPath (Join-Path $root $relative)).Hash }
function Identity-Fingerprint {
    & $python -c "import sqlite3,json,hashlib; from pathlib import Path; p=Path(r'C:\QAPP\dbfiles\core\app.db'); c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True); rows=[tuple(r) for r in c.execute('SELECT id,username,password_hash FROM users ORDER BY id')]; c.close(); print(hashlib.sha256(json.dumps(rows).encode()).hexdigest())"
    if ($LASTEXITCODE -ne 0) { throw 'Nao foi possivel validar identidades antes da ativacao' }
}
$before = Identity-Fingerprint
& $nssm set QAPP AppRotateFiles 1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Falha ao configurar rotacao NSSM' }
& $nssm set QAPP AppRotateOnline 1 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Falha ao configurar rotacao NSSM' }
& $nssm set QAPP AppRotateBytes 10485760 | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Falha ao configurar tamanho de rotacao NSSM' }
try {
    Restart-Service -Name QAPP
    $ready = $false
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Seconds 2
        try {
            $health = Invoke-RestMethod ($BaseUrl.TrimEnd('/') + '/health/ready') -TimeoutSec 3
            $login = Invoke-WebRequest ($BaseUrl.TrimEnd('/') + '/login') -UseBasicParsing -TimeoutSec 5
            if ($health.status -eq 'ok' -and $login.StatusCode -eq 200) { $ready=$true; break }
        } catch {}
    }
    if (-not $ready) { throw 'Servico nao ficou pronto apos ativacao' }
    $after = Identity-Fingerprint
    if ($before -ne $after) { throw 'Identidades alteradas durante a janela; investigar antes de concluir' }
    Write-Output 'ATIVACAO OK: readiness/login validos; IDs, usuarios e hashes de senha preservados.'
} catch {
    Stop-Service -Name QAPP -ErrorAction SilentlyContinue
    foreach ($relative in $changed) {
        $target = Join-Path $root $relative
        if ((Get-FileHash -LiteralPath $target).Hash -ne $candidateHashes[$relative]) { throw 'Codigo mudou depois da ativacao; retorno automatico recusado' }
        Copy-Item -LiteralPath (Join-Path $Baseline $relative) -Destination $target
    }
    Start-Service -Name QAPP
    throw 'Ativacao falhou; arquivos de codigo anteriores restaurados, sem substituir bancos. Verifique o servico.'
}
