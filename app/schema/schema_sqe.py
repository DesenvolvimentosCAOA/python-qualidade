"""SQE: tabelas do dominio SQE (reclamacoes, takt time, rotas, atendimento de linha, registros, administrativo).

Unico lugar onde estas tabelas sao criadas/migradas (antes em app/db_sqlite.py, cujas funcoes
init_* continuam existindo como atalhos para estas). Conexoes e constantes de colunas sao lidas
de `app.db_sqlite` em tempo de chamada, entao trocar `db_sqlite.get_conn`/`_BINDS` em testes vale aqui."""
from __future__ import annotations

import os

from app.common.dates import convert_iso_to_br as _convert_iso_to_br

from app import db_sqlite as _db


def init_sqe():
    conn = _db.get_conn('sqe')
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS reclamacoes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            system TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        )
        """
    )
    # Takt time registry (SQE > Registros)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS registros_takttime (
            code TEXT PRIMARY KEY,
            tipo TEXT,
            item TEXT,
            conteudo TEXT,
            atividade TEXT,
            atividade_eng TEXT,
            tempo TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def _alter_column_type(column_type: str) -> str:
    # ALTER TABLE ADD COLUMN não aceita PRIMARY KEY nem NOT NULL sem DEFAULT.
    normalized = column_type.upper()
    if 'PRIMARY KEY' in normalized:
        return normalized.split()[0]
    if 'NOT NULL' in normalized and 'DEFAULT' not in normalized:
        return normalized.replace('NOT NULL', '').strip()
    return column_type


def init_sqe_rotas() -> None:
    with _db.get_schema_lock('sqe'):
        conn = _db.get_conn('sqe')
        try:
            cur = conn.cursor()
            for table_name, columns in (
                (_db.SQE_ROTAS_REGISTRO_TABLE, _db.SQE_ROTAS_REGISTRO_COLUMNS),
                (_db.SQE_ROTAS_ATIVIDADES_TABLE, _db.SQE_ROTAS_ATIVIDADES_COLUMNS),
            ):
                column_sql = ', '.join(
                    f'"{name}" {column_type}' for name, column_type in columns.items()
                )
                cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_sql})')
                existing = {
                    str(row[1]).lower()
                    for row in cur.execute(f'PRAGMA table_info("{table_name}")')
                }
                for name, column_type in columns.items():
                    if name.lower() not in existing:
                        cur.execute(
                            f'ALTER TABLE "{table_name}" ADD COLUMN "{name}" '
                            f'{_alter_column_type(column_type)}'
                        )
            cur.execute(
                f'CREATE INDEX IF NOT EXISTS "idx_{_db.SQE_ROTAS_ATIVIDADES_TABLE}_id_rota" '
                f'ON "{_db.SQE_ROTAS_ATIVIDADES_TABLE}" ("id_rota")'
            )
            cur.execute(
                f'CREATE INDEX IF NOT EXISTS "idx_{_db.SQE_ROTAS_ATIVIDADES_TABLE}_data" '
                f'ON "{_db.SQE_ROTAS_ATIVIDADES_TABLE}" ("data")'
            )
            cur.execute(
                f'CREATE INDEX IF NOT EXISTS "idx_{_db.SQE_ROTAS_ATIVIDADES_TABLE}_usuario_fim" '
                f'ON "{_db.SQE_ROTAS_ATIVIDADES_TABLE}" ("usuario", "data_fim")'
            )
            conn.commit()
        finally:
            conn.close()


def init_sqe_atendimento_linha() -> None:
    with _db.get_schema_lock('sqe'):
        conn = _db.get_conn('sqe')
        try:
            cur = conn.cursor()
            table_name, columns = _db.SQE_ATENDIMENTO_LINHA_TABLE, _db.SQE_ATENDIMENTO_LINHA_COLUMNS
            column_sql = ', '.join(f'"{name}" {column_type}' for name, column_type in columns.items())
            cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_sql})')
            existing = {str(row[1]).lower() for row in cur.execute(f'PRAGMA table_info("{table_name}")')}
            for name, column_type in columns.items():
                if name.lower() not in existing:
                    cur.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{name}" {_alter_column_type(column_type)}')
            cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_{table_name}_data" ON "{table_name}" ("data")')
            conn.commit()
        finally:
            conn.close()


# ----- Registros, administrativo, pendencias e ativos operacionais -----

TAKTTIME_TABLE = 'registros_takttime'
OPERATIONAL_ASSET_TABLE = 'sqe_operational_assets'
ASSET_TABLE = OPERATIONAL_ASSET_TABLE


def _ensure_column(cur, table: str, column: str, coltype: str) -> None:
    cur.execute(f"PRAGMA table_info({table})")
    cols = {row[1] for row in cur.fetchall()}
    if column not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")


def _migrate_dates(conn, table: str) -> None:
    """Converte datas ISO antigas para dd/mm/aaaa (mesma regra das rotas de registros)."""
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id, data FROM {table} WHERE data IS NOT NULL")
        rows = cur.fetchall()
        updates = []
        for row in rows:
            rid, data = row
            new_val = _convert_iso_to_br(data)
            if new_val != data:
                updates.append((new_val, rid))
        if updates:
            cur.executemany(f"UPDATE {table} SET data = ? WHERE id = ?", updates)
            conn.commit()
    except Exception:
        pass


def _ensure_columns_amostrais(conn) -> None:
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(bd_atividades_amostrais)")
    cols = {row[1] for row in cur.fetchall()}
    expected = [
        ('qtd_ng', 'TEXT'),
        ('problema', 'TEXT'),
    ]
    for col, col_type in expected:
        if col not in cols:
            cur.execute(f"ALTER TABLE bd_atividades_amostrais ADD COLUMN {col} {col_type}")
    conn.commit()


def ensure_amostrais(connect=None):
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_atividades_amostrais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                predio TEXT,
                qtd TEXT,
                lote TEXT,
                lote_case TEXT,
                qtd_ng TEXT,
                problema TEXT,
                tipo TEXT,
                colaborador TEXT
            )
            """
        )
        _ensure_columns_amostrais(conn)
        conn.commit()
        _migrate_dates(conn, 'bd_atividades_amostrais')
    finally:
        conn.close()


def ensure_takttime(connect=None) -> None:
    """Ensure the takt time table exists and has expected columns."""
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()  # also ensures directories and base tables
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TAKTTIME_TABLE} (
                code TEXT PRIMARY KEY,
                tipo TEXT,
                item TEXT,
                conteudo TEXT,
                atividade TEXT,
                atividade_eng TEXT,
                tempo TEXT
            )
            """
        )
        # Lightweight migrations for missing columns
        cur.execute(f"PRAGMA table_info({TAKTTIME_TABLE})")
        existing_cols = {row[1] for row in cur.fetchall()}
        for col in ('tipo', 'item', 'conteudo', 'atividade_eng'):
            if col not in existing_cols:
                cur.execute(f"ALTER TABLE {TAKTTIME_TABLE} ADD COLUMN {col} TEXT")
        conn.commit()
    finally:
        conn.close()


def ensure_input_retrabalho(connect=None) -> None:
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_inputdados_retrabalho (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                modelo TEXT,
                marca TEXT,
                qtd TEXT,
                prob TEXT,
                tempo TEXT,
                code TEXT,
                colaborador TEXT,
                lote TEXT,
                lote_case TEXT,
                predio TEXT,
                selected_id TEXT,
                created_at_epoch INTEGER
            )
            """
        )
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'tempo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'lote', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'lote_case', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'predio', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'selected_id', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'modelo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'marca', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'created_at_epoch', 'INTEGER')
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_inputdados_retrabalho_selected_id '
            'ON bd_inputdados_retrabalho(selected_id)'
        )
        conn.commit()
        _migrate_dates(conn, 'bd_inputdados_retrabalho')
    finally:
        conn.close()


def ensure_input_inspecao(connect=None) -> None:
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_inputdados_inspecao (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                modelo TEXT,
                marca TEXT,
                qtd_ok TEXT,
                qtd_ng TEXT,
                qtd_ttl TEXT,
                tempo TEXT,
                prob TEXT,
                code TEXT,
                colaborador TEXT,
                lote TEXT,
                lote_case TEXT,
                predio TEXT,
                selected_id TEXT,
                created_at_epoch INTEGER
            )
            """
        )
        _ensure_column(cur, 'bd_inputdados_inspecao', 'tempo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'lote', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'lote_case', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'predio', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'selected_id', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'modelo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'marca', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'created_at_epoch', 'INTEGER')
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_inputdados_inspecao_selected_id '
            'ON bd_inputdados_inspecao(selected_id)'
        )
        conn.commit()
        _migrate_dates(conn, 'bd_inputdados_inspecao')
    finally:
        conn.close()


def ensure_cadastro_retr_insp(connect=None) -> None:
    """Ensure the bd_cadastro_retr_insp table exists with expected columns."""
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_cadastro_retr_insp (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                Marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                code TEXT,
                bqri TEXT,
                bp TEXT,
                predio TEXT,
                it_asset_id INTEGER,
                video_rep_asset_id INTEGER
            )
            """
        )
        # add missing display_id if table already existed
        cur.execute("PRAGMA table_info(bd_cadastro_retr_insp)")
        cols = {row[1] for row in cur.fetchall()}
        if 'display_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN display_id TEXT")
            cols.add('display_id')
        if 'modelo' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN modelo TEXT")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN predio TEXT")
        if 'it_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN it_asset_id INTEGER")
            cols.add('it_asset_id')
        if 'video_rep_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN video_rep_asset_id INTEGER")
        if 'bp' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN bp TEXT")
        conn.commit()
    finally:
        conn.close()


def ensure_cadastro_retr_insp_archive(connect=None) -> None:
    """Ensure the archive table exists for atividades arquivadas."""
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_cadastros_retr_insp_arquivo (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                Marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                code TEXT,
                bqri TEXT,
                bp TEXT,
                predio TEXT,
                it_asset_id INTEGER,
                video_rep_asset_id INTEGER,
                archived_at TEXT
            )
            """
        )
        cur.execute("PRAGMA table_info(bd_cadastros_retr_insp_arquivo)")
        cols = {row[1] for row in cur.fetchall()}
        if 'modelo' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN modelo TEXT")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN predio TEXT")
        if 'it_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN it_asset_id INTEGER")
            cols.add('it_asset_id')
        if 'video_rep_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN video_rep_asset_id INTEGER")
        if 'bp' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN bp TEXT")
        conn.commit()
    finally:
        conn.close()


def ensure_controle_atividades(connect=None):
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    conn = connect()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bd_inputdados_retrabalho (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT,
            part_number TEXT,
            part_name TEXT,
            modelo TEXT,
            marca TEXT,
            qtd TEXT,
            prob TEXT,
            tempo TEXT,
            code TEXT,
            colaborador TEXT,
            lote TEXT,
            lote_case TEXT,
            predio TEXT,
            selected_id TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bd_inputdados_inspecao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT,
            part_number TEXT,
            part_name TEXT,
            modelo TEXT,
            marca TEXT,
            qtd_ok TEXT,
            qtd_ng TEXT,
            qtd_ttl TEXT,
            tempo TEXT,
            prob TEXT,
            code TEXT,
            colaborador TEXT,
            lote TEXT,
            lote_case TEXT,
            predio TEXT,
            selected_id TEXT
        )
        """
    )
    _ensure_column(cur, 'bd_inputdados_retrabalho', 'modelo', 'TEXT')
    _ensure_column(cur, 'bd_inputdados_inspecao', 'modelo', 'TEXT')
    _ensure_column(cur, 'bd_inputdados_retrabalho', 'marca', 'TEXT')
    _ensure_column(cur, 'bd_inputdados_inspecao', 'marca', 'TEXT')
    conn.commit()
    _migrate_dates(conn, 'bd_inputdados_retrabalho')
    _migrate_dates(conn, 'bd_inputdados_inspecao')
    conn.close()


def ensure_relatorios_status(connect=None) -> None:
    connect = connect or (lambda: _db.get_conn('sqe'))
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS relatorios_status (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_pendencias(connect=None):
    """Garante o schema final de pendências com suporte a múltiplos tipos e itens."""
    connect = connect or (lambda: _db.get_conn('sqe'))
    conn = connect()
    try:
        cur = conn.cursor()
        # Se existir tabela com coluna antiga 'id', descarta para recriar no formato final
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='pendencias_sqe'")
        if cur.fetchone():
            cur.execute("PRAGMA table_info(pendencias_sqe)")
            cols = [r[1] for r in cur.fetchall()]
            if 'id' in cols:
                cur.execute("DROP TABLE pendencias_sqe")
        # Cria com o schema final
        cur.execute(
            "CREATE TABLE IF NOT EXISTS pendencias_sqe (\n"
            "  bqr TEXT PRIMARY KEY,\n"
            "  tipo_pendencia TEXT,\n"
            "  item_pendencia TEXT,\n"
            "  comentario TEXT,\n"
            "  colaborador TEXT,\n"
            "  status TEXT,\n"
            "  data_abertura TEXT,\n"
            "  data_fechamento TEXT\n"
            ")"
        )
        cur.execute("PRAGMA table_info(pendencias_sqe)")
        cols = {r[1] for r in cur.fetchall()}
        if 'item_pendencia' not in cols:
            cur.execute("ALTER TABLE pendencias_sqe ADD COLUMN item_pendencia TEXT")
        if 'pendencias_json' not in cols:
            cur.execute("ALTER TABLE pendencias_sqe ADD COLUMN pendencias_json TEXT")
        # Se porventura restou uma tabela temporária antiga, elimina
        cur.execute("DROP TABLE IF EXISTS pendencias_sqe_old")
        conn.commit()
    finally:
        conn.close()


def ensure_operational_assets(connect=None, storage_root=None) -> None:
    connect = connect or (lambda: _db.get_conn('sqe'))
    _db.init_sqe()
    try:
        if storage_root:
            os.makedirs(storage_root, exist_ok=True)
    except OSError:
        pass
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {ASSET_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                original_name TEXT NOT NULL DEFAULT '',
                stored_name TEXT NOT NULL DEFAULT '',
                relative_path TEXT NOT NULL DEFAULT '',
                mime_type TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL DEFAULT ''
            )
            '''
        )
        cur.execute(f'CREATE INDEX IF NOT EXISTS idx_{ASSET_TABLE}_kind ON {ASSET_TABLE}(kind)')
        cur.execute(f'CREATE INDEX IF NOT EXISTS idx_{ASSET_TABLE}_title ON {ASSET_TABLE}(title)')
        conn.commit()
    finally:
        conn.close()


# ----- Reclamacoes (ID CKD / sub-partes) -----
def _ddl_id_ckd(table_name: str) -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        id_ano INTEGER,
        ano INTEGER,
        data TEXT,
        colaborador TEXT,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        predio TEXT,
        descricao_problema TEXT,
        diferenca_okng TEXT,
        impacto TEXT,
        teste_aba TEXT,
        resultado_aba TEXT,
        contencao TEXT,
        reparo TEXT,
        titulo_concatenado TEXT,
        emitted_at TEXT
    );
    """


def _ddl_id_subpartes(table_name: str) -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        "BQR" TEXT NOT NULL,
        "part_number" TEXT,
        "part_name" TEXT,
        "Modelo" TEXT,
        "sub_number" TEXT,
        "sub_name" TEXT,
        "Qtd_Subparte" INTEGER,
        "Lote" TEXT,
        "Motivo" TEXT,
        "Data" TEXT,
        "Marca" TEXT,
        "Colaborador" TEXT,
        id_ano INTEGER,
        ano INTEGER,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT,
        emitted_at TEXT
    );
    """


def ensure_id_ckd_sequence(connect=None):
    """Mantém a tabela legada de controle de sequência por compatibilidade."""
    connect = connect or (lambda: _db.get_conn('sqe'))
    ddl = """
    CREATE TABLE IF NOT EXISTS id_ckd_sequence (
        ano INTEGER NOT NULL,
        prefix TEXT NOT NULL,
        last_seq INTEGER NOT NULL DEFAULT 0,
        last_id_ano INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT,
        PRIMARY KEY (ano, prefix)
    );
    """
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        conn.commit()
    finally:
        conn.close()


def ensure_all() -> None:
    """Cria/migra as tabelas do dominio SQE (o galpao/subpartes estao em schema_sqe_galpao)."""
    init_sqe()
    init_sqe_rotas()
    init_sqe_atendimento_linha()


def ensure_sob_demanda() -> None:
    """Criacao + migracao de dados (datas, descarte de formato antigo): fora do boot, como antes."""
    ensure_takttime()
    ensure_cadastro_retr_insp()
    ensure_cadastro_retr_insp_archive()
    ensure_relatorios_status()
    ensure_operational_assets()
    ensure_amostrais()
    ensure_input_retrabalho()
    ensure_input_inspecao()
    ensure_controle_atividades()
    ensure_pendencias()
    ensure_id_ckd_sequence()
