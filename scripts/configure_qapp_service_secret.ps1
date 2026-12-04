# Run from an elevated PowerShell. Never prints or logs the secret.
$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Abra o PowerShell como Administrador e execute este script novamente.'
}

$path = 'HKLM:\SYSTEM\CurrentControlSet\Services\QAPP\Parameters'
$service = Get-Service -Name QAPP
$parameters = Get-ItemProperty -LiteralPath $path
$extra = @($parameters.AppEnvironmentExtra | Where-Object { $_ })
$all = @($parameters.AppEnvironment | Where-Object { $_ }) + $extra
$configured = @($all | Where-Object { $_ -match '^(QAPP_SECRET_KEY|SECRET_KEY)=' })

if ($configured.Count -gt 0) {
    foreach ($entry in $configured) {
        if ($entry.Split('=', 2)[1].Trim().Length -lt 32) {
            throw 'Existe uma chave curta no ambiente. Revise a configuracao do NSSM; nenhuma chave foi substituida.'
        }
    }
    Write-Host 'Chave existente preservada.'
} else {
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $key = [Convert]::ToBase64String($bytes)
    $entry = 'QAPP_SECRET_KEY=' + $key
    $updated = @($extra) + @($entry)
    New-ItemProperty -LiteralPath $path -Name AppEnvironmentExtra -PropertyType MultiString -Value $updated -Force | Out-Null
    $stored = @((Get-ItemProperty -LiteralPath $path).AppEnvironmentExtra)
    if ($stored -cnotcontains $entry) {
        throw 'Falha ao verificar a configuracao. O servico nao foi reiniciado.'
    }
    Write-Host 'Chave aleatoria persistente configurada; demais variaveis preservadas.'
    Remove-Variable key, entry, bytes, updated, stored
}

Restart-Service -Name $service.Name
(Get-Service -Name QAPP).WaitForStatus('Running', [TimeSpan]::FromSeconds(30))
Write-Host 'Servico QAPP reiniciado. Confirme o acesso ao site e os logs de inicializacao.'
