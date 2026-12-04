# Migração da SECRET_KEY — roteiro (preparado em 16/11/2026, NÃO executado)

## Por quê

Sem `QAPP_USE_ENV_SECRET=1`, o QAPP assina a sessão com a chave padrão do código
(`app/__init__.py`). Quem conhece essa chave consegue forjar um cookie de sessão de
administrador. Na inicialização, o log `logs/operations.jsonl` registra
`configuration_warning` com `code = legacy_secret_preserved` enquanto a chave padrão
estiver em uso. É assim que se confere o estado atual.

A migração obrigatória anterior causou indisponibilidade, por isso continua **opt-in**.
Nada muda até alguém executar este roteiro.

## Efeito esperado

- Todas as sessões abertas expiram uma vez: todos precisam fazer login de novo.
- Nenhuma senha, usuário ou dado muda.

## Pré-requisitos

1. Janela de manutenção combinada (reinício do serviço `QAPP`).
2. Backup verificado (`scripts/run_qapp_backup.ps1`, destino `D:\Backup_QAPP`).
3. PowerShell **como Administrador** no servidor.

## Passos

1. Conferir no log o estado atual: procurar `legacy_secret_preserved` na última
   inicialização (`application_configured`).
2. Gerar e gravar a chave no NSSM sem exibi-la: `scripts/configure_qapp_service_secret.ps1`.
   O script preserva uma chave existente com 32 caracteres ou mais e **reinicia o serviço**.
   Ele grava só `QAPP_SECRET_KEY`. Sem o próximo passo, a chave nova é ignorada.
3. Ativar o opt-in acrescentando `QAPP_USE_ENV_SECRET=1` em `AppEnvironmentExtra`
   (`HKLM:\SYSTEM\CurrentControlSet\Services\QAPP\Parameters`), preservando as demais
   entradas, e reiniciar o serviço `QAPP`.
4. Validar:
   - o log da nova inicialização **não** tem `legacy_secret_preserved` nem
     `invalid_optional_secret_legacy_preserved`;
   - `/health/live` responde `ok`;
   - login, navegação e logout funcionam com um usuário comum e com o admin.

## Retorno (se algo falhar)

1. Remover `QAPP_USE_ENV_SECRET=1` de `AppEnvironmentExtra`.
   A `QAPP_SECRET_KEY` pode ficar, porque é ignorada sem o opt-in.
2. Reiniciar o serviço `QAPP`. Volta exatamente ao comportamento anterior
   (as sessões expiram mais uma vez).

## Cuidados

- Nunca registrar a chave em log, chat, commit ou documento.
- Homologação e produção devem ter chaves diferentes.
- Trocar a chave depois disso também derruba as sessões. Faça isso só em nova janela.
