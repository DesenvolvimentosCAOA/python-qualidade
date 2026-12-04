from __future__ import annotations

from io import BytesIO
import sqlite3

from flask import jsonify, redirect, render_template, request, session, send_file, url_for
from openpyxl import Workbook

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now
from app.routes.sqe.registros.cadastro import ensure_cadastro_retr_insp_table
from app.routes.banco_dados.job_carros_model import get_job_process_availability, list_version_tables, resolve_job_row_identity
from .estoque import TABLE_NAME as ESTOQUE_TABLE_NAME, ensure_bd_galpao_estoque_table


TABLE_NAME = 'bd_galpao_idmov'
TABLE_COLUMNS = (
    'id',
    'bqrmov',
    'tipo',
    'part_number',
    'part_name',
    'modelo',
    'predio',
    'qtd',
    'data',
    'marca',
    'colaborador',
    'motivo',
)
REGISTROS_EXPORT_COLUMNS = TABLE_COLUMNS
ENTRADA_PECA_COLUMNS = (
    'estoque_id',
    'bqrmov',
    'part_number',
    'part_name',
    'qtde',
    'tipo',
    'coletado',
    'colaborador',
    'motivo',
    'data_movimentacao',
)


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    if text.lower() == 'none':
        return ''
    return text


def _normalize_brand_prefix(brand: str) -> str:
    token = _normalize_text(brand).upper()
    if token in {'CHERY', 'CH'}:
        return 'CH'
    if token in {'CHANGAN', 'CG'}:
        return 'CG'
    raise ValueError('Marca inválida. Use Chery ou Changan.')


def _normalize_brand_name(value: object) -> str:
    token = _normalize_text(value).upper()
    if token in {'CH', 'CHERY'}:
        return 'Chery'
    if token in {'CG', 'CHANGAN'}:
        return 'Changan'
    if token in {'NACIONAL', 'NA', 'NAC', 'NC'}:
        return 'Nacional'
    raise ValueError('Marca inválida. Use Chery, Changan ou Nacional.')


def _brand_name_from_prefix(prefix: str) -> str:
    token = _normalize_text(prefix).upper()
    if token == 'CH':
        return 'Chery'
    if token == 'CG':
        return 'Changan'
    return 'Nacional'


def _infer_brand_from_bqrmov(bqrmov: object) -> str:
    value = _normalize_text(bqrmov).upper()
    if value.startswith('CH-'):
        return 'Chery'
    if value.startswith('CG-'):
        return 'Changan'
    return 'Nacional'


def _get_logged_username() -> str:
    return (session.get('username') or '').strip()


def _get_logged_user_colaborador(username: str | None = None) -> str:
    colaborador = ''
    try:
        uname = (username or _get_logged_username() or '').strip()
        mat = int(uname) if uname.isdigit() else None
        if mat is not None:
            from app.routes.usuarios.bd_usuarios import ensure_schema as _ensure_user_schema, DB_PATH as _USERS_DB

            _ensure_user_schema()
            users_conn = sqlite3.connect(_USERS_DB)
            try:
                cur = users_conn.cursor()
                cur.execute('SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1', (mat,))
                row = cur.fetchone()
                colaborador = ((row[0] if row else '') or '').strip()
            finally:
                users_conn.close()
        if not colaborador:
            colaborador = uname
    except Exception:
        colaborador = (username or _get_logged_username() or '').strip()
    return colaborador


def ensure_bd_galpao_idmov_table() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                id INTEGER PRIMARY KEY,
                bqrmov TEXT NOT NULL UNIQUE,
                tipo TEXT,
                part_number TEXT,
                part_name TEXT,
                modelo TEXT,
                predio TEXT,
                qtd INTEGER,
                motivo TEXT,
                colaborador TEXT,
                data TEXT,
                marca TEXT
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({TABLE_NAME})')
        existing = {row[1] for row in cur.fetchall()}
        columns = {
            'bqrmov': 'TEXT',
            'tipo': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'modelo': 'TEXT',
            'predio': 'TEXT',
            'qtd': 'INTEGER',
            'motivo': 'TEXT',
            'colaborador': 'TEXT',
            'data': 'TEXT',
            'marca': 'TEXT',
        }
        for column_name, column_type in columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {TABLE_NAME} ADD COLUMN {column_name} {column_type}')

        # Backfill de registros antigos para manter consistência dos novos campos.
        cur.execute(
            f'''
            UPDATE {TABLE_NAME}
               SET tipo = 'MOVIMENTACAO'
             WHERE COALESCE(TRIM(tipo), '') = ''
            '''
        )
        cur.execute(
            f'''
            UPDATE {TABLE_NAME}
               SET predio = 'Prédio 11'
             WHERE COALESCE(TRIM(predio), '') = ''
            '''
        )
        cur.execute(
            f'''
            UPDATE {TABLE_NAME}
               SET modelo = 'NAO INFORMADO'
             WHERE COALESCE(TRIM(modelo), '') = ''
            '''
        )
        cur.execute(
            f'''
            UPDATE {TABLE_NAME}
               SET marca = CASE
                   WHEN UPPER(COALESCE(TRIM(marca), '')) IN ('CH', 'CHERY') THEN 'Chery'
                   WHEN UPPER(COALESCE(TRIM(marca), '')) IN ('CG', 'CHANGAN') THEN 'Changan'
                   WHEN UPPER(COALESCE(TRIM(marca), '')) IN ('NACIONAL', 'NA', 'NAC', 'NC') THEN 'Nacional'
                   WHEN UPPER(COALESCE(TRIM(bqrmov), '')) LIKE 'CH-%' THEN 'Chery'
                   WHEN UPPER(COALESCE(TRIM(bqrmov), '')) LIKE 'CG-%' THEN 'Changan'
                   ELSE 'Nacional'
               END
            '''
        )
        cur.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS idx_{TABLE_NAME}_bqrmov ON {TABLE_NAME}(bqrmov)')
        conn.commit()
    finally:
        conn.close()


def _next_bqrmov(prefix: str, cursor=None) -> str:
    """Return the next movement code, optionally using an active transaction."""
    year_two = brasilia_now().strftime('%y')
    own_conn = cursor is None
    conn = _get_conn() if own_conn else None
    try:
        cur = cursor or conn.cursor()
        cur.execute(f'SELECT bqrmov FROM {TABLE_NAME} WHERE bqrmov LIKE ? ORDER BY id DESC', (f'{prefix}-MOV-%-{year_two}',))
        max_seq = 0
        for row in (cur.fetchall() or []):
            value = _normalize_text(row['bqrmov']).upper()
            parts = value.split('-')
            if len(parts) != 4:
                continue
            if parts[0] != prefix or parts[1] != 'MOV' or parts[3] != year_two:
                continue
            try:
                seq = int(parts[2])
            except (TypeError, ValueError):
                continue
            if seq > max_seq:
                max_seq = seq
        return f'{prefix}-MOV-{max_seq + 1}-{year_two}'
    finally:
        if own_conn and conn is not None:
            conn.close()


def _query_catalog_items() -> list[dict]:
    ensure_cadastro_retr_insp_table()
    entries = []
    version_tables = list_version_tables() or []
    for table_name in version_tables:
        if table_name.startswith('job_chery_'):
            prefix = 'CH'
            tail = table_name[len('job_chery_') :]
        elif table_name.startswith('job_changan_'):
            prefix = 'CG'
            tail = table_name[len('job_changan_') :]
        else:
            continue
        if '_' not in tail:
            continue
        carro, versao = tail.split('_', 1)
        carro = _normalize_text(carro).upper()
        versao = _normalize_text(versao).upper()
        if not carro or not versao:
            continue
        entries.append(
            {
                'table': table_name,
                'marca': prefix,
                'carro': carro,
                'versao': versao,
            }
        )
    return entries


def _resolve_version_table(marca: str, carro: str, versao: str) -> str:
    prefix = _normalize_brand_prefix(marca)
    carro_token = _normalize_text(carro).upper()
    versao_token = _normalize_text(versao).upper()
    if not carro_token:
        raise ValueError('Carro é obrigatório.')
    if not versao_token:
        raise ValueError('Versão é obrigatória.')

    catalog_items = _query_catalog_items() or []
    if not catalog_items:
        raise ValueError('Nenhuma tabela de catálogo foi encontrada para gerar o ID de movimentação.')

    for entry in catalog_items:
        if entry['marca'] == prefix and entry['carro'] == carro_token and entry['versao'] == versao_token:
            return entry['table']
    raise ValueError('Combinação de marca, carro e versão inválida.')


def _brand_token_from_prefix(prefix: str) -> str:
    normalized = _normalize_text(prefix).upper()
    if normalized == 'CH':
        return 'chery'
    if normalized == 'CG':
        return 'changan'
    raise ValueError('Marca inválida. Use Chery ou Changan.')


def _process_status_lookup() -> tuple[dict[str, dict], dict[tuple[str, str], dict], dict[tuple[str, str, str], dict]]:
    brands = {}
    cars = {}
    versions = {}
    for brand in (get_job_process_availability().get('brands') or []):
        brand_key = _normalize_text(brand.get('key')).lower()
        prefix = 'CH' if brand_key == 'chery' else ('CG' if brand_key == 'changan' else '')
        if not prefix or not brand.get('enabled'):
            continue
        brands[prefix] = brand
        for car in (brand.get('cars') or []):
            if car.get('enabled'):
                car_key = _normalize_text(car.get('key')).upper()
                cars[(prefix, car_key)] = car
                for version in (car.get('versions') or []):
                    if version.get('enabled'):
                        versions[(prefix, car_key, _process_version_key(version.get('versao')))] = version
                        table_key = _normalize_text(version.get('table_name')).lower()
                        if table_key:
                            versions[(prefix, car_key, table_key)] = version
    return brands, cars, versions


def _process_version_key(value: object) -> str:
    return ''.join(char for char in _normalize_text(value).upper() if char.isalnum())


def _nc_table_from_prefix(prefix: str) -> str:
    normalized = _normalize_text(prefix).upper()
    if normalized == 'CH':
        return 'job_nc_chery'
    if normalized == 'CG':
        return 'job_nc_changan'
    raise ValueError('Marca inválida. Use Chery ou Changan.')


def _catalog_target_identity(marca: str, carro: str, versao: str) -> dict:
    prefix = _normalize_brand_prefix(marca)
    brand_token = _brand_token_from_prefix(prefix)
    resolved = resolve_job_row_identity({'marca': brand_token, 'carro': carro, 'versao': versao})
    return {
        'prefix': prefix,
        'brand_token': brand_token,
        'carro': _normalize_text(resolved.get('carro') or carro).upper(),
        'versao': _normalize_text(resolved.get('versao') or versao).upper(),
    }


def _query_catalog_parts(marca: str, carro: str, versao: str) -> list[dict]:
    target = _catalog_target_identity(marca, carro, versao)
    table_names: list[str] = []

    try:
        table_names.append(_resolve_version_table(marca, carro, versao))
    except Exception:
        pass

    nc_table = _nc_table_from_prefix(target['prefix'])
    if nc_table not in table_names:
        table_names.append(nc_table)

    if not table_names:
        raise ValueError('Combinação de marca, carro e versão inválida.')

    parts_map: dict[tuple[str, str], dict] = {}
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        for table_name in table_names:
            cur.execute(
                f'''
                SELECT part_number, part_name, versao, marca, carro, titulo_op
                  FROM "{table_name}"
                 WHERE COALESCE(TRIM(part_number), '') <> ''
                   AND COALESCE(TRIM(part_name), '') <> ''
                 ORDER BY part_number ASC, part_name ASC
                '''
            )
            for row in cur.fetchall() or []:
                item = resolve_job_row_identity(dict(row), table_name=table_name)
                item_prefix = _normalize_brand_prefix(item.get('marca') or target['brand_token'])
                item_carro = _normalize_text(item.get('carro')).upper()
                item_versao = _normalize_text(item.get('versao')).upper()
                if item_prefix != target['prefix']:
                    continue
                if item_carro != target['carro']:
                    continue
                if item_versao != target['versao']:
                    continue

                part_number = _normalize_text(item.get('part_number'))
                part_name = _normalize_text(item.get('part_name'))
                if not part_number or not part_name:
                    continue
                key = (part_number.upper(), part_name.upper())
                parts_map[key] = {
                    'marca': target['prefix'],
                    'carro': target['carro'],
                    'versao': target['versao'],
                    'part_number': part_number,
                    'part_name': part_name,
                }
    finally:
        conn.close()

    return sorted(parts_map.values(), key=lambda item: (item['part_number'].upper(), item['part_name'].upper()))


def _query_registros(args) -> dict:
    ensure_bd_galpao_idmov_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    query = _normalize_text(args.get('q'))

    where_clause = ''
    params: list[object] = []
    if query:
        like = f'%{query}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqrmov, "")',
            'COALESCE(tipo, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(modelo, "")',
            'COALESCE(predio, "")',
            'COALESCE(motivo, "")',
            'COALESCE(marca, "")',
            'COALESCE(colaborador, "")',
            'COALESCE(data, "")',
        )
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) AS total FROM {TABLE_NAME}{where_clause}', params)
        total = int(cur.fetchone()['total'] or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT {", ".join(TABLE_COLUMNS)}
              FROM {TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        return {
            'items': items,
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _list_entrada_peca_items(query: str = '') -> list[dict]:
    ensure_bd_galpao_idmov_table()
    ensure_bd_galpao_estoque_table()

    where_clauses = ["UPPER(COALESCE(TRIM(e.bqr), '')) LIKE '%-MOV-%'"]
    params: list[object] = []
    query_text = _normalize_text(query)
    if query_text:
        like = f'%{query_text}%'
        searchable = (
            'CAST(e.id AS TEXT)',
            'COALESCE(e.bqr, "")',
            'COALESCE(e.part_number, "")',
            'COALESCE(e.part_name, "")',
            'COALESCE(e.tipo, "")',
            'COALESCE(e.coletado, "")',
            'COALESCE(m.colaborador, "")',
            'COALESCE(m.motivo, "")',
            'COALESCE(m.data, "")',
        )
        where_clauses.append('(' + ' OR '.join(f'{column} LIKE ?' for column in searchable) + ')')
        params.extend([like] * len(searchable))

    where_sql = ' WHERE ' + ' AND '.join(where_clauses)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT
                e.id AS estoque_id,
                COALESCE(e.bqr, '') AS bqrmov,
                COALESCE(e.part_number, '') AS part_number,
                COALESCE(e.part_name, '') AS part_name,
                e.qtde AS qtde,
                COALESCE(e.tipo, '') AS tipo,
                COALESCE(e.coletado, '') AS coletado,
                COALESCE(m.colaborador, '') AS colaborador,
                COALESCE(m.motivo, '') AS motivo,
                COALESCE(m.data, '') AS data_movimentacao
              FROM {ESTOQUE_TABLE_NAME} e
              LEFT JOIN {TABLE_NAME} m
                ON UPPER(COALESCE(TRIM(e.bqr), '')) = UPPER(COALESCE(TRIM(m.bqrmov), ''))
              {where_sql}
             ORDER BY e.id DESC
            ''',
            params,
        )
        return [dict(row) for row in (cur.fetchall() or [])]
    finally:
        conn.close()


def _query_entrada_peca(args) -> dict:
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    query = _normalize_text(args.get('q'))
    items = _list_entrada_peca_items(query)

    total = len(items)
    start = (page - 1) * per_page
    end = start + per_page
    return {
        'items': items[start:end],
        'page': page,
        'per_page': per_page,
        'total': total,
        'pages': max((total + per_page - 1) // per_page, 1),
    }


def _list_cancelamento_items(query: str = '') -> list[dict]:
    ensure_bd_galpao_idmov_table()
    ensure_bd_galpao_estoque_table()

    where_clauses = [
        "UPPER(COALESCE(TRIM(e.bqr), '')) LIKE '%-MOV-%'",
        "UPPER(COALESCE(TRIM(e.coletado), '')) <> 'SIM'",
    ]
    params: list[object] = []
    query_text = _normalize_text(query)
    if query_text:
        like = f'%{query_text}%'
        searchable = (
            'CAST(COALESCE(m.id, 0) AS TEXT)',
            'CAST(e.id AS TEXT)',
            'COALESCE(e.bqr, "")',
            'COALESCE(e.part_number, "")',
            'COALESCE(e.part_name, "")',
            'COALESCE(e.coletado, "")',
            'COALESCE(m.colaborador, "")',
            'COALESCE(m.motivo, "")',
            'COALESCE(m.data, "")',
        )
        where_clauses.append('(' + ' OR '.join(f'{column} LIKE ?' for column in searchable) + ')')
        params.extend([like] * len(searchable))

    where_sql = ' WHERE ' + ' AND '.join(where_clauses)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT
                COALESCE(m.id, 0) AS registro_id,
                e.id AS estoque_id,
                COALESCE(e.bqr, '') AS bqrmov,
                COALESCE(e.part_number, '') AS part_number,
                COALESCE(e.part_name, '') AS part_name,
                COALESCE(e.qtde, 0) AS qtde,
                COALESCE(e.coletado, '') AS coletado,
                COALESCE(m.colaborador, '') AS colaborador,
                COALESCE(m.motivo, '') AS motivo,
                COALESCE(m.data, '') AS data_movimentacao
              FROM {ESTOQUE_TABLE_NAME} e
              LEFT JOIN {TABLE_NAME} m
                ON UPPER(COALESCE(TRIM(e.bqr), '')) = UPPER(COALESCE(TRIM(m.bqrmov), ''))
              {where_sql}
             ORDER BY e.id DESC
            ''',
            params,
        )
        return [dict(row) for row in (cur.fetchall() or [])]
    finally:
        conn.close()


def _query_cancelamento(args) -> dict:
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    query = _normalize_text(args.get('q'))
    items = _list_cancelamento_items(query)

    total = len(items)
    start = (page - 1) * per_page
    end = start + per_page
    return {
        'items': items[start:end],
        'page': page,
        'per_page': per_page,
        'total': total,
        'pages': max((total + per_page - 1) // per_page, 1),
    }


def _export_entrada_peca_workbook(args):
    all_items = _normalize_text(args.get('all')).lower() in {'1', 'true', 'yes', 'on'}
    query = '' if all_items else _normalize_text(args.get('q'))
    items = _list_entrada_peca_items(query)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Entrada de Peca'
    headers = {
        'estoque_id': 'ID Estoque',
        'bqrmov': 'BQRMOV',
        'part_number': 'Part Number',
        'part_name': 'Part Name',
        'qtde': 'Qtde',
        'tipo': 'Tipo',
        'coletado': 'Coletado',
        'colaborador': 'Colaborador',
        'motivo': 'Motivo',
        'data_movimentacao': 'Data Movimentacao',
    }
    worksheet.append([headers[col] for col in ENTRADA_PECA_COLUMNS])
    for item in items:
        worksheet.append([item.get(col, '') for col in ENTRADA_PECA_COLUMNS])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()
    return send_file(
        output,
        as_attachment=True,
        download_name='entradas_peca_movimentacao.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def _export_registros_workbook(args):
    ensure_bd_galpao_idmov_table()
    query = _normalize_text(args.get('q'))

    where_clause = ''
    params: list[object] = []
    if query:
        like = f'%{query}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqrmov, "")',
            'COALESCE(tipo, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(modelo, "")',
            'COALESCE(predio, "")',
            'COALESCE(motivo, "")',
            'COALESCE(marca, "")',
            'COALESCE(colaborador, "")',
            'COALESCE(data, "")',
        )
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT {", ".join(REGISTROS_EXPORT_COLUMNS)}
              FROM {TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
            ''',
            params,
        )
        items = [dict(row) for row in (cur.fetchall() or [])]
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Registros de Entrada'
    headers = {
        'id': 'ID',
        'bqrmov': 'BQRMOV',
        'tipo': 'Tipo',
        'part_number': 'Part Number',
        'part_name': 'Part Name',
        'modelo': 'Modelo',
        'predio': 'Predio',
        'qtd': 'Quantidade',
        'data': 'Data',
        'marca': 'Marca',
        'colaborador': 'Colaborador',
        'motivo': 'Motivo',
    }
    worksheet.append([headers.get(col, col) for col in REGISTROS_EXPORT_COLUMNS])
    for item in items:
        worksheet.append([item.get(col, '') for col in REGISTROS_EXPORT_COLUMNS])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()
    return send_file(
        output,
        as_attachment=True,
        download_name='entradas_registros.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def _insert_idmov_into_estoque(cur, bqrmov: str, part_number: str, part_name: str, qtd: int, motivo: str) -> None:
    cur.execute(
        f'SELECT 1 FROM {ESTOQUE_TABLE_NAME} WHERE UPPER(COALESCE(TRIM(bqr), "")) = UPPER(COALESCE(TRIM(?), "")) LIMIT 1',
        (bqrmov,),
    )
    if cur.fetchone() is not None:
        return

    cur.execute(f'SELECT COALESCE(MAX(id), 0) + 1 AS next_id FROM {ESTOQUE_TABLE_NAME}')
    row = cur.fetchone()
    next_id = int((row['next_id'] if row and isinstance(row, sqlite3.Row) else (row[0] if row else 1)) or 1)
    obs_transferencia = 'Origem: ENTRADAS | ID de movimentacao criado'
    if motivo:
        obs_transferencia = f'{obs_transferencia} | Motivo: {motivo}'

    cur.execute(
        f'''
        INSERT INTO {ESTOQUE_TABLE_NAME} (
            id, bqr, part_number, part_name, qtde, tipo, coletado, data_coleta, endereco, obs_transferencia
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (next_id, bqrmov, part_number, part_name, qtd, 'MOVIMENTACAO', 'NAO', '', '', obs_transferencia),
    )


def _sync_idmov_update_to_estoque(cur, old_bqrmov: str, item: dict) -> int:
    new_bqrmov = _normalize_text(item.get('bqrmov'))
    part_number = _normalize_text(item.get('part_number'))
    part_name = _normalize_text(item.get('part_name'))
    qtd = int(item.get('qtd') or 0)
    motivo = _normalize_text(item.get('motivo'))
    if qtd < 1:
        qtd = 1

    obs_transferencia = 'Origem: ENTRADAS | ID de movimentacao atualizado'
    if motivo:
        obs_transferencia = f'{obs_transferencia} | Motivo: {motivo}'

    cur.execute(
        f'''
        UPDATE {ESTOQUE_TABLE_NAME}
           SET bqr = ?,
               part_number = ?,
               part_name = ?,
               qtde = ?,
               obs_transferencia = ?
         WHERE UPPER(COALESCE(TRIM(bqr), '')) = UPPER(COALESCE(TRIM(?), ''))
           AND UPPER(COALESCE(TRIM(tipo), '')) = 'MOVIMENTACAO'
        ''',
        (new_bqrmov, part_number, part_name, qtd, obs_transferencia, old_bqrmov),
    )
    updated = int(cur.rowcount or 0)

    if updated < 1 and _normalize_text(old_bqrmov).upper() != new_bqrmov.upper():
        cur.execute(
            f'''
            UPDATE {ESTOQUE_TABLE_NAME}
               SET part_number = ?,
                   part_name = ?,
                   qtde = ?,
                   obs_transferencia = ?
             WHERE UPPER(COALESCE(TRIM(bqr), '')) = UPPER(COALESCE(TRIM(?), ''))
               AND UPPER(COALESCE(TRIM(tipo), '')) = 'MOVIMENTACAO'
            ''',
            (part_number, part_name, qtd, obs_transferencia, new_bqrmov),
        )
        updated = int(cur.rowcount or 0)

    if updated < 1:
        _insert_idmov_into_estoque(cur, new_bqrmov, part_number, part_name, qtd, motivo)
        return 1
    return updated


def _sync_idmov_delete_from_estoque(cur, bqrmov: str) -> int:
    cur.execute(
        f'''
        DELETE FROM {ESTOQUE_TABLE_NAME}
         WHERE UPPER(COALESCE(TRIM(bqr), '')) = UPPER(COALESCE(TRIM(?), ''))
           AND UPPER(COALESCE(TRIM(tipo), '')) = 'MOVIMENTACAO'
        ''',
        (bqrmov,),
    )
    deleted = int(cur.rowcount or 0)
    if deleted < 1:
        cur.execute(
            f'''
            DELETE FROM {ESTOQUE_TABLE_NAME}
             WHERE UPPER(COALESCE(TRIM(bqr), '')) = UPPER(COALESCE(TRIM(?), ''))
            ''',
            (bqrmov,),
        )
        deleted = int(cur.rowcount or 0)
    return deleted


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administrador pode usar esta ação.'}), 403


def _delete_registro(rid: int) -> dict:
    ensure_bd_galpao_idmov_table()
    ensure_bd_galpao_estoque_table()
    target_id = int(rid)
    if target_id < 1:
        raise ValueError('ID inválido para exclusão.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT id, bqrmov FROM {TABLE_NAME} WHERE id = ? LIMIT 1', (target_id,))
        row = cur.fetchone()
        if row is None:
            raise ValueError('Registro não encontrado.')
        bqrmov = _normalize_text(row['bqrmov'])
        estoque_deleted = _sync_idmov_delete_from_estoque(cur, bqrmov)
        cur.execute(f'DELETE FROM {TABLE_NAME} WHERE id = ?', (target_id,))
        conn.commit()
        return {'ok': True, 'deleted': target_id, 'estoque_deleted': estoque_deleted}
    finally:
        conn.close()


def _cancelar_id_nao_coletado(rid: int) -> dict:
    ensure_bd_galpao_idmov_table()
    ensure_bd_galpao_estoque_table()
    target_id = int(rid)
    if target_id < 1:
        raise ValueError('ID inválido para cancelamento.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT id, bqrmov FROM {TABLE_NAME} WHERE id = ? LIMIT 1', (target_id,))
        row = cur.fetchone()
        if row is None:
            raise ValueError('Registro não encontrado para cancelamento.')

        bqrmov = _normalize_text(row['bqrmov'])
        if not bqrmov:
            raise ValueError('BQRMOV inválido para cancelamento.')

        cur.execute(
            f'''
            SELECT e.id
              FROM {ESTOQUE_TABLE_NAME} e
             WHERE UPPER(COALESCE(TRIM(e.bqr), '')) = UPPER(COALESCE(TRIM(?), ''))
               AND UPPER(COALESCE(TRIM(e.coletado), '')) <> 'SIM'
             LIMIT 1
            ''',
            (bqrmov,),
        )
        if cur.fetchone() is None:
            raise ValueError('Este ID já foi coletado e não pode ser cancelado nesta tela.')
    finally:
        conn.close()

    result = _delete_registro(target_id)
    return {
        **result,
        'bqrmov': bqrmov,
    }


def _update_registro(rid: int, payload: dict) -> dict:
    ensure_bd_galpao_idmov_table()
    ensure_bd_galpao_estoque_table()
    target_id = int(rid)
    if target_id < 1:
        raise ValueError('ID inválido para edição.')

    bqrmov = _normalize_text(payload.get('bqrmov'))
    tipo = _normalize_text(payload.get('tipo')).upper() or 'MOVIMENTACAO'
    part_number = _normalize_text(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    modelo = _normalize_text(payload.get('modelo')) or 'NAO INFORMADO'
    predio = _normalize_text(payload.get('predio')) or 'Prédio 11'
    data = _normalize_text(payload.get('data'))
    marca = _normalize_brand_name(payload.get('marca'))
    colaborador = _normalize_text(payload.get('colaborador'))
    motivo = _normalize_text(payload.get('motivo'))
    qtd_raw = payload.get('qtd')

    if not bqrmov:
        raise ValueError('BQR é obrigatório.')
    if not part_number:
        raise ValueError('Part Number é obrigatório.')
    if not part_name:
        raise ValueError('Part Name é obrigatório.')
    if not colaborador:
        raise ValueError('Colaborador é obrigatório.')
    if not data:
        raise ValueError('Data é obrigatória.')
    try:
        qtd = int(qtd_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError('Quantidade inválida.') from exc
    if qtd < 1:
        raise ValueError('Quantidade deve ser maior que zero.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {", ".join(TABLE_COLUMNS)} FROM {TABLE_NAME} WHERE id = ? LIMIT 1', (target_id,))
        current = cur.fetchone()
        if current is None:
            raise ValueError('Registro não encontrado.')

        cur.execute(
            f'''
            SELECT id
              FROM {TABLE_NAME}
             WHERE UPPER(COALESCE(TRIM(bqrmov), '')) = UPPER(COALESCE(TRIM(?), ''))
               AND id <> ?
             LIMIT 1
            ''',
            (bqrmov, target_id),
        )
        if cur.fetchone() is not None:
            raise ValueError('Já existe outro registro com o mesmo BQR.')

        cur.execute(
            f'''
            UPDATE {TABLE_NAME}
               SET bqrmov = ?,
                   tipo = ?,
                   part_number = ?,
                   part_name = ?,
                   modelo = ?,
                   predio = ?,
                   qtd = ?,
                   data = ?,
                   marca = ?,
                   colaborador = ?,
                   motivo = ?
             WHERE id = ?
            ''',
            (bqrmov, tipo, part_number, part_name, modelo, predio, qtd, data, marca, colaborador, motivo, target_id),
        )

        estoque_updated = _sync_idmov_update_to_estoque(
            cur,
            _normalize_text(current['bqrmov']),
            {
                'bqrmov': bqrmov,
                'part_number': part_number,
                'part_name': part_name,
                'qtd': qtd,
                'motivo': motivo,
            },
        )

        cur.execute(f'SELECT {", ".join(TABLE_COLUMNS)} FROM {TABLE_NAME} WHERE id = ? LIMIT 1', (target_id,))
        saved = dict(cur.fetchone())
        conn.commit()
        return {'ok': True, 'item': saved, 'estoque_updated': estoque_updated}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _template_context() -> dict:
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'criar-id', 'entrada-peca', 'registros', 'cancelar'}:
        initial_mode = ''
    profile, _perms = get_profile_and_permissions()
    return {
        'system_name': 'sqe',
        'default_data': brasilia_now().strftime('%d/%m/%Y'),
        'initial_mode': initial_mode,
        'is_admin': bool(profile.get('is_admin')),
    }


@bp.route('/sqe/galpao/entradas')
@login_required
def sq_galpao_entradas():
    ensure_bd_galpao_idmov_table()
    return render_template('sqe/galpao/entradas.html', **_template_context())


@bp.route('/sqe/galpao/entradas/criar-id')
@login_required
def sq_galpao_entradas_criar_id():
    return redirect(url_for('main.sq_galpao_entradas', mode='criar-id'))


@bp.route('/sqe/galpao/entradas/entrada-peca')
@login_required
def sq_galpao_entradas_entrada_peca():
    return redirect(url_for('main.sq_galpao_entradas', mode='entrada-peca'))


@bp.route('/sqe/galpao/entradas/registros')
@login_required
def sq_galpao_entradas_registros():
    return redirect(url_for('main.sq_galpao_entradas', mode='registros'))


@bp.route('/sqe/galpao/entradas/cancelar')
@login_required
def sq_galpao_entradas_cancelar():
    return redirect(url_for('main.sq_galpao_entradas', mode='cancelar'))


@bp.get('/sqe/galpao/entradas/wizard/marcas')
@login_required
def sq_galpao_entradas_wizard_marcas():
    try:
        items = _query_catalog_items() or []
        counts: dict[str, set[str]] = {}
        for item in items:
            marca = item['marca']
            if marca not in counts:
                counts[marca] = set()
            counts[marca].add(item['carro'])
        process_brands, _process_cars, _process_versions = _process_status_lookup()
        marcas = [
            {
                'marca': marca,
                'total': len(counts[marca]),
                'status': (process_brands.get(marca) or {}).get('status', 'producao'),
                'status_label': (process_brands.get(marca) or {}).get('status_label', 'Produção'),
            }
            for marca in sorted(counts.keys())
            if marca in process_brands
        ]
        return jsonify({'ok': True, 'items': marcas})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/wizard/carros')
@login_required
def sq_galpao_entradas_wizard_carros():
    marca = _normalize_text(request.args.get('marca'))
    try:
        prefix = _normalize_brand_prefix(marca)
        items = _query_catalog_items() or []
        carros: dict[str, int] = {}
        for item in items:
            if item['marca'] != prefix:
                continue
            carro = item['carro']
            carros[carro] = carros.get(carro, 0) + 1
        _process_brands, process_cars, _process_versions = _process_status_lookup()
        payload = [
            {
                'carro': key,
                'total': carros[key],
                'status': (process_cars.get((prefix, key)) or {}).get('status', 'producao'),
                'status_label': (process_cars.get((prefix, key)) or {}).get('status_label', 'Produção'),
            }
            for key in sorted(carros.keys())
            if (prefix, key) in process_cars
        ]
        return jsonify({'ok': True, 'items': payload})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/wizard/veiculos')
@login_required
def sq_galpao_entradas_wizard_veiculos_alias():
    # Alias de compatibilidade para chamadas antigas do frontend.
    return sq_galpao_entradas_wizard_carros()


@bp.get('/sqe/galpao/entradas/wizard/versoes')
@login_required
def sq_galpao_entradas_wizard_versoes():
    marca = _normalize_text(request.args.get('marca'))
    carro = _normalize_text(request.args.get('carro')).upper()
    try:
        prefix = _normalize_brand_prefix(marca)
        if not carro:
            raise ValueError('Carro é obrigatório.')
        items = _query_catalog_items() or []
        versoes: dict[str, dict] = {}
        for item in items:
            if item['marca'] != prefix:
                continue
            if item['carro'] != carro:
                continue
            versao = item['versao']
            version_entry = versoes.setdefault(versao, {'total': 0, 'table': item['table']})
            version_entry['total'] += 1
        _process_brands, _process_cars, process_versions = _process_status_lookup()
        payload = []
        for key in sorted(versoes.keys()):
            version_entry = versoes[key]
            process_version = process_versions.get((prefix, carro, _process_version_key(key)))
            if process_version is None:
                process_version = process_versions.get((prefix, carro, _normalize_text(version_entry.get('table')).lower()))
            if process_version is None:
                continue
            payload.append(
                {
                    'versao': key,
                    'total': version_entry['total'],
                    'status': process_version.get('status', 'producao'),
                    'status_label': process_version.get('status_label', 'Produção'),
                }
            )
        return jsonify({'ok': True, 'items': payload})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/wizard/pecas')
@login_required
def sq_galpao_entradas_wizard_pecas():
    marca = _normalize_text(request.args.get('marca'))
    carro = _normalize_text(request.args.get('carro'))
    versao = _normalize_text(request.args.get('versao'))
    query = _normalize_text(request.args.get('q')).lower()
    page = max(int(request.args.get('page') or 1), 1)
    per_page = max(min(int(request.args.get('per_page') or 20), 200), 1)
    try:
        rows = _query_catalog_parts(marca, carro, versao)
        filtered = []
        for row in rows:
            part_number = _normalize_text(row['part_number'])
            part_name = _normalize_text(row['part_name'])
            if query:
                haystack = ' '.join([part_number, part_name]).lower()
                if query not in haystack:
                    continue
            filtered.append(
                {
                    'marca': row['marca'],
                    'carro': row['carro'],
                    'versao': row['versao'],
                    'part_number': part_number,
                    'part_name': part_name,
                }
            )

        total = len(filtered)
        start = (page - 1) * per_page
        end = start + per_page
        return jsonify(
            {
                'ok': True,
                'items': filtered[start:end],
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': max((total + per_page - 1) // per_page, 1),
            }
        )
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/entradas/idmov/create')
@login_required
def sq_galpao_entradas_idmov_create():
    payload = request.get_json(silent=True) or request.form.to_dict()
    marca = _normalize_text(payload.get('marca'))
    carro = _normalize_text(payload.get('carro'))
    versao = _normalize_text(payload.get('versao'))
    part_number = _normalize_text(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    motivo = _normalize_text(payload.get('motivo'))
    qtd_raw = payload.get('qtd')

    try:
        prefix = _normalize_brand_prefix(marca)
        if not carro:
            raise ValueError('Carro é obrigatório.')
        if not versao:
            raise ValueError('Versão é obrigatória.')
        if not part_number:
            raise ValueError('Part Number é obrigatório.')
        if not part_name:
            raise ValueError('Part Name é obrigatório.')
        if not motivo:
            raise ValueError('Motivo é obrigatório.')
        try:
            qtd = int(qtd_raw)
        except (TypeError, ValueError) as exc:
            raise ValueError('Quantidade inválida.') from exc
        if qtd < 1:
            raise ValueError('Quantidade deve ser maior que zero.')

        created_by = _normalize_text(session.get('username')) or _normalize_text(request.cookies.get('username'))
        colaborador = _get_logged_user_colaborador(created_by) or 'SEM_USUARIO'
        data_registro = brasilia_now().strftime('%d/%m/%Y')
        tipo = 'MOVIMENTACAO'
        modelo = ' '.join([_normalize_text(carro).upper(), _normalize_text(versao).upper()]).strip()
        if not modelo:
            modelo = 'NAO INFORMADO'
        predio = 'Prédio 11'
        marca_valor = _brand_name_from_prefix(prefix)

        ensure_bd_galpao_idmov_table()
        ensure_bd_galpao_estoque_table()
        conn = _get_conn()
        try:
            # The sequence lookup and both inserts must be atomic. This prevents
            # concurrent requests from receiving the same movement code.
            conn.execute('BEGIN IMMEDIATE')
            cur = conn.cursor()
            bqrmov = _next_bqrmov(prefix, cur)
            cur.execute(
                f'''
                INSERT INTO {TABLE_NAME} (
                    bqrmov, tipo, part_number, part_name, modelo, predio, qtd, motivo, colaborador, data, marca
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (bqrmov, tipo, part_number, part_name, modelo, predio, qtd, motivo, colaborador, data_registro, marca_valor),
            )
            row_id = int(cur.lastrowid or 0)
            _insert_idmov_into_estoque(cur, bqrmov, part_number, part_name, qtd, motivo)
            saved_row = None
            if row_id > 0:
                cur.execute(
                    f'SELECT {", ".join(TABLE_COLUMNS)} FROM {TABLE_NAME} WHERE id = ? LIMIT 1',
                    (row_id,),
                )
                saved_row = cur.fetchone()

            # Fallback por bqrmov para cenários em que lastrowid não fique disponível.
            if saved_row is None:
                cur.execute(
                    f'''
                    SELECT {", ".join(TABLE_COLUMNS)}
                      FROM {TABLE_NAME}
                     WHERE UPPER(COALESCE(TRIM(bqrmov), '')) = UPPER(COALESCE(TRIM(?), ''))
                     ORDER BY id DESC
                     LIMIT 1
                    ''',
                    (bqrmov,),
                )
                saved_row = cur.fetchone()

            if saved_row is None:
                saved = {
                    'id': row_id if row_id > 0 else None,
                    'bqrmov': bqrmov,
                    'tipo': tipo,
                    'part_number': part_number,
                    'part_name': part_name,
                    'modelo': modelo,
                    'predio': predio,
                    'qtd': qtd,
                    'data': data_registro,
                    'marca': marca_valor,
                    'colaborador': colaborador,
                    'motivo': motivo,
                }
            else:
                saved = dict(saved_row)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        return jsonify({'ok': True, 'item': saved, 'message': f'ID de movimento {bqrmov} criado com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/registros/data')
@login_required
def sq_galpao_entradas_registros_data():
    try:
        return jsonify({'ok': True, **_query_registros(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/registros/export')
@login_required
def sq_galpao_entradas_registros_export():
    try:
        return _export_registros_workbook(request.args)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/entradas/registros/<int:rid>/delete')
@login_required
def sq_galpao_entradas_registros_delete(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_delete_registro(rid))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/entradas/registros/<int:rid>/update')
@login_required
def sq_galpao_entradas_registros_update(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        result = _update_registro(rid, payload)
        return jsonify({
            **result,
            'message': 'Registro atualizado com sucesso e sincronizado com estoque.',
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/entrada-peca/data')
@login_required
def sq_galpao_entradas_entrada_peca_data():
    try:
        return jsonify({'ok': True, **_query_entrada_peca(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/entrada-peca/export')
@login_required
def sq_galpao_entradas_entrada_peca_export():
    try:
        return _export_entrada_peca_workbook(request.args)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/entradas/cancelamento/data')
@login_required
def sq_galpao_entradas_cancelamento_data():
    try:
        return jsonify({'ok': True, **_query_cancelamento(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/entradas/cancelamento/<int:rid>/cancelar')
@login_required
def sq_galpao_entradas_cancelamento_cancelar(rid: int):
    try:
        result = _cancelar_id_nao_coletado(rid)
        return jsonify({
            **result,
            'message': f'ID {result.get("bqrmov") or rid} cancelado com sucesso.',
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
