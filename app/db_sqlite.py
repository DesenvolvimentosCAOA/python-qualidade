import os
import sqlite3
import threading
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash
from app.timezone_utils import brasilia_now, brasilia_timestamp

# Compute root paths similar to old __init__
_ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_DB_ROOT = os.path.join(_ROOT_DIR, 'dbfiles')
# Local antigo do banco de Nacionais (fora do projeto, por um caminho relativo com uma pasta a mais).
LEGACY_NACIONAIS_DB_PATH = os.path.join(os.path.dirname(_ROOT_DIR), 'dbfiles', 'nacionais', 'app.db')


def _nacionais_db_path() -> str:
    """Banco de Nacionais do projeto (dbfiles/nacionais/app.db).

    Enquanto ele estiver vazio (antes de scripts/migrate_nacionais_db.py --apply), continua usando o
    arquivo antigo, para nenhuma tela abrir sem dados se o serviço reiniciar antes da migração.
    QAPP_NACIONAIS_DB_PATH força um caminho (ex.: voltar ao antigo depois de migrar).
    """
    override = os.environ.get('QAPP_NACIONAIS_DB_PATH')
    if override:
        return override
    project = os.path.join(_DB_ROOT, 'nacionais', 'app.db')

    def has_data(path):
        try:
            return os.path.getsize(path) > 0
        except OSError:
            return False

    if not has_data(project) and has_data(LEGACY_NACIONAIS_DB_PATH):
        return LEGACY_NACIONAIS_DB_PATH
    return project


_BINDS = {
    'sqe': os.path.join(_DB_ROOT, 'sqe', 'app.db'),
    'fqe': os.path.join(_DB_ROOT, 'fqe', 'app.db'),
    'salvage': os.path.join(_DB_ROOT, 'salvage', 'app.db'),
    'logistica': os.path.join(_DB_ROOT, 'logistica', 'app.db'),
    'financeiro': os.path.join(_DB_ROOT, 'financeiro', 'app.db'),
    'body_shop': os.path.join(_DB_ROOT, 'body_shop', 'app.db'),
    'core': os.path.join(_DB_ROOT, 'core', 'app.db'),
    'banco_dados': os.path.join(_DB_ROOT, 'banco_dados', 'app.db'),
    # Nacionais (Job Allotment, triagem e RNC/AQ): ver _nacionais_db_path().
    'nacionais': _nacionais_db_path(),
}
_SCHEMA_LOCKS = {bind: threading.RLock() for bind in _BINDS}
FQE_JOB_TABLES = (
    'job_fqe_master',
    'job_fqe_t1e_24lphev',
    'job_fqe_t18_fl4phev',
    'job_fqe_m1d_cbu',
    'job_fqe_avatr_cbu',
    'job_fqe_c655_phev',
)
FQE_JOB_COLUMNS = {
    'part_number': 'TEXT',
    'part_name': 'TEXT',
    'part_name_eng': 'TEXT',
    'qtd_carro': 'INTEGER',
    'carro': 'TEXT',
    'versao': 'TEXT',
    'marca': 'TEXT',
}
FQE_CBU_REQUEST_COLUMNS = {
    'part_number': 'TEXT',
    'part_name': 'TEXT',
    'part_name_eng': 'TEXT',
    'quantidade': 'INTEGER',
    'versao': 'TEXT',
    'model_cbu': 'TEXT',
    'vin_cbu': 'TEXT',
    'pedido_no': 'TEXT',
    'nota_fiscal': 'TEXT',
    'descricao_problema': 'TEXT',
    'status_pedido': 'TEXT',
    'data_solicitacao': 'TEXT',
    'data_chegada_pedido': 'TEXT',
    'observação': 'TEXT',
}
FQE_CBU_STOCK_COLUMNS = {
    'id_cbu': 'TEXT PRIMARY KEY',
    'part_number': 'TEXT NOT NULL',
    'part_name': 'TEXT',
    'qtd': 'INTEGER NOT NULL DEFAULT 0',
    'data_entrada': 'TEXT',
    'endereco': 'TEXT',
    'observacao': 'TEXT',
}
FQE_CBU_MOVEMENT_COLUMNS = {
    'id_cbu': 'TEXT NOT NULL',
    'tipo': 'TEXT NOT NULL',
    'motivo': 'TEXT',
    'quantidade': 'INTEGER NOT NULL DEFAULT 0',
    'carro': 'TEXT',
    'modelo': 'TEXT',
    'part_number': 'TEXT',
    'part_name': 'TEXT',
    'endereco': 'TEXT',
    'endereco_origem': 'TEXT',
    'endereco_destino': 'TEXT',
    'observacao': 'TEXT',
    'data_movimentacao': 'TEXT',
    'usuario': 'TEXT',
}
FQE_CBU_LOCATION_COLUMNS = {
    'id_cbu': 'TEXT NOT NULL',
    'endereco': "TEXT NOT NULL DEFAULT ''",
    'quantidade': 'INTEGER NOT NULL DEFAULT 0',
    'atualizado_em': 'TEXT',
}
SALVAGE_TABLES = ('bd_svg_arquivo', 'bd_svg_registros')
SALVAGE_COLUMNS = {
    'bqr': 'TEXT',
    'part_numer': 'TEXT',
    'Part_name': 'TEXT',
    'predio_origem': 'TEXT',
    'modelo': 'TEXT',
    'data': 'TEXT',
    'quantidade': 'INTEGER',
    'defeito': 'TEXT',
    'status_peça': 'TEXT',
    'reparo': 'TEXT',
    'tipo_reparo': 'TEXT',
    'subcomponente': 'TEXT',
    'eficiencia_reparo': 'REAL',
    'validacao_final': 'TEXT',
    'data_validacao': 'TEXT',
    'destino_final': 'TEXT',
    'id_svg': 'TEXT',
    'marca': 'TEXT',
    'carro': 'TEXT',
    'versao': 'TEXT',
    'foto_etiqueta': 'TEXT',
    'foto_peca': 'TEXT',
    'created_by': 'TEXT',
    'cancelado_em': 'TEXT',
    'cancelado_por': 'TEXT',
    # Fluxo do esboço: ID -> Validação 1 (reparo) -> Validação 2 (final). Colunas acrescentadas ao fim
    # (ALTER TABLE ADD) para não reordenar tabelas já preenchidas.
    'colaborador': 'TEXT',
    'foto_reparo': 'TEXT',
    'validacao1_em': 'TEXT',
    'validacao1_por': 'TEXT',
    'quantidade_recuperada': 'INTEGER',
    'validacao2_em': 'TEXT',
    'validacao2_por': 'TEXT',
}
# SQE > Rotas: cadastro das rotas de inspeção/retrabalho e execuções por turno.
SQE_ROTAS_REGISTRO_TABLE = 'bd_rotas_registro_sqe'
SQE_ROTAS_REGISTRO_COLUMNS = {
    'id_rota': 'TEXT PRIMARY KEY',
    'part_number': 'TEXT',
    'part_name': 'TEXT',
    'modelo': 'TEXT',
    'descricao': 'TEXT',
    'predio': 'TEXT',
    # Rota arquivada continua no histórico, mas não aparece no Lançamento.
    'arquivada': 'INTEGER NOT NULL DEFAULT 0',
    'arquivada_em': 'TEXT',
    'arquivada_por': 'TEXT',
}
SQE_ROTAS_ATIVIDADES_TABLE = 'bd_rotas_atividades_sqe'
SQE_ROTAS_ATIVIDADES_COLUMNS = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    'id_rota': 'TEXT NOT NULL',
    'turno': 'TEXT',
    'part_number': 'TEXT',
    'part_name': 'TEXT',
    'modelo': 'TEXT',
    'descricao': 'TEXT',
    'local': 'TEXT',
    'predio': 'TEXT',
    'data': 'TEXT',
    'data_inicio': 'TEXT',
    'data_fim': 'TEXT',
    'status': 'TEXT',
    'qtd_ok': 'INTEGER NOT NULL DEFAULT 0',
    'qtd_ng': 'INTEGER NOT NULL DEFAULT 0',
    'observacao': 'TEXT',
    'colaborador': 'TEXT',
    # Horas decimais entre data_inicio e data_fim, gravadas no encerramento.
    'tempo_gasto': 'REAL',
    # Login (session username) de quem iniciou: identifica as rotas em andamento do colaborador.
    'usuario': 'TEXT',
}
# SQE > Lançamento > Atendimento a Linha: chamados da linha atendidos pelo inspetor.
SQE_ATENDIMENTO_LINHA_TABLE = 'bd_atendimento_linha'
SQE_ATENDIMENTO_LINHA_COLUMNS = {
    'id': 'INTEGER PRIMARY KEY AUTOINCREMENT',
    # Preenchidos pelo servidor (sessão e relógio de Brasília), nunca pelo formulário.
    'colaborador': 'TEXT',
    'data': 'TEXT',  # YYYY-MM-DD HH:MM:SS
    'predio': 'TEXT',
    'nome_solicitante': 'TEXT',
    'peca_inspecionada': 'TEXT',
    'resultado_inspecao': 'TEXT',
    # Tempo gasto em MINUTOS (bd_rotas_atividades_sqe.tempo_gasto está em horas).
    'tempo_gasto_min': 'REAL',
    'usuario': 'TEXT',
}


def ensure_dirs():
    for name, path in _BINDS.items():
        os.makedirs(os.path.dirname(path), exist_ok=True)


def get_db_path(bind: str) -> str:
    ensure_dirs()
    return _BINDS[bind]


def get_conn(bind: str) -> sqlite3.Connection:
    path = get_db_path(bind)
    conn = sqlite3.connect(path, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    # O ambiente gerenciado pode bloquear a exclusao de arquivos temporarios.
    # PERSIST evita o erro de I/O do SQLite ao tentar remover o *-journal no commit.
    conn.execute('PRAGMA journal_mode = PERSIST')
    conn.row_factory = sqlite3.Row
    return conn


def get_schema_lock(bind: str) -> threading.RLock:
    return _SCHEMA_LOCKS[bind]


# ----- Salvage -----

def init_salvage() -> None:
    with get_schema_lock('salvage'):
        conn = get_conn('salvage')
        try:
            cur = conn.cursor()
            column_sql = ', '.join(
                f'"{name}" {column_type}'
                for name, column_type in SALVAGE_COLUMNS.items()
            )
            for table_name in SALVAGE_TABLES:
                existing_info = cur.execute(f'PRAGMA table_info("{table_name}")').fetchall()
                existing_names = [str(row[1]).lower() for row in existing_info]
                if (existing_info and 'defeito' not in existing_names
                        and cur.execute(f'SELECT 1 FROM "{table_name}" LIMIT 1').fetchone() is None):
                    cur.execute(f'DROP TABLE "{table_name}"')
                cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_sql})')
                existing = {
                    str(row[1]).lower()
                    for row in cur.execute(f'PRAGMA table_info("{table_name}")')
                }
                for name, column_type in SALVAGE_COLUMNS.items():
                    if name.lower() not in existing:
                        cur.execute(
                            f'ALTER TABLE "{table_name}" ADD COLUMN "{name}" {column_type}'
                        )
                cur.execute(
                    f'CREATE UNIQUE INDEX IF NOT EXISTS "idx_{table_name}_id_svg" '
                    f'ON "{table_name}" ("id_svg")'
                )
            cur.execute(
                'CREATE TABLE IF NOT EXISTS bd_svg_sequence '
                '(ano INTEGER PRIMARY KEY, ultimo_numero INTEGER NOT NULL)'
            )
            cur.execute(
                'CREATE TABLE IF NOT EXISTS bd_svg_reusable_ids '
                '(ano INTEGER NOT NULL, numero INTEGER NOT NULL, liberado_em TEXT NOT NULL, '
                'PRIMARY KEY (ano, numero))'
            )
            conn.commit()
        finally:
            conn.close()


# ----- FQE (JOB) -----

def init_fqe() -> None:
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in FQE_JOB_COLUMNS.items()
        )
        for table_name in FQE_JOB_TABLES:
            cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_sql})')
            cur.execute(f'PRAGMA table_info("{table_name}")')
            existing_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
            for column_name, column_type in FQE_JOB_COLUMNS.items():
                if column_name.lower() not in existing_columns:
                    cur.execute(
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN "{column_name}" {column_type}'
                    )
        request_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in FQE_CBU_REQUEST_COLUMNS.items()
        )
        cur.execute(f'CREATE TABLE IF NOT EXISTS solicitacao_pecas_cbu ({request_column_sql})')
        cur.execute('PRAGMA table_info("solicitacao_pecas_cbu")')
        existing_request_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in FQE_CBU_REQUEST_COLUMNS.items():
            if column_name.lower() not in existing_request_columns:
                cur.execute(
                    f'ALTER TABLE "solicitacao_pecas_cbu" '
                    f'ADD COLUMN "{column_name}" {column_type}'
                )
        # Complete legacy requests that were saved before the CBU model existed.
        # Versions are normalized so historical labels with spaces, hyphens or
        # underscores receive the same model as new requests.
        normalized_version = (
            "UPPER(REPLACE(REPLACE(REPLACE(TRIM(COALESCE(versao, '')), ' ', ''), '_', ''), '-', ''))"
        )
        cur.execute(
            f'''
            UPDATE solicitacao_pecas_cbu
               SET model_cbu = CASE {normalized_version}
                   WHEN 'T18FL4PHEV' THEN 'Tiggo 8 PHEV'
                   WHEN 'T1E24LPHEV' THEN 'Tiggo 7 PHEV'
                   WHEN 'M1D' THEN 'M1D'
                   ELSE model_cbu
               END
             WHERE {normalized_version} IN ('T18FL4PHEV', 'T1E24LPHEV', 'M1D')
               AND TRIM(COALESCE(model_cbu, '')) IN ('', '-')
            '''
        )
        cur.execute(
            '''
            CREATE INDEX IF NOT EXISTS idx_solicitacao_pecas_cbu_versao
            ON solicitacao_pecas_cbu (versao)
            '''
        )
        cur.execute(
            '''
            CREATE INDEX IF NOT EXISTS idx_solicitacao_pecas_cbu_vin
            ON solicitacao_pecas_cbu (vin_cbu)
            '''
        )

        stock_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in FQE_CBU_STOCK_COLUMNS.items()
        )
        cur.execute(f'CREATE TABLE IF NOT EXISTS bd_estoque_cbus ({stock_column_sql})')
        cur.execute('PRAGMA table_info("bd_estoque_cbus")')
        existing_stock_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in FQE_CBU_STOCK_COLUMNS.items():
            if column_name.lower() not in existing_stock_columns:
                safe_type = column_type.replace(' PRIMARY KEY', '').replace(' NOT NULL', '')
                cur.execute(
                    'ALTER TABLE "bd_estoque_cbus" '
                    f'ADD COLUMN "{column_name}" {safe_type}'
                )

        movement_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in FQE_CBU_MOVEMENT_COLUMNS.items()
        )
        cur.execute(
            'CREATE TABLE IF NOT EXISTS bd_estoque_cbus_movimentacoes '
            f'(movimento_id INTEGER PRIMARY KEY AUTOINCREMENT, {movement_column_sql})'
        )
        cur.execute('PRAGMA table_info("bd_estoque_cbus_movimentacoes")')
        existing_movement_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in FQE_CBU_MOVEMENT_COLUMNS.items():
            if column_name.lower() not in existing_movement_columns:
                safe_type = column_type.replace(' PRIMARY KEY', '').replace(' NOT NULL', '')
                cur.execute(
                    'ALTER TABLE "bd_estoque_cbus_movimentacoes" '
                    f'ADD COLUMN "{column_name}" {safe_type}'
                )

        location_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in FQE_CBU_LOCATION_COLUMNS.items()
        )
        cur.execute(
            'CREATE TABLE IF NOT EXISTS bd_estoque_cbus_enderecos '
            f'(localizacao_id INTEGER PRIMARY KEY AUTOINCREMENT, {location_column_sql})'
        )
        cur.execute('PRAGMA table_info("bd_estoque_cbus_enderecos")')
        existing_location_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in FQE_CBU_LOCATION_COLUMNS.items():
            if column_name.lower() not in existing_location_columns:
                safe_type = column_type.replace(' PRIMARY KEY', '').replace(' NOT NULL', '')
                cur.execute(
                    'ALTER TABLE "bd_estoque_cbus_enderecos" '
                    f'ADD COLUMN "{column_name}" {safe_type}'
                )
        cur.execute(
            'CREATE UNIQUE INDEX IF NOT EXISTS idx_bd_estoque_cbus_id '
            'ON bd_estoque_cbus (id_cbu)'
        )
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_bd_estoque_cbus_part_number '
            'ON bd_estoque_cbus (part_number)'
        )
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_bd_estoque_cbus_mov_id '
            'ON bd_estoque_cbus_movimentacoes (id_cbu, movimento_id)'
        )
        cur.execute(
            'CREATE UNIQUE INDEX IF NOT EXISTS idx_bd_estoque_cbus_endereco '
            'ON bd_estoque_cbus_enderecos (id_cbu, endereco COLLATE NOCASE)'
        )
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_bd_estoque_cbus_endereco_busca '
            'ON bd_estoque_cbus_enderecos (endereco COLLATE NOCASE)'
        )
        cur.execute(
            '''
            INSERT INTO bd_estoque_cbus_enderecos
                (id_cbu, endereco, quantidade, atualizado_em)
            SELECT s.id_cbu, UPPER(TRIM(COALESCE(s.endereco, ''))),
                   COALESCE(s.qtd, 0), datetime('now', 'localtime')
              FROM bd_estoque_cbus s
             WHERE COALESCE(s.qtd, 0) > 0
               AND NOT EXISTS (
                   SELECT 1
                     FROM bd_estoque_cbus_enderecos l
                    WHERE l.id_cbu = s.id_cbu
               )
            '''
        )
        conn.commit()
    finally:
        conn.close()


# ----- Core (users) -----

def init_core():
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
        """
    )
    # Password reset tokens table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_resets_user_id ON password_resets(user_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_resets_token ON password_resets(token)")
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            protocol_code TEXT UNIQUE,
            requester_user_id INTEGER NOT NULL,
            requester_username TEXT NOT NULL,
            requester_name TEXT,
            requester_setor TEXT,
            requester_nivel TEXT,
            request_reason TEXT,
            status TEXT NOT NULL DEFAULT 'PENDENTE',
            decision_type TEXT,
            decision_notes TEXT,
            decided_by_user_id INTEGER,
            decided_by_username TEXT,
            requested_at TEXT DEFAULT (datetime('now')),
            decided_at TEXT,
            reset_token TEXT,
            reset_expires_at TEXT,
            reset_used_at TEXT,
            FOREIGN KEY(requester_user_id) REFERENCES users(id)
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_reset_requests_status ON password_reset_requests(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_reset_requests_requester ON password_reset_requests(requester_user_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_reset_requests_token ON password_reset_requests(reset_token)")
    cur.execute("PRAGMA table_info(password_reset_requests)")
    existing_request_cols = {row[1] for row in cur.fetchall()}
    request_columns = {
        'protocol_code': 'TEXT',
        'requester_name': 'TEXT',
        'requester_setor': 'TEXT',
        'requester_nivel': 'TEXT',
        'request_reason': 'TEXT',
        'status': 'TEXT',
        'decision_type': 'TEXT',
        'decision_notes': 'TEXT',
        'decided_by_user_id': 'INTEGER',
        'decided_by_username': 'TEXT',
        'requested_at': 'TEXT',
        'decided_at': 'TEXT',
        'reset_token': 'TEXT',
        'reset_expires_at': 'TEXT',
        'reset_used_at': 'TEXT',
    }
    for column_name, column_def in request_columns.items():
        if column_name not in existing_request_cols:
            cur.execute(f"ALTER TABLE password_reset_requests ADD COLUMN {column_name} {column_def}")
    # Bootstrap is explicit; never recreate accounts with a public password.
    from .auth_security import migrate_credentials, password_error
    bootstrap_password = os.environ.get('QAPP_BOOTSTRAP_ADMIN_PASSWORD')
    cur.execute("SELECT id FROM users WHERE username = ?", ('0000000',))
    if cur.fetchone() is None and bootstrap_password:
        if password_error(bootstrap_password):
            conn.close()
            raise RuntimeError('QAPP_BOOTSTRAP_ADMIN_PASSWORD deve ter pelo menos 12 caracteres.')
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ('0000000', generate_password_hash(bootstrap_password)),
        )
    migrate_credentials(conn)
    conn.commit()
    conn.close()


def get_user_by_username(username: str):
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute("SELECT id, username, password_hash, password_reset_required FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int):
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute("SELECT id, username, password_hash, password_reset_required FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def update_user_password(user_id: int, new_hash: str, *, temporary: bool = False) -> None:
    from .auth_security import is_legacy_hash
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute("UPDATE users SET password_hash = ?, password_reset_required = ?, password_reviewed_hash = ? WHERE id = ?", (new_hash, int(temporary or is_legacy_hash(new_hash)), new_hash, user_id))
    conn.commit()
    conn.close()


def create_password_reset(user_id: int, token: str, expires_at_iso: str) -> None:
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO password_resets (user_id, token, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (user_id, token, expires_at_iso, brasilia_timestamp())
    )
    conn.commit()
    conn.close()


def get_reset_by_token(token: str):
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute(
        "SELECT id, user_id, token, expires_at, used_at, created_at FROM password_resets WHERE token = ?",
        (token,)
    )
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def mark_reset_used(token: str) -> None:
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute(
        "UPDATE password_resets SET used_at = ? WHERE token = ?",
        (brasilia_timestamp(), token)
    )
    conn.commit()
    conn.close()


def get_open_password_reset_request_for_user(user_id: int):
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute(
        """
        SELECT *
          FROM password_reset_requests
         WHERE requester_user_id = ?
           AND status IN ('PENDENTE', 'LINK_GERADO')
           AND COALESCE(reset_used_at, '') = ''
           AND (status = 'PENDENTE' OR julianday(reset_expires_at) > julianday(?))
         ORDER BY requested_at DESC, id DESC
         LIMIT 1
        """,
        (user_id, brasilia_now().isoformat())
    )
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def create_password_reset_request(
    user_id: int,
    username: str,
    requester_name: str = '',
    requester_setor: str = '',
    requester_nivel: str = '',
    reason: str = '',
):
    existing = get_open_password_reset_request_for_user(user_id)
    if existing:
        return existing

    conn = get_conn('core')
    try:
        cur = conn.cursor()
        requested_at = brasilia_timestamp()
        cur.execute(
            """
            INSERT INTO password_reset_requests (
                requester_user_id,
                requester_username,
                requester_name,
                requester_setor,
                requester_nivel,
                request_reason,
                requested_at,
                status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDENTE')
            """,
            (user_id, username, requester_name, requester_setor, requester_nivel, reason, requested_at)
        )
        request_id = cur.lastrowid
        protocol_code = f"RST-{brasilia_now():%Y%m%d}-{int(request_id):05d}"
        cur.execute(
            "UPDATE password_reset_requests SET protocol_code = ? WHERE id = ?",
            (protocol_code, request_id),
        )
        conn.commit()
        cur.execute("SELECT * FROM password_reset_requests WHERE id = ?", (request_id,))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_password_reset_request(request_id: int):
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute("SELECT * FROM password_reset_requests WHERE id = ?", (request_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def list_password_reset_requests(status: str | None = None, limit: int = 120):
    conn = get_conn('core')
    try:
        cur = conn.cursor()
        params = []
        where_clause = ''
        status_norm = (status or '').strip().upper()
        if status_norm == 'OPEN':
            where_clause = "WHERE status IN ('PENDENTE', 'LINK_GERADO')"
        elif status_norm == 'CLOSED':
            where_clause = "WHERE status NOT IN ('PENDENTE', 'LINK_GERADO')"
        elif status_norm:
            where_clause = "WHERE status = ?"
            params.append(status_norm)
        params.append(max(1, int(limit or 120)))
        cur.execute(
            f"""
            SELECT *
              FROM password_reset_requests
              {where_clause}
             ORDER BY
                CASE status
                    WHEN 'PENDENTE' THEN 0
                    WHEN 'LINK_GERADO' THEN 1
                    ELSE 2
                END,
                requested_at DESC,
                id DESC
             LIMIT ?
            """,
            params,
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def page_password_reset_requests(*, scope='open', q='', status='', page=1, per_page=20):
    """Paginate the queue and count the entire history without exposing every token."""
    page = max(1, int(page))
    per_page = max(1, min(100, int(per_page)))
    clauses, params = [], []
    if scope == 'open':
        clauses.append("status IN ('PENDENTE', 'LINK_GERADO')")
    elif scope == 'closed':
        clauses.append("status NOT IN ('PENDENTE', 'LINK_GERADO')")
    if status:
        clauses.append('status = ?')
        params.append(status.upper())
    if q:
        clauses.append("(instr(lower(coalesce(protocol_code,'')), lower(?)) > 0 OR instr(lower(coalesce(requester_name,'')), lower(?)) > 0 OR instr(lower(coalesce(requester_username,'')), lower(?)) > 0 OR instr(lower(coalesce(requester_setor,'')), lower(?)) > 0)")
        params.extend([q] * 4)
    where = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
    conn = get_conn('core')
    try:
        counts = {row['status']: row['n'] for row in conn.execute('SELECT status, count(*) AS n FROM password_reset_requests GROUP BY status')}
        summary = {'total': sum(counts.values())}
        for key, value in [('pending', 'PENDENTE'), ('link_generated', 'LINK_GERADO'), ('default_reset', 'RESETADO_PADRAO'), ('denied', 'NEGADO'), ('completed', 'CONCLUIDO')]:
            summary[key] = counts.get(value, 0)
        total = conn.execute(f'SELECT count(*) FROM password_reset_requests {where}', params).fetchone()[0]
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        rows = conn.execute(f"SELECT * FROM password_reset_requests {where} ORDER BY CASE status WHEN 'PENDENTE' THEN 0 WHEN 'LINK_GERADO' THEN 1 ELSE 2 END, requested_at DESC, id DESC LIMIT ? OFFSET ?", [*params, per_page, (page - 1) * per_page])
        return dict(items=[dict(row) for row in rows], summary=summary, total=total, page=page, pages=pages, per_page=per_page)
    finally:
        conn.close()


def update_password_reset_request_decision(
    request_id: int,
    *,
    status: str,
    decision_type: str,
    approver_user_id: int | None,
    approver_username: str,
    notes: str = '',
    reset_token: str | None = None,
    reset_expires_at: str | None = None,
) -> None:
    conn = get_conn('core')
    try:
        cur = conn.cursor()
        decided_at = brasilia_timestamp()
        cur.execute(
            """
            UPDATE password_reset_requests
               SET status = ?,
                   decision_type = ?,
                   decision_notes = ?,
                   decided_by_user_id = ?,
                   decided_by_username = ?,
                   decided_at = ?,
                   reset_token = ?,
                   reset_expires_at = ?,
                   reset_used_at = CASE WHEN ? IS NULL OR ? = '' THEN reset_used_at ELSE NULL END
             WHERE id = ?
            """,
            (
                status,
                decision_type,
                notes,
                approver_user_id,
                approver_username,
                decided_at,
                reset_token,
                reset_expires_at,
                reset_token,
                reset_token,
                request_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def mark_password_reset_request_token_used(token: str) -> None:
    conn = get_conn('core')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE password_reset_requests
               SET reset_used_at = ?,
                   status = 'CONCLUIDO'
             WHERE reset_token = ?
            """,
            (brasilia_timestamp(), token),
        )
        conn.commit()
    finally:
        conn.close()


# ----- SQE (reclamacoes) -----

def init_sqe():
    conn = get_conn('sqe')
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
    with get_schema_lock('sqe'):
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            for table_name, columns in (
                (SQE_ROTAS_REGISTRO_TABLE, SQE_ROTAS_REGISTRO_COLUMNS),
                (SQE_ROTAS_ATIVIDADES_TABLE, SQE_ROTAS_ATIVIDADES_COLUMNS),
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
                f'CREATE INDEX IF NOT EXISTS "idx_{SQE_ROTAS_ATIVIDADES_TABLE}_id_rota" '
                f'ON "{SQE_ROTAS_ATIVIDADES_TABLE}" ("id_rota")'
            )
            cur.execute(
                f'CREATE INDEX IF NOT EXISTS "idx_{SQE_ROTAS_ATIVIDADES_TABLE}_data" '
                f'ON "{SQE_ROTAS_ATIVIDADES_TABLE}" ("data")'
            )
            cur.execute(
                f'CREATE INDEX IF NOT EXISTS "idx_{SQE_ROTAS_ATIVIDADES_TABLE}_usuario_fim" '
                f'ON "{SQE_ROTAS_ATIVIDADES_TABLE}" ("usuario", "data_fim")'
            )
            conn.commit()
        finally:
            conn.close()


def init_sqe_atendimento_linha() -> None:
    with get_schema_lock('sqe'):
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            table_name, columns = SQE_ATENDIMENTO_LINHA_TABLE, SQE_ATENDIMENTO_LINHA_COLUMNS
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
