param([Parameter(Mandatory=$true)][ValidatePattern('^([01][0-9]|2[0-3]):[0-5][0-9]$')][string]$Time)
$ErrorActionPreference = 'Stop'
$taskName = 'QAPP - Backup diario'
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { throw 'Tarefa ja existe; revise antes de substituir' }
$shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$script = Join-Path $PSScriptRoot 'run_qapp_backup.ps1'
$action = New-ScheduledTaskAction -Execute $shell -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -File `"$script`""
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Backup QAPP com snapshots SQLite, hashes e logs. Sem exclusao automatica.' | Out-Null
Write-Output "Tarefa criada: $taskName, diariamente as $Time"
