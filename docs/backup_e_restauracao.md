# Backup, retenção e restauração

## 1. O que o backup faz

`scripts/backup_qapp.py` (não importa nem inicializa o app) lê `scripts/backup_qapp_config.json`:

```json
{ "destination": "D:\\Backup_QAPP",
  "sources": [ {"name":"application","path":"..","application":true},
               {"name":"evidencias","path":"D:\\Evidências"}, {"name":"cadastros","path":"D:\\Cadastros"},
               {"name":"arquivo","path":"D:\\Arquivo"},       {"name":"salvage","path":"D:\\Salvage"} ] }
```

- Caminhos relativos são relativos a `scripts/` (`..` = raiz do projeto).
- `application: true` ignora `.git`, `.venv`, `node_modules`, `__pycache__`, `.tmp`, `artifacts`, `build`, `dist`,
  `wheelhouse`, `.superpowers`, pastas `tmp*`, arquivos `.rar`, `.tmp*` e jornais SQLite (`-wal`, `-shm`, `-journal`).
- **Cada arquivo SQLite** (detectado pelo cabeçalho) é copiado pela API de backup do SQLite com a origem aberta em
  somente leitura (snapshot consistente mesmo com o serviço no ar), `PRAGMA journal_mode=DELETE` e `integrity_check`.
- Os demais arquivos são copiados "ao vivo"; se um mudar durante a cópia, a execução **falha** (refaça numa janela quieta).
- Links simbólicos/junctions abortam a execução. Falta de espaço (< 110% + 100 MB) também.
- Saída: pasta `D:\Backup_QAPP\QAPP_<AAAAMMDD>T<hhmmss>_<µs>Z` com `manifest.json` (fontes, tamanho e SHA-256 de cada
  arquivo, status). Durante a cópia a pasta tem sufixo `.partial`; ao terminar é relida e verificada, e só então renomeada.
  Falha deixa `.partial` com `status: failed` (**não é um backup aprovado**).
- **Não** é um snapshot atômico global: bancos e mídias são copiados em momentos diferentes. Para correspondência temporal
  estrita, rode numa janela sem gravações/uploads.
- **Não inclui**: configuração do serviço (NSSM), variáveis de ambiente e tarefas agendadas. Para isso use
  `scripts\inventory_qapp_service.ps1` (grava em `instance\operations`, que **entra** no backup seguinte). `instance\certs`
  também entra: o backup contém **chaves privadas e segredos** — proteja o destino.

## 2. Executar

```powershell
# manual (com o backup desbloqueado)
.\.venv\Scripts\python.exe scripts\backup_qapp.py
# o mesmo, com mutex global, log, segunda cópia e prévia de retenção (o que a tarefa agendada roda)
.\scripts\run_qapp_backup.ps1
# reverificar uma pasta concluída
.\.venv\Scripts\python.exe scripts\backup_qapp.py --verify D:\Backup_QAPP\QAPP_20261008T101826_875441Z
```

`run_qapp_backup.ps1`: exige destino `D:\Backup_QAPP`, usa o mutex `Global\QAPP_Backup_Exclusive` (um backup por vez),
grava `D:\Backup_QAPP\logs\backup_<data>.log`, copia para `secondary_destination` (se configurado) e roda a retenção em
**prévia**. Agendamento: `register_qapp_backup_task.ps1 -Time 02:00` ([servico_windows.md](servico_windows.md)).

Mudou uma pasta de mídia (`QAPP_*_DIR`, `QAPP_DATA_DIR`)? **Edite `backup_qapp_config.json`**, senão o backup não a inclui.

## 3. Retenção

`scripts\backup_retention.py --root D:\Backup_QAPP --keep 14` lista (`PREVIEW`) os snapshots além dos 14 mais recentes.
Só considera pastas com nome `QAPP_…Z`, `creator = qapp-backup/v1` e `status = verified`; nunca remove `.partial`, pastas
desconhecidas nem o primeiro backup (sem o identificador). **Só apaga com `--apply`** — decisão explícita, hoje não
automatizada. Mantém no mínimo 2.

## 4. Segunda cópia (fora do servidor)

Preencha `"secondary_destination": "\\\\servidor\\compartilhamento\\QAPP"` no JSON (conta SYSTEM precisa de acesso).
`secondary_qapp_backup.py` copia um backup **verificado** para um destino separado, nunca sobrescreve pasta existente,
reconfere hashes e integridade e só então finaliza. Falha preserva a cópia local e faz a tarefa falhar. Uma pasta no
mesmo servidor **não** é cópia externa: ainda falta um destino real (RPO proposto: 24 h; RTO a definir após ensaio).

## 5. Restauração (sempre em pasta nova)

```powershell
# 1) restaurar para uma pasta que NÃO existe (verifica cada arquivo e cada banco; grava restore-report.json)
.\.venv\Scripts\python.exe scripts\restore_qapp_drill.py --backup D:\Backup_QAPP\QAPP_... --destination D:\Restore_QAPP_teste

# 2) subir a cópia, isolada, com smoke test (login, health, páginas principais) em http://127.0.0.1:5032
.\.venv\Scripts\python.exe scripts\homologate_qapp.py --restore D:\Restore_QAPP_teste --serve
```

A homologação define `QAPP_ENV=homologation`, redireciona **todas** as pastas de mídia para a cópia, bloqueia escrita fora
dela, leitura do projeto real e de `D:`, processos externos e rede fora do loopback. Cria um usuário sintético só na cópia.

**Restaurar em produção** (perda real):
1. Pare o serviço; preserve a instalação atual (copie `dbfiles`, `instance`, `config`).
2. Reverifique o backup (`--verify`) e confirme `status: verified`.
3. Restaure para pasta isolada, valide bancos, saldos, anexos e permissões.
4. Copie `application\dbfiles\*` e as mídias para os destinos reais (**nunca** copie `-wal/-shm/-journal` antigos).
5. Reinstale dependências (`requirements.txt`/wheelhouse), reinstale o serviço se necessário
   ([servico_windows.md](servico_windows.md)) e valide `/health/ready`.

⚠ **Numeração de BQR**: banco restaurado de backup antigo **reemite números já usados** (o BQR é o "menor livre"). Se houve
uso após o backup, confira duplicidades e as pastas de evidência ([midia_e_evidencias.md](midia_e_evidencias.md)).

## 6. Rotina recomendada

| Frequência | Ação |
|---|---|
| Diária | (com backup liberado) confirmar que a pasta mais nova de `D:\Backup_QAPP` é de hoje e tem `status: verified`; o monitor mostra a idade do último backup |
| Semanal | Conferir espaço em `D:` e prévia da retenção |
| Mensal / antes de mudança grande | `--verify` do último backup; restauração de ensaio + smoke test |
| Trimestral | Ensaio completo na máquina de recuperação; registrar tempo gasto (RTO) |

## 7. Histórico de validação (referência)

Em 08/10/2026: primeiro backup verificado `D:\Backup_QAPP\QAPP_20261008T101826_875441Z` (47.051 arquivos, ≈ 21,14 GiB,
10 bancos), restauração completa em cópia isolada, smoke tests antes e depois de um retorno de código. Isso valida
aquele backup e o procedimento; não substitui testes funcionais de todas as telas.
