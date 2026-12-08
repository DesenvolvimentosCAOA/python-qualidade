# Modelos de planilha (assets/xlsx)

Modelos usados pelos relatórios; o QAPP **só preenche as células mapeadas** (não acrescenta linhas), então logotipo, cabeçalhos e
formatação do modelo são preservados.

| Arquivo | Usado por |
|---|---|
| `Template_Relatorio.xlsx` | SQE › Administrativo › Relatórios (procura `Template_Relatório.xlsx`; aceita sem acento e qualquer arquivo que comece com `Template_Relatório`/`Template_Relatorio`) |
| `Template_Logistica.xlsx` | Logística › Administrativo › Relatórios |

Se o modelo faltar ou for inválido, o app usa uma planilha em branco. As etiquetas do galpão usam `assets/xlsm/EtiquetaG6.xlsm`
(caminho em `app/paths.py`). Esta pasta entra nos backups e nos releases? **Não** nos releases (só código); copie os modelos
manualmente ao reinstalar o servidor.
