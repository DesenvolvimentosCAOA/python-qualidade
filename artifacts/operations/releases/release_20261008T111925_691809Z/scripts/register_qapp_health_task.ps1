param([Parameter(Mandatory=$true)][string]$BaseUrl)
$ErrorActionPreference = 'Stop'
$taskName = 'QAPP - Saude do servico'
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { throw 'Tarefa ja existe; revise antes de substituir' }
$uri = [Uri]$BaseUrl
if ($uri.Scheme -notin @('http','https') -or $uri.UserInfo -or $uri.Query -or $BaseUrl -match '["`\s]') { throw 'URL invalida' }
$shell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$script = Join-Path $PSScriptRoot 'check_qapp_health.ps1'
$action = New-ScheduledTaskAction -Execute $shell -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -File `"$script`" -BaseUrl `"$BaseUrl`""
$trigger = New-ScheduledTaskTrigger -Daily -At '00:00'
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 1)
$trigger.Repetition = $repeat.Repetition
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Checa live/ready a cada 5 minutos. Registra falhas; nao reinicia o QAPP automaticamente.' | Out-Null
Write-Output 'Monitoramento de saude registrado a cada 5 minutos.'
