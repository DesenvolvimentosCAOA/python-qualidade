# Migração do banco de Nacionais

## Contexto

Em out/2026 o módulo Nacionais foi reiniciado: só a página Job Allotment continua. As páginas de Controle (Listagem, Reclamações Enviadas, Pendências, RNC/AQ, Controle de RNC's, Triagem) e Registro de Fornecedor foram removidas do sistema (cópia em `D:\Backup_QAPP\remocoes\nacionais_*`); as tabelas e os dados continuam no banco.

O banco de Nacionais tem quatro tabelas:

- `job_nacionais` (Job Allotment);
- `bd_triagem_nacional`;
- `bd_nacionais_rnc_aq`;
- `bd_nacionais_rnc_aq_registro`.

Até out/2026 ele ficava em `C:\dbfiles\nacionais\app.db`, fora do projeto e fora do backup. A causa era um caminho relativo (`../../../../dbfiles`) com uma pasta a mais.

Agora todos os consumidores usam o bind `nacionais` de `app/db_sqlite.py`:

- Job Allotment (`app/routes/nacionais/banco_dados.py`);
- Banco de Dados (`app/routes/banco_dados/api.py`);
- SQE Reclamações por ID (`app/routes/sqe/reclamacoes/id.py`);
- SQE Consulta de Peças (`app/routes/sqe/reclamacoes/pecas.py`).

O destino do bind é `C:\QAPP\dbfiles\nacionais\app.db`.

Recuo automático: enquanto o arquivo do projeto estiver vazio (0 bytes), o bind continua usando `C:\dbfiles\nacionais\app.db`. Um reinício antes da migração não deixa telas sem dados.

`QAPP_NACIONAIS_DB_PATH` força um caminho.

## Procedimento (janela com o serviço parado)

1. Simular. Não grava nada; confere integridade e contagens com uma cópia de ensaio:

   ```powershell
   .\.venv\Scripts\python.exe scripts\migrate_nacionais_db.py
   ```

2. Parar o serviço QAPP.
3. Migrar:

   ```powershell
   .\.venv\Scripts\python.exe scripts\migrate_nacionais_db.py --apply
   ```

   O script faz o seguinte:
   - Recusa se o serviço ainda responde na porta, ou se o destino já tem tabelas.
   - Grava em `D:\Backup_QAPP\migracoes\nacionais_<data>\`:
     - backup verificado da origem (`origem_app.db`);
     - o arquivo vazio substituído;
     - `relatorio.json`.
   - Copia via backup SQLite para `app.db.migrating`, confere tabelas, esquema e contagens, e só então troca o arquivo.
   - Nunca altera a origem.
4. Iniciar o serviço e conferir:
   - `nacionais/banco-dados/job-allotment`;
   - o card "Nacionais" em `sqe/consultas/pecas`.
5. Opcional: incluir `dbfiles\nacionais` na rotina de backup. Ele já fica dentro de `C:\QAPP`, que faz parte das fontes.

## Retorno

1. Parar o serviço.
2. Definir `QAPP_NACIONAIS_DB_PATH=C:\dbfiles\nacionais\app.db` no ambiente do serviço.
3. Iniciar o serviço.

O arquivo antigo continua intacto. Gravações feitas depois da migração ficam somente no banco novo e precisariam ser conciliadas.

Não apague `C:\dbfiles\nacionais\app.db` até a migração estar validada em uso.
