# Autenticacao: configuracao e migracao

> Atualizacao: por solicitacao do usuario, a exigencia de SECRET_KEY de ambiente
> foi revertida. O aplicativo voltou a usar a chave fixa legada, menos segura.
> A secao de configuracao de chave abaixo e historica e nao deve ser executada
> para esta versao. As protecoes e avisos de senha continuam ativos.

## Antes de reiniciar

Configure `QAPP_SECRET_KEY` no ambiente da conta ou servico que executa o QAPP.
`SECRET_KEY` tambem e aceita; `QAPP_SECRET_KEY` tem prioridade. Use um segredo
aleatorio de pelo menos 32 caracteres, mantido fora do repositorio e dos logs.
Exemplo no PowerShell, para iniciar nesta mesma sessao:

```powershell
$env:QAPP_SECRET_KEY = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
.\.venv\Scripts\python.exe run.py
```

No servico de producao, armazene essa mesma chave na configuracao segura do
servico. Nao gere uma chave nova a cada inicio: todos os processos devem usar
a mesma chave. O aplicativo recusa iniciar sem uma chave configurada e nao
recupera a chave antiga e publica como alternativa.

A troca de chave invalida cookies de sessao atuais. Os usuarios precisam entrar
novamente; suas contas e senhas nao mudam. Nao configure a chave antiga como
chave de fallback. Esta alteracao nao apaga nenhum banco.

Com HTTPS, configure `QAPP_COOKIE_SECURE=true`. Nao habilite em instalacoes que
ainda usam HTTP, pois o navegador deixaria de enviar o cookie nessas conexoes.
Cookies de sessao usam HttpOnly e SameSite=Lax.

## Contas existentes

A migracao aditiva em `core.users` cria `password_reset_required` e
`password_reviewed_hash`. Confere hashes contra as antigas senhas conhecidas
e marca as contas correspondentes, sem alterar IDs, senhas ou permissoes.
Hashes ja revisados nao sao verificados novamente em cada inicializacao.

O login continua permitido, inclusive com senhas pessoais antigas mais curtas.
Contas marcadas recebem aviso persistente nas paginas que usam o layout base,
com link ao perfil. A troca pessoal exige a senha atual e remove o aviso.
Redefinicoes por link tambem removem o aviso. Novas senhas pessoais exigem
12 caracteres. Nao ha bloqueio automatico das contas marcadas: ate a troca,
a senha antiga continua sendo um risco e deve ser substituida prontamente.

Redefinicoes administrativas geram uma senha aleatoria exclusiva, exibida
somente na resposta ao operador autorizado, com Cache-Control: no-store.
Entregue-a por canal seguro. Ela mantem o aviso ate a troca pessoal.
Os codigos historicos RESETADO_PADRAO/PADRAO sao preservados por compatibilidade.

## Instalacao nova

Nao sao mais criadas contas `admin/password` ou `0000000/admin` automaticamente.
Para criar o administrador `0000000`, configure temporariamente
`QAPP_BOOTSTRAP_ADMIN_PASSWORD` com pelo menos 12 caracteres antes do primeiro
inicio. Remova essa variavel depois. Ela nunca sobrescreve uma conta existente.
O cadastro administrativo complementar utiliza o mesmo hash do banco core,
sem alternativa de armazenamento de senha em texto puro.

## Verificacao

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_auth_hardening.py
```

Os testes usam bancos SQLite em memoria e nao inicializam nem modificam bancos de
producao. Configure o ambiente antes da implantacao; mantenha o procedimento
habitual de backup dos bancos antes de qualquer atualizacao.
