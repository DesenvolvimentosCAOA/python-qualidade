# Temas e tokens de design (QAPP)

## Temas
Só existem **Light** e **Dark** (`html[data-theme="light"|"dark"]`). Os temas de jogo/retro (Fallout, Cyberpunk, Steins;Gate, EVA-01, Retro, Synthwave)
foram removidos. Quem tinha um deles salvo no cookie/menu volta automaticamente para Light (`templates/base.html` e `static/js/theme.js`).
Os arquivos dos temas removidos não estão mais no projeto (o backup da sessão ficou fora dele).

## Onde mudar cores, fontes e formas
**Um único arquivo: `static/css/tokens.css`** (carregado em `base.html` depois do DaisyUI e antes de `qapp_base.css`).

1. **Paleta por tema** (blocos `html[data-theme="light"]` e `html[data-theme="dark"]`): variáveis DaisyUI em OKLCH `L C H`
   (`--p` primária, `--s`, `--a`, `--n`, `--b1` superfície, `--b2` fundo, `--b3` borda, `--bc` texto, `--in/--su/--wa/--er` estados).
   Os componentes DaisyUI (`btn`, `badge`, `alert`, `table`…) usam essas variáveis; mudar aqui muda o sistema inteiro.
2. **Tokens semânticos `--qapp-*`** (iguais nos dois temas, derivam da paleta): `--qapp-bg`, `--qapp-surface`, `--qapp-surface-2`,
   `--qapp-line`, `--qapp-text`, `--qapp-text-muted`, `--qapp-accent`, `--qapp-success/-warning/-danger/-info` (+ `-soft` e `-ink`),
   tipografia (`--qapp-fs-caption|small|body|lead|title|display`, `--qapp-fw-*`, `--qapp-font-sans|mono`),
   formas (`--qapp-radius-sm|md|lg`, `--qapp-shadow-sm|md|lg`, `--qapp-space-*`).
3. **Classes prontas**: `.qapp-card`, `.qapp-card-title`, `.qapp-page-title`, `.qapp-muted`, `.qapp-badge-success|warning|danger|info`.

## Regra para telas novas
Nunca escreva `#hex` em CSS/template de tela. Use `var(--qapp-...)`. Para uma cor nova que se repete, crie o token em `tokens.css`.
Cores de gráficos (JavaScript) continuam em `static/js/qapp_chart_theme.js` / arquivos de cada dashboard.

## O que foi migrado (04/12/2026)
- `qapp_corporate.css` (sidebar/menus claros) e `qapp_base.css` passaram a usar os tokens.
- Telas com cores fixas trocadas por tokens: `banco_dados/dados_marcas`, `banco_dados/job_carros`, `logistica/embarques/lotes` e `cadastro_lotes`,
  `dashboards/sqe/acompanhamento_relatorios`, `financeiro/custos_*`, `administrativo/insumos/*`, `avisos/Maintenance`.
- `account.css`, `auth.css`, `system_selector.css`, `qapp_shell.css` (Chamados, Conta, Login, Seletor de sistemas) já derivavam das variáveis DaisyUI e
  herdam a nova paleta sem mudança.
- **Fora da migração (de propósito):** páginas de laboratório em `testes_dev` (visual próprio), `particle_sphere.css`, cores dentro de `<script>`
  (gráficos) e `color: #fff` sobre fundos coloridos.

## Financeiro > Custos - Não Qualidade (padrão único, 04/12/2026)
As 4 telas (Retrabalho e Inspeção, Custom Clearance, Scrap, Parada de Linha) usam **`static/css/financeiro/custos.css`**:
`.fin-page` (largura), `.fin-header` + `.fin-header-icon` + `.fin-eyebrow` + `.fin-subtitle` (cabeçalho com ícone), `.fin-panel` (caixa padrão),
`.fin-panel-head` / `.fin-panel-title` / `.fin-panel-sub` (título dentro da caixa), `.fin-tabs`, `.fin-stats` (indicadores), `.fin-table`, `.fin-money`, `.brand-tab`.
- Antes cada tela tinha o seu painel; três usavam `hsl(var(--b1))`, que o DaisyUI atual não aceita (a caixa ficava sem fundo/borda), e a quarta usava `card` do DaisyUI.
- **Planilha laranja da Debit Note não mudou:** continua `#f4b183`, borda escura e texto escuro, com fundo branco nos dois temas (é o padrão da planilha).
- Para criar uma tela de custos nova, use essas classes; mude o visual de todas em `custos.css` / `tokens.css`.
- Ainda existem `hsl(var(--...))` quebrados em outras telas (lista: `grep -rn "hsl(var" templates static/css`); migrar para `oklch(var(--...))` ou tokens.
