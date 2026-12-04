import os
import re
import shutil
import sqlite3
import time
import unicodedata
from datetime import date, datetime
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.routes.sqe.administrativo.relatorios import _get_part_name_eng_by_pn
from app.routes.sqe.reclamacoes.id import DB_PATH as SQE_DB_PATH, _resolve_evidence_target_dir, ensure_id_subpartes_tables
from app.timezone_utils import brasilia_year


DB_PATH = SQE_DB_PATH
DATE_SQL_EXPR = (
    "CASE "
    "WHEN data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
    "THEN substr(data,7,4)||'-'||substr(data,4,2)||'-'||substr(data,1,2) "
    "WHEN data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
    "THEN substr(data,1,10) "
    "ELSE '' END"
)
LIST_COLUMNS = (
    'id', 'bqr', 'tipo_id', 'data', 'colaborador', 'marca', 'modelo', 'part_number',
    'part_name', 'qtde', 'teste_aba', 'resultado_aba', 'status_registro', 'id_ano', 'ano', 'source_table'
)
TABLE_LABELS = {
    'id_ckd': 'atual',
    'id_ckd_arquivo': 'arquivo',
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
    'qtde': 'IFNULL(qtde, 0)',
    'status_registro': 'UPPER(COALESCE(status_registro, ""))',
}
CANONICAL_TYPES = ('REPOSIÇÃO', 'MELHORIA', 'SUB-PARTE')
SQLITE_BUSY_TIMEOUT_MS = 15000
SQLITE_BUSY_RETRIES = 3
SQLITE_BUSY_RETRY_SLEEP_SECONDS = 0.35
BRAND_DISPLAY = {
    'chery': 'Chery',
    'changan': 'Changan',
    'hyundai': 'Hyundai',
    'nacional': 'Nacional',
    'caoa': 'CAOA',
}
BRAND_CODES = {
    'chery': 'CH',
    'changan': 'CG',
    'hyundai': 'HY',
    'nacional': 'NBR',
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
    'modo_falha': 'modo_falha',
    'local_problema': 'local_problema',
    'predio': 'predio',
    'descricao_problema': 'descricao_problema',
    'descricao': 'descricao_problema',
    'diferenca_okng': 'diferenca_okng',
    'impacto': 'impacto',
    'teste_aba': 'teste_aba',
    'resultado_aba': 'resultado_aba',
    'contencao': 'contencao',
    'reparo': 'reparo',
    'titulo_concatenado': 'titulo_concatenado',
    'status': 'status_registro',
    'status_registro': 'status_registro',
    'ano': 'ano',
    'id_ano': 'id_ano',
}
EDITABLE_BQR_FIELDS = (
    'data',
    'colaborador',
    'marca',
    'modelo',
    'part_number',
    'part_name',
    'qtde',
    'lote',
    'lote_case',
    'origem',
    'grupo_falha',
    'modo_falha',
    'local_problema',
    'predio',
    'descricao_problema',
    'diferenca_okng',
    'impacto',
    'teste_aba',
    'resultado_aba',
    'contencao',
    'reparo',
)
EDITABLE_BQR_INTEGER_FIELDS = {'qtde'}
SUBPARTES_EDIT_FIELD_MAP = {
    'data': 'Data',
    'colaborador': 'Colaborador',
    'marca': 'Marca',
    'modelo': 'Modelo',
    'part_number': 'Part number',
    'part_name': 'Part Name',
    'qtde': 'Qtd_Subparte',
    'lote': 'Lote',
    'descricao_problema': 'Motivo',
}
GALPAO_EDIT_TABLES = {
    'bd_galpao_estoque': {'part_number': 'part_number', 'part_name': 'part_name', 'qtde': 'qtde'},
    'bd_galpao_saidas': {'part_number': 'part_number', 'part_name': 'part_name', 'qtde': 'qtde'},
    'bd_galpao_idmov': {'part_number': 'part_number', 'part_name': 'part_name', 'qtde': 'qtd', 'modelo': 'modelo', 'marca': 'marca', 'colaborador': 'colaborador', 'data': 'data'},
}


def _is_locked_error(exc: Exception) -> bool:
    message = str(exc or '').lower()
    return 'database is locked' in message or 'database schema is locked' in message


def _get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f'PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}')
    except Exception:
        pass
    return conn


def _table_exists(cur: sqlite3.Cursor, table_name: str) -> bool:
        cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
        return cur.fetchone() is not None


def _base_rows_sql(table_name: str, cur: sqlite3.Cursor) -> str:
        if table_name == 'id_ckd':
                parts = [
                        '''
                        SELECT
                                id,
                                COALESCE(bqr, '') AS bqr,
                                COALESCE(tipo_id, '') AS tipo_id,
                                COALESCE(data, '') AS data,
                                COALESCE(colaborador, '') AS colaborador,
                                COALESCE(marca, '') AS marca,
                                COALESCE(modelo, '') AS modelo,
                                COALESCE(part_number, '') AS part_number,
                                COALESCE(part_name, '') AS part_name,
                                COALESCE(qtde, 0) AS qtde,
                                COALESCE(teste_aba, '') AS teste_aba,
                                COALESCE(resultado_aba, '') AS resultado_aba,
                                COALESCE(status_registro, '') AS status_registro,
                                COALESCE(id_ano, 0) AS id_ano,
                                COALESCE(ano, 0) AS ano,
                                COALESCE(lote, '') AS lote,
                                COALESCE(lote_case, '') AS lote_case,
                                COALESCE(origem, '') AS origem,
                                COALESCE(grupo_falha, '') AS grupo_falha,
                                COALESCE(modo_falha, '') AS modo_falha,
                                COALESCE(descricao_problema, '') AS descricao_problema,
                                COALESCE(titulo_concatenado, '') AS titulo_concatenado,
                                'id_ckd' AS source_table
                            FROM id_ckd
                        '''
                ]
                if _table_exists(cur, 'id_subpartes'):
                        parts.append(
                                '''
                                SELECT
                                        id,
                                        COALESCE("BQR", '') AS bqr,
                                        'SUB-PARTES' AS tipo_id,
                                        COALESCE("Data", '') AS data,
                                        COALESCE("Colaborador", '') AS colaborador,
                                        COALESCE("Marca", '') AS marca,
                                        COALESCE("Modelo", '') AS modelo,
                                        COALESCE("Part number", '') AS part_number,
                                        COALESCE("Part Name", '') AS part_name,
                                        COALESCE("Qtd_Subparte", 0) AS qtde,
                                        '' AS teste_aba,
                                        '' AS resultado_aba,
                                        COALESCE(status_registro, 'ATIVO') AS status_registro,
                                        id AS id_ano,
                                        CASE
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                                            THEN CAST(substr("Data", 7, 4) AS INTEGER)
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                                            THEN CAST(substr("Data", 1, 4) AS INTEGER)
                                            ELSE 0
                                        END AS ano,
                                        COALESCE("Lote", '') AS lote,
                                        '' AS lote_case,
                                        '' AS origem,
                                        '' AS grupo_falha,
                                        '' AS modo_falha,
                                        COALESCE("Motivo", '') AS descricao_problema,
                                        (COALESCE("BQR", '') || ' ' || COALESCE("Part number", '') || ' ' || COALESCE("Part Name", '')) AS titulo_concatenado,
                                        'id_subpartes' AS source_table
                                    FROM id_subpartes
                                '''
                        )
                return '\nUNION ALL\n'.join(parts)

        if table_name == 'id_ckd_arquivo':
                parts = [
                        '''
                        SELECT
                                id,
                                COALESCE(bqr, '') AS bqr,
                                COALESCE(tipo_id, '') AS tipo_id,
                                COALESCE(data, '') AS data,
                                COALESCE(colaborador, '') AS colaborador,
                                COALESCE(marca, '') AS marca,
                                COALESCE(modelo, '') AS modelo,
                                COALESCE(part_number, '') AS part_number,
                                COALESCE(part_name, '') AS part_name,
                                COALESCE(qtde, 0) AS qtde,
                                COALESCE(teste_aba, '') AS teste_aba,
                                COALESCE(resultado_aba, '') AS resultado_aba,
                                COALESCE(status_registro, '') AS status_registro,
                                COALESCE(id_ano, 0) AS id_ano,
                                COALESCE(ano, 0) AS ano,
                                COALESCE(lote, '') AS lote,
                                COALESCE(lote_case, '') AS lote_case,
                                COALESCE(origem, '') AS origem,
                                COALESCE(grupo_falha, '') AS grupo_falha,
                                COALESCE(modo_falha, '') AS modo_falha,
                                COALESCE(descricao_problema, '') AS descricao_problema,
                                COALESCE(titulo_concatenado, '') AS titulo_concatenado,
                                'id_ckd_arquivo' AS source_table
                            FROM id_ckd_arquivo
                        '''
                ]
                if _table_exists(cur, 'id_subpartes_arquivo'):
                        parts.append(
                                '''
                                SELECT
                                        id,
                                        COALESCE("BQR", '') AS bqr,
                                        'SUB-PARTES' AS tipo_id,
                                        COALESCE("Data", '') AS data,
                                        COALESCE("Colaborador", '') AS colaborador,
                                        COALESCE("Marca", '') AS marca,
                                        COALESCE("Modelo", '') AS modelo,
                                        COALESCE("Part number", '') AS part_number,
                                        COALESCE("Part Name", '') AS part_name,
                                        COALESCE("Qtd_Subparte", 0) AS qtde,
                                        '' AS teste_aba,
                                        '' AS resultado_aba,
                                        COALESCE(status_registro, 'ATIVO') AS status_registro,
                                        id AS id_ano,
                                        CASE
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                                            THEN CAST(substr("Data", 7, 4) AS INTEGER)
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                                            THEN CAST(substr("Data", 1, 4) AS INTEGER)
                                            ELSE 0
                                        END AS ano,
                                        COALESCE("Lote", '') AS lote,
                                        '' AS lote_case,
                                        '' AS origem,
                                        '' AS grupo_falha,
                                        '' AS modo_falha,
                                        COALESCE("Motivo", '') AS descricao_problema,
                                        (COALESCE("BQR", '') || ' ' || COALESCE("Part number", '') || ' ' || COALESCE("Part Name", '')) AS titulo_concatenado,
                                        'id_subpartes_arquivo' AS source_table
                                    FROM id_subpartes_arquivo
                                '''
                        )
                return '\nUNION ALL\n'.join(parts)

        raise ValueError('Tabela inválida para listagem de registros.')


def _normalize_ascii(value: str) -> str:
    try:
        return unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii')
    except Exception:
        return str(value or '')


def _normalize_key(value: str) -> str:
    text = _normalize_ascii(value).strip().lower()
    text = re.sub(r'[^a-z0-9]+', '_', text)
    return text.strip('_')


def _normalize_brand(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    if not raw:
        return ''
    return BRAND_DISPLAY.get(raw, str(value or '').strip())


def _brand_code(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    return BRAND_CODES.get(raw, '')


def _canonical_tipo(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    if not raw:
        return ''
    if raw.startswith('repo'):
        return 'REPOSIÇÃO'
    if raw.startswith('melh'):
        return 'MELHORIA'
    if raw.startswith('sub'):
        return 'SUB-PARTES'
    if raw.startswith('cancel'):
        return 'CANCELADO'
    return str(value or '').strip().upper()


def _base_prefix_for_tipo(tipo_id: str) -> str:
    tipo = _canonical_tipo(tipo_id)
    if tipo == 'MELHORIA':
        return 'BQRI'
    if tipo == 'SUB-PARTES':
        return 'SPR'
    return 'BQRC'


def _compose_bqr_prefix(brand_prefix: str, base_prefix: str) -> str:
    brand = (brand_prefix or '').strip().upper()
    base = (base_prefix or '').strip().upper()
    if not brand:
        return base
    if brand == 'NBR' and base == 'BR':
        return 'NBR'
    return f'{brand}-{base}'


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
        re.compile(r'\b(?:[A-Z]{2,4}-)?(?:BQRC|BQRI|SPR|BR)-?(\d{1,6})-(\d{2,4})\b', re.IGNORECASE),
        re.compile(r'\b([A-Z]{2,4})(?:BQRC|BQRI|SPR|BR)-(\d{1,6})-(\d{2,4})\b', re.IGNORECASE),
    ]
    for pattern in patterns:
        match = pattern.search(raw)
        if not match:
            continue
        groups = match.groups()
        if len(groups) == 2:
            seq, year = groups
        else:
            _, seq, year = groups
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
        re.compile(r'^(?P<brand>[A-Z]{2,4})-(?P<base>BQRC|BQRI|SPR|BR)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
        re.compile(r'^(?P<base>BQRC|BQRI|SPR|BR)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
        re.compile(r'^(?P<brand>[A-Z]{2,4})(?P<base>BQRC|BQRI|SPR|BR)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
    ]
    for pattern in canonical_patterns:
        match = pattern.match(compact)
        if not match:
            continue
        brand = (match.groupdict().get('brand') or '').upper()
        base = (match.groupdict().get('base') or '').upper()
        seq = str(_coerce_int(match.group('seq'), 0))
        year = f"{_coerce_int(match.group('year'), 0) % 100:02d}"
        if brand:
            adapted = '-' not in compact[:len(brand) + len(base) + 1]
            return f'{brand}-{base}-{seq}-{year}', adapted
        return f'{base}-{seq}-{year}', False

    normalized_text = _normalize_ascii(raw).lower()
    inferred_tipo = _canonical_tipo(tipo_id)
    if not inferred_tipo:
        if 'melhor' in normalized_text:
            inferred_tipo = 'MELHORIA'
        elif 'sub' in normalized_text:
            inferred_tipo = 'SUB-PARTES'
        else:
            inferred_tipo = 'REPOSIÇÃO'

    inferred_brand = _normalize_brand(marca)
    if not inferred_brand:
        for key, label in BRAND_DISPLAY.items():
            if key in normalized_text:
                inferred_brand = label
                break

    seq_num, year_num = _parse_sequence_year(raw)
    if not seq_num or not year_num:
        return raw, False

    base_prefix = 'BR' if _normalize_ascii(inferred_brand).strip().lower() == 'nacional' else _base_prefix_for_tipo(inferred_tipo)
    brand_prefix = _brand_code(inferred_brand)
    full_prefix = _compose_bqr_prefix(brand_prefix, base_prefix)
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
        tipo_id = 'REPOSIÇÃO'

    marca = _normalize_brand(data_map.get('marca') or merged_text)
    raw_bqr = str(data_map.get('bqr') or '').strip()
    bqr_source = raw_bqr or data_map.get('titulo_concatenado') or merged_text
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
    normalized['marca'] = marca or normalized.get('marca', '')
    normalized['bqr'] = bqr
    normalized['ano'] = _coerce_int(normalized.get('ano') or year_num, year_num or brasilia_year())
    normalized['id_ano'] = _coerce_int(normalized.get('id_ano') or seq_num, seq_num or 0)
    if not normalized.get('status_registro'):
        normalized['status_registro'] = 'ATIVO'
    normalized['titulo_concatenado'] = _title_value(normalized)
    return normalized, adapted


def _normalized_types_on_tables() -> None:
    try:
        conn = _get_conn()
        try:
            cur = conn.cursor()
            for table_name in ('id_ckd', 'id_ckd_arquivo'):
                cur.execute(f"UPDATE {table_name} SET tipo_id='REPOSIÇÃO' WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'repo%'")
                cur.execute(f"UPDATE {table_name} SET tipo_id='MELHORIA' WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'melh%'")
                cur.execute(f"UPDATE {table_name} SET tipo_id='SUB-PARTES' WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'sub%'")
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


def _quote_identifier(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _table_columns(cur: sqlite3.Cursor, table_name: str) -> set[str]:
    if not _table_exists(cur, table_name):
        return set()
    cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})')
    return {str(row[1]) for row in cur.fetchall() or []}


def _normalize_edit_payload(payload: dict) -> dict:
    data = payload.get('fields') if isinstance(payload.get('fields'), dict) else payload
    normalized = {}
    for key in EDITABLE_BQR_FIELDS:
        if key not in data:
            continue
        if key in EDITABLE_BQR_INTEGER_FIELDS:
            normalized[key] = _coerce_int(data.get(key), 0)
        elif key == 'data':
            normalized[key] = _normalize_display_date(data.get(key))
        else:
            normalized[key] = str(data.get(key) or '').strip()
    return normalized


def _source_bqr_for_record(cur: sqlite3.Cursor, source: str, rid: int, archived: bool = False) -> str:
    source = str(source or '').strip().lower()
    if source in {'id_ckd', 'id_ckd_arquivo'}:
        table_name = 'id_ckd_arquivo' if archived else 'id_ckd'
        if source != table_name:
            raise ValueError('Origem invalida para esta aba.')
        cur.execute(f'SELECT COALESCE(bqr, "") AS bqr FROM {table_name} WHERE id=?', (rid,))
    elif source in {'id_subpartes', 'id_subpartes_arquivo'}:
        table_name = 'id_subpartes_arquivo' if archived else 'id_subpartes'
        if source != table_name:
            raise ValueError('Origem invalida para esta aba.')
        if not _table_exists(cur, table_name):
            raise ValueError('Tabela de Sub-Partes nao disponivel.')
        cur.execute(f'SELECT COALESCE("BQR", "") AS bqr FROM {table_name} WHERE id=?', (rid,))
    else:
        raise ValueError('Origem invalida para edicao.')
    row = cur.fetchone()
    if not row:
        raise LookupError('BQR nao encontrado.')
    return str(row['bqr'] if isinstance(row, sqlite3.Row) else row[0] or '').strip()


def _update_by_bqr(cur: sqlite3.Cursor, table_name: str, bqr_column: str, column_map: dict[str, str], updates: dict, where_column_expr: str | None = None) -> int:
    columns = _table_columns(cur, table_name)
    if not columns:
        return 0

    assignments = []
    params = []
    for key, column_name in column_map.items():
        if key not in updates or column_name not in columns:
            continue
        assignments.append(f'{_quote_identifier(column_name)}=?')
        params.append(updates[key])
    if not assignments:
        return 0

    where_expr = where_column_expr or _quote_identifier(bqr_column)
    params.append(updates['_bqr'])
    cur.execute(
        f'''
        UPDATE {_quote_identifier(table_name)}
           SET {", ".join(assignments)}
         WHERE UPPER(TRIM(COALESCE({where_expr}, ''))) = UPPER(TRIM(?))
        ''',
        params,
    )
    return int(cur.rowcount or 0)


def _refresh_ckd_titles(cur: sqlite3.Cursor, table_name: str, bqr: str) -> None:
    columns = _table_columns(cur, table_name)
    if not {'titulo_concatenado', 'bqr', 'part_number', 'part_name'}.issubset(columns):
        return
    cur.execute(
        f'''
        UPDATE {_quote_identifier(table_name)}
           SET titulo_concatenado = TRIM(COALESCE(bqr, '') || ' ' || COALESCE(part_number, '') || ' ' || COALESCE(part_name, ''))
         WHERE UPPER(TRIM(COALESCE(bqr, ''))) = UPPER(TRIM(?))
        ''',
        (bqr,),
    )


def _update_master_lists_for_bqr(cur: sqlite3.Cursor, bqr: str, updates: dict) -> int:
    master_updates = {
        'marca': 'Marca',
        'part_number': 'Part Number',
        'part_name': 'Part Name',
        'qtde': 'Qtde',
    }
    changed = 0
    try:
        from app.routes.sqe.administrativo.lista_mestra import MASTER_LIST_DEFS, _ensure_table_with_fields
    except Exception:
        return 0

    payload = {**updates, '_bqr': bqr}
    for config in MASTER_LIST_DEFS.values():
        for table_key in ('table_name', 'archive_table_name'):
            table_name = str(config.get(table_key) or '').strip()
            if not table_name:
                continue
            try:
                _ensure_table_with_fields(cur, table_name, config['fields'])
                changed += _update_by_bqr(cur, table_name, 'BQR', master_updates, payload)
            except Exception:
                continue
    return changed


def _update_galpao_for_bqr(cur: sqlite3.Cursor, bqr: str, updates: dict) -> int:
    changed = 0
    payload = {**updates, '_bqr': bqr}
    for table_name, column_map in GALPAO_EDIT_TABLES.items():
        bqr_column = 'bqrmov' if table_name == 'bd_galpao_idmov' else 'bqr'
        changed += _update_by_bqr(cur, table_name, bqr_column, column_map, payload)
    return changed


def _update_bqr_information(cur: sqlite3.Cursor, bqr: str, updates: dict) -> dict:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        raise ValueError('BQR invalido para edicao.')
    if not updates:
        raise ValueError('Nenhuma informacao editavel enviada.')

    payload = {**updates, '_bqr': target_bqr}
    totals = {
        'id_ckd': 0,
        'id_ckd_arquivo': 0,
        'id_subpartes': 0,
        'id_subpartes_arquivo': 0,
        'listas_mestras': 0,
        'galpao': 0,
    }
    ckd_map = {key: key for key in EDITABLE_BQR_FIELDS}
    for table_name in ('id_ckd', 'id_ckd_arquivo'):
        totals[table_name] += _update_by_bqr(cur, table_name, 'bqr', ckd_map, payload)
        if any(key in updates for key in ('part_number', 'part_name')):
            _refresh_ckd_titles(cur, table_name, target_bqr)

    for table_name in ('id_subpartes', 'id_subpartes_arquivo'):
        totals[table_name] += _update_by_bqr(cur, table_name, 'BQR', SUBPARTES_EDIT_FIELD_MAP, payload)

    totals['listas_mestras'] = _update_master_lists_for_bqr(cur, target_bqr, updates)
    totals['galpao'] = _update_galpao_for_bqr(cur, target_bqr, updates)
    totals['total'] = sum(int(value or 0) for value in totals.values())
    return totals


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
                'titulo_concatenado LIKE ?',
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


def _fetch_filter_options(cur: sqlite3.Cursor, base_sql: str) -> dict:
    def distinct_values(column_name: str) -> list[str]:
        cur.execute(
            f"""
            SELECT DISTINCT {column_name}
              FROM ({base_sql}) src
             WHERE COALESCE(TRIM({column_name}), '') <> ''
             ORDER BY UPPER({column_name}) ASC
            """
        )
        return [str(row[0]).strip() for row in cur.fetchall() if row[0] is not None and str(row[0]).strip()]

    cur.execute(f"SELECT DISTINCT ano FROM ({base_sql}) src WHERE IFNULL(ano, 0) > 0 ORDER BY ano DESC")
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
    # Guarantee Sub-Parte schema before querying unions that reference new columns.
    ensure_id_subpartes_tables()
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

    last_exc = None
    for attempt in range(SQLITE_BUSY_RETRIES):
        conn = _get_conn()
        try:
            cur = conn.cursor()
            base_sql = _base_rows_sql(table_name, cur)
            cur.execute(f'SELECT COUNT(*) AS c FROM ({base_sql}) src {where}', params)
            total = int(cur.fetchone()[0] or 0)
            select_sql = f"SELECT {', '.join(LIST_COLUMNS)} FROM ({base_sql}) src {where} {order_clause}"
            query_params = list(params)
            if include_pagination:
                select_sql += ' LIMIT ? OFFSET ?'
                query_params.extend([per_page, offset])
            cur.execute(select_sql, query_params)
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                row['part_name_eng'] = _get_part_name_eng_by_pn(row.get('part_number') or '') or ''
            filters = _fetch_filter_options(cur, base_sql)
            break
        except sqlite3.OperationalError as exc:
            last_exc = exc
            if (not _is_locked_error(exc)) or attempt == SQLITE_BUSY_RETRIES - 1:
                raise
            time.sleep(SQLITE_BUSY_RETRY_SLEEP_SECONDS * (attempt + 1))
        finally:
            conn.close()
    else:
        raise last_exc or sqlite3.OperationalError('database is locked')

    payload = {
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
    }
    if include_pagination:
        payload['pages'] = max(1, (total + per_page - 1) // per_page)
    return payload


def _export_table_rows(table_name: str):
    # Respeitar paginação para evitar timeout em tabelas grandes
    # Se page/per_page não forem passados, usa valores padrão razoáveis
    args = request.args.copy()
    if 'per_page' not in args:
        args = args.to_dict()
        args['per_page'] = '1000'  # Limite padrão de 1000 registros por export
    
    payload = _query_table_rows(table_name, args, include_pagination=True)
    cols = list(LIST_COLUMNS)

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
        filename = f'registros_{label}_{stamp}_pag{page}de{total_pages}.xlsx'
    else:
        filename = f'registros_{label}_{stamp}.xlsx'
    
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
                normalized['tipo_id'] = 'REPOSIÇÃO'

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
                row_data['tipo_id'] = 'REPOSIÇÃO'
            if 'qtde' in row_data:
                row_data['qtde'] = _coerce_int(row_data.get('qtde'), 0)
            if not row_data.get('status_registro'):
                row_data['status_registro'] = 'ATIVO'
            row_data['titulo_concatenado'] = _title_value(row_data)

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
    cur.execute('SELECT * FROM id_ckd WHERE id=?', (rid,))
    row = cur.fetchone()
    if not row:
        return {'ok': False, 'error': f'ID {rid} não encontrado.'}

    cur.execute('PRAGMA table_info(id_ckd_arquivo)')
    cols = [item[1] for item in cur.fetchall() if item[1] != 'id']
    data_map = {col: row[col] for col in cols if col in row.keys()}
    bqr = str(data_map.get('bqr') or '').strip()

    existing_row = None
    if bqr:
        cur.execute('SELECT id FROM id_ckd_arquivo WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?)) ORDER BY id DESC LIMIT 1', (bqr,))
        existing_row = cur.fetchone()

    if existing_row:
        set_clause = ', '.join([f'{col}=?' for col in cols])
        cur.execute(f'UPDATE id_ckd_arquivo SET {set_clause} WHERE id=?', [data_map.get(col) for col in cols] + [existing_row[0]])
        archived_id = int(existing_row[0])
    else:
        placeholders = ','.join(['?'] * len(cols))
        cur.execute(f"INSERT INTO id_ckd_arquivo ({','.join(cols)}) VALUES ({placeholders})", [data_map.get(col) for col in cols])
        archived_id = int(cur.lastrowid)

    cur.execute('DELETE FROM id_ckd WHERE id=?', (rid,))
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
        bqrs: list[str] = []
        folders_removed = 0

        for row in rows:
            rid = int((row['id'] if isinstance(row, sqlite3.Row) else row[0]) or 0)
            bqr = str((row['bqr'] if isinstance(row, sqlite3.Row) else row[1]) or '').strip()
            tipo_id = str((row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]) or '').strip()
            if rid > 0:
                deleted_ids.append(rid)
            if bqr:
                bqrs.append(bqr)
            folder_removed, _folder_path = _remove_evidence_tree(bqr, tipo_id)
            if folder_removed:
                folders_removed += 1

        cur.execute(f'DELETE FROM {table_name}')

        for bqr in sorted(set(bqrs)):
            _delete_from_table_if_exists(cur, 'pendencias_sqe', 'bqr=?', (bqr,))

        if bqrs:
            try:
                from app.routes.sqe.administrativo.lista_mestra import delete_master_rows_by_bqrs

                delete_master_rows_by_bqrs(cur, bqrs)
            except Exception:
                pass

        if table_name == 'id_ckd' and deleted_ids:
            placeholders = ','.join(['?'] * len(deleted_ids))
            _delete_from_table_if_exists(cur, 'relatorios_status', f'rid IN ({placeholders})', tuple(deleted_ids))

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


@bp.route('/sqe/administrativo/registros')
@login_required
def sq_registros():
    _normalized_types_on_tables()
    return render_template('sqe/administrativo/registros.html', system_name='sqe')


@bp.get('/sqe/administrativo/registros/data')
@login_required
def sq_registros_data():
    return jsonify(_query_table_rows('id_ckd', request.args, include_pagination=True))


@bp.get('/sqe/administrativo/registros/export')
@login_required
def sq_registros_export():
    return _export_table_rows('id_ckd')


@bp.post('/sqe/administrativo/registros/import')
@login_required
def sq_registros_import():
    return _import_into_table('id_ckd')


@bp.post('/sqe/administrativo/registros/clear')
@login_required
def sq_registros_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_ckd'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/registros/<int:rid>/detail')
@login_required
def sq_registros_detail(rid: int):
    source = str(request.args.get('source') or 'id_ckd').strip().lower()
    if source not in {'id_ckd', 'id_subpartes'}:
        return jsonify({'ok': False, 'error': 'Origem inválida para detalhes.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if source == 'id_subpartes':
            if not _table_exists(cur, 'id_subpartes'):
                return jsonify({'ok': False, 'error': 'Tabela de Sub-Partes não disponível.'}), 404
            cur.execute(
                '''
                SELECT
                    id,
                    COALESCE("BQR", '') AS bqr,
                    'SUB-PARTES' AS tipo_id,
                    COALESCE("Data", '') AS data,
                    COALESCE("Colaborador", '') AS colaborador,
                    COALESCE("Marca", '') AS marca,
                    COALESCE("Modelo", '') AS modelo,
                    COALESCE("Part number", '') AS part_number,
                    COALESCE("Part Name", '') AS part_name,
                    COALESCE("Qtd_Subparte", 0) AS qtde,
                    COALESCE("Lote", '') AS lote,
                    COALESCE("Motivo", '') AS descricao_problema,
                    COALESCE("Sub Number", '') AS sub_number,
                    COALESCE("Sub Name", '') AS sub_name,
                    id AS id_ano,
                    CASE
                      WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                      THEN CAST(substr("Data", 7, 4) AS INTEGER)
                      WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                      THEN CAST(substr("Data", 1, 4) AS INTEGER)
                      ELSE 0
                    END AS ano,
                                        COALESCE(status_registro, 'ATIVO') AS status_registro,
                    'id_subpartes' AS source_table
                  FROM id_subpartes
                 WHERE id=?
                ''',
                (rid,),
            )
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID não encontrado'}), 404
            item = dict(row)
        else:
            cur.execute('SELECT *, "id_ckd" AS source_table FROM id_ckd WHERE id=?', (rid,))
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID não encontrado'}), 404
            item = dict(row)

        item['part_name_eng'] = _get_part_name_eng_by_pn(item.get('part_number') or '') or ''
        return jsonify({'ok': True, 'item': item})
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/<int:rid>/update')
@login_required
def sq_registros_update(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    source = str(request.args.get('source') or 'id_ckd').strip().lower()
    payload = request.get_json(silent=True) or {}
    updates = _normalize_edit_payload(payload)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        bqr = _source_bqr_for_record(cur, source, rid, archived=False)
        totals = _update_bqr_information(cur, bqr, updates)
        conn.commit()
        return jsonify({'ok': True, 'bqr': bqr, 'updated': totals})
    except LookupError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/<int:rid>/delete')
@login_required
def sq_registros_delete(rid: int):
    source = str(request.args.get('source') or 'id_ckd').strip().lower()
    if source not in {'id_ckd', 'id_subpartes'}:
        return jsonify({'ok': False, 'error': 'Origem inválida para exclusão.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()

        if source == 'id_subpartes':
            if not _table_exists(cur, 'id_subpartes'):
                return jsonify({'ok': False, 'error': 'Tabela de Sub-Partes não disponível.'}), 404
            cur.execute('SELECT id, COALESCE("BQR", "") AS bqr FROM id_subpartes WHERE id=?', (rid,))
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID Sub-Parte não encontrado'}), 404
            bqr = row['bqr'] if isinstance(row, sqlite3.Row) else row[1]
            tipo_id = 'SUB-PARTES'
        else:
            cur.execute('SELECT id, bqr, tipo_id FROM id_ckd WHERE id=?', (rid,))
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID não encontrado'}), 404
            bqr = row['bqr'] if isinstance(row, sqlite3.Row) else row[1]
            tipo_id = row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]

        try:
            folder_removed, folder_path = _remove_evidence_tree(bqr, tipo_id)
        except Exception as exc:
            return jsonify({'ok': False, 'error': f'Falha ao remover a pasta de evidências: {exc}'}), 500

        if source == 'id_subpartes':
            cur.execute('DELETE FROM id_subpartes WHERE id=?', (rid,))
            _delete_from_table_if_exists(cur, 'id_subpartes_arquivo', '"BQR"=?', (bqr,))
        else:
            cur.execute('DELETE FROM id_ckd WHERE id=?', (rid,))
            _delete_from_table_if_exists(cur, 'id_ckd_arquivo', 'bqr=?', (bqr,))

        try:
            from app.routes.sqe.administrativo.lista_mestra import delete_master_rows_by_bqrs

            delete_master_rows_by_bqrs(cur, [bqr])
        except Exception:
            pass
        _delete_from_table_if_exists(cur, 'pendencias_sqe', 'bqr=?', (bqr,))
        if source == 'id_ckd':
            _delete_from_table_if_exists(cur, 'relatorios_status', 'rid=?', (rid,))

        if source == 'id_subpartes':
            if _table_exists(cur, 'id_subpartes'):
                _reset_table_sequence(cur, 'id_subpartes')
            if _table_exists(cur, 'id_subpartes_arquivo'):
                _reset_table_sequence(cur, 'id_subpartes_arquivo')
        else:
            _reset_table_sequence(cur, 'id_ckd')
            _reset_table_sequence(cur, 'id_ckd_arquivo')

        conn.commit()
        return jsonify({
            'ok': True,
            'deleted': rid,
            'bqr': bqr,
            'source_table': source,
            'folder_removed': folder_removed,
            'folder_path': folder_path,
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/<int:rid>/archive')
@login_required
def sq_registros_archive(rid: int):
    conn = _get_conn()
    try:
        cur = conn.cursor()
        result = _archive_record(cur, rid)
        if not result.get('ok'):
            return jsonify(result), 404
        _reset_table_sequence(cur, 'id_ckd')
        conn.commit()
        return jsonify(result)
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/archive-bulk')
@login_required
def sq_registros_archive_bulk():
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
        _reset_table_sequence(cur, 'id_ckd')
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


@bp.get('/sqe/administrativo/registros/arquivo/data')
@login_required
def sq_registros_arquivo_data():
    return jsonify(_query_table_rows('id_ckd_arquivo', request.args, include_pagination=True))


@bp.get('/sqe/administrativo/registros/arquivo/export')
@login_required
def sq_registros_arquivo_export():
    return _export_table_rows('id_ckd_arquivo')


@bp.post('/sqe/administrativo/registros/arquivo/import')
@login_required
def sq_registros_arquivo_import():
    return _import_into_table('id_ckd_arquivo')


@bp.post('/sqe/administrativo/registros/arquivo/clear')
@login_required
def sq_registros_arquivo_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_ckd_arquivo'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/registros/arquivo/<int:rid>/detail')
@login_required
def sq_registros_arquivo_detail(rid: int):
    source = str(request.args.get('source') or 'id_ckd_arquivo').strip().lower()
    if source not in {'id_ckd_arquivo', 'id_subpartes_arquivo'}:
        return jsonify({'ok': False, 'error': 'Origem inválida para detalhes do arquivo.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if source == 'id_subpartes_arquivo':
            if not _table_exists(cur, 'id_subpartes_arquivo'):
                return jsonify({'ok': False, 'error': 'Tabela de Sub-Partes (arquivo) não disponível.'}), 404
            cur.execute(
                '''
                SELECT
                    id,
                    COALESCE("BQR", '') AS bqr,
                    'SUB-PARTES' AS tipo_id,
                    COALESCE("Data", '') AS data,
                    COALESCE("Colaborador", '') AS colaborador,
                    COALESCE("Marca", '') AS marca,
                    COALESCE("Modelo", '') AS modelo,
                    COALESCE("Part number", '') AS part_number,
                    COALESCE("Part Name", '') AS part_name,
                    COALESCE("Qtd_Subparte", 0) AS qtde,
                    COALESCE("Lote", '') AS lote,
                    COALESCE("Motivo", '') AS descricao_problema,
                    COALESCE("Sub Number", '') AS sub_number,
                    COALESCE("Sub Name", '') AS sub_name,
                    id AS id_ano,
                    CASE
                      WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                      THEN CAST(substr("Data", 7, 4) AS INTEGER)
                      WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                      THEN CAST(substr("Data", 1, 4) AS INTEGER)
                      ELSE 0
                    END AS ano,
                    'ATIVO' AS status_registro,
                    'id_subpartes_arquivo' AS source_table
                  FROM id_subpartes_arquivo
                 WHERE id=?
                ''',
                (rid,),
            )
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID não encontrado no arquivo'}), 404
            return jsonify({'ok': True, 'item': dict(row)})

        cur.execute('SELECT *, "id_ckd_arquivo" AS source_table FROM id_ckd_arquivo WHERE id=?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID não encontrado no arquivo'}), 404
        return jsonify({'ok': True, 'item': dict(row)})
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/arquivo/<int:rid>/update')
@login_required
def sq_registros_arquivo_update(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    source = str(request.args.get('source') or 'id_ckd_arquivo').strip().lower()
    payload = request.get_json(silent=True) or {}
    updates = _normalize_edit_payload(payload)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        bqr = _source_bqr_for_record(cur, source, rid, archived=True)
        totals = _update_bqr_information(cur, bqr, updates)
        conn.commit()
        return jsonify({'ok': True, 'bqr': bqr, 'updated': totals})
    except LookupError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/arquivo/<int:rid>/delete')
@login_required
def sq_registros_arquivo_delete(rid: int):
    source = str(request.args.get('source') or 'id_ckd_arquivo').strip().lower()
    if source not in {'id_ckd_arquivo', 'id_subpartes_arquivo'}:
        return jsonify({'ok': False, 'error': 'Origem inválida para exclusão no arquivo.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()

        if source == 'id_subpartes_arquivo':
            if not _table_exists(cur, 'id_subpartes_arquivo'):
                return jsonify({'ok': False, 'error': 'Tabela de Sub-Partes (arquivo) não disponível.'}), 404
            cur.execute('SELECT id, COALESCE("BQR", "") AS bqr FROM id_subpartes_arquivo WHERE id=?', (rid,))
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID Sub-Parte não encontrado no arquivo'}), 404
            bqr = row['bqr'] if isinstance(row, sqlite3.Row) else row[1]
            tipo_id = 'SUB-PARTES'
        else:
            cur.execute('SELECT id, bqr, tipo_id FROM id_ckd_arquivo WHERE id=?', (rid,))
            row = cur.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'ID não encontrado no arquivo'}), 404
            bqr = row['bqr'] if isinstance(row, sqlite3.Row) else row[1]
            tipo_id = row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]

        try:
            folder_removed, folder_path = _remove_evidence_tree(bqr, tipo_id)
        except Exception as exc:
            return jsonify({'ok': False, 'error': f'Falha ao remover a pasta de evidências: {exc}'}), 500

        if source == 'id_subpartes_arquivo':
            cur.execute('DELETE FROM id_subpartes_arquivo WHERE id=?', (rid,))
        else:
            cur.execute('DELETE FROM id_ckd_arquivo WHERE id=?', (rid,))

        try:
            from app.routes.sqe.administrativo.lista_mestra import delete_master_rows_by_bqrs

            delete_master_rows_by_bqrs(cur, [bqr])
        except Exception:
            pass
        _delete_from_table_if_exists(cur, 'pendencias_sqe', 'bqr=?', (bqr,))

        if source == 'id_subpartes_arquivo':
            if _table_exists(cur, 'id_subpartes_arquivo'):
                _reset_table_sequence(cur, 'id_subpartes_arquivo')
        else:
            _reset_table_sequence(cur, 'id_ckd_arquivo')

        conn.commit()
        return jsonify({
            'ok': True,
            'deleted': rid,
            'bqr': bqr,
            'source_table': source,
            'folder_removed': folder_removed,
            'folder_path': folder_path,
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()
