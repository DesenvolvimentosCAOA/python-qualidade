# QAPP: backup operacional (etapa 1)

## Executar

No PowerShell, com uma conta que possa ler as fontes e gravar no destino:

```powershell
Set-Location C:\QAPP
& .\.venv\Scripts\python.exe scripts\backup_qapp.py
```

Configuracao: `scripts/backup_qapp_config.json`. Destino: `D:\Backup_QAPP`.
Cada execucao cria uma pasta independente, com data UTC no nome e um
`manifest.json` contendo fontes, tamanhos, hashes SHA-256 e resultado.
Nenhum backup antigo e removido automaticamente.

Inclui codigo, templates, static, dbfiles, instance, configuracoes locais,
documentacao e pastas externas Evidencias, Cadastros, Arquivo e Salvage.
Se `QAPP_SALVAGE_PHOTO_DIR` ou `SQE_OPERATIONAL_ASSET_ROOT` forem personalizados,
adicione as respectivas fontes na configuracao antes de executar.
Nao inclui ambientes virtuais, node_modules, arquivos RAR, caches, builds,
artefatos de testes nem metadados Git. Dependencias devem ser reinstaladas a
partir de requirements.txt/package-lock.json; disponibilidade offline precisa
ser preparada separadamente. Configuracoes do servico Windows, variaveis de
ambiente e tarefas agendadas nao sao exportadas por este script.

## Consistencia e verificacao

SQLite e copiado pela API de backup, com origem aberta somente para leitura.
Jornais SQLite nao sao copiados como arquivos comuns. Cada banco tem um
snapshot consistente e passa por `PRAGMA integrity_check`.
Todos os arquivos copiados sao relidos e comparados com seus hashes.
Uma falha deixa a pasta com sufixo `.partial` e status `failed`; ela nao e um
backup aprovado. Ausencia de fonte ou erro de leitura interrompe a execucao.

Os bancos e as evidencias NAO formam um snapshot atomico global. Para uma
restauracao com correspondencia temporal estrita entre eles, execute numa
janela sem gravacoes/uploads, coordenada com a operacao. O script nao para o
servico automaticamente. Arquivos alterados durante a copia fazem a execucao
falhar. Nao execute duas copias simultaneamente: ha impacto de disco e CPU.

Para reverificar uma pasta concluida:

```powershell
& C:\QAPP\.venv\Scripts\python.exe C:\QAPP\scripts\backup_qapp.py --verify D:\Backup_QAPP\QAPP_DATA_UTC
```

## Restauracao segura

1. Reverifique o backup e confirme `status: verified` no manifesto.
2. Copie `application` para um ambiente isolado, nunca sobre producao em uso.
3. Reinstale dependencias e configure as fontes externas usando o manifesto.
4. Valide bancos, registros, saldos, anexos e permissoes nesse ambiente.
5. Planeje a janela de troca e preserve a instalacao anterior antes de restaurar
   em producao. Nao reutilize jornais WAL/SHM/journal da instalacao anterior.

O teste automatizado restaura e consulta um banco sintetico e detecta arquivo
corrompido. Isso nao substitui um ensaio completo de restauracao do QAPP.

## Protecao e pendencias

Os backups contem dados pessoais e possivelmente configuracoes sensiveis.
Pasta configurada nesta instalacao para Administradores, SYSTEM e
CAOA\henrique.marques, sem heranca das permissoes amplas do disco D.
Nao a publique via web nem via compartilhamento geral. Encriptacao ainda
precisa ser definida conforme politica da empresa.
Um backup no mesmo servidor nao protege contra perda do servidor ou ransomware.
Prepare uma segunda copia externa/offline e defina retencao antes de automatizar.

A etapa 1 ainda inclui: inventario de servicos/configuracoes, ambientes
separados, logs estruturados, saude do servico, implantacao/retorno versionados,
agendamento e restauracao completa em homologacao. Este incremento trata do
backup local sem alterar autenticacao, bancos originais ou servicos.
