from __future__ import annotations

import sqlite3
import unicodedata
from contextlib import closing
from io import BytesIO
from pathlib import Path

from flask import jsonify, redirect, render_template, request, send_file, url_for
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn, get_db_path
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

from .estoque import ensure_bd_galpao_estoque_table, save_galpao_estoque_item


SOURCE_SQE = 'SQE'
SOURCE_LOGISTICA = 'LOGISTICA'
SOURCE_MOVIMENTACAO = 'MOVIMENTACAO'
SOURCE_OPTIONS = (SOURCE_SQE, SOURCE_LOGISTICA, SOURCE_MOVIMENTACAO)
SOURCE_ORIGIN_CKD = 'CKD'
SOURCE_ORIGIN_SUBPARTE = 'SUBPARTE'
SOURCE_ORIGIN_LOGISTICA = 'LOGISTICA'
SOURCE_ORIGIN_MOVIMENTACAO = 'MOVIMENTACAO'
OBS_OPTIONS = (
    'Saldo Transferido',
    'Sem Saldo',
    'Não Movimenta Saldo',
    'Saldo Incompleto',
)


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    if text.lower() == 'none':
        return ''
    return text


def _normalize_obs_token(value: object) -> str:
    text = _normalize_text(value)
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(char for char in text if not unicodedata.combining(char))
    return ' '.join(text.upper().split())


def _normalize_obs_transferencia(value: object) -> str:
    raw_value = value
    if isinstance(raw_value, (list, tuple)):
        raw_value = raw_value[0] if raw_value else ''

    token = _normalize_obs_token(raw_value)
    if not token:
        raise ValueError('Selecione a observação da coleta.')

    for option in OBS_OPTIONS:
        if token == _normalize_obs_token(option):
            return option
    raise ValueError('Observação inválida para coleta.')


def _extract_obs_option(value: object) -> str:
    raw = _normalize_text(value)
    if not raw:
        return ''

    direct_token = _normalize_obs_token(raw)
    for option in OBS_OPTIONS:
        if direct_token == _normalize_obs_token(option):
            return option

    parts = [segment.strip() for segment in raw.split('|') if segment and segment.strip()]
    for part in reversed(parts):
        part_token = _normalize_obs_token(part)
        for option in OBS_OPTIONS:
            if part_token == _normalize_obs_token(option):
                return option

    for option in OBS_OPTIONS:
        option_token = _normalize_obs_token(option)
        if option_token and option_token in direct_token:
            return option

    return ''


def _normalize_existing_stock_obs_transferencia() -> int:
    ensure_bd_galpao_estoque_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT id, COALESCE(obs_transferencia, '') AS obs_transferencia
              FROM bd_galpao_estoque
             WHERE COALESCE(TRIM(obs_transferencia), '') <> ''
            '''
        )
        rows = cur.fetchall() or []
        updated = 0
        for row in rows:
            current_value = _normalize_text(row['obs_transferencia'])
            target_value = _extract_obs_option(current_value)
            if not target_value or target_value == current_value:
                continue
            cur.execute(
                'UPDATE bd_galpao_estoque SET obs_transferencia = ? WHERE id = ?',
                (target_value, int(row['id'] or 0)),
            )
            updated += int(cur.rowcount or 0)
        if updated > 0:
            conn.commit()
        return updated
    finally:
        conn.close()


def _base_template_context() -> dict:
    profile, _perms = get_profile_and_permissions()
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'unica', 'multi', 'entradas'}:
        initial_mode = ''
    return {
        'system_name': 'sqe',
        'is_admin': bool(profile.get('is_admin')),
        'default_data_coleta': brasilia_now().strftime('%d/%m/%Y'),
        'initial_mode': initial_mode,
    }


def _source_bind(source_system: str) -> str:
    normalized = _normalize_text(source_system).upper()
    if normalized == SOURCE_SQE:
        return 'sqe'
    if normalized == SOURCE_LOGISTICA:
        return 'logistica'
    raise ValueError('Origem inválida para coleta.')


def _is_coletado_sim(value: object) -> bool:
    token = _normalize_text(value).lower()
    return token in {'1', 'sim', 's', 'true', 'x', 'ok', 'coletado', 'yes'}


def _get_stock_bqrs() -> set[str]:
    ensure_bd_galpao_estoque_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT UPPER(TRIM(bqr)) AS bqr
              FROM bd_galpao_estoque
             WHERE COALESCE(TRIM(bqr), '') <> ''
            '''
        )
        return {str(row['bqr']).strip().upper() for row in cur.fetchall() if _normalize_text(row['bqr'])}
    finally:
        conn.close()


def _active_saida_where_clause(cur) -> str:
    cur.execute("PRAGMA table_info(bd_galpao_saidas)")
    columns = {str(row[1] or '').strip().lower() for row in cur.fetchall() or []}
    predicates = ["COALESCE(TRIM(bqr), '') <> ''"]
    if 'cancelado_em' in columns:
        predicates.append("COALESCE(TRIM(cancelado_em), '') = ''")
    if 'status' in columns:
        predicates.append("UPPER(COALESCE(TRIM(status), '')) NOT IN ('CANCELADO', 'CANCELADA')")
    if 'status_registro' in columns:
        predicates.append("UPPER(COALESCE(TRIM(status_registro), '')) NOT IN ('CANCELADO', 'CANCELADA')")
    if 'cancelado' in columns:
        predicates.append("UPPER(COALESCE(TRIM(cancelado), '')) NOT IN ('1', 'SIM', 'TRUE', 'CANCELADO', 'CANCELADA')")
    return ' AND '.join(predicates)


def _get_active_saida_bqrs() -> set[str]:
    conn = get_conn('sqe')
    try:
        if not _table_exists(conn, 'bd_galpao_saidas'):
            return set()
        cur = conn.cursor()
        where_clause = _active_saida_where_clause(cur)
        cur.execute(
            f'''
            SELECT UPPER(TRIM(bqr)) AS bqr
              FROM bd_galpao_saidas
             WHERE {where_clause}
            '''
        )
        return {str(row['bqr']).strip().upper() for row in cur.fetchall() if _normalize_text(row['bqr'])}
    finally:
        conn.close()


def _has_active_saida_bqr(bqr: object, active_saida_bqrs: set[str] | None = None) -> bool:
    bqr_token = _normalize_text(bqr).upper()
    if not bqr_token:
        return False
    if active_saida_bqrs is None:
        active_saida_bqrs = _get_active_saida_bqrs()
    return bqr_token in active_saida_bqrs


def _table_exists(conn, table_name: str) -> bool:
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
        (str(table_name or '').strip(),),
    )
    return cur.fetchone() is not None


def _query_source_items(bind: str) -> list[dict]:
    source_system = SOURCE_SQE if bind == 'sqe' else SOURCE_LOGISTICA
    conn = get_conn(bind)
    try:
        cur = conn.cursor()
        if bind == 'sqe':
            has_subpartes = _table_exists(conn, 'id_subpartes')
            if has_subpartes:
                cur.execute(
                    '''
                    SELECT
                        source_row_id,
                        source_id,
                        tipo_id,
                        bqr,
                        part_number,
                        part_name,
                        qtde,
                        marca,
                        modelo,
                        data,
                        source_origin
                    FROM (
                        SELECT
                            id AS source_row_id,
                            COALESCE(id_ano, id) AS source_id,
                            tipo_id,
                            bqr,
                            part_number,
                            part_name,
                            qtde,
                            marca,
                            modelo,
                            data,
                            'CKD' AS source_origin
                          FROM id_ckd
                         WHERE UPPER(COALESCE(TRIM(tipo_id), '')) = 'REPOSIÇÃO'
                           AND UPPER(COALESCE(TRIM(tipo_id), '')) <> 'CANCELADO'
                           AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'

                        UNION ALL

                        SELECT
                            id AS source_row_id,
                            id AS source_id,
                            'SUB-PARTE' AS tipo_id,
                            COALESCE("BQR", '') AS bqr,
                            COALESCE("Part number", '') AS part_number,
                            COALESCE("Part Name", '') AS part_name,
                            COALESCE("Qtd_Subparte", 0) AS qtde,
                            COALESCE("Marca", '') AS marca,
                            COALESCE("Modelo", '') AS modelo,
                            COALESCE("Data", '') AS data,
                            'SUBPARTE' AS source_origin
                          FROM id_subpartes
                         WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                    )
                    ORDER BY source_id DESC, source_row_id DESC
                    '''
                )
            else:
                cur.execute(
                    '''
                    SELECT
                        id AS source_row_id,
                        COALESCE(id_ano, id) AS source_id,
                        tipo_id,
                        bqr,
                        part_number,
                        part_name,
                        qtde,
                        marca,
                        modelo,
                        data,
                        'CKD' AS source_origin
                      FROM id_ckd
                     WHERE UPPER(COALESCE(TRIM(tipo_id), '')) = 'REPOSIÇÃO'
                       AND UPPER(COALESCE(TRIM(tipo_id), '')) <> 'CANCELADO'
                       AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                     ORDER BY COALESCE(id_ano, id) DESC, id DESC
                    '''
                )
        else:
            cur.execute(
                '''
                SELECT
                    id AS source_row_id,
                    COALESCE(id_ano, id) AS source_id,
                                        tipo_id,
                    bqr,
                    part_number,
                    part_name,
                    qtde,
                    marca,
                    modelo,
                                        data,
                                        'LOGISTICA' AS source_origin
                  FROM id_logistica
                 WHERE UPPER(COALESCE(TRIM(tipo_id), '')) = 'LOG C'
                                     AND UPPER(COALESCE(TRIM(tipo_id), '')) <> 'CANCELADO'
                   AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                 ORDER BY COALESCE(id_ano, id) DESC, id DESC
                '''
            )
        items = []
        for row in cur.fetchall():
            items.append(
                {
                    'source_system': source_system,
                    'source_row_id': int(row['source_row_id'] or 0),
                    'source_id': int(row['source_id'] or 0),
                    'tipo_id': _normalize_text(row['tipo_id']),
                    'bqr': _normalize_text(row['bqr']),
                    'part_number': _normalize_text(row['part_number']),
                    'part_name': _normalize_text(row['part_name']),
                    'qtde': row['qtde'],
                    'marca': _normalize_text(row['marca']),
                    'modelo': _normalize_text(row['modelo']),
                    'data': _normalize_text(row['data']),
                    'source_origin': _normalize_text(row['source_origin']) or (
                        SOURCE_ORIGIN_CKD if source_system == SOURCE_SQE else SOURCE_ORIGIN_LOGISTICA
                    ),
                }
            )
        return items
    finally:
        conn.close()


def _query_movimentacao_items() -> list[dict]:
    ensure_bd_galpao_estoque_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT
                id AS source_row_id,
                id AS source_id,
                bqr,
                part_number,
                part_name,
                qtde,
                tipo,
                '' AS marca,
                '' AS modelo,
                data_coleta,
                coletado,
                obs_transferencia
              FROM bd_galpao_estoque
             WHERE UPPER(COALESCE(TRIM(bqr), '')) LIKE '%-MOV-%'
             ORDER BY id DESC
            '''
        )
        items = []
        for row in cur.fetchall() or []:
            if _is_coletado_sim(row['coletado']):
                continue
            items.append(
                {
                    'source_system': SOURCE_MOVIMENTACAO,
                    'source_row_id': int(row['source_row_id'] or 0),
                    'source_id': int(row['source_id'] or 0),
                    'tipo_id': _normalize_text(row['tipo']) or 'MOVIMENTACAO',
                    'bqr': _normalize_text(row['bqr']),
                    'part_number': _normalize_text(row['part_number']),
                    'part_name': _normalize_text(row['part_name']),
                    'qtde': row['qtde'],
                    'marca': _normalize_text(row['marca']),
                    'modelo': _normalize_text(row['modelo']),
                    'data': _normalize_text(row['data_coleta']),
                    'coletado': _normalize_text(row['coletado']),
                    'obs_transferencia': _normalize_text(row['obs_transferencia']),
                    'source_origin': SOURCE_ORIGIN_MOVIMENTACAO,
                }
            )
        return items
    finally:
        conn.close()


def _selection_key(item: dict) -> str:
    source_origin = _normalize_text(item.get('source_origin')).upper()
    if not source_origin:
        source_origin = SOURCE_ORIGIN_MOVIMENTACAO if item.get('source_system') == SOURCE_MOVIMENTACAO else SOURCE_ORIGIN_CKD
    return f"{item['source_system']}:{source_origin}:{item['source_row_id']}"


def _query_available_source_items(args) -> dict:
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    query = _normalize_text(args.get('q')).upper()
    source_filter = _normalize_text(args.get('source')).upper()
    stock_bqrs = _get_stock_bqrs()
    active_saida_bqrs = _get_active_saida_bqrs()

    all_items: list[dict] = []
    for bind in ('sqe', 'logistica'):
        all_items.extend(_query_source_items(bind))
    all_items.extend(_query_movimentacao_items())

    filtered_items: list[dict] = []
    for item in all_items:
        bqr_token = _normalize_text(item.get('bqr')).upper()
        if bqr_token and bqr_token in active_saida_bqrs:
            continue
        if item.get('source_system') != SOURCE_MOVIMENTACAO and bqr_token and bqr_token in stock_bqrs:
            continue
        if source_filter in SOURCE_OPTIONS and item['source_system'] != source_filter:
            continue
        if query:
            haystack = ' '.join(
                [
                    str(item.get('source_id') or ''),
                    item.get('source_system') or '',
                    item.get('bqr') or '',
                    item.get('part_number') or '',
                    item.get('part_name') or '',
                    item.get('marca') or '',
                    item.get('modelo') or '',
                ]
            ).upper()
            if query not in haystack:
                continue
        item['selection_key'] = _selection_key(item)
        filtered_items.append(item)

    filtered_items.sort(key=lambda item: (item['source_system'], int(item.get('source_id') or 0), int(item.get('source_row_id') or 0)), reverse=True)

    total = len(filtered_items)
    start = (page - 1) * per_page
    end = start + per_page
    return {
        'items': filtered_items[start:end],
        'page': page,
        'per_page': per_page,
        'total': total,
        'pages': max((total + per_page - 1) // per_page, 1),
    }


def _query_entradas_historico(args, *, paginate=True) -> dict:
    def page_number(value, default, maximum):
        try:
            return max(1, min(int(value), maximum))
        except (TypeError, ValueError):
            return default

    page = page_number(args.get('page'), 1, 1000000)
    per_page = page_number(args.get('per_page'), 20, 100)
    query = _normalize_text(args.get('q'))[:100]
    situacao = _normalize_text(args.get('situacao')).lower()
    if situacao not in {'estoque', 'saida'}:
        situacao = ''

    path = Path(get_db_path('sqe')).resolve()
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=15)) as conn:
        conn.row_factory = sqlite3.Row
        sources = []
        if _table_exists(conn, 'bd_galpao_estoque'):
            sources.append('''
                SELECT id, bqr, part_number, part_name, qtde, tipo,
                       data_coleta AS data_entrada, endereco, obs_transferencia,
                       '' AS data_saida, '' AS tipo_saida, 'estoque' AS situacao
                  FROM bd_galpao_estoque
                 WHERE UPPER(COALESCE(TRIM(coletado), '')) NOT IN ('NAO', 'NÃO', 'N', '0', 'FALSE')
            ''')
        if _table_exists(conn, 'bd_galpao_saidas'):
            columns = {row[1] for row in conn.execute('PRAGMA table_info(bd_galpao_saidas)')}

            def saved(column):
                return column if column in columns else "''"

            stock_id = 'COALESCE(id_estoque, id)' if 'id_estoque' in columns else 'id'
            sources.append(f'''
                SELECT {stock_id} AS id, bqr, part_number, part_name, qtde,
                       {saved('estoque_tipo')} AS tipo,
                       {saved('estoque_data_coleta')} AS data_entrada,
                       endereco, {saved('estoque_obs_transferencia')} AS obs_transferencia,
                       data_saida, tipo_saida, 'saida' AS situacao
                  FROM bd_galpao_saidas
            ''')
        if not sources:
            return {'items': [], 'page': 1, 'per_page': per_page, 'total': 0, 'pages': 1}

        base = f"WITH entradas AS ({' UNION ALL '.join(sources)})"
        where = []
        params = []
        if situacao:
            where.append('situacao = ?')
            params.append(situacao)
        if query:
            where.append('(' + ' OR '.join(
                f'COALESCE(CAST({column} AS TEXT), \'\') LIKE ?'
                for column in ('id', 'bqr', 'part_number', 'part_name', 'tipo', 'endereco', 'data_entrada')
            ) + ')')
            params.extend([f'%{query}%'] * 7)
        filter_sql = f" WHERE {' AND '.join(where)}" if where else ''
        if paginate:
            total = conn.execute(f'{base} SELECT COUNT(*) FROM entradas{filter_sql}', params).fetchone()[0]
            pages = max(1, (total + per_page - 1) // per_page)
            page = min(page, pages)
        else:
            total = 0
            pages = 1
            page = 1
        limit_sql = 'LIMIT ? OFFSET ?' if paginate else ''
        query_params = [*params, per_page, (page - 1) * per_page] if paginate else params
        rows = conn.execute(
            f'''{base}
                SELECT id, bqr, part_number, part_name, qtde, tipo, data_entrada,
                       endereco, obs_transferencia, data_saida, tipo_saida, situacao
                  FROM entradas{filter_sql}
                 ORDER BY id DESC, situacao ASC
                 {limit_sql}''',
            query_params,
        ).fetchall()
        if not paginate:
            total = len(rows)
    return {
        'items': [dict(row) for row in rows], 'page': page,
        'per_page': per_page, 'total': total, 'pages': pages,
    }


def _entradas_historico_xlsx(items):
    columns = (
        ('ID', 'id', 12), ('Data de entrada', 'data_entrada', 20),
        ('BQR', 'bqr', 26), ('Part Number', 'part_number', 24),
        ('Part Name', 'part_name', 44), ('Quantidade', 'qtde', 14),
        ('Tipo', 'tipo', 22), ('Endereço', 'endereco', 22),
        ('Situação', 'situacao', 18), ('Data de saída', 'data_saida', 20),
        ('Motivo da saída', 'tipo_saida', 22), ('Observação', 'obs_transferencia', 34),
    )
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Entradas do Galpão'
    sheet.append([title for title, _, _ in columns])
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='17324D')
        cell.font = Font(color='FFFFFF', bold=True)
    for index, (_, _, width) in enumerate(columns, 1):
        sheet.column_dimensions[sheet.cell(1, index).column_letter].width = width
    for item in items:
        values = []
        for _, key, _ in columns:
            value = item.get(key)
            if key == 'situacao':
                value = 'Com saída' if value == 'saida' else 'Em estoque'
            values.append(value if value is not None else '')
        sheet.append(values)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = 's'
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def _parse_selection_key(value: object) -> tuple[str, str, int]:
    raw = _normalize_text(value)
    parts = [segment.strip() for segment in raw.split(':') if segment is not None]
    if len(parts) not in (2, 3):
        raise ValueError('Seleção inválida para coleta.')

    source_system = parts[0]
    if len(parts) == 2:
        source_origin = (
            SOURCE_ORIGIN_MOVIMENTACAO if source_system.upper() == SOURCE_MOVIMENTACAO
            else (SOURCE_ORIGIN_LOGISTICA if source_system.upper() == SOURCE_LOGISTICA else SOURCE_ORIGIN_CKD)
        )
        raw_row_id = parts[1]
    else:
        source_origin = parts[1]
        raw_row_id = parts[2]

    normalized_source = _normalize_text(source_system).upper()
    if normalized_source not in SOURCE_OPTIONS:
        raise ValueError('Seleção inválida para coleta.')
    normalized_origin = _normalize_text(source_origin).upper()
    if normalized_source == SOURCE_SQE and normalized_origin not in {SOURCE_ORIGIN_CKD, SOURCE_ORIGIN_SUBPARTE}:
        raise ValueError('Seleção inválida para coleta.')
    if normalized_source == SOURCE_LOGISTICA and normalized_origin != SOURCE_ORIGIN_LOGISTICA:
        raise ValueError('Seleção inválida para coleta.')
    if normalized_source == SOURCE_MOVIMENTACAO and normalized_origin != SOURCE_ORIGIN_MOVIMENTACAO:
        raise ValueError('Seleção inválida para coleta.')

    try:
        row_id = int(raw_row_id)
    except (TypeError, ValueError) as exc:
        raise ValueError('Seleção inválida para coleta.') from exc
    if row_id < 1:
        raise ValueError('Seleção inválida para coleta.')
    return (normalized_source, normalized_origin, row_id)


def _fetch_source_item(source_system: str, source_origin: str, source_row_id: int) -> dict:
    if source_system == SOURCE_MOVIMENTACAO:
        ensure_bd_galpao_estoque_table()
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute(
                '''
                SELECT
                    id AS source_row_id,
                    id AS source_id,
                    bqr,
                    part_number,
                    part_name,
                    qtde,
                    tipo,
                        '' AS marca,
                    '' AS modelo,
                    data_coleta,
                    coletado,
                    obs_transferencia
                  FROM bd_galpao_estoque
                 WHERE id = ?
                   AND UPPER(COALESCE(TRIM(bqr), '')) LIKE '%-MOV-%'
                 LIMIT 1
                ''',
                (source_row_id,),
            )
            row = cur.fetchone()
            if not row:
                raise ValueError('ID de movimentação não está disponível para coleta.')
            if _is_coletado_sim(row['coletado']):
                raise ValueError('Este ID de movimentação já foi coletado.')
            item = {
                'source_system': SOURCE_MOVIMENTACAO,
                'source_row_id': int(row['source_row_id'] or 0),
                'source_id': int(row['source_id'] or 0),
                'tipo_id': _normalize_text(row['tipo']) or 'MOVIMENTACAO',
                'bqr': _normalize_text(row['bqr']),
                'part_number': _normalize_text(row['part_number']),
                'part_name': _normalize_text(row['part_name']),
                'qtde': row['qtde'],
                'marca': _normalize_text(row['marca']),
                'modelo': _normalize_text(row['modelo']),
                'data': _normalize_text(row['data_coleta']),
                'coletado': _normalize_text(row['coletado']),
                'obs_transferencia': _normalize_text(row['obs_transferencia']),
                'source_origin': SOURCE_ORIGIN_MOVIMENTACAO,
            }
            item['selection_key'] = _selection_key(item)
            return item
        finally:
            conn.close()

    bind = _source_bind(source_system)
    conn = get_conn(bind)
    try:
        cur = conn.cursor()
        if bind == 'sqe':
            if source_origin == SOURCE_ORIGIN_SUBPARTE:
                if not _table_exists(conn, 'id_subpartes'):
                    raise ValueError('IDs de Sub-Parte ainda não estão disponíveis para coleta neste ambiente.')
                cur.execute(
                    '''
                    SELECT
                        id AS source_row_id,
                        id AS source_id,
                        'SUB-PARTE' AS tipo_id,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Part number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Qtd_Subparte", 0) AS qtde,
                        COALESCE("Marca", '') AS marca,
                        COALESCE("Modelo", '') AS modelo,
                        COALESCE("Data", '') AS data,
                        'SUBPARTE' AS source_origin
                      FROM id_subpartes
                     WHERE id = ?
                     LIMIT 1
                    ''',
                    (source_row_id,),
                )
            else:
                cur.execute(
                    '''
                    SELECT
                        id AS source_row_id,
                        COALESCE(id_ano, id) AS source_id,
                        tipo_id,
                        bqr,
                        part_number,
                        part_name,
                        qtde,
                        marca,
                        modelo,
                        data,
                        'CKD' AS source_origin
                      FROM id_ckd
                     WHERE id = ?
                       AND UPPER(COALESCE(TRIM(tipo_id), '')) = 'REPOSIÇÃO'
                       AND UPPER(COALESCE(TRIM(tipo_id), '')) <> 'CANCELADO'
                       AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                     LIMIT 1
                    ''',
                    (source_row_id,),
                )
        else:
            cur.execute(
                '''
                SELECT
                    id AS source_row_id,
                    COALESCE(id_ano, id) AS source_id,
                    tipo_id,
                    bqr,
                    part_number,
                    part_name,
                    qtde,
                    marca,
                    modelo,
                    data,
                    'LOGISTICA' AS source_origin
                  FROM id_logistica
                 WHERE id = ?
                   AND UPPER(COALESCE(TRIM(tipo_id), '')) = 'LOG C'
                   AND UPPER(COALESCE(TRIM(tipo_id), '')) <> 'CANCELADO'
                   AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                 LIMIT 1
                ''',
                (source_row_id,),
            )
        row = cur.fetchone()
        if not row:
            raise ValueError('ID não está disponível para coleta.')
        item = {
            'source_system': SOURCE_SQE if bind == 'sqe' else SOURCE_LOGISTICA,
            'source_row_id': int(row['source_row_id'] or 0),
            'source_id': int(row['source_id'] or 0),
            'tipo_id': _normalize_text(row['tipo_id']),
            'bqr': _normalize_text(row['bqr']),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'qtde': row['qtde'],
            'marca': _normalize_text(row['marca']),
            'modelo': _normalize_text(row['modelo']),
            'data': _normalize_text(row['data']),
            'source_origin': _normalize_text(row['source_origin']) or (
                SOURCE_ORIGIN_CKD if bind == 'sqe' else SOURCE_ORIGIN_LOGISTICA
            ),
        }
        item['selection_key'] = _selection_key(item)
        return item
    finally:
        conn.close()


def _compose_obs(item: dict, user_obs: str) -> str:
    return _normalize_obs_transferencia(user_obs)


def _build_stock_payload(item: dict, obs_transferencia: str) -> dict:
    tipo_value = _normalize_text(item.get('tipo_id')) or 'REPOSIÇÃO'
    return {
        'bqr': item.get('bqr') or '',
        'part_number': item.get('part_number') or '',
        'part_name': item.get('part_name') or '',
        'qtde': item.get('qtde') or '',
        'tipo': tipo_value,
        'coletado': 'SIM',
        'data_coleta': brasilia_now().strftime('%d/%m/%Y'),
        'endereco': '',
        'obs_transferencia': _compose_obs(item, obs_transferencia),
    }


def _build_mov_stock_update_payload(item: dict, obs_transferencia: str) -> dict:
    selected_obs = _normalize_obs_transferencia(obs_transferencia)
    return {
        'bqr': item.get('bqr') or '',
        'part_number': item.get('part_number') or '',
        'part_name': item.get('part_name') or '',
        'qtde': item.get('qtde') or '',
        'tipo': item.get('tipo_id') or 'MOVIMENTACAO',
        'coletado': 'SIM',
        'data_coleta': brasilia_now().strftime('%d/%m/%Y'),
        'endereco': '',
        'obs_transferencia': selected_obs,
    }


@bp.route('/sqe/galpao/coleta')
@login_required
def sq_galpao_coleta():
    ensure_bd_galpao_estoque_table()
    try:
        _normalize_existing_stock_obs_transferencia()
    except Exception:
        pass
    return render_template('sqe/galpao/coleta.html', **_base_template_context())


@bp.route('/sqe/galpao/coleta/unica')
@login_required
def sq_galpao_coleta_unica():
    return redirect(url_for('main.sq_galpao_coleta', mode='unica'))


@bp.route('/sqe/galpao/coleta/multi')
@login_required
def sq_galpao_coleta_multi():
    return redirect(url_for('main.sq_galpao_coleta', mode='multi'))


@bp.get('/sqe/galpao/coleta/ids')
@login_required
def sq_galpao_coleta_ids():
    try:
        try:
            _normalize_existing_stock_obs_transferencia()
        except Exception:
            pass
        return jsonify({'ok': True, **_query_available_source_items(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/coleta/entradas')
@login_required
def sq_galpao_coleta_entradas():
    try:
        return jsonify({'ok': True, **_query_entradas_historico(request.args)})
    except sqlite3.Error:
        return jsonify({'ok': False, 'error': 'Não foi possível carregar as entradas do galpão.'}), 500


@bp.get('/sqe/galpao/coleta/entradas/export')
@login_required
def sq_galpao_coleta_entradas_export():
    try:
        items = _query_entradas_historico(request.args, paginate=False)['items']
        output = _entradas_historico_xlsx(items)
    except sqlite3.Error:
        return jsonify({'ok': False, 'error': 'Não foi possível exportar as entradas do galpão.'}), 500
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='entradas_galpao.xlsx',
    )


@bp.post('/sqe/galpao/coleta/collect')
@login_required
def sq_galpao_coleta_collect():
    payload = request.get_json(silent=True) or request.form.to_dict()
    selection_key = payload.get('selection_key')
    obs_transferencia = _normalize_obs_transferencia(payload.get('obs_transferencia'))

    try:
        source_system, source_origin, source_row_id = _parse_selection_key(selection_key)
        item = _fetch_source_item(source_system, source_origin, source_row_id)
        if _has_active_saida_bqr(item.get('bqr')):
            raise ValueError('Este BQR ja possui saida registrada e nao pode voltar para coleta.')
        if source_system == SOURCE_MOVIMENTACAO:
            saved_item = save_galpao_estoque_item(
                _build_mov_stock_update_payload(item, obs_transferencia),
                row_id=int(item.get('source_row_id') or 0),
            )
            message = f"ID de movimentação {item['bqr']} coletado com sucesso."
        else:
            stock_bqrs = _get_stock_bqrs()
            bqr_key = _normalize_text(item.get('bqr')).upper()
            if bqr_key and bqr_key in stock_bqrs:
                raise ValueError('Este ID já foi coletado para o estoque.')
            saved_item = save_galpao_estoque_item(_build_stock_payload(item, obs_transferencia))
            message = f"{item['source_system']} ID {item['source_id']} coletado com sucesso."
        return jsonify(
            {
                'ok': True,
                'item': saved_item,
                'source_item': item,
                'message': message,
            }
        )
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/coleta/collect-bulk')
@login_required
def sq_galpao_coleta_collect_bulk():
    payload = request.get_json(silent=True) or request.form.to_dict(flat=False)
    raw_keys = payload.get('selection_keys') or []
    if not isinstance(raw_keys, list):
        raw_keys = [raw_keys]
    obs_transferencia = _normalize_obs_transferencia(payload.get('obs_transferencia'))

    if not raw_keys:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um ID para coleta.'}), 400

    try:
        parsed_keys = []
        unique_tokens: set[str] = set()
        for raw_key in raw_keys:
            token = _normalize_text(raw_key)
            if not token or token in unique_tokens:
                continue
            unique_tokens.add(token)
            parsed_keys.append(_parse_selection_key(token))

        if not parsed_keys:
            raise ValueError('Selecione ao menos um ID para coleta.')

        stock_bqrs = _get_stock_bqrs()
        active_saida_bqrs = _get_active_saida_bqrs()
        collected_items = []
        for source_system, source_origin, source_row_id in parsed_keys:
            item = _fetch_source_item(source_system, source_origin, source_row_id)
            bqr_key = _normalize_text(item.get('bqr')).upper()
            if bqr_key and bqr_key in active_saida_bqrs:
                raise ValueError(f"{item['source_system']} ID {item['source_id']} ja possui saida registrada e nao pode voltar para coleta.")
            if source_system != SOURCE_MOVIMENTACAO and bqr_key and bqr_key in stock_bqrs:
                raise ValueError(f"{item['source_system']} ID {item['source_id']} já foi coletado para o estoque.")
            collected_items.append(item)
            if source_system != SOURCE_MOVIMENTACAO and bqr_key:
                stock_bqrs.add(bqr_key)

        saved_items = []
        for item in collected_items:
            if item.get('source_system') == SOURCE_MOVIMENTACAO:
                saved_items.append(
                    save_galpao_estoque_item(
                        _build_mov_stock_update_payload(item, obs_transferencia),
                        row_id=int(item.get('source_row_id') or 0),
                    )
                )
            else:
                saved_items.append(save_galpao_estoque_item(_build_stock_payload(item, obs_transferencia)))

        return jsonify(
            {
                'ok': True,
                'count': len(saved_items),
                'items': saved_items,
                'message': f'{len(saved_items)} ID(s) coletado(s) com sucesso.',
            }
        )
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/coleta/save')
@login_required
def sq_galpao_coleta_save():
    payload = request.get_json(silent=True) or request.form.to_dict()
    raw_id = str(payload.get('id') or '').strip()
    if raw_id:
        return jsonify({'ok': False, 'error': 'O ID do estoque é gerado automaticamente em sequência.'}), 400

    normalized_payload = {
        'bqr': payload.get('bqr') or '',
        'part_number': payload.get('part_number') or '',
        'part_name': payload.get('part_name') or '',
        'qtde': payload.get('qtde') or '',
        'tipo': payload.get('tipo') or '',
        'coletado': payload.get('coletado') or 'SIM',
        'data_coleta': brasilia_now().strftime('%d/%m/%Y'),
        'endereco': '',
        'obs_transferencia': payload.get('obs_transferencia') or '',
    }

    try:
        item = save_galpao_estoque_item(normalized_payload)
        action_label = 'registrado'
        return jsonify(
            {
                'ok': True,
                'item': item,
                'message': f'ID {int(item.get("id") or 0)} {action_label} com sucesso na coleta.',
            }
        )
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
