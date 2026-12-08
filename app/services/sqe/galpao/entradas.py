"""Regras de negocio de sqe > galpao > entradas (sem HTTP).

Usado pelas rotas em app/routes/sqe/galpao/entradas.py; pode ser testado sem Flask."""
from __future__ import annotations

from app.job_carros_model import get_job_process_availability, resolve_job_row_identity
from app.common.text import normalize_text as _normalize_text
from app.timezone_utils import brasilia_now
from app.job_carros_model import list_version_tables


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


def _next_bqrmov(prefix: str, cursor=None, *, _get_conn) -> str:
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


def _query_catalog_items(*, ensure_cadastro_retr_insp_table) -> list[dict]:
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


def _resolve_version_table(marca: str, carro: str, versao: str, *, _query_catalog_items) -> str:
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


def _query_catalog_parts(marca: str, carro: str, versao: str, *, _resolve_version_table, get_conn) -> list[dict]:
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


def _query_registros(args, *, _get_conn, ensure_bd_galpao_idmov_table) -> dict:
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


def _list_entrada_peca_items(query: str = '', *, ESTOQUE_TABLE_NAME, _get_conn, ensure_bd_galpao_estoque_table, ensure_bd_galpao_idmov_table) -> list[dict]:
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


def _query_entrada_peca(args, *, _list_entrada_peca_items) -> dict:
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


def _list_cancelamento_items(query: str = '', *, ESTOQUE_TABLE_NAME, _get_conn, ensure_bd_galpao_estoque_table, ensure_bd_galpao_idmov_table) -> list[dict]:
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


def _query_cancelamento(args, *, _list_cancelamento_items) -> dict:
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


def _insert_idmov_into_estoque(cur, bqrmov: str, part_number: str, part_name: str, qtd: int, motivo: str, *, ESTOQUE_TABLE_NAME, next_stock_id) -> None:
    cur.execute(
        f'SELECT 1 FROM {ESTOQUE_TABLE_NAME} WHERE UPPER(COALESCE(TRIM(bqr), "")) = UPPER(COALESCE(TRIM(?), "")) LIMIT 1',
        (bqrmov,),
    )
    if cur.fetchone() is not None:
        return

    next_id = next_stock_id(cur)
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


def _sync_idmov_update_to_estoque(cur, old_bqrmov: str, item: dict, *, ESTOQUE_TABLE_NAME, _insert_idmov_into_estoque) -> int:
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


def _sync_idmov_delete_from_estoque(cur, bqrmov: str, *, ESTOQUE_TABLE_NAME) -> int:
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


def _delete_registro(rid: int, *, _get_conn, _sync_idmov_delete_from_estoque, ensure_bd_galpao_estoque_table, ensure_bd_galpao_idmov_table) -> dict:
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


def _update_registro(rid: int, payload: dict, *, _get_conn, _sync_idmov_update_to_estoque, ensure_bd_galpao_estoque_table, ensure_bd_galpao_idmov_table) -> dict:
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
