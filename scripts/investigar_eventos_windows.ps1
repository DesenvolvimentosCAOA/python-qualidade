<#
.SYNOPSIS
  Investigacao somente leitura dos eventos do Windows: quem logou, acesso/copia/exclusao de arquivos,
  dispositivos USB e conexoes de saida para a internet, num intervalo de datas.

.DESCRIPTION
  Nao altera nada: nao liga auditoria, nao limpa log, nao mexe em permissoes. Apenas le os logs e grava
  CSVs + um resumo.txt numa pasta nova.
  Precisa de PowerShell COMO ADMINISTRADOR para ler o Log de Seguranca (logons, arquivos, rede).
  Sem administrador, coleta apenas os logs que o usuario consegue ler (RDP, BITS, USB, Sistema).

  LIMITES DO WINDOWS (importante para interpretar):
  - O Windows nao registra "copia" nem "envio pela internet" diretamente.
  - Copia/leitura de arquivo so aparece (evento 4663) se a auditoria "Sistema de Arquivos" estiver ligada
    E a pasta tiver regra de auditoria (SACL). O script informa se isso estava ativo.
  - Envio pela internet: so da para ver QUAL programa conectou EM QUAL endereco externo (evento 5156, se a
    auditoria "Conexao da Plataforma de Filtragem" estiver ligada, ou Sysmon se instalado). Nao mostra o
    conteudo nem o volume enviado.

.EXAMPLE
  .\investigar_eventos_windows.ps1
  .\investigar_eventos_windows.ps1 -Inicio '2026-11-27' -Fim '2026-11-30 23:59'
  .\investigar_eventos_windows.ps1 -Saida D:\Investigacao -IncluirContasSistema
#>
param(
    [datetime]$Inicio = '2026-11-27',
    [datetime]$Fim = (Get-Date),
    [string]$Saida = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('Investigacao_Windows_' + (Get-Date -Format 'yyyyMMdd_HHmm'))),
    [int]$MaxEventosPorConsulta = 300000,
    [switch]$IncluirContasSistema
)
$ErrorActionPreference = 'Stop'
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
New-Item -ItemType Directory -Path $Saida -Force | Out-Null
$resumo = New-Object System.Collections.Generic.List[string]
function Add-Resumo([string]$t) { $resumo.Add($t); Write-Host $t }

# ---------- utilitarios ----------
function Read-Events([string]$Log, [int[]]$Ids) {
    $filtro = @{ LogName = $Log; StartTime = $Inicio; EndTime = $Fim }
    if ($Ids) { $filtro.Id = $Ids }
    try {
        $ev = @(Get-WinEvent -FilterHashtable $filtro -MaxEvents $MaxEventosPorConsulta -ErrorAction Stop)
        if ($ev.Count -ge $MaxEventosPorConsulta) { Add-Resumo "  AVISO: ${Log} atingiu o limite de $MaxEventosPorConsulta eventos; use -MaxEventosPorConsulta maior." }
        return $ev
    } catch {
        if ($_.FullyQualifiedErrorId -match 'NoMatchingEventsFound') { return @() }
        if ($_.Exception.Message -match 'n.o existe|There is not an event log|no event log') { return @() }
        Add-Resumo "  Nao foi possivel ler ${Log}: $($_.Exception.Message)"
        return @()
    }
}
function Get-EvData($e) {
    $x = [xml]$e.ToXml(); $h = @{}
    if ($x.Event.EventData) { foreach ($d in $x.Event.EventData.Data) { if ($d.Name) { $h[$d.Name] = $d.'#text' } } }
    if ($x.Event.UserData) { foreach ($n in $x.Event.UserData.FirstChild.ChildNodes) { $h[$n.LocalName] = $n.InnerText } }
    return $h
}
function Test-ContaSistema([string]$u) {
    if ($IncluirContasSistema) { return $false }
    if (-not $u -or $u -eq '-') { return $true }
    return ($u -match '\$$' -or $u -match '^(SYSTEM|SISTEMA|LOCAL SERVICE|SERVI.O LOCAL|NETWORK SERVICE|SERVI.O DE REDE|ANONYMOUS LOGON|LOGON AN.NIMO|DWM-\d+|UMFD-\d+|Font Driver Host)$')
}
function Test-IpExterno([string]$ip) {
    if (-not $ip -or $ip -in @('-', '::', '0.0.0.0', '::1', '255.255.255.255')) { return $false }
    if ($ip -match '^(10\.|127\.|169\.254\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|22[4-9]\.|23\d\.|0\.)') { return $false }
    if ($ip -match '^(fe80|fc|fd|ff)' -or $ip -match '^::ffff:(10\.|127\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)') { return $false }
    return $true
}
$tiposLogon = @{ '2'='Interativo (teclado local)'; '3'='Rede (compartilhamento/SMB)'; '4'='Lote/tarefa'; '5'='Servico'; '7'='Desbloqueio de tela'; '8'='Rede texto claro'; '9'='Credencial alternativa (runas /netonly)'; '10'='Area de Trabalho Remota'; '11'='Credencial em cache' }
function Get-Acao([string]$mask) {
    try { $m = [Convert]::ToInt64(($mask -replace '^0x', ''), 16) } catch { return $mask }
    $a = @()
    if ($m -band 0x1) { $a += 'Leitura/copia' }
    if ($m -band 0x6) { $a += 'Gravacao' }
    if ($m -band 0x10000) { $a += 'Exclusao' }
    if ($m -band 0xC0000) { $a += 'Mudanca de permissao/dono' }
    if (-not $a) { $a += "Outro ($mask)" }
    return ($a -join ' + ')
}
function Export-Secao($dados, [string]$nome) {
    $arq = Join-Path $Saida $nome
    $lista = @($dados | Where-Object { $_ })
    if ($lista.Count) { $lista | Export-Csv -LiteralPath $arq -NoTypeInformation -Encoding UTF8 -Delimiter ';' }
    return $lista.Count
}

Add-Resumo ("INVESTIGACAO DE EVENTOS DO WINDOWS - {0}" -f $env:COMPUTERNAME)
Add-Resumo ("Periodo: {0:dd/MM/yyyy HH:mm} ate {1:dd/MM/yyyy HH:mm}  |  Gerado em {2:dd/MM/yyyy HH:mm}  |  Administrador: {3}" -f $Inicio, $Fim, (Get-Date), $isAdmin)
Add-Resumo ("Saida: $Saida")
if (-not $isAdmin) { Add-Resumo "AVISO: sem administrador o Log de Seguranca (logons, arquivos, conexoes) NAO pode ser lido. Rode de novo como Administrador." }

# ---------- 0. Cobertura: o que o Windows estava registrando ----------
Add-Resumo ''; Add-Resumo '== 0. COBERTURA DA AUDITORIA'
$subcats = [ordered]@{
    '{0CCE9215-69AE-11D9-BED3-505054503030}' = 'Logon'
    '{0CCE921D-69AE-11D9-BED3-505054503030}' = 'Sistema de Arquivos (leitura/copia/exclusao - 4663/4660)'
    '{0CCE9245-69AE-11D9-BED3-505054503030}' = 'Armazenamento Removivel (USB - 4663)'
    '{0CCE9224-69AE-11D9-BED3-505054503030}' = 'Compartilhamento de Arquivos (5140)'
    '{0CCE9244-69AE-11D9-BED3-505054503030}' = 'Compartilhamento Detalhado (5145)'
    '{0CCE9226-69AE-11D9-BED3-505054503030}' = 'Conexao da Plataforma de Filtragem (rede - 5156)'
    '{0CCE922B-69AE-11D9-BED3-505054503030}' = 'Criacao de Processo (programas executados - 4688)'
}
if ($isAdmin) {
    try {
        $ap = auditpol /get /category:* /r | Where-Object { $_ } | ConvertFrom-Csv
        foreach ($g in $subcats.Keys) {
            $row = $ap | Where-Object { $_.PSObject.Properties.Value -contains $g } | Select-Object -First 1
            $val = if ($row) { @($row.PSObject.Properties.Value)[4] } else { '?' }
            Add-Resumo ("  {0,-60} {1}" -f $subcats[$g], $val)
        }
    } catch { Add-Resumo "  auditpol falhou: $($_.Exception.Message)" }
    try {
        $sec = Get-WinEvent -ListLog Security
        $maisAntigo = (Get-WinEvent -LogName Security -MaxEvents 1 -Oldest).TimeCreated
        Add-Resumo ("  Log de Seguranca: {0:N0} MB maximo, evento mais antigo em {1:dd/MM/yyyy HH:mm}" -f ($sec.MaximumSizeInBytes / 1MB), $maisAntigo)
        if ($maisAntigo -gt $Inicio) { Add-Resumo "  ATENCAO: o log de Seguranca nao cobre o inicio do periodo (sobrescrito ou limpo)." }
    } catch { }
}
$temSysmon = [bool](Get-WinEvent -ListLog 'Microsoft-Windows-Sysmon/Operational' -ErrorAction SilentlyContinue)
Add-Resumo ("  Sysmon instalado: {0}" -f $temSysmon)

# ---------- 1. Limpeza de logs / mudanca de auditoria ----------
Add-Resumo ''; Add-Resumo '== 1. LOGS LIMPOS OU AUDITORIA ALTERADA'
$lim = @()
if ($isAdmin) {
    foreach ($e in (Read-Events 'Security' @(1102, 4719))) {
        $d = Get-EvData $e
        $lim += [pscustomobject]@{ Data = $e.TimeCreated; Evento = $e.Id; Descricao = $(if ($e.Id -eq 1102) { 'Log de Seguranca LIMPO' } else { 'Politica de auditoria alterada' }); Usuario = "$($d.SubjectDomainName)\$($d.SubjectUserName)"; Detalhe = "$($d.SubcategoryGuid) $($d.AuditPolicyChanges)" }
    }
}
foreach ($e in (Read-Events 'System' @(104))) { $lim += [pscustomobject]@{ Data = $e.TimeCreated; Evento = 104; Descricao = 'Um log de eventos foi limpo'; Usuario = ''; Detalhe = ($e.Message -split "`n")[0] } }
$n = Export-Secao ($lim | Sort-Object Data) '01_logs_limpos_auditoria_alterada.csv'
Add-Resumo "  $n evento(s) (agrupados por minuto; a conta do computador terminada em `$ indica Politica de Grupo/GPO do dominio)"
$lim | Group-Object { $_.Data.ToString('dd/MM HH:mm') }, Descricao, Usuario | ForEach-Object { Add-Resumo ("  {0,4}x  {1}" -f $_.Count, ($_.Name -replace ', ', '  ')) }

# ---------- 2. Logons ----------
Add-Resumo ''; Add-Resumo '== 2. LOGONS (quem entrou na maquina)'
$logons = @()
if ($isAdmin) {
    foreach ($e in (Read-Events 'Security' @(4624, 4625, 4634, 4647, 4648, 4672, 4778, 4779, 4800, 4801))) {
        $d = Get-EvData $e
        $user = switch ($e.Id) { { $_ -in 4624, 4625, 4634, 4647 } { $d.TargetUserName } 4648 { $d.SubjectUserName } { $_ -in 4778, 4779 } { $d.AccountName } default { $d.SubjectUserName } }
        $dom = switch ($e.Id) { { $_ -in 4624, 4625, 4634, 4647 } { $d.TargetDomainName } { $_ -in 4778, 4779 } { $d.AccountDomain } default { $d.SubjectDomainName } }
        if (Test-ContaSistema $user) { continue }
        if ($e.Id -in 4624, 4634 -and $d.LogonType -eq '5') { continue }
        $desc = switch ($e.Id) {
            4624 { 'Logon OK' } 4625 { 'Logon FALHOU' } 4634 { 'Logoff' } 4647 { 'Logoff pelo usuario' }
            4648 { "Usou credencial de $($d.TargetDomainName)\$($d.TargetUserName) em $($d.TargetServerName)" }
            4672 { 'Logon com privilegio de administrador' } 4778 { 'Reconectou sessao RDP' } 4779 { 'Desconectou sessao RDP' }
            4800 { 'Bloqueou a tela' } 4801 { 'Desbloqueou a tela' }
        }
        $logons += [pscustomobject]@{
            Data = $e.TimeCreated; Evento = $e.Id; Descricao = $desc; Usuario = "$dom\$user"
            TipoLogon = $(if ($d.LogonType) { "$($d.LogonType) - $($tiposLogon[[string]$d.LogonType])" } else { '' })
            IpOrigem = $(if ($d.IpAddress) { $d.IpAddress } else { $d.ClientAddress }); Estacao = $(if ($d.WorkstationName) { $d.WorkstationName } else { $d.ClientName })
            Programa = $d.ProcessName; Motivo = $(if ($e.Id -eq 4625) { "Status $($d.Status) / $($d.SubStatus) $($d.FailureReason)" } else { '' }); LogonId = $d.TargetLogonId
        }
    }
}
# Area de Trabalho Remota (logs legiveis mesmo sem administrador, na maioria das maquinas)
foreach ($e in (Read-Events 'Microsoft-Windows-TerminalServices-LocalSessionManager/Operational' @(21, 23, 24, 25))) {
    $d = Get-EvData $e
    $desc = @{ 21 = 'RDP/console: sessao iniciada'; 23 = 'RDP/console: logoff'; 24 = 'RDP/console: desconectou'; 25 = 'RDP/console: reconectou' }[$e.Id]
    $logons += [pscustomobject]@{ Data = $e.TimeCreated; Evento = "TS-$($e.Id)"; Descricao = $desc; Usuario = $d.User; TipoLogon = 'Sessao'; IpOrigem = $d.Address; Estacao = ''; Programa = ''; Motivo = ''; LogonId = $d.SessionID }
}
foreach ($e in (Read-Events 'Microsoft-Windows-TerminalServices-RemoteConnectionManager/Operational' @(1149))) {
    $d = Get-EvData $e
    $logons += [pscustomobject]@{ Data = $e.TimeCreated; Evento = 'RCM-1149'; Descricao = 'RDP: autenticacao de rede aceita'; Usuario = "$($d.Param2)\$($d.Param1)"; TipoLogon = '10 - Area de Trabalho Remota'; IpOrigem = $d.Param3; Estacao = ''; Programa = ''; Motivo = ''; LogonId = '' }
}
$n = Export-Secao ($logons | Sort-Object Data) '02_logons.csv'
Add-Resumo "  $n evento(s). Por usuario (primeiro/ultimo, tipos, IPs):"
$logons | Where-Object { $_.Evento -in 4624, 'TS-21', 'TS-25', 'RCM-1149', 4801 } | Group-Object Usuario | Sort-Object Count -Descending | ForEach-Object {
    $g = $_.Group | Sort-Object Data
    Add-Resumo ("  {0,-35} {1,4}x  {2:dd/MM HH:mm} -> {3:dd/MM HH:mm}  tipos: {4}  IPs: {5}" -f $_.Name, $_.Count, $g[0].Data, $g[-1].Data, (($g.TipoLogon | Where-Object { $_ } | ForEach-Object { ($_ -split ' - ')[0] } | Sort-Object -Unique) -join ','), (($g.IpOrigem | Where-Object { $_ -and $_ -ne '-' } | Sort-Object -Unique) -join ','))
}
$falhas = $logons | Where-Object Evento -eq 4625
if ($falhas) { Add-Resumo "  Falhas de logon por usuario/IP:"; $falhas | Group-Object Usuario, IpOrigem | Sort-Object Count -Descending | Select-Object -First 15 | ForEach-Object { Add-Resumo ("    {0,4}x  {1}" -f $_.Count, $_.Name) } }

# ---------- 3. Arquivos (leitura/copia, gravacao, exclusao, compartilhamento) ----------
Add-Resumo ''; Add-Resumo '== 3. ARQUIVOS (acesso, copia, exclusao, compartilhamentos)'
$arqs = @()
if ($isAdmin) {
    $handles = @{}
    $evArq = Read-Events 'Security' @(4656, 4663, 4660, 4670, 5140, 5145)
    foreach ($e in ($evArq | Sort-Object TimeCreated)) {
        $d = Get-EvData $e
        if (Test-ContaSistema $d.SubjectUserName) { continue }
        $key = "$($d.ProcessId)|$($d.HandleId)"
        if ($e.Id -in 4656, 4663 -and $d.ObjectName) { $handles[$key] = $d.ObjectName }
        if ($e.Id -eq 4656) { continue }   # 4656 so serve para descobrir o nome do arquivo do 4660
        $obj = switch ($e.Id) { 4660 { $handles[$key] } { $_ -in 5140, 5145 } { "\\$($d.ShareName)\$($d.RelativeTargetName)".TrimEnd('\') } default { $d.ObjectName } }
        $acao = switch ($e.Id) { 4660 { 'Exclusao (confirmada)' } 4670 { 'Mudanca de permissao' } 5140 { 'Acessou compartilhamento' } default { Get-Acao $d.AccessMask } }
        $arqs += [pscustomobject]@{ Data = $e.TimeCreated; Evento = $e.Id; Usuario = "$($d.SubjectDomainName)\$($d.SubjectUserName)"; Acao = $acao; Arquivo = $obj; Programa = $d.ProcessName; IpOrigem = $d.IpAddress }
    }
}
$n = Export-Secao ($arqs | Sort-Object Data) '03_arquivos.csv'
Add-Resumo "  $n evento(s)."
if ($isAdmin -and $n -eq 0) { Add-Resumo '  Nenhum evento de arquivo: a auditoria de Sistema de Arquivos/SACL provavelmente NAO estava ligada (ver secao 0). Copias nao ficaram registradas.' }
$arqs | Group-Object Usuario, Acao | Sort-Object Count -Descending | Select-Object -First 25 | ForEach-Object { Add-Resumo ("  {0,6}x  {1}" -f $_.Count, $_.Name) }
$exc = $arqs | Where-Object { $_.Acao -match 'Exclusao' -and $_.Arquivo -match 'Backup_QAPP|QAPP|dbfiles|Evid|Salvage|Cadastros|Arquivo' }
if ($exc) { Add-Resumo '  Exclusoes em pastas do QAPP (primeiras 30):'; $exc | Select-Object -First 30 | ForEach-Object { Add-Resumo ("    {0:dd/MM HH:mm:ss}  {1}  {2}  [{3}]" -f $_.Data, $_.Usuario, $_.Arquivo, $_.Programa) } }

# ---------- 4. USB / midia removivel ----------
Add-Resumo ''; Add-Resumo '== 4. DISPOSITIVOS USB / MIDIA REMOVIVEL'
$usb = @()
foreach ($e in (Read-Events 'Microsoft-Windows-Partition/Diagnostic' @(1006))) {
    $d = Get-EvData $e
    if ($d.Capacity -eq '0') { continue }
    $usb += [pscustomobject]@{ Data = $e.TimeCreated; Fonte = 'Partition 1006'; Dispositivo = "$($d.Manufacturer) $($d.Model)".Trim(); Serie = $d.SerialNumber; Detalhe = "Capacidade $([math]::Round([double]$d.Capacity / 1GB, 1)) GB  Barramento $($d.BusType)" }
}
foreach ($e in (Read-Events 'Microsoft-Windows-Kernel-PnP/Configuration' @(400, 410, 430))) {
    $d = Get-EvData $e
    if ($d.DeviceInstanceId -notmatch '^(USBSTOR|SCSI\\DISK|SWD\\WPDBUSENUM|USB\\VID)') { continue }
    $usb += [pscustomobject]@{ Data = $e.TimeCreated; Fonte = "PnP $($e.Id)"; Dispositivo = $d.DeviceInstanceId; Serie = ''; Detalhe = $d.DriverName }
}
$n = Export-Secao ($usb | Sort-Object Data) '04_usb.csv'
Add-Resumo "  $n evento(s)"; $usb | Where-Object Fonte -eq 'Partition 1006' | Sort-Object Data | ForEach-Object { Add-Resumo ("  {0:dd/MM HH:mm}  {1}  serie {2}  {3}" -f $_.Data, $_.Dispositivo, $_.Serie, $_.Detalhe) }

# ---------- 5. Programas executados (ferramentas de copia/envio) ----------
Add-Resumo ''; Add-Resumo '== 5. PROGRAMAS DE COPIA/ENVIO EXECUTADOS'
$vigiados = 'robocopy|xcopy|\\copy|curl|wget|scp|sftp|ftp|rclone|winscp|filezilla|azcopy|bitsadmin|7z|winrar|rar\.exe|zip|onedrive|dropbox|googledrive|mega|teams|whatsapp|telegram|anydesk|teamviewer|rustdesk|chrome|msedge|firefox|powershell|pwsh|python'
$procs = @()
if ($isAdmin) {
    foreach ($e in (Read-Events 'Security' @(4688))) {
        $d = Get-EvData $e
        if (Test-ContaSistema $d.SubjectUserName) { continue }
        if ("$($d.NewProcessName) $($d.CommandLine)" -notmatch $vigiados) { continue }
        $procs += [pscustomobject]@{ Data = $e.TimeCreated; Usuario = "$($d.SubjectDomainName)\$($d.SubjectUserName)"; Programa = $d.NewProcessName; LinhaDeComando = $d.CommandLine; Pai = $d.ParentProcessName }
    }
}
if ($temSysmon) {
    foreach ($e in (Read-Events 'Microsoft-Windows-Sysmon/Operational' @(1))) {
        $d = Get-EvData $e
        if ("$($d.Image) $($d.CommandLine)" -notmatch $vigiados) { continue }
        $procs += [pscustomobject]@{ Data = $e.TimeCreated; Usuario = $d.User; Programa = $d.Image; LinhaDeComando = $d.CommandLine; Pai = $d.ParentImage }
    }
}
foreach ($e in (Read-Events 'Microsoft-Windows-PowerShell/Operational' @(4104))) {
    if ($e.Message -notmatch 'Invoke-WebRequest|Invoke-RestMethod|WebClient|UploadFile|Start-BitsTransfer|Copy-Item|Compress-Archive|Remove-Item|Backup_QAPP|-OutFile|ftp://|https?://') { continue }
    $procs += [pscustomobject]@{ Data = $e.TimeCreated; Usuario = $e.UserId; Programa = 'PowerShell (bloco de script)'; LinhaDeComando = ($e.Message -replace '\s+', ' ').Substring(0, [Math]::Min(500, ($e.Message -replace '\s+', ' ').Length)); Pai = '' }
}
$n = Export-Secao ($procs | Sort-Object Data) '05_programas_copia_envio.csv'
Add-Resumo "  $n evento(s)."
if ($isAdmin -and -not ($procs | Where-Object Programa -ne 'PowerShell (bloco de script)')) { Add-Resumo '  (sem 4688/Sysmon: a auditoria de Criacao de Processo provavelmente estava desligada)' }
$procs | Group-Object Usuario, { Split-Path $_.Programa -Leaf } | Sort-Object Count -Descending | Select-Object -First 25 | ForEach-Object { Add-Resumo ("  {0,5}x  {1}" -f $_.Count, $_.Name) }

# ---------- 6. Conexoes de saida para a internet ----------
Add-Resumo ''; Add-Resumo '== 6. CONEXOES DE SAIDA PARA ENDERECOS EXTERNOS (internet)'
$con = @()
if ($isAdmin) {
    foreach ($e in (Read-Events 'Security' @(5156))) {
        $d = Get-EvData $e
        if ($d.Direction -notmatch '14593') { continue }   # %%14593 = saida
        if (-not (Test-IpExterno $d.DestAddress)) { continue }
        $con += [pscustomobject]@{ Data = $e.TimeCreated; Programa = $d.Application; IpDestino = $d.DestAddress; Porta = $d.DestPort; Usuario = ''; Host = '' }
    }
}
if ($temSysmon) {
    foreach ($e in (Read-Events 'Microsoft-Windows-Sysmon/Operational' @(3))) {
        $d = Get-EvData $e
        if ($d.Initiated -ne 'true' -or -not (Test-IpExterno $d.DestinationIp)) { continue }
        $con += [pscustomobject]@{ Data = $e.TimeCreated; Programa = $d.Image; IpDestino = $d.DestinationIp; Porta = $d.DestinationPort; Usuario = $d.User; Host = $d.DestinationHostname }
    }
}
$agg = $con | Group-Object Programa, IpDestino, Porta | ForEach-Object {
    $g = $_.Group | Sort-Object Data
    [pscustomobject]@{ Programa = $g[0].Programa; IpDestino = $g[0].IpDestino; Porta = $g[0].Porta; Host = $g[0].Host; Usuario = (($g.Usuario | Where-Object { $_ } | Sort-Object -Unique) -join ','); Conexoes = $_.Count; Primeira = $g[0].Data; Ultima = $g[-1].Data }
} | Sort-Object Conexoes -Descending
$n = Export-Secao $agg '06_conexoes_externas_resumo.csv'
Export-Secao ($con | Sort-Object Data) '06_conexoes_externas_detalhe.csv' | Out-Null
Add-Resumo "  $($con.Count) conexao(oes) externas, $n combinacoes programa/destino."
if ($isAdmin -and -not $con.Count) { Add-Resumo '  (sem 5156/Sysmon: a auditoria de conexoes provavelmente estava desligada; nao ha como ver envios pela rede)' }
$agg | Where-Object { $_.Programa -match $vigiados } | Select-Object -First 30 | ForEach-Object { Add-Resumo ("  {0,5}x  {1}  ->  {2}:{3} {4}  ({5:dd/MM HH:mm} a {6:dd/MM HH:mm})" -f $_.Conexoes, (Split-Path $_.Programa -Leaf), $_.IpDestino, $_.Porta, $_.Host, $_.Primeira, $_.Ultima) }

# ---------- 7. Transferencias BITS (upload/download em segundo plano) ----------
Add-Resumo ''; Add-Resumo '== 7. TRANSFERENCIAS BITS'
$bits = foreach ($e in (Read-Events 'Microsoft-Windows-Bits-Client/Operational' @(3, 59, 60))) {
    $d = Get-EvData $e
    [pscustomobject]@{ Data = $e.TimeCreated; Evento = $e.Id; Trabalho = $d.name; Url = $d.url; Usuario = $d.User; Bytes = $d.bytesTransferred; Processo = $d.processPath }
}
$n = Export-Secao ($bits | Sort-Object Data) '07_bits.csv'
Add-Resumo "  $n evento(s). URLs fora de Microsoft/Windows Update:"
$bits | Where-Object { $_.Url -and $_.Url -notmatch 'microsoft|windowsupdate|msedge|office|live\.com|bing\.com|aka\.ms' } | Select-Object -First 20 | ForEach-Object { Add-Resumo ("  {0:dd/MM HH:mm}  {1}  {2}" -f $_.Data, $_.Trabalho, $_.Url) }

# ---------- 8. Reinicios / desligamentos / nome do computador ----------
Add-Resumo ''; Add-Resumo '== 8. REINICIOS, QUEDAS E ALTERACOES DO SISTEMA'
$sis = foreach ($e in (Read-Events 'System' @(41, 1074, 6005, 6006, 6008, 7040, 7045))) {
    [pscustomobject]@{ Data = $e.TimeCreated; Evento = $e.Id; Mensagem = (($e.Message -split "`n")[0]).Trim() }
}
$n = Export-Secao ($sis | Sort-Object Data) '08_sistema.csv'
Add-Resumo "  $n evento(s)"; $sis | Where-Object Evento -in 41, 1074, 6008, 7045 | Sort-Object Data | ForEach-Object { Add-Resumo ("  {0:dd/MM HH:mm:ss}  {1}  {2}" -f $_.Data, $_.Evento, $_.Mensagem.Substring(0, [Math]::Min(170, $_.Mensagem.Length))) }

$resumo | Set-Content -LiteralPath (Join-Path $Saida 'resumo.txt') -Encoding UTF8
Write-Host ''
Write-Host "Concluido. Resumo e CSVs em: $Saida"
