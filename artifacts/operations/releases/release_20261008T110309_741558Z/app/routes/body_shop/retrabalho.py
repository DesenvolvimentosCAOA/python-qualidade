from flask import jsonify, render_template, request

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.banco_dados.job_carros_model import get_job_process_availability, get_master_rows, resolve_job_row_identity
from app.timezone_utils import brasilia_timestamp


TABLE_NAME = 'bd_body_retrabalho'

BRAND_OPTIONS = [
    {'key': 'chery', 'label': 'Chery', 'accent': 'from-rose-600 to-red-500'},
    {'key': 'changan', 'label': 'Changan', 'accent': 'from-sky-600 to-cyan-500'},
    {'key': 'hyundai', 'label': 'Hyundai', 'accent': 'from-indigo-600 to-blue-500'},
    {'key': 'nacional', 'label': 'Nacional', 'accent': 'from-emerald-600 to-teal-500'},
]

ACTIVITY_OPTIONS = [
    'Retrabalho de solda',
    'Ajuste dimensional',
    'Acabamento',
    'Alinhamento',
    'Reparo de ponto',
    'Inspeção pós-retrabalho',
    'Outros',
]


def _brand_keys() -> set[str]:
    return {item['key'] for item in BRAND_OPTIONS}


def _brand_label(key: str) -> str:
    lookup = {item['key']: item['label'] for item in BRAND_OPTIONS}
    return lookup.get(str(key or '').strip().lower(), str(key or '').strip().title())


def _operational_brand_options() -> list[dict]:
    active = {
        str(item.get('key') or '').strip().lower(): item
        for item in (get_job_process_availability().get('brands') or [])
        if item.get('enabled') and any(
            car.get('enabled') and any(version.get('enabled') for version in (car.get('versions') or []))
            for car in (item.get('cars') or [])
        )
    }
    output = []
    for option in BRAND_OPTIONS:
        if option['key'] == 'nacional':
            output.append(option)
            continue
        process = active.get(option['key'])
        if process:
            output.append({**option, 'status': process.get('status'), 'status_label': process.get('status_label')})
    return output


def _normalize_brand(value: str) -> str:
    token = str(value or '').strip().lower()
    aliases = {
        'caoa chery': 'chery',
        'chery': 'chery',
        'changan': 'changan',
        'hyundai': 'hyundai',
        'nacional': 'nacional',
        'nacionais': 'nacional',
    }
    token = aliases.get(token, token)
    return token if token in _brand_keys() else ''


def _clean(value) -> str:
    return str(value or '').strip()


def _ensure_body_retrabalho_table() -> None:
    conn = get_conn('body_shop')
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                atividade TEXT,
                code TEXT,
                tempo TEXT,
                predio TEXT,
                observacao TEXT,
                status TEXT DEFAULT 'ATIVO',
                created_at TEXT,
                updated_at TEXT
            )
            """
        )
        cur.execute(f'PRAGMA table_info({TABLE_NAME})')
        existing = {row[1] for row in (cur.fetchall() or [])}
        columns = {
            'display_id': 'TEXT',
            'marca': 'TEXT',
            'modelo': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'problema': 'TEXT',
            'atividade': 'TEXT',
            'code': 'TEXT',
            'tempo': 'TEXT',
            'predio': 'TEXT',
            'observacao': 'TEXT',
            'status': "TEXT DEFAULT 'ATIVO'",
            'created_at': 'TEXT',
            'updated_at': 'TEXT',
        }
        for column_name, column_def in columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {TABLE_NAME} ADD COLUMN {column_name} {column_def}')
        conn.commit()
    finally:
        conn.close()


def _next_display_id() -> str:
    _ensure_body_retrabalho_table()
    conn = get_conn('body_shop')
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT display_id FROM {TABLE_NAME} WHERE display_id LIKE ?", ('%/BODY-RET',))
        max_number = 0
        for row in cur.fetchall() or []:
            raw = str(row[0] or '')
            try:
                number = int(raw.split('/', 1)[0])
            except Exception:
                continue
            max_number = max(max_number, number)
        return f'{max_number + 1}/BODY-RET'
    finally:
        conn.close()


def _row_to_item(row) -> dict:
    item = dict(row)
    marca = _normalize_brand(item.get('marca')) or _clean(item.get('marca'))
    item['marca'] = marca
    item['marca_label'] = _brand_label(marca)
    item['id'] = int(item.get('id') or 0)
    item['display_id'] = _clean(item.get('display_id'))
    item['modelo'] = _clean(item.get('modelo'))
    item['part_number'] = _clean(item.get('part_number'))
    item['part_name'] = _clean(item.get('part_name'))
    item['problema'] = _clean(item.get('problema'))
    item['atividade'] = _clean(item.get('atividade'))
    item['code'] = _clean(item.get('code'))
    item['tempo'] = _clean(item.get('tempo'))
    item['predio'] = _clean(item.get('predio')) or 'Body Shop'
    item['observacao'] = _clean(item.get('observacao'))
    item['status'] = _clean(item.get('status')) or 'ATIVO'
    return item


def _list_retrabalho_items(*, marca: str = '', atividade: str = '', q: str = '', limit: int = 250) -> list[dict]:
    _ensure_body_retrabalho_table()
    where = ["COALESCE(status, 'ATIVO') <> 'EXCLUIDO'"]
    params = []

    marca_key = _normalize_brand(marca)
    if marca_key:
        where.append('LOWER(COALESCE(marca, "")) = ?')
        params.append(marca_key)

    atividade_text = _clean(atividade)
    if atividade_text:
        where.append('LOWER(COALESCE(atividade, "")) = ?')
        params.append(atividade_text.lower())

    query_text = _clean(q)
    if query_text:
        like = f'%{query_text}%'
        where.append(
            """
            (
                part_number LIKE ? OR
                part_name LIKE ? OR
                problema LIKE ? OR
                atividade LIKE ? OR
                code LIKE ? OR
                modelo LIKE ?
            )
            """
        )
        params.extend([like, like, like, like, like, like])

    params.append(max(1, min(int(limit or 250), 500)))
    sql = f"""
        SELECT *
          FROM {TABLE_NAME}
         WHERE {' AND '.join(where)}
         ORDER BY COALESCE(updated_at, created_at, '') DESC, id DESC
         LIMIT ?
    """
    conn = get_conn('body_shop')
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        return [_row_to_item(row) for row in cur.fetchall() or []]
    finally:
        conn.close()


def _activity_summary(items: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for item in items:
        activity = item.get('atividade') or 'Sem atividade'
        bucket = grouped.setdefault(
            activity,
            {
                'atividade': activity,
                'count': 0,
                'codes': set(),
                'tempos': set(),
                'parts': set(),
            },
        )
        bucket['count'] += 1
        if item.get('code'):
            bucket['codes'].add(item['code'])
        if item.get('tempo'):
            bucket['tempos'].add(item['tempo'])
        if item.get('part_number'):
            bucket['parts'].add(item['part_number'])

    summaries = []
    for bucket in grouped.values():
        summaries.append(
            {
                'atividade': bucket['atividade'],
                'count': bucket['count'],
                'codes': sorted(bucket['codes'])[:4],
                'tempos': sorted(bucket['tempos'])[:3],
                'parts_count': len(bucket['parts']),
            }
        )
    return sorted(summaries, key=lambda row: (row['atividade'] or '').lower())


@bp.route('/body-shop/retrabalho-linha')
@login_required
def body_shop_retrabalho_linha():
    _ensure_body_retrabalho_table()
    return render_template(
        'body_shop/retrabalho_linha.html',
        system_name='body-shop',
        brand_options=_operational_brand_options(),
    )


@bp.get('/body-shop/retrabalho-linha/atividades')
@login_required
def body_shop_retrabalho_linha_atividades():
    items = _list_retrabalho_items(
        marca=request.args.get('marca') or '',
        atividade=request.args.get('atividade') or '',
        q=request.args.get('q') or '',
    )
    return jsonify({'items': items, 'activities': _activity_summary(items)})


@bp.route('/body-shop/cadastro-retrabalho')
@login_required
def body_shop_cadastro_retrabalho():
    _ensure_body_retrabalho_table()
    return render_template(
        'body_shop/cadastro_retrabalho.html',
        system_name='body-shop',
        brand_options=_operational_brand_options(),
        activity_options=ACTIVITY_OPTIONS,
    )


@bp.get('/body-shop/cadastro-retrabalho/data')
@login_required
def body_shop_cadastro_retrabalho_data():
    items = _list_retrabalho_items(
        marca=request.args.get('marca') or '',
        q=request.args.get('q') or '',
    )
    return jsonify({'items': items})


@bp.get('/body-shop/cadastro-retrabalho/job-master')
@login_required
def body_shop_cadastro_retrabalho_job_master():
    brand_filter = _normalize_brand(request.args.get('marca') or request.args.get('brand') or '')
    query_text = _clean(request.args.get('q') or '').lower()
    limit = max(1, min(int(request.args.get('limit') or 80), 200))
    items = []

    for row in get_master_rows():
        resolved = resolve_job_row_identity(row)
        if brand_filter and resolved.get('marca') != brand_filter:
            continue

        predio = _clean(resolved.get('predio'))
        predio_upper = predio.upper()
        if predio and 'BODY' not in predio_upper and predio_upper != 'BS':
            continue

        part_number = _clean(resolved.get('part_number'))
        part_name = _clean(resolved.get('part_name') or resolved.get('part_name_eng'))
        modelo = _clean(resolved.get('versao') or resolved.get('carro') or resolved.get('titulo_op'))
        searchable = ' '.join(
            [
                part_number,
                part_name,
                modelo,
                _clean(resolved.get('estacao')),
                _clean(resolved.get('aps')),
                predio,
            ]
        ).lower()
        if query_text and query_text not in searchable:
            continue

        items.append(
            {
                'seq': resolved.get('seq'),
                'marca': resolved.get('marca'),
                'marca_label': resolved.get('marca_label') or _brand_label(resolved.get('marca')),
                'modelo': modelo,
                'part_number': part_number,
                'part_name': part_name,
                'part_name_eng': _clean(resolved.get('part_name_eng')),
                'predio': predio,
                'estacao': _clean(resolved.get('estacao')),
                'aps': _clean(resolved.get('aps')),
                'imagem_url': _clean(resolved.get('imagem_url')),
            }
        )
        if len(items) >= limit:
            break

    return jsonify({'items': items})


@bp.post('/body-shop/cadastro-retrabalho/save')
@login_required
def body_shop_cadastro_retrabalho_save():
    _ensure_body_retrabalho_table()
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    record_id = payload.get('id')
    marca = _normalize_brand(payload.get('marca'))
    if not marca:
        return jsonify({'ok': False, 'message': 'Selecione uma marca válida.'}), 400

    part_number = _clean(payload.get('part_number')).upper()
    part_name = _clean(payload.get('part_name'))
    atividade = _clean(payload.get('atividade'))
    if not part_number:
        return jsonify({'ok': False, 'message': 'Informe o part number.'}), 400
    if not atividade:
        return jsonify({'ok': False, 'message': 'Informe a atividade de retrabalho.'}), 400

    values = {
        'marca': marca,
        'modelo': _clean(payload.get('modelo')),
        'part_number': part_number,
        'part_name': part_name,
        'problema': _clean(payload.get('problema')),
        'atividade': atividade,
        'code': _clean(payload.get('code')).upper(),
        'tempo': _clean(payload.get('tempo')),
        'predio': _clean(payload.get('predio')) or 'Body Shop',
        'observacao': _clean(payload.get('observacao')),
        'updated_at': brasilia_timestamp(),
    }

    conn = get_conn('body_shop')
    try:
        cur = conn.cursor()
        if record_id:
            cur.execute(f'SELECT id FROM {TABLE_NAME} WHERE id = ?', (record_id,))
            if not cur.fetchone():
                return jsonify({'ok': False, 'message': 'Cadastro não encontrado.'}), 404
            cur.execute(
                f"""
                UPDATE {TABLE_NAME}
                   SET marca = ?,
                       modelo = ?,
                       part_number = ?,
                       part_name = ?,
                       problema = ?,
                       atividade = ?,
                       code = ?,
                       tempo = ?,
                       predio = ?,
                       observacao = ?,
                       updated_at = ?,
                       status = 'ATIVO'
                 WHERE id = ?
                """,
                (
                    values['marca'],
                    values['modelo'],
                    values['part_number'],
                    values['part_name'],
                    values['problema'],
                    values['atividade'],
                    values['code'],
                    values['tempo'],
                    values['predio'],
                    values['observacao'],
                    values['updated_at'],
                    record_id,
                ),
            )
        else:
            now = brasilia_timestamp()
            cur.execute(
                f"""
                INSERT INTO {TABLE_NAME} (
                    display_id,
                    marca,
                    modelo,
                    part_number,
                    part_name,
                    problema,
                    atividade,
                    code,
                    tempo,
                    predio,
                    observacao,
                    status,
                    created_at,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ATIVO', ?, ?)
                """,
                (
                    _next_display_id(),
                    values['marca'],
                    values['modelo'],
                    values['part_number'],
                    values['part_name'],
                    values['problema'],
                    values['atividade'],
                    values['code'],
                    values['tempo'],
                    values['predio'],
                    values['observacao'],
                    now,
                    now,
                ),
            )
            record_id = cur.lastrowid
        conn.commit()
        cur.execute(f'SELECT * FROM {TABLE_NAME} WHERE id = ?', (record_id,))
        item = _row_to_item(cur.fetchone())
        return jsonify({'ok': True, 'item': item})
    finally:
        conn.close()


@bp.post('/body-shop/cadastro-retrabalho/<int:record_id>/delete')
@login_required
def body_shop_cadastro_retrabalho_delete(record_id: int):
    _ensure_body_retrabalho_table()
    conn = get_conn('body_shop')
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            UPDATE {TABLE_NAME}
               SET status = 'EXCLUIDO',
                   updated_at = ?
             WHERE id = ?
            """,
            (brasilia_timestamp(), record_id),
        )
        conn.commit()
        if cur.rowcount <= 0:
            return jsonify({'ok': False, 'message': 'Cadastro não encontrado.'}), 404
        return jsonify({'ok': True})
    finally:
        conn.close()
