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

    Enquanto ele estiver vazio (banco ainda não migrado para dentro do projeto), continua usando o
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
    'audit_veicular': os.path.join(_DB_ROOT, 'audit_veicular', 'app.db'),   # módulo Auditoria (FAI)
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
    'observacao': 'TEXT',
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
    'status_peca': 'TEXT',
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
    # DDL em app/schema/schema_salvage.py (import tardio: o schema importa este modulo)
    from app.schema.schema_salvage import init_salvage as _impl
    return _impl()


# ----- FQE (JOB) -----

def init_fqe() -> None:
    # DDL em app/schema/schema_fqe.py (import tardio: o schema importa este modulo)
    from app.schema.schema_fqe import init_fqe as _impl
    return _impl()


# ----- Core (users) -----

def init_core():
    # DDL em app/schema/schema_core.py (import tardio: o schema importa este modulo)
    from app.schema.schema_core import init_core as _impl
    return _impl()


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
    requester_cargo: str = '',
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
                requester_cargo,
                request_reason,
                requested_at,
                status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDENTE')
            """,
            (user_id, username, requester_name, requester_setor, requester_cargo, reason, requested_at)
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
    # DDL em app/schema/schema_sqe.py (import tardio: o schema importa este modulo)
    from app.schema.schema_sqe import init_sqe as _impl
    return _impl()


def _alter_column_type(column_type: str) -> str:
    from app.schema.schema_sqe import _alter_column_type as _impl
    return _impl(column_type)


def init_sqe_rotas() -> None:
    # DDL em app/schema/schema_sqe.py (import tardio: o schema importa este modulo)
    from app.schema.schema_sqe import init_sqe_rotas as _impl
    return _impl()


def init_sqe_atendimento_linha() -> None:
    # DDL em app/schema/schema_sqe.py (import tardio: o schema importa este modulo)
    from app.schema.schema_sqe import init_sqe_atendimento_linha as _impl
    return _impl()
