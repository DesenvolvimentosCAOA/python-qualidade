# Segurança e autenticação

## 1. Contas e login

Duas tabelas no banco `core` ligadas **por matrícula** (sem chave estrangeira):

- `users`: `username` (matrícula com 7 dígitos), `password_hash`, `password_reset_required`, `password_reviewed_hash`. Só autentica.
- `usuarios`: perfil — nome, matrícula, setor, cargo, estações, turno, e-mail, `Colaborador` (`"<matrícula> - <nome>"`, o texto
  gravado nos registros).

Fluxo (`app/routes/auth.py`, `app/services/auth.py`):
1. Matrícula numérica é completada com zeros à esquerda até 7 dígitos.
2. **Limite de tentativas em memória** (`LoginThrottle`): 5 falhas por IP+matrícula e 30 por IP em 15 min. Não bloqueia a
   conta, só faz a origem esperar. **Reiniciar o serviço zera** o contador.
3. Confere o hash (Werkzeug). Conta com a estação `PENDENTE` (cadastro público aguardando aprovação) não entra.
4. Cria a sessão (`user_id`, `username`, `perfil`, `password_change_required`).
5. Senha padrão/legada ou reset marcado → a pessoa só acessa o **Perfil** até trocar.

Regras de senha pessoal (`app/auth_security.py`): mínimo **8** caracteres; não pode ser `admin`, `password`, `caoa2025@`
nem o padrão do reset administrativo `CaoaAAAA@`. Reset administrativo (Usuários › Acessos) entrega uma senha
`Caoa<ano>@` **somente na resposta ao operador**, com `Cache-Control: no-store`, e mantém a exigência de troca.

### Recuperação de senha
Tela "Esqueci a senha" cria um pedido (`password_reset_requests`, protocolo `RST-AAAAMMDD-00001`); a resposta é sempre a
mesma (não revela se a matrícula existe). Quem tem acesso a Usuários › Solicitações de Senha atende: **Gerar link**
(token único, válido por 48 h, tabela `password_resets`) ou **senha temporária**. O link é enviado ao e-mail cadastrado
(seção 5) e também aparece na tela para entrega manual. Senha temporária **nunca** vai por e-mail.

**Envio direto (sem aprovação)** — desde 08/12/2026: se o e-mail do cadastro termina em `@caoamontadora.com.br`, o QAPP gera
o link e envia na hora (`enviar_link_direto` em `app/services/usuarios/index_acoes.py`, domínio em `DOMINIO_ENVIO_DIRETO`). O
pedido fica `LINK_GERADO`, atendido por "Envio automático". Outro domínio, cadastro sem e-mail ou falha no envio (SMTP
fora, senha de app revogada) deixam o pedido `PENDENTE` na fila, como antes. Quem conhece uma matrícula consegue disparar
o e-mail para o dono dela (como em qualquer "esqueci a senha"); só o dono do e-mail recebe o link.
### Administrador e primeiro acesso
Não há contas padrão. O admin `0000000` só é criado em banco **novo** se `QAPP_BOOTSTRAP_ADMIN_PASSWORD` (≥ 12 caracteres)
estiver definida no início; nunca sobrescreve conta existente. Remova a variável depois. A estação `ADMINISTRADOR`
(só administrador concede) dá acesso total.

## 2. Sessão e `SECRET_KEY`

- Cookie `HttpOnly`, `SameSite=Lax`; `Secure` com `QAPP_BEHIND_PROXY=1` ou `QAPP_COOKIE_SECURE=1`.
- **Situação atual (dívida de segurança conhecida):** sem `QAPP_USE_ENV_SECRET=1`, a sessão é assinada com uma chave fixa
  do código. Quem a conhece forja sessão de qualquer usuário. A migração obrigatória causou indisponibilidade e foi
  **revertida de propósito**; hoje é **opt-in**. O log mostra `configuration_warning` com `legacy_secret_preserved` enquanto
  a chave legada estiver em uso.
- **Migrar (janela combinada, PowerShell Administrador, backup antes):**
  1. `scripts\configure_qapp_service_secret.ps1` — gera 48 bytes aleatórios, grava `QAPP_SECRET_KEY` em `AppEnvironmentExtra`
     do serviço (preserva uma chave existente ≥ 32 caracteres, nunca exibe o valor) e reinicia o serviço. Sozinha, a chave é ignorada.
  2. Acrescente `QAPP_USE_ENV_SECRET=1` em `AppEnvironmentExtra` e reinicie.
  3. Valide: o log da nova inicialização **sem** `legacy_secret_preserved`; `/health/live`; login/navegação/logout com
     usuário comum e admin. Efeito: todos precisam entrar de novo uma vez; nada mais muda.
  4. **Retorno:** remova `QAPP_USE_ENV_SECRET=1` e reinicie (a chave nova pode ficar).
  Homologação e produção devem ter chaves **diferentes**; nunca registre a chave em log, chat, commit ou documento.

## 3. Autorização

- Cada tela é uma "página" em `NAV_CONFIG` (`app/nav.py`); o catálogo `ENDPOINT_ACCESS` liga o **endpoint** a
  (sistema, menu, página). `enforce_page_access` exige **visualizar** em `GET` e **interagir** nos demais métodos.
- **Rota fora de `ENDPOINT_ACCESS` só exige login.** Ao criar rota, registre-a no menu ou herde a permissão da página
  (`_inherit_page_access`); verifique também dentro da rota ações específicas. O menu escondido é só visual.
- As camadas somam (global, setor+cargo, cargo, estação, usuário) e há **regras especiais** (capacidades):
  [acessos_e_notificacoes.md](acessos_e_notificacoes.md).
- Páginas podem ser marcadas em manutenção/quebradas/proibidas em Banco de Dados › Controle-Sistema.

## 4. Proteções da camada web (`app/operations.py`, `app/routes/__init__.py`)

| Proteção | Como |
|---|---|
| **CSRF** | `POST/PUT/PATCH/DELETE` com `Origin`/`Referer` de outro host → 403. Hosts extras: `QAPP_TRUSTED_ORIGINS` |
| **Cabeçalhos** | `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: same-origin`, `Permissions-Policy` (`microphone=(self)`, câmera/geo/pagamento/USB bloqueados), `Cross-Origin-Opener-Policy: same-origin`, HSTS 1 ano em HTTPS |
| **CSP** | Efetiva: `frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'`. Política ampla só em *Report-Only* (relatórios em `/csp-report`) |
| **Cache** | HTML/JSON `no-store`; estáticos com `?v=` 1 dia, demais 5 min |
| **Upload** | Teto `QAPP_MAX_UPLOAD_MB` (padrão 1024) → 413 com mensagem |
| **Servidor** | `server_name='QAPP'` (cheroot) / `ident='QAPP'` (Waitress): não anuncia o produto |
| **Planilhas** | `texto_seguro` neutraliza fórmulas (`=`,`+`,`-`,`@`) nas exportações |
| **Mídia** | `evidence_media.send_evidence`: nome sem `..`/`\`, `commonpath` dentro da pasta, tipos ativos como download |

## 5. Auditoria (trilha de negócio)

`app/audit_log.py` grava em `dbfiles/auditoria/audit.db` (só inserção): login/falha/bloqueio/logout, criações, edições,
exclusões, uploads, mudanças de permissão, downloads/exportações, visualização de arquivos e acessos negados. **Nunca** grava
corpo, senha, cookie ou token; query string é truncada e chaves com `pass/senha/token/secret/key/hash` são descartadas;
falha ao gravar não derruba a requisição. Consulta: Usuários › Gestão › Auditoria. Desligar (retorno rápido):
`QAPP_AUDIT=0` no serviço. O arquivo é separado de `app.db` para não aparecer no Registro Geral.

Isso cobre o que acontece **pelo navegador**. Acesso direto a arquivos no servidor (Explorer, RDP, `C$`/`D$`) depende da
auditoria do Windows, a cargo da TI (`scripts\investigar_eventos_windows.ps1` ajuda a investigar).

## 6. E-mail de recuperação de senha (Gmail)

Código: `app/services/email_envio.py`. O e-mail do usuário fica em `usuarios.Email` (obrigatório no cadastro; usuários
antigos: preencher em Usuários › Acessos › editar).

1. Use uma conta Gmail só para avisos, com **Verificação em duas etapas** e uma **Senha de app** de 16 letras
   (myaccount.google.com/apppasswords; só aparece uma vez; não use a senha normal).
2. Crie `config\email.private.json` (não existe modelo no repositório):
   ```json
   { "QAPP_SMTP_USER": "conta@gmail.com", "QAPP_SMTP_PASSWORD": "abcd efgh ijkl mnop" }
   ```
   Opcionais: `QAPP_SMTP_HOST` (padrão `smtp.gmail.com`), `QAPP_SMTP_PORT` (587 = STARTTLS; 465 = SSL),
   `QAPP_SMTP_FROM_NAME` (padrão `QAPP`), `QAPP_PUBLIC_URL` (força o endereço do link; sem ele usa o endereço com que a
   liderança abriu o QAPP, trocando `localhost` pelo IP atual do servidor). Variáveis de ambiente de mesmo nome têm
   **prioridade** sobre o arquivo.
3. **O arquivo contém a senha em texto**: restrinja a pasta `config` (ACL), não envie por e-mail/chat, e lembre que ele
   entra nos backups (releases o ignoram, veja [deploy_e_release.md](deploy_e_release.md)). `*.private.json` está no `.gitignore`.
4. Libere a saída do servidor para `smtp.gmail.com:587` no firewall/proxy. Reinicie o QAPP e teste (cadastre seu usuário
   com seu e-mail, peça a redefinição, atenda em Solicitações de senha › Gerar link: a tela mostra
   "Link gerado e enviado para a****@dominio.com").
5. Falhas: "Google recusou o login" = usuário/senha de app errados (revogue e recrie se vazou); "Não foi possível enviar" =
   rede/porta/limite (~500 e-mails/dia no Gmail comum). Em qualquer caso entregue o link manualmente.

## 7. API de BI (Power BI)

`GET /api/bi` (índice) e `/api/bi/sqe/galpao/{estoque,entradas,entradas-historico,saidas}`,
`/api/bi/sqe/administrativo/registros`, `/api/bi/sqe/administrativo/lista-mestra/<kind>`: JSON somente leitura.
**Não usam login.** A proteção é o token `QAPP_BI_TOKEN` (query `?token=`, cabeçalho `X-QAPP-BI-Token` ou
`Authorization: Bearer`). **Se a variável não estiver definida, a API responde a qualquer um da rede.** Defina-a no serviço
e entregue o token só a quem monta o relatório (admins veem o token nas telas de Estoque/Lista Mestra para copiar).

## 8. Checklist de segurança do servidor

- [ ] `QAPP_ENV=production` no serviço; `QAPP_SERVER_MONITOR=0`.
- [ ] `QAPP_BI_TOKEN` definido.
- [ ] `config\email.private.json` e `instance\certs\*.key` com ACL restrita; `logs\` e `instance\operations\` idem.
- [ ] Decidir/agendar a migração da `SECRET_KEY` (seção 2).
- [ ] Certificado confiável nos PCs ([certificado_https.md](certificado_https.md)); `.key` nunca distribuída.
- [ ] Sem contas de teste; `QAPP_BOOTSTRAP_ADMIN_PASSWORD` removida.
- [ ] Porta 8000 liberada só para a rede interna (ou 443, se IIS).
- [ ] Revisar periodicamente Usuários › Acessos e a trilha de auditoria.
