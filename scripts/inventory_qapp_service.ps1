param([string]$Destination = (Join-Path (Split-Path -Parent $PSScriptRoot) 'instance\operations'))
$ErrorActionPreference = 'Stop'
$expected = [IO.Path]::GetFullPath((Join-Path (Split-Path -Parent $PSScriptRoot) 'instance\operations'))
$full = [IO.Path]::GetFullPath($Destination)
if ($full -ne $expected -and -not $full.StartsWith('D:\Backup_QAPP\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Destino fora da pasta operacional protegida' }
New-Item -ItemType Directory -Path $full -Force | Out-Null
$service = Get-CimInstance Win32_Service -Filter "Name='QAPP'"
$parameters = Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Services\QAPP\Parameters'
$fields = @('Application','AppDirectory','AppParameters','AppEnvironment','AppEnvironmentExtra','AppStdout','AppStderr','AppRotateFiles','AppRotateOnline','AppRotateBytes','AppExit','AppRestartDelay')
$settings = @{}
foreach ($name in $fields) { if ($null -ne $parameters.$name) { $settings[$name] = $parameters.$name } }
$inventory = @{ captured_at = [DateTime]::UtcNow.ToString('o'); service = @{ name=$service.Name; account=$service.StartName; executable=$service.PathName; start_mode=$service.StartMode }; nssm=$settings }
$inventory | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $full 'service-inventory.private.json') -Encoding utf8
$inventory | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $full ('service-inventory_' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ') + '.private.json')) -Encoding utf8
foreach ($task in @(Get-ScheduledTask | Where-Object { $_.TaskName -like '*QAPP*' })) {
    Export-ScheduledTask -TaskName $task.TaskName -TaskPath $task.TaskPath | Set-Content -LiteralPath (Join-Path $full (($task.TaskName -replace '[^a-zA-Z0-9_-]','_') + '.xml')) -Encoding utf8
}
Write-Output 'Inventario operacional salvo na pasta protegida. Valores de ambiente nao exibidos.'
