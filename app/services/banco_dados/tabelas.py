"""Regras de negocio de banco_dados > tabelas (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/tabelas.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.schema import schema_banco_dados as _schema_banco_dados
import sqlite3

LEGACY_AUDIT_IDMS_TABLE = 'audit_idms'

AUDIT_IDMS_TABLE = 'audit_idms_chery'


def _ensure_audit_idms_table(*, DB_PATH, DMS_SUPPLIER_TABLES, _quote_identifier) -> None:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?, ?)",
            (LEGACY_AUDIT_IDMS_TABLE, AUDIT_IDMS_TABLE),
        )
        existing = {row[0] for row in cur.fetchall()}
        if LEGACY_AUDIT_IDMS_TABLE in existing and AUDIT_IDMS_TABLE not in existing:
            cur.execute(
                f'ALTER TABLE {_quote_identifier(LEGACY_AUDIT_IDMS_TABLE)} RENAME TO {_quote_identifier(AUDIT_IDMS_TABLE)}'
            )
        for table_name, config in DMS_SUPPLIER_TABLES.items():
            columns_sql = ', '.join(
                f'{_quote_identifier(column)} TEXT'
                for column in config['columns']
            )
            _schema_banco_dados.create_dms_supplier_table(cur, _quote_identifier(table_name), _quote_identifier("row_id"), columns_sql)
            unique_column = config['unique_column']
            index_name = f'idx_{table_name}_{unique_column.lower().replace(" ", "_").replace(".", "")}_unique'
            cur.execute(
                f'CREATE UNIQUE INDEX IF NOT EXISTS {_quote_identifier(index_name)} '
                f'ON {_quote_identifier(table_name)} '
                f'(TRIM({_quote_identifier(unique_column)})) '
                f'WHERE TRIM(COALESCE({_quote_identifier(unique_column)}, "")) <> ""'
            )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Job de carros / Master / Dados por marca. As rotas só mostram a mensagem (flash) e redirecionam.
# ---------------------------------------------------------------------------
def importar_job_carros(target_table, arquivo):
    """Importa um XLSX numa tabela de versão e reconstrói a Master. Devolve (mensagem, categoria)."""
    from openpyxl import load_workbook
    from app.job_carros_model import bulk_import_to_table, list_version_tables, rebuild_master_from_versions

    if not target_table:
        return 'Selecione uma tabela de versão para importar.', 'danger'
    if target_table not in set(list_version_tables(include_inactive=True)):
        return 'Tabela de destino inválida para importação.', 'danger'
    if not arquivo or not arquivo.filename.lower().endswith('.xlsx'):
        return 'Arquivo inválido. Envie um XLSX.', 'danger'
    try:
        rows_iter = load_workbook(arquivo, data_only=True).active.iter_rows(values_only=True)
        header = [str(h) for h in next(rows_iter) if h is not None]
        dict_rows = [dict(zip(header, r)) for r in rows_iter]
    except Exception as e:
        return f'Falha ao ler XLSX: {e}', 'danger'

    bulk_import_to_table(target_table, dict_rows)
    total = rebuild_master_from_versions()  # a Master acompanha a importação
    return f'{len(dict_rows)} registros importados em {target_table}. Master atualizada ({total} linhas).', 'success'


_CAMPOS_MASTER = (
    'seq', 'data_it', 'predio', 'aps', 'titulo_op', 'part_number', 'part_name_eng', 'part_name', 'versao',
    'estacao', 'lado', 'grupo_envio', 'range', 'qtd_carro', 'imagem_url', 'grau_peca',
)


def atualizar_master(form):
    """Edita uma linha da Master a partir do formulário e sincroniza o job do veículo. Devolve (mensagem, categoria)."""
    from app.job_carros_model import update_master_row

    rowid = form.get('rowid')
    if not rowid:
        return 'RowID inválido.', 'danger'
    data = {campo: form.get(campo) for campo in _CAMPOS_MASTER}
    if data['qtd_carro'] is not None and data['qtd_carro'] != '':
        try:
            data['qtd_carro'] = int(data['qtd_carro'])
        except ValueError:
            pass
    result = update_master_row(int(rowid), data)
    if int(result.get('updated_master') or 0) == 0:
        return 'Linha não encontrada na Master.', 'danger'
    synced_rows = int(result.get('synced_rows') or 0)
    if synced_rows > 0:
        return f'Linha atualizada na Master e sincronizada em {synced_rows} registro(s) do job do veículo.', 'success'
    return 'Linha atualizada na Master. Nenhum job do veículo correspondente foi encontrado para sincronizar.', 'warning'


def listar_tabelas_marcas(*, db_path, DMS_SUPPLIER_TABLES):
    """Tabelas por marca/modelo (legado chery_/hyundai_/changan_, job_*, pecas_master, DMS) com a contagem de linhas."""
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    all_tables = [row[0] for row in cur.fetchall()]

    def is_interesting(t: str) -> bool:
        return (
            t == 'pecas_master'
            or t in DMS_SUPPLIER_TABLES
            or t.startswith(('chery_', 'hyundai_', 'changan_', 'job_'))
        )

    items = []
    for t in sorted(t for t in all_tables if is_interesting(t)):
        try:
            cur.execute(f"SELECT COUNT(1) FROM {t}")
            count = cur.fetchone()[0]
        except Exception:
            count = None
        items.append({'name': t, 'count': count})
    conn.close()
    return items


def remover_tabelas_legadas(names, *, db_path):
    """Apaga tabelas que não são job_* nem Master e reconstrói a Master. Devolve (removidas, ignoradas, total_master)."""
    from app.job_carros_model import rebuild_master_from_versions

    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    existing = {row[0] for row in cur.fetchall()}
    dropped = []
    skipped = []
    for t in names:
        if t not in existing or t == 'Master' or t.startswith('job_'):
            skipped.append(t)
            continue
        try:
            cur.execute(f'DROP TABLE IF EXISTS "{t}"')
            dropped.append(t)
        except Exception:
            skipped.append(t)
    conn.commit()
    conn.close()
    try:
        total = rebuild_master_from_versions()
    except Exception:
        total = None
    return dropped, skipped, total
