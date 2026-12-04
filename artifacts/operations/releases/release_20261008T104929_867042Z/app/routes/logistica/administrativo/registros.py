import os
import re
import shutil
import sqlite3
import unicodedata
from datetime import date, datetime
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.timezone_utils import brasilia_year
from app.routes.logistica.reclamacoes.id import _get_conn, _resolve_evidence_target_dir, ensure_id_logistica_tables
from app.routes.sqe.administrativo.relatorios import _get_part_name_eng_by_pn


DATE_SQL_EXPR = (
    "CASE "
    "WHEN data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
    "THEN substr(data,7,4)||'-'||substr(data,4,2)||'-'||substr(data,1,2) "
    "WHEN data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
    "THEN substr(data,1,10) "
    "ELSE '' END"
)
LIST_COLUMNS = (
    'id', 'bqr', 'tipo_id', 'data', 'colaborador', 'marca', 'modelo',
    'part_number', 'part_name', 'grupo_falha', 'qtde', 'status_registro', 'id_ano', 'ano'
)
TABLE_LABELS = {
    'id_logistica': 'atual',
    'id_logistica_arquivo': 'arquivo',
}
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
BRAND_CODES = {
    'chery': 'CH',
    'changan': 'CG',
    'hyundai': 'HY',
    'nacional': 'NBR',
    'caoa': 'CAOA',
}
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


def _normalize_ascii(value: str) -> str:
    try:
        return unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii')
    except Exception:
        return str(value or '')


def _normalize_key(value: str) -> str:
    text = _normalize_ascii(value).strip().lower()
    text = re.sub(r'[^a-z0-9]+', '_', text)
    return text.strip('_')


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


def _brand_code_for_marca(marca: str) -> str:
    raw = _normalize_ascii(marca).strip().lower()
    if raw in BRAND_CODES:
        return BRAND_CODES[raw]
    if raw.startswith('cher'):
        return 'CH'
    if raw.startswith('chan'):
        return 'CG'
    if raw.startswith('hyun'):
        return 'HY'
    if raw.startswith('nac'):
        return 'NBR'
    if raw.startswith('caoa'):
        return 'CAOA'
    return raw[:4].upper() if raw else ''


def _normalize_display_date(value) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')
    text = str(value).strip()
    if not text:
        return ''
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}', text):
        return text
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}(:\d{2})?', text):
        return text
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%d-%m-%Y', '%d-%m-%Y %H:%M:%S'):
        try:
            return datetime.strptime(text, fmt).strftime('%d/%m/%Y')
        except Exception:
            continue
    return text


def _safe_iso_date(value: str) -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        return text
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}', text):
        day, month, year = text.split('/')
        return f'{year}-{month}-{day}'
    return ''


def _coerce_int(value, default: int = 0) -> int:
    if value in (None, ''):
        return default
    try:
        return int(float(str(value).strip().replace(',', '.')))
    except Exception:
        return default


def _coerce_excel_value(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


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


def _title_value(data_map: dict) -> str:
    parts = [
        str(data_map.get('bqr') or '').strip(),
        str(data_map.get('part_number') or '').strip(),
        str(data_map.get('part_name') or '').strip(),
    ]
    return ' '.join([part for part in parts if part]).strip()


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


def _normalized_types_on_tables() -> None:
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


def _reset_table_sequence(cur: sqlite3.Cursor, table_name: str) -> None:
    cur.execute(f'SELECT IFNULL(MAX(id),0) FROM {table_name}')
    new_max = cur.fetchone()[0]
    if new_max == 0:
        cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (table_name,))
    else:
        cur.execute('UPDATE sqlite_sequence SET seq=? WHERE name=?', (new_max, table_name))


def _remove_evidence_tree(bqr: str, tipo_id: str) -> tuple[bool, str]:
    if not bqr:
        return False, ''
    try:
        folder_path, _tipo_dir = _resolve_evidence_target_dir(bqr, tipo_id or '')
    except Exception:
        return False, ''
    if not os.path.isdir(folder_path):
        return False, folder_path
    shutil.rmtree(folder_path, ignore_errors=False)
    return True, folder_path


def _delete_from_table_if_exists(cur: sqlite3.Cursor, table_name: str, where_clause: str, params: tuple) -> None:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    if not cur.fetchone():
        return
    cur.execute(f'DELETE FROM {table_name} WHERE {where_clause}', params)


def _search_terms(raw_query: str) -> list[str]:
    pieces = re.split(r'[\s,;\n\r]+', str(raw_query or '').strip())
    return [piece for piece in pieces if piece]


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


def _query_table_rows(table_name: str, args, include_pagination: bool = True) -> dict:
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


def _export_table_rows(table_name: str):
    # Respeitar paginação para evitar timeout em tabelas grandes
    # Se page/per_page não forem passados, usa valores padrão razoáveis
    args = request.args.copy()
    if 'per_page' not in args:
        args = args.to_dict()
        args['per_page'] = '1000'  # Limite padrão de 1000 registros por export
    
    payload = _query_table_rows(table_name, args, include_pagination=True)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table_name})')
        cols = [row[1] for row in cur.fetchall()]
    finally:
        conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = table_name
    ws.append(cols)
    for item in payload['items']:
        ws.append([item.get(col) for col in cols])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    stamp = datetime.now().strftime('%Y%m%d_%H%M')
    label = TABLE_LABELS.get(table_name, table_name)
    
    # Incluir info da página no nome do arquivo se houver paginação
    page = payload.get('page', 1)
    total_pages = payload.get('pages', 1)
    if total_pages > 1:
        filename = f'logistica_registros_{label}_{stamp}_pag{page}de{total_pages}.xlsx'
    else:
        filename = f'logistica_registros_{label}_{stamp}.xlsx'
    
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def _load_import_rows(file_storage) -> tuple[list[str], list[tuple]]:
    workbook = load_workbook(filename=BytesIO(file_storage.read()), read_only=True, data_only=True)
    worksheet = workbook.worksheets[0]
    rows_iter = worksheet.iter_rows(values_only=True)
    headers = next(rows_iter, None)
    if not headers:
        raise ValueError('Planilha vazia.')
    header_keys = []
    for header in headers:
        mapped = HEADER_ALIASES.get(_normalize_key(header))
        header_keys.append(mapped or '')
    if not any(header_keys):
        raise ValueError('Cabeçalhos incompatíveis com a importação de registros.')
    return header_keys, list(rows_iter)


def _resolve_existing_row_id(cur: sqlite3.Cursor, table_name: str, normalized: dict) -> int | None:
    explicit_id = _coerce_int(normalized.get('id'), 0)
    if explicit_id > 0:
        cur.execute(f'SELECT id FROM {table_name} WHERE id=?', (explicit_id,))
        row = cur.fetchone()
        if row:
            return int(row[0])
    bqr = str(normalized.get('bqr') or '').strip()
    if bqr:
        cur.execute(f'SELECT id FROM {table_name} WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?)) ORDER BY id DESC LIMIT 1', (bqr,))
        row = cur.fetchone()
        if row:
            return int(row[0])
    return None


def _import_into_table(table_name: str):
    ensure_id_logistica_tables()
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado.'}), 400

    try:
        headers, data_rows = _load_import_rows(file_storage)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table_name})')
        table_cols = [row[1] for row in cur.fetchall() if row[1] != 'id']
        preserve_original_bqr = table_name.endswith('_arquivo')
        known_bqrs: set[str] = set()
        known_bqr_tipo_keys: set[tuple[str, str]] = set()
        if preserve_original_bqr:
            cur.execute(f'SELECT bqr, tipo_id FROM {table_name} WHERE TRIM(COALESCE(bqr, "")) <> ""')
            known_bqr_tipo_keys = {
                _bqr_tipo_duplicate_key(row[0], row[1])
                for row in cur.fetchall()
                if str(row[0] or '').strip()
            }
        else:
            cur.execute(f'SELECT bqr FROM {table_name} WHERE TRIM(COALESCE(bqr, "")) <> ""')
            known_bqrs = {str(row[0] or '').strip().upper() for row in cur.fetchall() if str(row[0] or '').strip()}
        inserted = 0
        ignored = 0
        skipped = 0
        adapted = 0

        for row in data_rows:
            raw_map = {}
            for idx, value in enumerate(row):
                mapped_key = headers[idx] if idx < len(headers) else ''
                if not mapped_key:
                    continue
                raw_map[mapped_key] = value

            normalized, was_adapted = _normalize_import_row(raw_map, preserve_original_bqr=preserve_original_bqr)
            if not normalized or not str(normalized.get('bqr') or '').strip():
                skipped += 1
                continue

            if not normalized.get('tipo_id'):
                normalized['tipo_id'] = 'LOG C'

            normalized_bqr = str(normalized.get('bqr') or '').strip().upper()
            if preserve_original_bqr:
                duplicate_key = _bqr_tipo_duplicate_key(normalized_bqr, normalized.get('tipo_id'))
                if duplicate_key in known_bqr_tipo_keys:
                    ignored += 1
                    continue
            else:
                if normalized_bqr in known_bqrs:
                    ignored += 1
                    continue

            if was_adapted:
                adapted += 1

            row_data = {}
            for col in table_cols:
                if col in normalized:
                    row_data[col] = normalized[col]
            if not row_data.get('tipo_id'):
                row_data['tipo_id'] = 'LOG C'
            if 'qtde' in row_data:
                row_data['qtde'] = _coerce_int(row_data.get('qtde'), 0)
            if not row_data.get('status_registro'):
                row_data['status_registro'] = 'ATIVO'
            row_data['Titulo_concatenado'] = _title_value(row_data)

            cols = list(row_data.keys())
            placeholders = ','.join(['?'] * len(cols))
            cur.execute(
                f"INSERT INTO {table_name} ({','.join(cols)}) VALUES ({placeholders})",
                [row_data[col] for col in cols],
            )
            if preserve_original_bqr:
                known_bqr_tipo_keys.add(_bqr_tipo_duplicate_key(normalized_bqr, row_data.get('tipo_id')))
            else:
                known_bqrs.add(normalized_bqr)
            inserted += 1

        _reset_table_sequence(cur, table_name)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'inserted': inserted,
        'ignored': ignored,
        'skipped': skipped,
        'adapted': adapted,
    })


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


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administrador pode usar esta ferramenta.'}), 403


def _clear_records_table(table_name: str) -> dict:
    if table_name not in TABLE_LABELS:
        raise ValueError('Tabela inválida.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT id, bqr, tipo_id FROM {table_name}')
        rows = cur.fetchall()

        deleted_ids: list[int] = []
        deleted_bqrs: list[str] = []
        folders_removed = 0

        for row in rows:
            rid = int((row['id'] if isinstance(row, sqlite3.Row) else row[0]) or 0)
            bqr = str((row['bqr'] if isinstance(row, sqlite3.Row) else row[1]) or '').strip()
            tipo_id = str((row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]) or '').strip()
            if rid > 0:
                deleted_ids.append(rid)
            if bqr:
                deleted_bqrs.append(bqr)
            folder_removed, _folder_path = _remove_evidence_tree(bqr, tipo_id)
            if folder_removed:
                folders_removed += 1

        cur.execute(f'DELETE FROM {table_name}')
        if table_name == 'id_logistica' and deleted_ids:
            try:
                from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

                placeholders = ','.join(['?'] * len(deleted_ids))
                cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid IN ({placeholders})', deleted_ids)
            except Exception:
                pass
        for bqr in sorted(set(deleted_bqrs)):
            _delete_from_table_if_exists(cur, 'pendencias_logistica', 'bqr=?', (bqr,))
        if deleted_bqrs:
            try:
                from app.routes.logistica.administrativo.lista_mestra import delete_master_rows_by_bqrs

                delete_master_rows_by_bqrs(cur, deleted_bqrs)
            except Exception:
                pass
        _reset_table_sequence(cur, table_name)
        conn.commit()
        return {
            'ok': True,
            'table': table_name,
            'label': TABLE_LABELS.get(table_name, table_name),
            'deleted_count': len(rows),
            'folders_removed': folders_removed,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _detail_item_from_row(row: sqlite3.Row) -> dict:
    item = dict(row)
    if 'Titulo_concatenado' in item and 'titulo_concatenado' not in item:
        item['titulo_concatenado'] = item.get('Titulo_concatenado') or ''
    item['part_name_eng'] = _get_part_name_eng_by_pn(item.get('part_number') or '') or ''
    return item


@bp.route('/logistica/administrativo/registros')
@login_required
def log_registros():
    ensure_id_logistica_tables()
    _normalized_types_on_tables()
    return render_template('logistica/administrativo/registros.html', system_name='logistica')


@bp.get('/logistica/administrativo/registros/data')
@login_required
def log_registros_data():
    return jsonify(_query_table_rows('id_logistica', request.args, include_pagination=True))


@bp.get('/logistica/administrativo/registros/export')
@login_required
def log_registros_export():
    return _export_table_rows('id_logistica')


@bp.post('/logistica/administrativo/registros/import')
@login_required
def log_registros_import():
    return _import_into_table('id_logistica')


@bp.post('/logistica/administrativo/registros/clear')
@login_required
def log_registros_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_logistica'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/registros/<int:rid>/detail')
@login_required
def log_registros_detail(rid: int):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT * FROM id_logistica WHERE id=?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID não encontrado'}), 404
        return jsonify({'ok': True, 'item': _detail_item_from_row(row)})
    finally:
        conn.close()


@bp.post('/logistica/administrativo/registros/<int:rid>/delete')
@login_required
def log_registros_delete(rid: int):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT id, bqr, tipo_id FROM id_logistica WHERE id=?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID não encontrado'}), 404

        bqr = row['bqr'] if isinstance(row, sqlite3.Row) else row[1]
        tipo_id = row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]
        try:
            folder_removed, folder_path = _remove_evidence_tree(bqr, tipo_id)
        except Exception as exc:
            return jsonify({'ok': False, 'error': f'Falha ao remover a pasta de evidências: {exc}'}), 500

        cur.execute('DELETE FROM id_logistica WHERE id=?', (rid,))
        cur.execute('DELETE FROM id_logistica_arquivo WHERE bqr=?', (bqr,))
        try:
            from app.routes.logistica.administrativo.lista_mestra import delete_master_rows_by_bqrs

            delete_master_rows_by_bqrs(cur, [bqr])
        except Exception:
            pass
        _delete_from_table_if_exists(cur, 'pendencias_logistica', 'bqr=?', (bqr,))
        try:
            from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

            cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid=?', (rid,))
        except Exception:
            pass
        _reset_table_sequence(cur, 'id_logistica')
        _reset_table_sequence(cur, 'id_logistica_arquivo')
        conn.commit()
        return jsonify({'ok': True, 'deleted': rid, 'bqr': bqr, 'folder_removed': folder_removed, 'folder_path': folder_path})
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/logistica/administrativo/registros/<int:rid>/archive')
@login_required
def log_registros_archive(rid: int):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        result = _archive_record(cur, rid)
        if not result.get('ok'):
            return jsonify(result), 404
        try:
            from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

            cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid=?', (rid,))
        except Exception:
            pass
        _reset_table_sequence(cur, 'id_logistica')
        conn.commit()
        return jsonify(result)
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/logistica/administrativo/registros/archive-bulk')
@login_required
def log_registros_archive_bulk():
    ensure_id_logistica_tables()
    payload = request.get_json(silent=True) or {}
    raw_ids = payload.get('ids') or []
    ids: list[int] = []
    for raw_id in raw_ids:
        parsed = _coerce_int(raw_id, 0)
        if parsed > 0 and parsed not in ids:
            ids.append(parsed)
    if not ids:
        return jsonify({'ok': False, 'error': 'Nenhum ID válido foi informado.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        archived = []
        missing = []
        for rid in ids:
            result = _archive_record(cur, rid)
            if result.get('ok'):
                archived.append(result)
            else:
                missing.append({'id': rid, 'error': result.get('error') or 'ID não encontrado.'})
        if archived:
            try:
                from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

                archived_ids = [int(item.get('removed_id') or 0) for item in archived if int(item.get('removed_id') or 0) > 0]
                if archived_ids:
                    placeholders = ','.join(['?'] * len(archived_ids))
                    cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid IN ({placeholders})', archived_ids)
            except Exception:
                pass
        _reset_table_sequence(cur, 'id_logistica')
        conn.commit()
        return jsonify({
            'ok': True,
            'archived': archived,
            'missing': missing,
            'archived_count': len(archived),
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.get('/logistica/administrativo/registros/arquivo/data')
@login_required
def log_registros_arquivo_data():
    return jsonify(_query_table_rows('id_logistica_arquivo', request.args, include_pagination=True))


@bp.get('/logistica/administrativo/registros/arquivo/export')
@login_required
def log_registros_arquivo_export():
    return _export_table_rows('id_logistica_arquivo')


@bp.post('/logistica/administrativo/registros/arquivo/import')
@login_required
def log_registros_arquivo_import():
    return _import_into_table('id_logistica_arquivo')


@bp.post('/logistica/administrativo/registros/arquivo/clear')
@login_required
def log_registros_arquivo_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_logistica_arquivo'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/registros/arquivo/<int:rid>/detail')
@login_required
def log_registros_arquivo_detail(rid: int):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT * FROM id_logistica_arquivo WHERE id=?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID não encontrado no arquivo'}), 404
        return jsonify({'ok': True, 'item': _detail_item_from_row(row)})
    finally:
        conn.close()


@bp.post('/logistica/administrativo/registros/arquivo/<int:rid>/delete')
@login_required
def log_registros_arquivo_delete(rid: int):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT id, bqr, tipo_id FROM id_logistica_arquivo WHERE id=?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID não encontrado no arquivo'}), 404

        bqr = row['bqr'] if isinstance(row, sqlite3.Row) else row[1]
        tipo_id = row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]
        try:
            folder_removed, folder_path = _remove_evidence_tree(bqr, tipo_id)
        except Exception as exc:
            return jsonify({'ok': False, 'error': f'Falha ao remover a pasta de evidências: {exc}'}), 500

        cur.execute('DELETE FROM id_logistica_arquivo WHERE id=?', (rid,))
        try:
            from app.routes.logistica.administrativo.lista_mestra import delete_master_rows_by_bqrs

            delete_master_rows_by_bqrs(cur, [bqr])
        except Exception:
            pass
        _delete_from_table_if_exists(cur, 'pendencias_logistica', 'bqr=?', (bqr,))
        try:
            from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

            cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid=?', (rid,))
        except Exception:
            pass
        _reset_table_sequence(cur, 'id_logistica_arquivo')
        conn.commit()
        return jsonify({'ok': True, 'deleted': rid, 'bqr': bqr, 'folder_removed': folder_removed, 'folder_path': folder_path})
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()