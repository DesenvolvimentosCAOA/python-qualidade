"""Regras de negocio de sqe > subpartes > base (sem HTTP).

Usado pelas rotas em app/routes/sqe/subpartes/base.py; pode ser testado sem Flask."""
from __future__ import annotations

import re

from app.common.capacidades import PEDIDOS_SUBPARTES, pode
from app.timezone_utils import brasilia_timestamp
from app.schema.schema_sqe_galpao import TABELA_SUBPARTES, TABELA_SUBPARTES_ESTOQUE, TABELA_SUBPARTES_MOVIMENTACAO, TABELA_SUBPARTES_PEDIDOS, MOVIMENTACAO_COLUMNS
from app.schema import schema_sqe_galpao as _schema_sqe_galpao
from app.common.sql import quote_identifier as _quote_identifier


BRAND_LABELS = {
    'chery': 'Chery',
    'changan': 'Changan',
    'hyundai': 'Hyundai',
}

BRAND_BY_LABEL = {
    'chery': 'chery',
    'changan': 'changan',
    'hyundai': 'hyundai',
}

# Pedidos que reservam saldo até a entrega: a reserva é a quantidade ainda não entregue.
PEDIDO_STATUS_RESERVA = {
    'PENDENTE',
    'AGUARDANDO_ESTOQUE',
    'APROVADO',
}


def _brand_label(value: str) -> str:
    return BRAND_LABELS.get(value, str(value or '').title())


def _normalize_level_token(value: object) -> str:
    token = _normalize_text(value).lower()
    token = token.translate(str.maketrans('áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc'))
    return token.replace(' ', '').replace('_', '').replace('-', '')


def _can_view_all_pedidos(profile: dict) -> bool:
    """Regra especial da matriz de acessos (Usuários › Acessos › Regras especiais): ver e atender todos os pedidos."""
    return pode(profile, PEDIDOS_SUBPARTES)


def _can_manage_pedidos(profile: dict) -> bool:
    return _can_view_all_pedidos(profile)


def _pedido_history_append(existing: str, collaborator: str, action: str, note: str = '') -> str:
    base = _normalize_text(existing)
    suffix = f' ({_normalize_text(note)})' if _normalize_text(note) else ''
    line = f'{brasilia_timestamp()} - {collaborator}: {action}{suffix}'
    if not base:
        return line
    return f'{base}\n{line}'


def _ensure_table(cur, table_name: str, columns: dict[str, str]) -> None:
    _schema_sqe_galpao._ensure_table(cur, table_name, columns)


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _normalize_brand_key(value: object) -> str:
    token = _normalize_text(value).lower()
    return token if token in BRAND_LABELS else ''


def _brand_key_from_any(value: object) -> str:
    key = _normalize_brand_key(value)
    if key:
        return key
    token = _normalize_text(value).lower()
    return BRAND_BY_LABEL.get(token, '')


def _friendly_model(model_key: str) -> str:
    mk = _normalize_text(model_key).lower().replace(' ', '')
    if mk.startswith('tiggo'):
        suffix = mk.replace('tiggo', '', 1)
        if suffix.isdigit():
            return f'Tiggo {int(suffix)}'
    if mk in {'s202', 'c928', 'c655', 'hr'}:
        return mk.upper()
    if mk == 'tucson':
        return 'New Tucson'
    return model_key.upper() if model_key else ''


def _friendly_version(version_key: str) -> str:
    return _normalize_text(version_key).replace('_', ' ')


def _parse_version_table(name: str):
    table_name = _normalize_text(name)
    if not table_name.startswith('job_'):
        return None
    if table_name.startswith('job_nc_') or table_name.endswith('_nc'):
        return None
    parts = table_name.split('_')
    if len(parts) < 4:
        return None
    brand = parts[1].lower()
    model = parts[2].lower()
    version = '_'.join(parts[3:]).strip()
    if not version:
        return None
    return brand, model, version


def _build_table_name(brand_key: str, model_key: str, version_key: str) -> str:
    return f'job_{brand_key}_{model_key}_{version_key}'


def _safe_token(value: object) -> str:
    text = _normalize_text(value)
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', text)
    return text.strip('-._').upper()


def _safe_file_stem(value: object) -> str:
    text = _normalize_text(value)
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', text)
    text = text.strip('-._')
    return text or 'arquivo'


def _next_sequential_sub_number(cur, part_number: str) -> str:
    base = _safe_token(part_number)
    cur.execute(
        f'SELECT sub_number FROM {TABELA_SUBPARTES} WHERE UPPER(COALESCE(sub_number, "")) LIKE UPPER(?)',
        (f'{base}-%',),
    )
    max_seq = 0
    pattern = re.compile(rf'^{re.escape(base)}-(\d+)$', re.IGNORECASE)
    for row in (cur.fetchall() or []):
        current = _normalize_text(row[0] if not isinstance(row, dict) else row.get('sub_number'))
        match = pattern.match(current)
        if not match:
            continue
        try:
            max_seq = max(max_seq, int(match.group(1)))
        except ValueError:
            continue
    return f'{base}-{max_seq + 1}'


def _subpartes_bqr_date_expr(alias: str = 's') -> str:
    return (
        f"CASE "
        f"WHEN COALESCE({alias}.\"Data\", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
        f"THEN substr({alias}.\"Data\", 7, 4) || '-' || substr({alias}.\"Data\", 4, 2) || '-' || substr({alias}.\"Data\", 1, 2) "
        f"WHEN COALESCE({alias}.\"Data\", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
        f"THEN substr({alias}.\"Data\", 1, 10) "
        f"ELSE '' END"
    )


def _subpartes_bqr_filters(args) -> tuple[str, list]:
    where: list[str] = []
    params: list = []
    search = _normalize_text(args.get('q'))
    brand = _normalize_text(args.get('marca'))
    model = _normalize_text(args.get('modelo'))
    status = _normalize_text(args.get('status')).upper()
    pendencia = _normalize_text(args.get('pendencia')).upper()
    year = _safe_int(args.get('ano'), 0)
    date_from = _normalize_text(args.get('data_inicial'))
    date_to = _normalize_text(args.get('data_final'))

    if search:
        like = f'%{search}%'
        where.append(
            '('
            'UPPER(COALESCE(s."BQR", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."part_number", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."part_name", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."sub_number", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."sub_name", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Lote", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Motivo", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Colaborador", "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like] * 8)
    if brand:
        where.append('UPPER(TRIM(COALESCE(s."Marca", ""))) = UPPER(?)')
        params.append(brand)
    if model:
        where.append('UPPER(TRIM(COALESCE(s."Modelo", ""))) = UPPER(?)')
        params.append(model)
    if status:
        where.append("UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) = ?")
        params.append(status)
    if year:
        where.append('COALESCE(s.ano, 0) = ?')
        params.append(year)
    if pendencia == 'ABERTA':
        where.append("COALESCE(p.pendencia_status, '') = 'ABERTA'")
    elif pendencia == 'SEM_PENDENCIA':
        where.append("COALESCE(p.pendencia_status, '') <> 'ABERTA'")
    if date_from:
        where.append(f'{_subpartes_bqr_date_expr()} >= ?')
        params.append(date_from)
    if date_to:
        where.append(f'{_subpartes_bqr_date_expr()} <= ?')
        params.append(date_to)

    return (f"WHERE {' AND '.join(where)}" if where else ''), params


def _subpartes_bqr_query_parts(args) -> tuple[str, str, list]:
    where_sql, params = _subpartes_bqr_filters(args)
    join_sql = '''
        LEFT JOIN (
            SELECT bqr,
                   CASE
                       WHEN SUM(CASE WHEN UPPER(COALESCE(status, '')) = 'ABERTA' THEN 1 ELSE 0 END) > 0
                       THEN 'ABERTA'
                       WHEN COUNT(1) > 0 THEN 'FECHADA'
                       ELSE ''
                   END AS pendencia_status,
                   MAX(COALESCE(tipo_pendencia, '')) AS tipo_pendencia,
                   MAX(COALESCE(item_pendencia, '')) AS item_pendencia
              FROM pendencias_sqe
             GROUP BY bqr
        ) p ON p.bqr = s."BQR"
    '''
    return join_sql, where_sql, params


def _safe_int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _pedido_status_sql(column: str = 'status') -> str:
    return f"UPPER(COALESCE(NULLIF(TRIM({column}), ''), 'PENDENTE'))"


def _status_list_sql(statuses) -> str:
    return ', '.join(f"'{status}'" for status in sorted(statuses))


def _key_sql(column: str) -> str:
    return f"UPPER(TRIM(COALESCE({column}, '')))"


def _reserved_qty(cur, part_number: str, sub_number: str, exclude_pedido_id: int | None = None) -> int:
    """Quantidade ainda não entregue de pedidos que reservam saldo (chave: part number + sub number)."""
    params: list = [_normalize_text(part_number), _normalize_text(sub_number)]
    exclude_sql = ''
    if exclude_pedido_id:
        exclude_sql = 'AND rowid <> ?'
        params.append(int(exclude_pedido_id))
    cur.execute(
        f'''
        SELECT COALESCE(SUM(MAX(COALESCE(quantidade, 0) - COALESCE(qtd_entregue, 0), 0)), 0) AS reservado
        FROM {TABELA_SUBPARTES_PEDIDOS}
        WHERE {_key_sql('part_number')} = UPPER(TRIM(?)) AND {_key_sql('sub_number')} = UPPER(TRIM(?))
          AND {_pedido_status_sql()} IN ({_status_list_sql(PEDIDO_STATUS_RESERVA)}) {exclude_sql}
        ''',
        params,
    )
    return _safe_int(cur.fetchone()['reservado'], 0)


def _stock_qty(cur, part_number: str, sub_number: str) -> int:
    cur.execute(
        f'''
        SELECT COALESCE(SUM(COALESCE(qtd, 0)), 0) AS saldo FROM {TABELA_SUBPARTES_ESTOQUE}
        WHERE {_key_sql('part_number')} = UPPER(TRIM(?)) AND {_key_sql('sub_number')} = UPPER(TRIM(?)) AND COALESCE(qtd, 0) > 0
        ''',
        (_normalize_text(part_number), _normalize_text(sub_number)),
    )
    return _safe_int(cur.fetchone()['saldo'], 0)


def _reserva_join(alias: str, join_alias: str = 'res') -> str:
    """LEFT JOIN com a reserva por part number + sub number (colunas reservado e pedidos_reserva)."""
    return f'''
        LEFT JOIN (
            SELECT {_key_sql('part_number')} AS part_key, {_key_sql('sub_number')} AS sub_key,
                   SUM(MAX(COALESCE(quantidade, 0) - COALESCE(qtd_entregue, 0), 0)) AS reservado,
                   COUNT(1) AS pedidos_reserva
            FROM {TABELA_SUBPARTES_PEDIDOS}
            WHERE {_pedido_status_sql()} IN ({_status_list_sql(PEDIDO_STATUS_RESERVA)})
            GROUP BY 1, 2
        ) {join_alias} ON {join_alias}.part_key = {_key_sql(f'{alias}.part_number')}
                      AND {join_alias}.sub_key = {_key_sql(f'{alias}.sub_number')}
    '''


def _insert_movimentacao(
    cur,
    tipo: str,
    part_number: str,
    part_name: str,
    sub_number: str,
    sub_name: str,
    endereco: str,
    motivo: str,
    origem: str,
    qtd: int,
    colaborador: str,
    pedido_id: int | None = None,
) -> None:
    cols = list(MOVIMENTACAO_COLUMNS.keys())
    quoted_cols = ', '.join(_quote_identifier(col) for col in cols)
    placeholders = ', '.join(['?'] * len(cols))
    values = [
        tipo,
        part_number,
        part_name,
        sub_number,
        sub_name,
        brasilia_timestamp(),
        endereco,
        motivo,
        origem,
        int(qtd),
        colaborador,
        pedido_id,
    ]
    cur.execute(
        f'INSERT INTO {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} ({quoted_cols}) VALUES ({placeholders})',
        values,
    )
