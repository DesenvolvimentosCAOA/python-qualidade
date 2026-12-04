# Lista Mestra de Melhoria Columns Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reordenar as colunas da Lista Mestra de Melhoria, exibir `Status Melhoria` como `Status` e ocultar `Marca` e `Origem` na tabela e no XLSX.

**Architecture:** A configuração de campos do backend continuará sendo a fonte de dados para formulário, tabela e exportação. Um metadado `hidden` separará campos internos de campos visíveis; `_visible_master_fields()` produzirá uma única lista ordenada consumida pela tabela e pela exportação XLSX.

**Tech Stack:** Flask, Python, JavaScript, Jinja2, unittest, DaisyUI.

## Global Constraints

- Manter `Marca` e `Origem` disponíveis internamente.
- Não alterar o schema nem os registros existentes.
- Não modificar a Lista Mestra de Reposição.
- A ordem visível deve ser: BQR, Status, Tipo, Part Number, Part Name, Lote, Data, Qtde, Data Email, Resposta Email, Causa Raiz, Ações Contenção, Ações Definitivas, Observações, BreakPoint.

---

### Task 1: Configuração e exportação das colunas

**Files:**
- Create: `tests/test_sqe_lista_melhoria_columns.py`
- Modify: `app/routes/sqe/administrativo/lista_mestra.py`

**Interfaces:**
- Consumes: `MASTER_LIST_DEFS['melhoria']['fields']` e `_visible_master_fields(config_fields, kind)`.
- Produces: campos com `hidden: True` e a sequência visível aprovada para tabela e XLSX.

- [ ] **Step 1: Escrever o teste que exige a nova ordem e ocultação**

```python
import unittest

from app.routes.sqe.administrativo import lista_mestra


class ListaMelhoriaColumnsTest(unittest.TestCase):
    def test_visible_improvement_columns_match_approved_order(self):
        fields = lista_mestra.MASTER_LIST_DEFS['melhoria']['fields']
        visible = lista_mestra._visible_master_fields(fields, 'melhoria')
        self.assertEqual(
            [field['label'] for field in visible],
            [
                'BQR', 'Status', 'Tipo', 'Part Number', 'Part Name', 'Lote',
                'Data', 'Qtde', 'Data Email', 'Resposta Email', 'Causa Raiz',
                'Acoes Contencao', 'Acoes Definitivas', 'Observacoes', 'BreakPoint',
            ],
        )
        self.assertNotIn('Marca', [field['label'] for field in visible])
        self.assertNotIn('Origem', [field['label'] for field in visible])

    def test_replacement_columns_keep_existing_visibility(self):
        fields = lista_mestra.MASTER_LIST_DEFS['reposicao']['fields']
        visible = lista_mestra._visible_master_fields(fields, 'reposicao')
        self.assertIn('Marca', [field['label'] for field in visible])
```

- [ ] **Step 2: Executar o teste e confirmar a falha pela ordem antiga**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_sqe_lista_melhoria_columns -v`

Expected: FAIL porque a saída ainda contém `Marca`, `Origem`, `Status Melhoria` e `Causa Raiz` na posição antiga.

- [ ] **Step 3: Aplicar a configuração mínima no backend**

```python
VISIBLE_IMPROVEMENT_EXTRA_FIELDS = [
    {'key': 'fonte_registro', 'label': 'Origem', 'type': 'text', 'hidden': True},
]

# Em fields de melhoria:
{'key': 'status_melhoria', 'label': 'Status', 'db': 'Status Melhoria', 'type': 'select', 'edit_existing': True, 'options': ['Enviado', 'Validação BP', 'Concluido', 'Improcedente']}
{'key': 'marca', 'label': 'Marca', 'db': 'Marca', 'type': 'text', 'readonly': True, 'edit_existing': False, 'hidden': True}

# Em _visible_master_fields.push_field:
if field.get('hidden'):
    return
```

Reordenar `status_melhoria` para depois de `bqr` e `causa_raiz` para depois de `resposta_email`.

- [ ] **Step 4: Executar o teste e confirmar aprovação**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_sqe_lista_melhoria_columns -v`

Expected: PASS em ambos os testes.

### Task 2: Usar a lista visível do backend na tabela web

**Files:**
- Modify: `static/js/logistica/administrativo/lista_mestra.js`
- Modify: `templates/logistica/administrativo/lista_mestra.html`

**Interfaces:**
- Consumes: `table_fields` produzido por `_visible_master_fields(config['fields'], kind)` e serializado no elemento `log-lista-mestra-table-fields`.
- Produces: `getTableFields()` com a mesma ordem usada no XLSX; formulários e filtros continuam recebendo `fields` completo.

- [ ] **Step 1: Passar os campos visíveis para o template**

```python
return render_template(
    'logistica/administrativo/lista_mestra.html',
    fields=config['fields'],
    table_fields=_visible_master_fields(config['fields'], kind),
)
```

- [ ] **Step 2: Serializar a lista visível separadamente**

```html
<script id="log-lista-mestra-table-fields" type="application/json">{{ table_fields | default([]) | tojson }}</script>
```

- [ ] **Step 3: Consumir a lista visível no JavaScript com fallback para as demais páginas**

```javascript
const configuredTableFields = JSON.parse(document.getElementById('log-lista-mestra-table-fields')?.textContent || '[]');

function getTableFields() {
  if (configuredTableFields.length) return configuredTableFields;
  // Preservar o construtor existente como fallback para outros sistemas.
}
```

Atualizar a versão do script no template para invalidar cache.

- [ ] **Step 4: Executar testes e verificação de sintaxe**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_sqe_lista_melhoria_columns -v`

Run: `node --check static\js\logistica\administrativo\lista_mestra.js`

Expected: testes PASS e `node --check` com exit code 0.

### Task 3: Verificação integrada

**Files:**
- Verify: `app/routes/sqe/administrativo/lista_mestra.py`
- Verify: `static/js/logistica/administrativo/lista_mestra.js`
- Verify: `templates/logistica/administrativo/lista_mestra.html`

**Interfaces:**
- Consumes: configuração final e página Flask existente.
- Produces: evidência de que a tabela e o XLSX usam a ordem aprovada.

- [ ] **Step 1: Executar o conjunto de testes relacionado**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_sqe_lista_melhoria_columns -v`

Expected: todos os testes PASS.

- [ ] **Step 2: Compilar o módulo Python**

Run: `.\.venv\Scripts\python.exe -m py_compile app\routes\sqe\administrativo\lista_mestra.py`

Expected: exit code 0.

- [ ] **Step 3: Validar a página no navegador**

Abrir `/sqe/administrativo/lista_melhoria`, confirmar a ordem do cabeçalho, ausência de `Marca` e `Origem`, e ausência de overflow incoerente em desktop e mobile.

- [ ] **Step 4: Validar os cabeçalhos do XLSX**

Chamar `_visible_master_fields()` no teste e confirmar que a sequência usada por `_export_master_rows()` é exatamente a sequência aprovada.
