# QAPP

Aplicação web interna para operação de Qualidade e áreas parceiras (SQE, Logística, Banco de Dados, Nacionais, Usuários, dashboards e módulos administrativos).

Este projeto foi pensado para uso diário em ambiente corporativo: cadastro e acompanhamento de reclamações, consultas de peças, gestão de estoque/entradas no galpão, registros de inspeção/retrabalho e manutenção de bases de apoio.

## O que o sistema cobre hoje

- SQE
  - Reclamações por ID, pendências, cancelamento e relatório diário.
  - Consultas de peças.
  - Registros de retrabalho, inspeção, lançamento e amostrais.
  - Galpão: estoque, coleta, etiquetas, entradas, endereçamento e saídas.
  - Administrativo: lista mestra, registros e relatórios.
- Logística
  - Fluxo de reclamações e telas administrativas equivalentes.
- Banco de Dados
  - Tabelas por marca/modelo/versão.
  - Job Carros e Master para consolidação de peças.
  - Cadastro NC e DMS Fornecedores.
- Nacionais
  - Listagem de controle e base de fornecedores/Job Allotment.
- Usuários
  - Perfil, status online, cadastro, acessos e solicitações de redefinição de senha.

## Arquitetura resumida

- Backend: Flask.
- Banco: SQLite com múltiplos arquivos em dbfiles/<modulo>/app.db.
- Frontend: templates Jinja + assets estáticos.
- Execução local: Flask (run.py).
- Execução produção: Waitress (via FLASK_ENV=production).

## Requisitos

- Windows (ambiente atual do projeto).
- Python 3.14.x (homologado no fluxo offline local).
- pip atualizado.
- Node.js (opcional, apenas para build de assets JS específicos).

## Instalação local (com internet)

```powershell
cd C:\QAPP
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
```

A aplicação abre, por padrão, em:
- http://127.0.0.1:5000

## Instalação local sem internet (wheelhouse)

O projeto já possui scripts para preparar e instalar dependências offline.

1. Em uma máquina com internet, gerar o wheelhouse:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\offline_deps\prepare_wheelhouse.ps1 -RequirementsPath C:\QAPP\requirements.txt -OutputDir C:\QAPP\wheelhouse -PythonExe python -TargetPythonVersion 3.14 -TargetPlatform win_amd64 -TargetAbi cp314
```

2. Na máquina offline, instalar no ambiente virtual:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\offline_deps\install_wheelhouse_local.ps1 -RequirementsPath C:\QAPP\requirements.txt -WheelhouseDir C:\QAPP\wheelhouse -PythonExe C:\QAPP\.venv\Scripts\python.exe
```

## Primeiro acesso

Em base nova, o sistema cria usuários padrão automaticamente.

- Matrícula: 0000000
- Senha inicial: admin

Recomendação: alterar senha e revisar permissões logo após a primeira entrada.

## Permissões e segurança de acesso

- O acesso é controlado por sessão e permissões por sistema/menu/página.
- O backend valida visualização e interação (não depende só da interface).
- Usuário sem permissão recebe bloqueio de acesso (403).

## Fluxo importante: Job Master e Job do veículo

No módulo Banco de Dados, ao editar uma peça no Master, a alteração deve refletir no job correspondente do veículo.

Estado atual do sistema:
- Edição via tela do Master sincroniza também os registros correspondentes nas tabelas job_*.
- Edição via API do Master segue a mesma regra de sincronização.

## Banco de dados

Os bancos SQLite ficam separados por domínio em dbfiles:

- dbfiles/core/app.db
- dbfiles/sqe/app.db
- dbfiles/logistica/app.db
- dbfiles/banco_dados/app.db
- dbfiles/nacionais/app.db
- outros módulos conforme uso

Na inicialização, o sistema garante criação de diretórios e tabelas essenciais.

## Execução em produção

Com variável de ambiente FLASK_ENV=production, a aplicação usa Waitress.

```powershell
$env:FLASK_ENV = "production"
python run.py
```

Observação:
- O host/porta de produção estão definidos em run.py.
- Ajuste esses valores conforme a rede/servidor antes de publicar.

## Build de assets front-end (opcional)

Existe pipeline Node para bundle/minificação de JS da tela de Reclamações por ID:

```powershell
npm install
npm run build
```

## Estrutura principal do projeto

```text
app/                # Aplicação Flask (rotas, regras, acesso, init)
templates/          # HTML (Jinja)
static/             # CSS, JS e imagens
dbfiles/            # Bancos SQLite por módulo
scripts/offline_deps/ # Fluxo de dependências offline
run.py              # Entrada local/produção
requirements.txt    # Dependências Python
```

## Problemas comuns

- Erro de pacote ausente:
  - Reinstale com pip install -r requirements.txt (ou via wheelhouse offline).
- Porta ocupada:
  - Troque a variável PORT antes de executar localmente.
- Falha em importação de XLSX:
  - Verifique openpyxl no ambiente ativo.
- Erro de permissão em página:
  - Validar perfil e regras de acesso no módulo Usuários.

## Referências internas úteis

- README_tabelas.md: visão das tabelas SQLite por módulo.
- [Manual técnico do QAPP](docs/guia_completo_qapp.md): arquitetura, módulos, fluxo dos dados, bibliotecas e operação.
- scripts/offline_deps/README_OFFLINE_DEPS.txt: passo a passo de instalação offline.

---

Se você estiver chegando agora no projeto, comece por:
1. Subir o ambiente local.
2. Testar login com usuário administrador inicial.
3. Validar acesso aos módulos críticos (SQE, Banco de Dados e Usuários).
4. Ajustar permissões e senha padrão antes de uso em operação.
