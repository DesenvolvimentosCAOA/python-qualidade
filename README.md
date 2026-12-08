# QAPP

Aplicação web interna da CAOA para Qualidade e áreas parceiras: reclamações (BQR), galpão, sub-partes, listas
mestras, FQE/CBU, Nacionais/IDF, Salvage, Financeiro, Auditoria veicular (FAI), dashboards, banco de dados de peças
e gestão de usuários e acessos.

É um **monólito modular** em Python/Flask, com SQLite por domínio, páginas Jinja + JavaScript puro e servidor HTTPS
próprio (cheroot) no Windows. Idioma pt-BR, fuso `America/Sao_Paulo`.

> A documentação anterior (etapas de migração, modulação, roteiros "não executados") foi substituída em 08/12/2026.
> O que ficou de histórico está em [docs/legado/](docs/legado/) e **não é referência**: o código é.

## Comece por aqui

| Preciso de… | Leia |
|---|---|
| Visão geral e índice | [docs/README.md](docs/README.md) |
| Subir o sistema (dev, homologação, produção) | [docs/instalacao_e_ambientes.md](docs/instalacao_e_ambientes.md) |
| Certificado HTTPS (gerar, instalar, trocar, IIS) | [docs/certificado_https.md](docs/certificado_https.md) |
| Serviço Windows, logs, monitor, saúde | [docs/servico_windows.md](docs/servico_windows.md) |
| Backup, restauração, retenção | [docs/backup_e_restauracao.md](docs/backup_e_restauracao.md) |
| Publicar código novo (release/deploy/retorno) | [docs/deploy_e_release.md](docs/deploy_e_release.md) |
| Manutenção do dia a dia e problemas comuns | [docs/manutencao.md](docs/manutencao.md) |
| Segurança, senhas, sessão, e-mail | [docs/seguranca_e_autenticacao.md](docs/seguranca_e_autenticacao.md) |
| Arquitetura e como programar aqui | [docs/arquitetura.md](docs/arquitetura.md), [docs/desenvolvimento.md](docs/desenvolvimento.md) |
| O que cada módulo faz | [docs/modulos.md](docs/modulos.md) |
| Tabelas dos bancos | [README_tabelas.md](README_tabelas.md) |

## Início rápido (desenvolvimento, com internet)

```powershell
cd C:\QAPP
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
$env:QAPP_ENV = 'development'
python run.py
```

Abre em `https://NOME-DO-PC:5000` (o QAPP **só atende em HTTPS**; o certificado é autoassinado e gerado
automaticamente, veja [certificado_https.md](docs/certificado_https.md)). Sem instalar o certificado como
confiável, o navegador mostra um aviso, e o microfone da Auditoria não funciona.

> Atenção: `python run.py` (e qualquer `import app`) **cria e altera tabelas** em `dbfiles/`. Para testar sem tocar
> em dados reais, use uma cópia do projeto ou `QAPP_INIT_DB=0` / `create_app(init_db=False)`.
> Veja [instalacao_e_ambientes.md](docs/instalacao_e_ambientes.md).

## Ambientes e portas

| Ambiente (`QAPP_ENV`) | Porta | Uso |
|---|---|---|
| `development` | 5000 | Desenvolvimento; recarregamento automático; depurador só em `127.x` |
| `homologation` | 5032 | Cópia restaurada e isolada (`scripts/homologate_qapp.py`) |
| `production` | 8000 | Servidor real, serviço Windows `QAPP` (NSSM), HTTPS no IP da máquina |

Valor desconhecido em `QAPP_ENV` vira **production**. A porta e o número de threads vêm de
`config/operations.<ambiente>.json` (a variável `QAPP_PORT` do serviço **não** é lida; veja
[instalacao_e_ambientes.md](docs/instalacao_e_ambientes.md)).

## Primeiro acesso

Não existe conta padrão. Em um banco novo, o administrador `0000000` só é criado se a variável
`QAPP_BOOTSTRAP_ADMIN_PASSWORD` (mínimo de 12 caracteres) estiver definida no primeiro início; depois, remova-a.
Detalhes em [seguranca_e_autenticacao.md](docs/seguranca_e_autenticacao.md).

## Estrutura do repositório

```text
run.py                  entrada: HTTPS (cheroot) ou Waitress atrás de proxy
app/                    aplicação Flask (rotas, serviços, schema, acesso, auditoria)
  routes/<sistema>/     HTTP: lê requisição, confere permissão, chama serviço
  services/<sistema>/   regra de negócio e SQL (sem Flask)
  schema/               único lugar com CREATE TABLE / migrações
  common/               utilitários genéricos (texto, datas, Excel, paginação)
templates/ static/      Jinja, CSS, JS e bibliotecas locais (static/vendor, funciona sem internet)
config/                 perfis operations.<ambiente>.json e email.private.json (segredo, fora do git)
dbfiles/<dominio>/      bancos SQLite (DADOS REAIS, fora do git)
instance/               certificados (certs/), fotos da Auditoria, modelos de voz/tradução, inventário do serviço
logs/                   operations.jsonl, health.jsonl, stdout/stderr do serviço
scripts/                backup, release, deploy, homologação, certificado, serviço, monitor
tests/                  ~100 arquivos de teste (unittest) e 2 testes de navegador (.cjs)
modelo_nova_tela/       molde para criar uma tela nova
docs/                   documentação (esta)
deploy/iis/web.config   regras do IIS (opcional, proxy reverso)
wheelhouse/             pacotes Python para instalação offline (fora do git)
```

## Testes

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_architecture tests.test_auth_hardening
```

Alguns testes antigos chamam `create_app()`. Antes de rodar tudo, leia [desenvolvimento.md](docs/desenvolvimento.md#testes).

## Pendências operacionais conhecidas (08/12/2026)

- **Backup automático bloqueado** a pedido (27/11/2026): `BACKUP_BLOCKED = True` em `scripts/backup_qapp.py` e
  `$BackupBlocked = $true` em `scripts/run_qapp_backup.ps1`. Veja [backup_e_restauracao.md](docs/backup_e_restauracao.md).
- **Chave de sessão legada** em uso (opt-in para trocar): [seguranca_e_autenticacao.md](docs/seguranca_e_autenticacao.md).
- **Segunda cópia de backup fora do servidor** ainda não configurada.
- `config/email.private.json` contém a senha do e-mail de avisos em texto: restrinja o acesso à pasta `config`.
