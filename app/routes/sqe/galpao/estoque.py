from __future__ import annotations

import os
from datetime import date, datetime
from io import BytesIO
import unicodedata

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.logistica.administrativo.lista_mestra import _lookup_audit_map, _resolve_reposicao_dynamic_values


TABLE_NAME = 'bd_galpao_estoque'
SAIDAS_TABLE_NAME = 'bd_galpao_saidas'  # definida em saidas.py; importar de lá criaria ciclo
LIST_COLUMNS = (
    'id',
    'bqr',
    'part_number',
    'part_name',
    'qtde',
    'tipo',
    'coletado',
    'data_coleta',
    'endereco',
    'obs_transferencia',
)
EXPORT_HEADERS = {
    'id': 'ID',
    'bqr': 'BQR',
    'approval_status_label': 'Valida\u00e7\u00e3o BQR',
    'modelo_versao': 'Modelo/Vers\u00e3o',
    'part_number': 'Part Number',
    'part_name': 'Part Name',
    'qtde': 'Qtde',
    'tipo': 'Tipo',
    'coletado': 'Coletado',
    'data_coleta': 'Data Coleta',
    'endereco': 'Endereco',
    'obs_transferencia': 'Obs Transferencia',
}
EXPORT_COLUMNS = (
    'id', 'bqr', 'approval_status_label', 'modelo_versao',
    *LIST_COLUMNS[2:],
)
HEADER_ALIASES = {
    'id': 'id',
    'bqr': 'bqr',
    'partnumber': 'part_number',
    'part_number': 'part_number',
    'part number': 'part_number',
    'pn': 'part_number',
    'partname': 'part_name',
    'part_name': 'part_name',
    'part name': 'part_name',
    'qtde': 'qtde',
    'qtd': 'qtde',
    'quantidade': 'qtde',
    'tipo': 'tipo',
    'coletado': 'coletado',
    'data_coleta': 'data_coleta',
    'data coleta': 'data_coleta',
    'datacoleta': 'data_coleta',
    'endereco': 'endereco',
    'endereço': 'endereco',
    'obs_transferencia': 'obs_transferencia',
    'obs transferencia': 'obs_transferencia',
    'obstransferencia': 'obs_transferencia',
    'observacao transferencia': 'obs_transferencia',
    'observação transferência': 'obs_transferencia',
}
TRUTHY_VALUES = {'1', 'sim', 's', 'true', 'x', 'ok', 'coletado', 'yes'}
STATUS_ATIVO = 'ATIVO'
STATUS_CANCELADO = 'CANCELADO'
BRAND_FILTERS = {
    'chery': 'Chery',
    'changan': 'Changan',
    'nacional': 'Nacional',
    'outros': 'Outros',
}
AGING_FILTERS = {
    '0-30': 'Até 30 dias',
    '31-60': '31 a 60 dias',
    '61-90': '61 a 90 dias',
    '90+': 'Mais de 90 dias',
    'sem': 'Sem data de coleta',
}
APPROVAL_FILTERS = {
    'aprovado': 'Aprovado',
    'aguardando': 'Aguardando',
    'cancelado': 'Cancelado',
    'naoaplica': 'Não se aplica',
}
SORT_OPTIONS = ('recentes', 'aging_desc', 'aging_asc', 'qtde_desc', 'bqr', 'endereco')
ORIGIN_FILTERS = {
    'nacional': 'Nacional',
    'reposicao': 'Reposição',
    'logistica': 'Logística',
    'subparte': 'Subparte',
    'movimentacao': 'Movimentação',
}


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _normalize_header(value: object) -> str:
    raw = unicodedata.normalize('NFKD', str(value or '').strip().lower())
    raw = ''.join(char for char in raw if not unicodedata.combining(char))
    cleaned = []
    for char in raw:
        if char.isalnum():
            cleaned.append(char)
        elif char in {' ', '_', '-'}:
            cleaned.append(' ')
    normalized = ' '.join(''.join(cleaned).split())
    return normalized


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    if text.lower() == 'none':
        return ''
    return text


def _normalize_integer(value: object) -> int | None:
    if value in (None, ''):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except (TypeError, ValueError) as exc:
        raise ValueError(f'Valor numerico invalido: {value}') from exc


def _normalize_coletado(value: object) -> str:
    if value in (None, ''):
        return ''
    text = str(value).strip()
    if text.lower() in TRUTHY_VALUES:
        return 'SIM'
    if text.lower() in {'0', 'nao', 'não', 'n', 'false', 'pendente', 'no'}:
        return 'NAO'
    return text.upper()


def _sanitize_payload(payload: dict | None) -> dict:
    source = payload or {}
    return {
        'bqr': _normalize_text(source.get('bqr')),
        'part_number': _normalize_text(source.get('part_number')),
        'part_name': _normalize_text(source.get('part_name')),
        'qtde': _normalize_integer(source.get('qtde')),
        'tipo': _normalize_text(source.get('tipo')),
        'coletado': _normalize_coletado(source.get('coletado')),
        'data_coleta': _normalize_text(source.get('data_coleta')),
        'endereco': _normalize_text(source.get('endereco')),
        'obs_transferencia': _normalize_text(source.get('obs_transferencia')),
    }


def _normalize_bqr_key(value: object) -> str:
    return _normalize_text(value).upper()


def _normalize_lookup_key(value: object) -> str:
    normalized = unicodedata.normalize('NFKD', _normalize_text(value))
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return normalized.upper()


def _normalize_filter_key(value: object) -> str:
    normalized = unicodedata.normalize('NFKD', _normalize_text(value).lower())
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ''.join(char for char in normalized if char.isalnum())


def _infer_brand_key_from_bqr(value: object) -> str:
    text = _normalize_lookup_key(value)
    compact = ''.join(char for char in text if char.isalnum())
    if compact.startswith('CH') or text.startswith('CH-') or text.startswith('CH '):
        return 'chery'
    if compact.startswith('CG') or text.startswith('CG-') or text.startswith('CG '):
        return 'changan'
    if compact.startswith('NBR') or compact.startswith('NC') or 'NACIONAL' in text:
        return 'nacional'
    return 'outros'


def _infer_origin_key(item: dict) -> str:
    brand_key = _infer_brand_key_from_bqr(item.get('bqr'))
    if brand_key == 'nacional':
        return 'nacional'

    tipo_key = _normalize_filter_key(item.get('tipo'))
    bqr_key = _normalize_lookup_key(item.get('bqr'))
    if 'subparte' in tipo_key or '-SP-' in bqr_key:
        return 'subparte'
    if 'movimentacao' in tipo_key or 'retornodesaida' in tipo_key or '-MOV-' in bqr_key:
        return 'movimentacao'
    if tipo_key in {'logc', 'logistica'} or 'LQRC' in bqr_key:
        return 'logistica'
    return 'reposicao'


def _normalize_item_status(raw_status: object, raw_tipo: object = None) -> str:
    tipo = _normalize_text(raw_tipo).upper()
    status = _normalize_text(raw_status).upper() or STATUS_ATIVO
    if tipo == STATUS_CANCELADO or status == STATUS_CANCELADO:
        return STATUS_CANCELADO
    return STATUS_ATIVO


def _table_exists(cur, table_name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1", (table_name,))
    return cur.fetchone() is not None


def _table_columns(cur, table_name: str) -> set[str]:
    cur.execute(f'PRAGMA table_info({table_name})')
    return {str(row['name'] if isinstance(row, dict) else row[1]) for row in cur.fetchall() or []}


def _build_status_map(cur, bqrs: list[object]) -> dict[str, str]:
    keys = sorted({_normalize_bqr_key(bqr) for bqr in bqrs if _normalize_bqr_key(bqr)})
    if not keys:
        return {}

    placeholders = ','.join('?' for _ in keys)
    status_map: dict[str, str] = {}
    source_specs = (
        ('id_ckd', 'bqr', 'status_registro', 'tipo_id'),
        ('id_ckd_arquivo', 'bqr', 'status_registro', 'tipo_id'),
        ('id_subpartes', '"BQR"', 'status_registro', None),
        ('id_subpartes_arquivo', '"BQR"', 'status_registro', None),
    )

    for table_name, bqr_expr, status_expr, tipo_expr in source_specs:
        if not _table_exists(cur, table_name):
            continue
        tipo_sql = f'COALESCE({tipo_expr}, \"\")' if tipo_expr else "''"
        cur.execute(
            f'''
            SELECT
                UPPER(TRIM(COALESCE({bqr_expr}, ''))) AS bqr_key,
                COALESCE({status_expr}, '{STATUS_ATIVO}') AS status_registro,
                {tipo_sql} AS tipo_id
            FROM {table_name}
            WHERE UPPER(TRIM(COALESCE({bqr_expr}, ''))) IN ({placeholders})
            ''',
            keys,
        )
        for row in cur.fetchall():
            bqr_key = _normalize_bqr_key(row['bqr_key'])
            status = _normalize_item_status(row['status_registro'], row['tipo_id'])
            current = status_map.get(bqr_key)
            if current == STATUS_ATIVO:
                continue
            if status == STATUS_ATIVO or current is None:
                status_map[bqr_key] = status

    return status_map


def _build_reposicao_context_map(cur, bqrs: list[object]) -> dict[str, dict]:
    keys = sorted({_normalize_bqr_key(bqr) for bqr in bqrs if _normalize_bqr_key(bqr)})
    if not keys:
        return {}

    placeholders = ','.join('?' for _ in keys)
    source_specs = (
        ('id_ckd', 'bqr', 'tipo_id', 'status_registro'),
        ('id_ckd_arquivo', 'bqr', 'tipo_id', 'status_registro'),
        ('id_logistica', 'bqr', 'tipo_id', 'status_registro'),
        ('id_logistica_arquivo', 'bqr', 'tipo_id', 'status_registro'),
    )
    source_meta: dict[str, dict[str, str]] = {}
    for table_name, bqr_expr, tipo_expr, status_expr in source_specs:
        if not _table_exists(cur, table_name):
            continue
        columns = _table_columns(cur, table_name)
        description_expr = "''"
        if 'descricao_problema' in columns:
            description_expr = 'COALESCE(descricao_problema, "")'
        elif 'Motivo' in columns:
            description_expr = 'COALESCE("Motivo", "")'
        cur.execute(
            f'''
            SELECT
                UPPER(TRIM(COALESCE({bqr_expr}, ''))) AS bqr_key,
                COALESCE({tipo_expr}, '') AS tipo_id,
                COALESCE({status_expr}, '{STATUS_ATIVO}') AS status_registro,
                {description_expr} AS descricao_problema
            FROM {table_name}
            WHERE UPPER(TRIM(COALESCE({bqr_expr}, ''))) IN ({placeholders})
            ''',
            keys,
        )
        for row in cur.fetchall():
            bqr_key = _normalize_bqr_key(row['bqr_key'])
            if not bqr_key or bqr_key in source_meta:
                continue
            source_meta[bqr_key] = {
                'tipo_id': _normalize_text(row['tipo_id']),
                'status_registro': _normalize_item_status(row['status_registro'], row['tipo_id']),
                'descricao_problema': _normalize_text(row['descricao_problema']),
            }

    master_rows: list[tuple[str, str]] = []
    master_specs = (
        ('sqe', 'bd_sqe_lm_reposicao'),
        ('logistica', 'bd_log_lm_reposicao'),
    )
    for bind, table_name in master_specs:
        conn = get_conn(bind)
        try:
            master_cur = conn.cursor()
            if not _table_exists(master_cur, table_name):
                continue
            master_cur.execute(
                f'''
                SELECT
                    UPPER(TRIM(COALESCE("BQR", ''))) AS bqr_key,
                    COALESCE("DMS", '') AS dms
                FROM {table_name}
                WHERE UPPER(TRIM(COALESCE("BQR", ''))) IN ({placeholders})
                ''',
                keys,
            )
            for row in master_cur.fetchall() or []:
                bqr_key = _normalize_bqr_key(row['bqr_key'])
                if not bqr_key:
                    continue
                master_rows.append((bqr_key, _normalize_text(row['dms'])))
        finally:
            conn.close()

    audit_map = _lookup_audit_map([dms for _bqr, dms in master_rows])
    master_status_map: dict[str, str] = {}
    for bqr_key, dms in master_rows:
        if bqr_key in master_status_map:
            continue
        master_status_map[bqr_key] = _resolve_reposicao_dynamic_values(dms, audit_map)['status_dms']

    context_map: dict[str, dict] = {}
    for bqr_key in keys:
        source = source_meta.get(bqr_key) or {}
        tipo_key = _normalize_lookup_key(source.get('tipo_id'))
        source_status_key = _normalize_lookup_key(source.get('status_registro'))
        master_status = _normalize_text(master_status_map.get(bqr_key))
        master_status_key = _normalize_lookup_key(master_status)
        is_reposicao = bool(master_status) or tipo_key == 'LOG C' or 'REPOS' in tipo_key or 'BQRC' in bqr_key or 'LQRC' in bqr_key
        if not is_reposicao:
            continue

        if source_status_key == STATUS_CANCELADO or master_status_key == STATUS_CANCELADO:
            status_label = 'Cancelado'
            status_tone = 'cancelled'
            status_raw = 'CANCELADO'
        elif master_status_key == 'AGREED':
            status_label = 'Aprovado'
            status_tone = 'approved'
            status_raw = master_status or 'Agreed'
        else:
            status_label = 'Aguardando'
            status_tone = 'pending'
            status_raw = master_status or 'PARA ENVIAR'

        context_map[bqr_key] = {
            'is_reposicao': True,
            'approval_status_raw': status_raw,
            'approval_status_label': status_label,
            'approval_status_tone': status_tone,
            'descricao_problema': _normalize_text(source.get('descricao_problema')),
        }

    return context_map


def _build_vehicle_context_map(bqrs: list[object]) -> dict[str, str]:
    keys = sorted({_normalize_bqr_key(bqr) for bqr in bqrs if _normalize_bqr_key(bqr)})
    if not keys:
        return {}

    placeholders = ','.join('?' for _ in keys)
    source_specs = (
        ('sqe', 'id_ckd', 'bqr', 'modelo'),
        ('sqe', 'id_ckd_arquivo', 'bqr', 'modelo'),
        ('sqe', 'id_subpartes', '"BQR"', '"Modelo"'),
        ('sqe', 'id_subpartes_arquivo', '"BQR"', '"Modelo"'),
        ('sqe', 'bd_galpao_idmov', 'bqrmov', 'modelo'),
        ('logistica', 'id_logistica', 'bqr', 'modelo'),
        ('logistica', 'id_logistica_arquivo', 'bqr', 'modelo'),
    )
    result: dict[str, str] = {}
    connections: dict[str, object] = {}
    try:
        for bind, table_name, bqr_expr, model_expr in source_specs:
            conn = connections.get(bind)
            if conn is None:
                conn = get_conn(bind)
                connections[bind] = conn
            cur = conn.cursor()
            if not _table_exists(cur, table_name):
                continue
            columns = {column.lower() for column in _table_columns(cur, table_name)}
            if model_expr.strip('"').lower() not in columns:
                continue
            cur.execute(
                f'''
                SELECT
                    UPPER(TRIM(COALESCE({bqr_expr}, ''))) AS bqr_key,
                    COALESCE({model_expr}, '') AS modelo_versao
                FROM {table_name}
                WHERE UPPER(TRIM(COALESCE({bqr_expr}, ''))) IN ({placeholders})
                  AND TRIM(COALESCE({model_expr}, '')) <> ''
                ORDER BY rowid DESC
                ''',
                keys,
            )
            for row in cur.fetchall() or []:
                bqr_key = _normalize_bqr_key(row['bqr_key'])
                model = _normalize_text(row['modelo_versao'])
                if bqr_key and model:
                    result.setdefault(bqr_key, model)
    finally:
        for conn in connections.values():
            conn.close()
    return result


def _apply_item_status(
    item: dict,
    status_map: dict[str, str],
    reposicao_context_map: dict[str, dict] | None = None,
    vehicle_context_map: dict[str, str] | None = None,
) -> dict:
    bqr_key = _normalize_bqr_key(item.get('bqr'))
    status = status_map.get(bqr_key, STATUS_ATIVO)
    reposicao_context = (reposicao_context_map or {}).get(bqr_key) or {}
    is_cancelado = status == STATUS_CANCELADO or reposicao_context.get('approval_status_tone') == 'cancelled'
    brand_key = _infer_brand_key_from_bqr(item.get('bqr'))
    item['status_registro'] = STATUS_CANCELADO if is_cancelado else status
    item['is_cancelado'] = is_cancelado
    item['status_label'] = 'Cancelado' if item['is_cancelado'] else 'Ativo'
    item['status_key'] = 'cancelado' if item['is_cancelado'] else 'ativo'
    item['marca_key'] = brand_key
    item['marca_label'] = BRAND_FILTERS.get(brand_key, 'Outros')
    item['origem_key'] = _infer_origin_key(item)
    item['origem_label'] = ORIGIN_FILTERS.get(item['origem_key'], 'Reposição')
    item['is_reposicao'] = bool(reposicao_context.get('is_reposicao'))
    item['approval_status_raw'] = reposicao_context.get('approval_status_raw', '')
    item['approval_status_label'] = reposicao_context.get('approval_status_label', '')
    item['approval_status_tone'] = reposicao_context.get('approval_status_tone', '')
    item['descricao_problema'] = reposicao_context.get('descricao_problema', '') if item['is_reposicao'] else ''
    item['modelo_versao'] = (vehicle_context_map or {}).get(bqr_key, '')
    return item


def ensure_bd_galpao_estoque_table() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                id INTEGER PRIMARY KEY,
                bqr TEXT,
                part_number TEXT,
                part_name TEXT,
                qtde INTEGER,
                tipo TEXT,
                coletado TEXT,
                data_coleta TEXT,
                endereco TEXT,
                obs_transferencia TEXT
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({TABLE_NAME})')
        existing = {row[1] for row in cur.fetchall()}
        missing_columns = {
            'bqr': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'qtde': 'INTEGER',
            'tipo': 'TEXT',
            'coletado': 'TEXT',
            'data_coleta': 'TEXT',
            'endereco': 'TEXT',
            'obs_transferencia': 'TEXT',
        }
        for column_name, column_type in missing_columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {TABLE_NAME} ADD COLUMN {column_name} {column_type}')
        conn.commit()
    finally:
        conn.close()


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administrador pode usar esta ferramenta.'}), 403


def next_stock_id(cur) -> int:
    """Próximo ID de linha sem reaproveitar IDs que já saíram do estoque.

    As saídas guardam o ID da linha; reutilizar MAX(id)+1 do estoque depois que os
    últimos IDs saem faria uma peça nova herdar o número de uma saída antiga.
    """
    cur.execute(f'SELECT COALESCE(MAX(id), 0) FROM {TABLE_NAME}')
    highest = int(cur.fetchone()[0] or 0)
    cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (SAIDAS_TABLE_NAME,))
    if cur.fetchone() is not None:
        cur.execute(f'PRAGMA table_info({SAIDAS_TABLE_NAME})')
        columns = {row[1] for row in cur.fetchall()}
        expressions = ['MAX(id)'] + (['MAX(id_estoque)'] if 'id_estoque' in columns else [])
        cur.execute(f'SELECT {", ".join(expressions)} FROM {SAIDAS_TABLE_NAME}')
        highest = max([highest, *(int(value or 0) for value in cur.fetchone())])
    return highest + 1


_next_available_id = next_stock_id


def _upsert_row(cur, row_id: int, payload: dict) -> None:
    values = [
        row_id,
        payload.get('bqr') or '',
        payload.get('part_number') or '',
        payload.get('part_name') or '',
        payload.get('qtde'),
        payload.get('tipo') or '',
        payload.get('coletado') or '',
        payload.get('data_coleta') or '',
        payload.get('endereco') or '',
        payload.get('obs_transferencia') or '',
    ]
    cur.execute(
        f'''
        INSERT INTO {TABLE_NAME} (
            id, bqr, part_number, part_name, qtde, tipo, coletado, data_coleta, endereco, obs_transferencia
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            bqr = excluded.bqr,
            part_number = excluded.part_number,
            part_name = excluded.part_name,
            qtde = excluded.qtde,
            tipo = excluded.tipo,
            coletado = excluded.coletado,
            data_coleta = excluded.data_coleta,
            endereco = excluded.endereco,
            obs_transferencia = excluded.obs_transferencia
        ''',
        values,
    )


def save_galpao_estoque_item(payload: dict | None = None, row_id: int | None = None) -> dict:
    ensure_bd_galpao_estoque_table()
    normalized = _sanitize_payload(payload)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        target_id = int(row_id) if row_id is not None else _next_available_id(cur)
        if target_id < 1:
            raise ValueError('O ID deve ser maior que zero.')
        _upsert_row(cur, target_id, normalized)
        conn.commit()
        cur.execute(f'SELECT {", ".join(LIST_COLUMNS)} FROM {TABLE_NAME} WHERE id = ?', (target_id,))
        row = cur.fetchone()
        return dict(row) if row else {'id': target_id, **normalized}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _today() -> date:
    from app.timezone_utils import brasilia_now
    return brasilia_now().date()


def _matches_filtered_status(item: dict, status_filter: str) -> bool:
    if not status_filter:
        return True
    if status_filter == 'cancelado':
        return bool(item.get('is_cancelado'))
    if status_filter == 'ativo':
        return not bool(item.get('is_cancelado'))
    return True


def _parse_collection_date(value: object) -> date | None:
    raw = _normalize_text(value)
    if not raw:
        return None
    for pattern in ('%d/%m/%Y', '%Y-%m-%d', '%d/%m/%Y %H:%M', '%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(raw[:19], pattern).date()
        except ValueError:
            continue
    return None


def _aging_bucket(days: int | None) -> str:
    # Mesmas faixas do selo de aging da tela (30/60/90 dias).
    if days is None:
        return 'sem'
    if days > 90:
        return '90+'
    if days > 60:
        return '61-90'
    if days > 30:
        return '31-60'
    return '0-30'


def _apply_aging(item: dict, today: date) -> dict:
    collected = _parse_collection_date(item.get('data_coleta'))
    days = max(0, (today - collected).days) if collected else None
    item['aging_dias'] = days
    item['aging_faixa'] = _aging_bucket(days)
    return item


def _approval_key(item: dict) -> str:
    if not item.get('is_reposicao'):
        return 'naoaplica'
    tone = _normalize_text(item.get('approval_status_tone')).lower()
    if tone == 'approved':
        return 'aprovado'
    if tone == 'cancelled':
        return 'cancelado'
    return 'aguardando'


def _sort_items(items: list[dict], order: str) -> list[dict]:
    if order == 'aging_desc':
        return sorted(items, key=lambda item: (item.get('aging_dias') is None, -(item.get('aging_dias') or 0)))
    if order == 'aging_asc':
        return sorted(items, key=lambda item: (item.get('aging_dias') is None, item.get('aging_dias') or 0))
    if order == 'qtde_desc':
        return sorted(items, key=lambda item: -int(item.get('qtde') or 0))
    if order == 'bqr':
        return sorted(items, key=lambda item: _normalize_lookup_key(item.get('bqr')))
    if order == 'endereco':
        return sorted(items, key=lambda item: (not _normalize_text(item.get('endereco')), _normalize_lookup_key(item.get('endereco'))))
    return items


def _count_by(items: list[dict], key_fn, keys) -> dict:
    counts = {key: 0 for key in keys}
    for item in items:
        key = key_fn(item)
        if key in counts:
            counts[key] += 1
    return counts


def _build_summary(items: list[dict]) -> dict:
    return {
        'total_rows': len(items),
        'piece_quantity': sum(int(item.get('qtde') or 0) for item in items),
        'collected_rows': sum(1 for item in items if _normalize_coletado(item.get('coletado')).lower() in TRUTHY_VALUES),
        'addressed_rows': sum(1 for item in items if _normalize_text(item.get('endereco'))),
        'transfer_rows': sum(1 for item in items if _normalize_text(item.get('obs_transferencia'))),
        'cancelled_rows': sum(1 for item in items if item.get('is_cancelado')),
    }


def _query_rows(args, paginate: bool = True) -> dict:
    ensure_bd_galpao_estoque_table()
    page = max(int((args.get('page') or 1)), 1)
    per_page = max(min(int((args.get('per_page') or 20)), 200), 1)
    q = _normalize_text(args.get('q'))
    marca_filter = _normalize_filter_key(args.get('marca'))
    if marca_filter not in BRAND_FILTERS:
        marca_filter = ''
    origem_filter = _normalize_filter_key(args.get('origem'))
    if origem_filter not in ORIGIN_FILTERS:
        origem_filter = ''
    status_filter = _normalize_filter_key(args.get('status_bqr'))
    if status_filter not in {'ativo', 'cancelado'}:
        status_filter = ''
    aging_filter = _normalize_text(args.get('aging'))
    if aging_filter not in AGING_FILTERS:
        aging_filter = ''
    approval_filter = _normalize_filter_key(args.get('aprovacao'))
    if approval_filter not in APPROVAL_FILTERS:
        approval_filter = ''
    order = _normalize_text(args.get('ordem')).lower()
    if order not in SORT_OPTIONS:
        order = 'recentes'
    today = _today()
    where_clause = ''
    params: list[object] = []

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT {", ".join(LIST_COLUMNS)}
              FROM {TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
            ''',
            params,
        )
        items = [dict(row) for row in cur.fetchall()]
        status_map = _build_status_map(cur, [item.get('bqr') for item in items])
        reposicao_context_map = _build_reposicao_context_map(cur, [item.get('bqr') for item in items])
        vehicle_context_map = _build_vehicle_context_map([item.get('bqr') for item in items])
        items = [
            _apply_aging(_apply_item_status(item, status_map, reposicao_context_map, vehicle_context_map), today)
            for item in items
        ]
        for item in items:
            item['aprovacao_key'] = _approval_key(item)
        if q:
            query_key = _normalize_lookup_key(q)
            items = [
                item for item in items
                if query_key in _normalize_lookup_key(item.get('descricao_problema'))
                or any(
                    query_key in _normalize_lookup_key(item.get(field))
                    for field in ('id', 'bqr', 'modelo_versao', 'part_number', 'part_name', 'tipo', 'coletado', 'data_coleta', 'endereco', 'obs_transferencia')
                )
            ]
        if marca_filter:
            items = [item for item in items if item.get('marca_key') == marca_filter]
        if origem_filter:
            items = [item for item in items if item.get('origem_key') == origem_filter]
        if status_filter:
            items = [item for item in items if _matches_filtered_status(item, status_filter)]
        # Distribuições ignoram o próprio filtro para continuarem clicáveis como atalhos.
        before_aging = [item for item in items if not approval_filter or item['aprovacao_key'] == approval_filter]
        before_approval = [item for item in items if not aging_filter or item['aging_faixa'] == aging_filter]
        if aging_filter:
            items = [item for item in items if item['aging_faixa'] == aging_filter]
        if approval_filter:
            items = [item for item in items if item['aprovacao_key'] == approval_filter]
        items = _sort_items(items, order)
        total = len(items)
        offset = (page - 1) * per_page
        paged_items = items[offset:offset + per_page] if paginate else items
        summary = _build_summary(items)
        summary['aging_buckets'] = _count_by(before_aging, lambda item: item['aging_faixa'], AGING_FILTERS)
        summary['approval_buckets'] = _count_by(before_approval, lambda item: item['aprovacao_key'], APPROVAL_FILTERS)
        aging_values = [item['aging_dias'] for item in items if item.get('aging_dias') is not None]
        summary['aging_avg'] = round(sum(aging_values) / len(aging_values), 1) if aging_values else None
        summary['aging_max'] = max(aging_values) if aging_values else None
        return {
            'items': paged_items,
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': max((total + per_page - 1) // per_page, 1),
            'summary': summary,
        }
    finally:
        conn.close()


def _parse_import_workbook(file_storage) -> dict:
    workbook = load_workbook(filename=BytesIO(file_storage.read()), read_only=True, data_only=True)
    worksheet = workbook.worksheets[0]
    rows_iter = worksheet.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if not header_row:
        raise ValueError('Arquivo vazio.')

    mapped_headers = []
    for header in header_row:
        normalized = _normalize_header(header)
        mapped_headers.append(HEADER_ALIASES.get(normalized, ''))

    if not any(mapped_headers):
        raise ValueError('Cabecalho invalido. Use colunas como ID, BQR, Part Number e Part Name.')

    ensure_bd_galpao_estoque_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        inserted = 0
        updated = 0
        for row in rows_iter:
            if not row or not any(cell not in (None, '') for cell in row):
                continue
            raw_payload = {}
            raw_id = None
            for index, field_name in enumerate(mapped_headers):
                if not field_name:
                    continue
                value = row[index] if index < len(row) else None
                if field_name == 'id':
                    raw_id = _normalize_integer(value)
                else:
                    raw_payload[field_name] = value
            row_id = raw_id if raw_id is not None else _next_available_id(cur)
            if row_id < 1:
                raise ValueError('A planilha contém um ID inválido. Use apenas valores maiores que zero.')
            cur.execute(f'SELECT 1 FROM {TABLE_NAME} WHERE id = ?', (row_id,))
            existed = cur.fetchone() is not None
            _upsert_row(cur, row_id, _sanitize_payload(raw_payload))
            if existed:
                updated += 1
            else:
                inserted += 1
        conn.commit()
        return {'inserted': inserted, 'updated': updated}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _export_workbook(args):
    result = _query_rows(args, paginate=False)
    rows = result['items']

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Galpao Estoque'
    worksheet.append([EXPORT_HEADERS[column] for column in EXPORT_COLUMNS])
    for row in rows:
        worksheet.append([row.get(column) for column in EXPORT_COLUMNS])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name='bd_galpao_estoque_filtrado.xlsx' if any(
            _normalize_text(args.get(key)) for key in ('q', 'marca', 'origem', 'status_bqr', 'aging', 'aprovacao')
        ) else 'bd_galpao_estoque_todos.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.route('/sqe/galpao/estoque')
@login_required
def sq_galpao_estoque():
    ensure_bd_galpao_estoque_table()
    profile, _perms = get_profile_and_permissions()
    is_admin = bool(profile.get('is_admin'))
    return render_template(
        'sqe/galpao/estoque.html',
        system_name='sqe',
        aging_filters=AGING_FILTERS,
        approval_filters=APPROVAL_FILTERS,
        is_admin=is_admin,
        bi_copy_token=(os.environ.get('QAPP_BI_TOKEN') or '').strip() if is_admin else '',
    )


@bp.get('/sqe/galpao/estoque/data')
@login_required
def sq_galpao_estoque_data():
    return jsonify({'ok': True, **_query_rows(request.args)})


@bp.get('/sqe/galpao/estoque/<int:rid>/detail')
@login_required
def sq_galpao_estoque_detail(rid: int):
    ensure_bd_galpao_estoque_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {", ".join(LIST_COLUMNS)} FROM {TABLE_NAME} WHERE id = ?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID não encontrado.'}), 404
        item = dict(row)
        status_map = _build_status_map(cur, [item.get('bqr')])
        reposicao_context_map = _build_reposicao_context_map(cur, [item.get('bqr')])
        vehicle_context_map = _build_vehicle_context_map([item.get('bqr')])
        enriched = _apply_aging(_apply_item_status(item, status_map, reposicao_context_map, vehicle_context_map), _today())
        enriched['aprovacao_key'] = _approval_key(enriched)
        return jsonify({'ok': True, 'item': enriched})
    finally:
        conn.close()


@bp.post('/sqe/galpao/estoque/add-id')
@login_required
def sq_galpao_estoque_add_id():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or {}
    requested_id = payload.get('id')
    if requested_id not in (None, ''):
        return jsonify({'ok': False, 'error': 'O ID do estoque é gerado automaticamente em sequência.'}), 400
    try:
        item = save_galpao_estoque_item({})
        return jsonify({'ok': True, 'item': item, 'message': f'ID {int(item.get("id") or 0)} adicionado com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/estoque/import')
@login_required
def sq_galpao_estoque_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    file_storage = request.files.get('file')
    if not file_storage or not file_storage.filename:
        return jsonify({'ok': False, 'error': 'Selecione um arquivo XLSX para importar.'}), 400
    try:
        result = _parse_import_workbook(file_storage)
        return jsonify({'ok': True, **result, 'message': 'Importação concluída com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/estoque/export')
@login_required
def sq_galpao_estoque_export():
    return _export_workbook(request.args)
