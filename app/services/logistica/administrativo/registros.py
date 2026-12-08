"""Regras de negocio de logistica > administrativo > registros (sem HTTP).

Usado pelas rotas em app/routes/logistica/administrativo/registros.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import sqlite3

from app.timezone_utils import brasilia_year
from app.common.dates import normalize_display_date as _normalize_display_date, safe_iso_date as _safe_iso_date
from app.common.excel import coerce_excel_value as _coerce_excel_value
from app.common.text import normalize_ascii as _normalize_ascii, search_terms as _search_terms, title_value as _title_value, int_or_default as _coerce_int
from app.services.logistica.reclamacoes.id import _brand_code_for_marca
from app.services.registros_importacao import carregar_planilha, localizar_linha_existente


DATE_SQL_EXPR = (
    "CASE "
    "WHEN data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
    "THEN substr(data,7,4)||'-'||substr(data,4,2)||'-'||substr(data,1,2) "
    "WHEN data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
    "THEN substr(data,1,10) "
    "ELSE '' END"
)

SORT_COLUMNS = {
    'id': 'id',
    'id_ano': 'IFNULL(id_ano, 0)',
    'bqr': 'UPPER(COALESCE(bqr, ""))',
    'tipo_id': 'UPPER(COALESCE(tipo_id, ""))',
    'data': DATE_SQL_EXPR,
    'colaborador': 'UPPER(COALESCE(colaborador, ""))',
    'marca': 'UPPER(COALESCE(marca, ""))',
    'modelo': 'UPPER(COALESCE(modelo, ""))',
    'part_number': 'UPPER(COALESCE(part_number, ""))',
    'part_name': 'UPPER(COALESCE(part_name, ""))',
    'grupo_falha': 'UPPER(COALESCE(grupo_falha, ""))',
    'qtde': 'IFNULL(qtde, 0)',
    'status_registro': 'UPPER(COALESCE(status_registro, ""))',
}

CANONICAL_TYPES = ('LOG C', 'LOG I')

HEADER_ALIASES = {
    'id': 'id',
    'rid': 'id',
    'bqr': 'bqr',
    'codigo': 'bqr',
    'codigo_id': 'bqr',
    'tipo': 'tipo_id',
    'tipo_id': 'tipo_id',
    'data': 'data',
    'colaborador': 'colaborador',
    'usuario': 'colaborador',
    'marca': 'marca',
    'modelo': 'modelo',
    'versao': 'modelo',
    'part_number': 'part_number',
    'partnumber': 'part_number',
    'pn': 'part_number',
    'part_name': 'part_name',
    'partname': 'part_name',
    'nome_peca': 'part_name',
    'peca': 'part_name',
    'qtde': 'qtde',
    'qtd': 'qtde',
    'quantidade': 'qtde',
    'lote': 'lote',
    'lote_case': 'lote_case',
    'case': 'lote_case',
    'origem': 'origem',
    'grupo_falha': 'grupo_falha',
    'grupo_de_falha': 'grupo_falha',
    'grupofalha': 'grupo_falha',
    'modo_falha': 'modo_falha',
    'tipo_problema': 'modo_falha',
    'local_problema': 'local_problema',
    'predio': 'predio',
    'descricao_problema': 'descricao_problema',
    'descricao': 'descricao_problema',
    'titulo_concatenado': 'Titulo_concatenado',
    'status': 'status_registro',
    'status_registro': 'status_registro',
    'ano': 'ano',
    'id_ano': 'id_ano',
}


def _canonical_tipo(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    if not raw:
        return ''
    if raw in {'log c', 'logc'} or raw.startswith('repo') or raw.startswith('claim') or 'peca inteira' in raw:
        return 'LOG C'
    if raw in {'log i', 'logi'} or raw.startswith('melh') or raw.startswith('improv'):
        return 'LOG I'
    if raw.startswith('cancel'):
        return 'CANCELADO'
    return str(value or '').strip().upper()


def _base_prefix_for_tipo(tipo_id: str) -> str:
    return 'LQRI' if _canonical_tipo(tipo_id) == 'LOG I' else 'LQRC'


def _parse_sequence_year(text: str) -> tuple[int | None, int | None]:
    raw = str(text or '').strip().upper()
    if not raw:
        return None, None

    patterns = [
        re.compile(r'\b(?:ID\s*)?(\d{1,6})\s*/\s*(\d{2,4})S?\b', re.IGNORECASE),
        re.compile(r'\b(?:[A-Z]{2,4}-)?(?:LQRC|LQRI)-?(\d{1,6})-(\d{2,4})\b', re.IGNORECASE),
    ]
    for pattern in patterns:
        match = pattern.search(raw)
        if not match:
            continue
        seq, year = match.groups()
        seq_num = _coerce_int(seq, 0)
        year_num = _coerce_int(year, 0)
        if year_num and year_num < 100:
            year_num += 2000
        return (seq_num or None), (year_num or None)
    return None, None


def _normalize_bqr_candidate(raw_bqr: str, tipo_id: str, marca: str) -> tuple[str, bool]:
    raw = str(raw_bqr or '').strip().upper()
    if not raw:
        return '', False

    compact = re.sub(r'\s+', '', raw)
    canonical_patterns = [
        re.compile(r'^(?P<brand>[A-Z]{2,4})-(?P<base>LQRC|LQRI)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
        re.compile(r'^(?P<base>LQRC|LQRI)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
        re.compile(r'^(?P<brand>[A-Z]{2,4})(?P<base>LQRC|LQRI)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
    ]
    for pattern in canonical_patterns:
        match = pattern.match(compact)
        if not match:
            continue
        brand = (match.groupdict().get('brand') or '').upper()
        base = match.groupdict().get('base') or ''
        seq = str(_coerce_int(match.group('seq'), 0))
        year = f"{_coerce_int(match.group('year'), 0) % 100:02d}"
        if brand:
            adapted = compact != f'{brand}-{base}-{seq}-{year}'
            return f'{brand}-{base}-{seq}-{year}', adapted
        return f'{base}-{seq}-{year}', compact != f'{base}-{seq}-{year}'

    seq_num, year_num = _parse_sequence_year(raw)
    if not seq_num or not year_num:
        return raw, False
    prefix = _base_prefix_for_tipo(tipo_id or 'LOG C')
    brand_prefix = _brand_code_for_marca(marca)
    full_prefix = f'{brand_prefix}-{prefix}' if brand_prefix else prefix
    return f'{full_prefix}-{seq_num}-{year_num % 100:02d}', True


def _bqr_tipo_duplicate_key(bqr: object, tipo_id: object) -> tuple[str, str]:
    normalized_bqr = str(bqr or '').strip().upper()
    normalized_tipo = _canonical_tipo(str(tipo_id or ''))
    return normalized_bqr, normalized_tipo


def _normalize_import_row(row_map: dict, preserve_original_bqr: bool = False) -> tuple[dict, bool]:
    data_map = {key: _coerce_excel_value(value) for key, value in (row_map or {}).items()}
    if not any(str(value or '').strip() for value in data_map.values()):
        return {}, False

    merged_text = ' '.join(str(value or '') for value in data_map.values() if value)
    tipo_id = _canonical_tipo(data_map.get('tipo_id') or merged_text)
    if not tipo_id:
        tipo_id = 'LOG C'

    marca = str(data_map.get('marca') or '').strip()
    raw_bqr = str(data_map.get('bqr') or '').strip()
    bqr_source = raw_bqr or data_map.get('Titulo_concatenado') or merged_text
    if preserve_original_bqr and raw_bqr:
        bqr = raw_bqr
        adapted = False
    else:
        bqr, adapted = _normalize_bqr_candidate(bqr_source, tipo_id, marca)

    seq_num, year_num = _parse_sequence_year(bqr or bqr_source)
    if not year_num:
        year_num = brasilia_year()

    normalized = {}
    for key, value in data_map.items():
        if key == 'id':
            normalized['id'] = _coerce_int(value, 0)
            continue
        if key == 'qtde':
            normalized[key] = _coerce_int(value, 0)
            continue
        if key == 'data':
            normalized[key] = _normalize_display_date(value)
            continue
        normalized[key] = str(value or '').strip()

    normalized['tipo_id'] = tipo_id
    normalized['bqr'] = bqr
    normalized['ano'] = _coerce_int(normalized.get('ano') or year_num, year_num or brasilia_year())
    normalized['id_ano'] = _coerce_int(normalized.get('id_ano') or seq_num, seq_num or 0)
    if not normalized.get('status_registro'):
        normalized['status_registro'] = 'ATIVO'
    normalized['Titulo_concatenado'] = _title_value(normalized)
    return normalized, adapted


def _build_where_clause(args) -> tuple[str, list]:
    where_parts = []
    params: list = []
    query = (args.get('q') or '').strip()
    tipo = _canonical_tipo(args.get('tipo') or '')
    marca = (args.get('marca') or '').strip()
    colaborador = (args.get('colaborador') or '').strip()
    status_registro = (args.get('status') or '').strip()
    date_from = _safe_iso_date(args.get('date_from') or '')
    date_to = _safe_iso_date(args.get('date_to') or '')

    if query:
        for term in _search_terms(query):
            like = f'%{term}%'
            term_parts = [
                'bqr LIKE ?',
                'part_number LIKE ?',
                'part_name LIKE ?',
                'modelo LIKE ?',
                'marca LIKE ?',
                'colaborador LIKE ?',
                'lote LIKE ?',
                'lote_case LIKE ?',
                'grupo_falha LIKE ?',
                'modo_falha LIKE ?',
                'descricao_problema LIKE ?',
                'Titulo_concatenado LIKE ?',
            ]
            term_params = [like] * len(term_parts)
            if term.isdigit():
                term_parts.extend(['CAST(id AS TEXT)=?', 'CAST(IFNULL(id_ano, 0) AS TEXT)=?'])
                term_params.extend([term, term])
            where_parts.append('(' + ' OR '.join(term_parts) + ')')
            params.extend(term_params)

    if tipo and tipo != 'TODOS':
        where_parts.append('tipo_id = ?')
        params.append(tipo)
    if marca:
        where_parts.append('UPPER(COALESCE(marca, "")) = UPPER(?)')
        params.append(marca)
    if colaborador:
        where_parts.append('UPPER(COALESCE(colaborador, "")) = UPPER(?)')
        params.append(colaborador)
    if status_registro:
        where_parts.append('UPPER(COALESCE(status_registro, "")) = UPPER(?)')
        params.append(status_registro)
    if date_from:
        where_parts.append(f'{DATE_SQL_EXPR} >= ?')
        params.append(date_from)
    if date_to:
        where_parts.append(f'{DATE_SQL_EXPR} <= ?')
        params.append(date_to)

    where = ('WHERE ' + ' AND '.join(where_parts)) if where_parts else ''
    return where, params


def _order_clause(args) -> str:
    sort_by = (args.get('sort_by') or 'id').strip().lower()
    sort_dir = (args.get('sort_dir') or 'desc').strip().lower()
    if sort_dir not in ('asc', 'desc'):
        sort_dir = 'desc'
    sort_expr = SORT_COLUMNS.get(sort_by, SORT_COLUMNS['id'])
    return f'ORDER BY {sort_expr} {sort_dir.upper()}, id DESC'


def _fetch_filter_options(cur: sqlite3.Cursor, table_name: str) -> dict:
    def distinct_values(column_name: str) -> list[str]:
        cur.execute(
            f"SELECT DISTINCT {column_name} FROM {table_name} WHERE COALESCE(TRIM({column_name}), '') <> '' ORDER BY UPPER({column_name}) ASC"
        )
        return [str(row[0]).strip() for row in cur.fetchall() if row[0] is not None and str(row[0]).strip()]

    cur.execute(f'SELECT DISTINCT ano FROM {table_name} WHERE IFNULL(ano, 0) > 0 ORDER BY ano DESC')
    anos = [int(row[0]) for row in cur.fetchall() if row[0]]
    tipos = [item for item in distinct_values('tipo_id') if item]
    ordered_tipos = [tipo for tipo in CANONICAL_TYPES if tipo in tipos] + [tipo for tipo in tipos if tipo not in CANONICAL_TYPES]
    return {
        'tipos': ordered_tipos,
        'marcas': distinct_values('marca'),
        'colaboradores': distinct_values('colaborador'),
        'statuses': distinct_values('status_registro'),
        'anos': anos,
    }


def _load_import_rows(file_storage) -> tuple[list[str], list[tuple]]:
    return carregar_planilha(file_storage, HEADER_ALIASES)


_resolve_existing_row_id = localizar_linha_existente


def _archive_record(cur: sqlite3.Cursor, rid: int) -> dict:
    cur.execute('SELECT * FROM id_logistica WHERE id=?', (rid,))
    row = cur.fetchone()
    if not row:
        return {'ok': False, 'error': f'ID {rid} não encontrado.'}

    cur.execute('PRAGMA table_info(id_logistica_arquivo)')
    cols = [item[1] for item in cur.fetchall() if item[1] != 'id']
    data_map = {col: row[col] for col in cols if col in row.keys()}
    bqr = str(data_map.get('bqr') or '').strip()

    existing_row = None
    if bqr:
        cur.execute('SELECT id FROM id_logistica_arquivo WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?)) ORDER BY id DESC LIMIT 1', (bqr,))
        existing_row = cur.fetchone()

    if existing_row:
        set_clause = ', '.join([f'{col}=?' for col in cols])
        cur.execute(f'UPDATE id_logistica_arquivo SET {set_clause} WHERE id=?', [data_map.get(col) for col in cols] + [existing_row[0]])
        archived_id = int(existing_row[0])
    else:
        placeholders = ','.join(['?'] * len(cols))
        cur.execute(f"INSERT INTO id_logistica_arquivo ({','.join(cols)}) VALUES ({placeholders})", [data_map.get(col) for col in cols])
        archived_id = int(cur.lastrowid)

    cur.execute('DELETE FROM id_logistica WHERE id=?', (rid,))
    return {'ok': True, 'removed_id': rid, 'archived_id': archived_id, 'bqr': bqr}

LIST_COLUMNS = (
    'id', 'bqr', 'tipo_id', 'data', 'colaborador', 'marca', 'modelo',
    'part_number', 'part_name', 'grupo_falha', 'qtde', 'status_registro', 'id_ano', 'ano'
)

TABLE_LABELS = {
    'id_logistica': 'atual',
    'id_logistica_arquivo': 'arquivo',
}


def _normalized_types_on_tables(*, _get_conn) -> None:
    try:
        conn = _get_conn()
        try:
            cur = conn.cursor()
            for table_name in ('id_logistica', 'id_logistica_arquivo'):
                cur.execute(
                    f"UPDATE {table_name} SET tipo_id='LOG C' "
                    "WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'repo%' "
                    "OR LOWER(COALESCE(tipo_id,'')) IN ('log c', 'logc')"
                )
                cur.execute(
                    f"UPDATE {table_name} SET tipo_id='LOG I' "
                    "WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'melh%' "
                    "OR LOWER(COALESCE(tipo_id,'')) LIKE 'improv%' "
                    "OR LOWER(COALESCE(tipo_id,'')) IN ('log i', 'logi')"
                )
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass




def _query_table_rows(table_name: str, args, include_pagination: bool = True, *, _get_conn, _get_part_name_eng_by_pn, ensure_id_logistica_tables) -> dict:
    ensure_id_logistica_tables()
    where, params = _build_where_clause(args)
    order_clause = _order_clause(args)
    try:
        page = max(1, int(args.get('page') or 1))
    except Exception:
        page = 1
    try:
        per_page = int(args.get('per_page') or 20)
    except Exception:
        per_page = 20
    per_page = min(200, max(5, per_page))
    offset = (page - 1) * per_page

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) AS c FROM {table_name} {where}', params)
        total = int(cur.fetchone()[0] or 0)
        select_sql = f"SELECT {', '.join(LIST_COLUMNS)} FROM {table_name} {where} {order_clause}"
        query_params = list(params)
        if include_pagination:
            select_sql += ' LIMIT ? OFFSET ?'
            query_params.extend([per_page, offset])
        cur.execute(select_sql, query_params)
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            row['part_name_eng'] = _get_part_name_eng_by_pn(row.get('part_number') or '') or ''
        filters = _fetch_filter_options(cur, table_name)
    finally:
        conn.close()

    return {
        'ok': True,
        'items': rows,
        'total': total,
        'page': page,
        'per_page': per_page,
        'filters': filters,
        'summary': {
            'filtered': total,
            'returned': len(rows),
            'tab': TABLE_LABELS.get(table_name, table_name),
        },
        'pages': max(1, (total + per_page - 1) // per_page) if include_pagination else 1,
    }


def _detail_item_from_row(row: sqlite3.Row, *, _get_part_name_eng_by_pn) -> dict:
    item = dict(row)
    if 'Titulo_concatenado' in item and 'titulo_concatenado' not in item:
        item['titulo_concatenado'] = item.get('Titulo_concatenado') or ''
    item['part_name_eng'] = _get_part_name_eng_by_pn(item.get('part_number') or '') or ''
    return item
