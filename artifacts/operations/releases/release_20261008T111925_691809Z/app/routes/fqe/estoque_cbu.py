from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import FQE_JOB_COLUMNS, get_conn, init_fqe
from app.routes import bp, login_required
from app.timezone_utils import brasilia_date, brasilia_now, brasilia_timestamp


STOCK_TABLE = 'bd_estoque_cbus'
MOVEMENT_TABLE = 'bd_estoque_cbus_movimentacoes'
LOCATION_TABLE = 'bd_estoque_cbus_enderecos'
JOB_TABLE = 'job_fqe_master'
EXIT_REASONS = {'Reparo', 'Descarte', 'Devolução', 'Envio Pós-Venda'}
MOVEMENT_TYPES = {'ENTRADA', 'SAIDA', 'MOVIMENTACAO', 'REENDERECAMENTO'}
ID_PATTERN = re.compile(r'^CBU_(\d+)_(\d{2})$', re.IGNORECASE)


def _text(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    return str(value).strip()


def _positive_int(value: Any) -> int:
    try:
        number = int(str(value or '').strip())
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _normalized_token(value: Any) -> str:
    text = unicodedata.normalize('NFKD', _text(value))
    text = ''.join(char for char in text if not unicodedata.combining(char)).lower()
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def _exit_reason(value: Any) -> str:
    normalized = _normalized_token(value)
    return {
        'reparo': 'Reparo',
        'descarte': 'Descarte',
        'devolucao': 'Devolução',
        'envio pos venda': 'Envio Pós-Venda',
    }.get(normalized, '')


def _vehicle_image(carro: Any, modelo: Any = '') -> str:
    token = f'{_normalized_token(carro)} {_normalized_token(modelo)}'
    if 'tiggo 8' in token or 't18' in token:
        return '/static/img/cars/tiggo8phev.png'
    if 'tiggo 7' in token or 't1e' in token:
        return '/static/img/cars/tiggo7phev.png'
    if 'm1d' in token or 'arrizo' in token:
        return '/static/img/cars/m1d.png'
    return '/static/img/cars/m1d.png'


def _display_date(value: Any, *, with_time: bool = False) -> str:
    raw = _text(value)
    if not raw:
        return ''
    formats = (
        ('%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M'),
        ('%Y-%m-%d', '%d/%m/%Y'),
        ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M'),
        ('%d/%m/%Y', '%d/%m/%Y'),
    )
    for input_format, output_format in formats:
        try:
            parsed = datetime.strptime(raw[:19] if '%H' in input_format else raw[:10], input_format)
            if with_time and '%H' not in output_format:
                return parsed.strftime('%d/%m/%Y')
            return parsed.strftime(output_format)
        except ValueError:
            continue
    return raw


def _job_part(cur, carro: str, modelo: str, part_number: str):
    columns_sql = ', '.join(f'"{column}"' for column in FQE_JOB_COLUMNS)
    cur.execute(
        f'''
        SELECT {columns_sql}
          FROM "{JOB_TABLE}"
         WHERE TRIM(COALESCE(carro, '')) = ? COLLATE NOCASE
           AND TRIM(COALESCE(versao, '')) = ? COLLATE NOCASE
           AND TRIM(COALESCE(part_number, '')) = ? COLLATE NOCASE
         ORDER BY rowid DESC
         LIMIT 1
        ''',
        (carro, modelo, part_number),
    )
    return cur.fetchone()


def _next_cbu_id(cur, year_suffix: str) -> str:
    cur.execute(
        f'SELECT id_cbu FROM "{STOCK_TABLE}" WHERE id_cbu LIKE ?',
        (f'CBU_%_{year_suffix}',),
    )
    highest = 0
    for row in cur.fetchall() or []:
        match = ID_PATTERN.match(_text(row[0]))
        if match and match.group(2) == year_suffix:
            highest = max(highest, int(match.group(1)))
    return f'CBU_{highest + 1:02d}_{year_suffix}'


def _movement_entry(cur, id_cbu: str):
    cur.execute(
        f'''
        SELECT carro, modelo
          FROM "{MOVEMENT_TABLE}"
         WHERE id_cbu = ? AND tipo = 'ENTRADA'
         ORDER BY movimento_id ASC
         LIMIT 1
        ''',
        (id_cbu,),
    )
    return cur.fetchone()


def _address(value: Any) -> str:
    return re.sub(r'\s+', ' ', _text(value)).strip().upper()


def _stock_locations(cur, id_cbu: str) -> list[dict[str, Any]]:
    cur.execute(
        f'''
        SELECT localizacao_id, endereco, COALESCE(quantidade, 0) AS quantidade,
               atualizado_em
          FROM "{LOCATION_TABLE}"
         WHERE id_cbu = ? AND COALESCE(quantidade, 0) > 0
         ORDER BY endereco COLLATE NOCASE, localizacao_id
        ''',
        (id_cbu,),
    )
    return [dict(row) for row in cur.fetchall()]


def _add_location_quantity(cur, id_cbu: str, endereco: str, quantidade: int) -> None:
    if quantidade <= 0:
        return
    normalized_address = _address(endereco)
    cur.execute(
        f'''
        SELECT localizacao_id
          FROM "{LOCATION_TABLE}"
         WHERE id_cbu = ? AND endereco = ? COLLATE NOCASE
         LIMIT 1
        ''',
        (id_cbu, normalized_address),
    )
    existing = cur.fetchone()
    if existing:
        cur.execute(
            f'''
            UPDATE "{LOCATION_TABLE}"
               SET quantidade = COALESCE(quantidade, 0) + ?, atualizado_em = ?
             WHERE localizacao_id = ?
            ''',
            (quantidade, brasilia_timestamp(), existing['localizacao_id']),
        )
        return
    cur.execute(
        f'''
        INSERT INTO "{LOCATION_TABLE}"
            (id_cbu, endereco, quantidade, atualizado_em)
        VALUES (?, ?, ?, ?)
        ''',
        (id_cbu, normalized_address, quantidade, brasilia_timestamp()),
    )


def _ensure_stock_locations(cur, stock) -> list[dict[str, Any]]:
    id_cbu = _text(stock['id_cbu']).upper()
    stock_quantity = max(int(stock['qtd'] or 0), 0)
    locations = _stock_locations(cur, id_cbu)
    located_quantity = sum(int(item.get('quantidade') or 0) for item in locations)

    if stock_quantity <= 0:
        if located_quantity:
            cur.execute(f'DELETE FROM "{LOCATION_TABLE}" WHERE id_cbu = ?', (id_cbu,))
        return []

    if located_quantity < stock_quantity:
        fallback_address = (
            _address(locations[0].get('endereco'))
            if locations
            else _address(stock['endereco'])
        )
        _add_location_quantity(cur, id_cbu, fallback_address, stock_quantity - located_quantity)
    elif located_quantity > stock_quantity:
        excess = located_quantity - stock_quantity
        for location in reversed(locations):
            if excess <= 0:
                break
            current = int(location.get('quantidade') or 0)
            deduction = min(current, excess)
            cur.execute(
                f'''
                UPDATE "{LOCATION_TABLE}"
                   SET quantidade = quantidade - ?, atualizado_em = ?
                 WHERE localizacao_id = ?
                ''',
                (deduction, brasilia_timestamp(), location['localizacao_id']),
            )
            excess -= deduction
        cur.execute(
            f'DELETE FROM "{LOCATION_TABLE}" WHERE id_cbu = ? AND COALESCE(quantidade, 0) <= 0',
            (id_cbu,),
        )
    return _stock_locations(cur, id_cbu)


def _refresh_master_address(cur, id_cbu: str) -> list[dict[str, Any]]:
    locations = _stock_locations(cur, id_cbu)
    if len(locations) == 1:
        address_summary = _address(locations[0].get('endereco'))
    elif locations:
        address_summary = ' | '.join(
            f"{_address(item.get('endereco')) or 'SEM ENDERECO'} ({int(item.get('quantidade') or 0)})"
            for item in locations
        )
    else:
        address_summary = ''
    cur.execute(
        f'UPDATE "{STOCK_TABLE}" SET endereco = ? WHERE id_cbu = ?',
        (address_summary, id_cbu),
    )
    return locations


def _deduct_location_quantity(cur, stock, quantidade: int) -> None:
    id_cbu = _text(stock['id_cbu']).upper()
    locations = _ensure_stock_locations(cur, stock)
    remaining = quantidade
    for location in locations:
        if remaining <= 0:
            break
        available = int(location.get('quantidade') or 0)
        deduction = min(available, remaining)
        cur.execute(
            f'''
            UPDATE "{LOCATION_TABLE}"
               SET quantidade = quantidade - ?, atualizado_em = ?
             WHERE localizacao_id = ?
            ''',
            (deduction, brasilia_timestamp(), location['localizacao_id']),
        )
        remaining -= deduction
    if remaining > 0:
        raise ValueError(f'Saldo por endereço insuficiente para o ID {id_cbu}.')
    cur.execute(
        f'DELETE FROM "{LOCATION_TABLE}" WHERE id_cbu = ? AND COALESCE(quantidade, 0) <= 0',
        (id_cbu,),
    )


def _query_catalog(args) -> dict[str, Any]:
    init_fqe()
    carro = _text(args.get('carro'))
    modelo = _text(args.get('modelo'))
    query = _text(args.get('q'))
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT DISTINCT TRIM(carro)
              FROM "{JOB_TABLE}"
             WHERE TRIM(COALESCE(carro, '')) <> ''
             ORDER BY TRIM(carro) COLLATE NOCASE
            '''
        )
        carros = [_text(row[0]) for row in cur.fetchall()]

        modelos: list[str] = []
        if carro:
            cur.execute(
                f'''
                SELECT DISTINCT TRIM(versao)
                  FROM "{JOB_TABLE}"
                 WHERE TRIM(COALESCE(carro, '')) = ? COLLATE NOCASE
                   AND TRIM(COALESCE(versao, '')) <> ''
                 ORDER BY TRIM(versao) COLLATE NOCASE
                ''',
                (carro,),
            )
            modelos = [_text(row[0]) for row in cur.fetchall()]

        pecas: list[dict[str, Any]] = []
        if carro and modelo:
            params: list[Any] = [carro, modelo]
            search_sql = ''
            if query:
                search_sql = (
                    "AND (part_number LIKE ? OR part_name LIKE ? OR part_name_eng LIKE ?)"
                )
                like = f'%{query}%'
                params.extend([like, like, like])
            cur.execute(
                f'''
                SELECT
                    TRIM(part_number) AS part_number,
                    MAX(TRIM(COALESCE(part_name, ''))) AS part_name,
                    MAX(TRIM(COALESCE(part_name_eng, ''))) AS part_name_eng,
                    MAX(COALESCE(qtd_carro, 0)) AS qtd_carro
                  FROM "{JOB_TABLE}"
                 WHERE TRIM(COALESCE(carro, '')) = ? COLLATE NOCASE
                   AND TRIM(COALESCE(versao, '')) = ? COLLATE NOCASE
                   AND TRIM(COALESCE(part_number, '')) <> ''
                   {search_sql}
                 GROUP BY UPPER(TRIM(part_number))
                 ORDER BY part_name COLLATE NOCASE, part_number COLLATE NOCASE
                 LIMIT 500
                ''',
                params,
            )
            pecas = [dict(row) for row in cur.fetchall()]
        return {
            'carros': carros,
            'veiculos': [
                {'nome': item, 'imagem': _vehicle_image(item)}
                for item in carros
            ],
            'modelos': [
                {'nome': item, 'imagem': _vehicle_image(carro, item)}
                for item in modelos
            ],
            'pecas': pecas,
        }
    finally:
        conn.close()


def _query_stock(args) -> dict[str, Any]:
    init_fqe()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(10, min(int(args.get('per_page') or 25), 100))
    all_rows = _text(args.get('all')).lower() in {'1', 'true', 'sim'}
    query = _text(args.get('q'))
    status = _text(args.get('status')).lower()
    carro = _text(args.get('carro'))
    modelo = _text(args.get('modelo'))
    only_available = _text(args.get('only_available')).lower() in {'1', 'true', 'sim'}

    clauses: list[str] = []
    params: list[Any] = []
    if query:
        like = f'%{query}%'
        clauses.append(
            '(' + ' OR '.join((
                's.id_cbu LIKE ?',
                's.part_number LIKE ?',
                's.part_name LIKE ?',
                's.endereco LIKE ?',
                f'EXISTS (SELECT 1 FROM "{LOCATION_TABLE}" search_location '
                'WHERE search_location.id_cbu = s.id_cbu AND search_location.endereco LIKE ?)',
                's.observacao LIKE ?',
                'e.carro LIKE ?',
                'e.modelo LIKE ?',
            )) + ')'
        )
        params.extend([like] * 8)
    if only_available or status == 'disponivel':
        clauses.append('COALESCE(s.qtd, 0) > 0')
    elif status == 'esgotado':
        clauses.append('COALESCE(s.qtd, 0) <= 0')
    if carro:
        clauses.append("TRIM(COALESCE(e.carro, '')) = ? COLLATE NOCASE")
        params.append(carro)
    if modelo:
        clauses.append("TRIM(COALESCE(e.modelo, '')) = ? COLLATE NOCASE")
        params.append(modelo)
    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
    entry_join = f'''
        LEFT JOIN "{MOVEMENT_TABLE}" e
          ON e.movimento_id = (
              SELECT MIN(first_entry.movimento_id)
                FROM "{MOVEMENT_TABLE}" first_entry
               WHERE first_entry.id_cbu = s.id_cbu
                 AND first_entry.tipo = 'ENTRADA'
          )
    '''

    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(*), COALESCE(SUM(COALESCE(s.qtd, 0)), 0),
                   COALESCE(SUM(CASE WHEN COALESCE(s.qtd, 0) > 0 THEN 1 ELSE 0 END), 0),
                   COALESCE(SUM(CASE WHEN COALESCE(s.qtd, 0) <= 0 THEN 1 ELSE 0 END), 0)
              FROM "{STOCK_TABLE}" s
              {entry_join}
              {where_sql}
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = int(summary_row[0] or 0)
        if all_rows:
            per_page = max(total, 1)
            pages = 1
            page = 1
        else:
            pages = max((total + per_page - 1) // per_page, 1)
            page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT s.rowid AS _row_id, s.id_cbu, s.part_number, s.part_name,
                   COALESCE(s.qtd, 0) AS qtd, s.data_entrada, s.endereco,
                   s.observacao, COALESCE(e.carro, '') AS carro,
                   COALESCE(e.modelo, '') AS modelo
              FROM "{STOCK_TABLE}" s
              {entry_join}
              {where_sql}
             ORDER BY s.rowid DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = []
        for raw_row in cur.fetchall():
            item = dict(raw_row)
            item['data_entrada_iso'] = _text(item.get('data_entrada'))
            item['data_entrada'] = _display_date(item.get('data_entrada'))
            item['status'] = 'Disponível' if int(item.get('qtd') or 0) > 0 else 'Esgotado'
            items.append(item)

        locations_by_id: dict[str, list[dict[str, Any]]] = {}
        item_ids = [_text(item.get('id_cbu')) for item in items if _text(item.get('id_cbu'))]
        if item_ids:
            placeholders = ', '.join('?' for _ in item_ids)
            cur.execute(
                f'''
                SELECT id_cbu, endereco, COALESCE(quantidade, 0) AS quantidade
                  FROM "{LOCATION_TABLE}"
                 WHERE id_cbu IN ({placeholders}) AND COALESCE(quantidade, 0) > 0
                 ORDER BY endereco COLLATE NOCASE
                ''',
                item_ids,
            )
            for location_row in cur.fetchall():
                location = dict(location_row)
                locations_by_id.setdefault(_text(location.get('id_cbu')), []).append({
                    'endereco': _text(location.get('endereco')),
                    'quantidade': int(location.get('quantidade') or 0),
                })
        for item in items:
            item['enderecos'] = locations_by_id.get(_text(item.get('id_cbu')), [])

        cur.execute(
            f'''
            SELECT DISTINCT TRIM(COALESCE(carro, ''))
              FROM "{MOVEMENT_TABLE}"
             WHERE tipo = 'ENTRADA' AND TRIM(COALESCE(carro, '')) <> ''
             ORDER BY TRIM(carro) COLLATE NOCASE
            '''
        )
        carros = [_text(row[0]) for row in cur.fetchall()]
        cur.execute(
            f'''
            SELECT DISTINCT TRIM(COALESCE(modelo, ''))
              FROM "{MOVEMENT_TABLE}"
             WHERE tipo = 'ENTRADA' AND TRIM(COALESCE(modelo, '')) <> ''
             ORDER BY TRIM(modelo) COLLATE NOCASE
            '''
        )
        modelos = [_text(row[0]) for row in cur.fetchall()]
        return {
            'items': items,
            'page': page,
            'pages': pages,
            'per_page': per_page,
            'total': total,
            'summary': {
                'registros': total,
                'pecas': int(summary_row[1] or 0),
                'disponiveis': int(summary_row[2] or 0),
                'esgotados': int(summary_row[3] or 0),
            },
            'filters': {'carros': carros, 'modelos': modelos},
        }
    finally:
        conn.close()


def _query_movements(args) -> dict[str, Any]:
    init_fqe()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(10, min(int(args.get('per_page') or 25), 100))
    query = _text(args.get('q'))
    movement_type = _text(args.get('tipo')).upper()
    reason = _exit_reason(args.get('motivo'))
    clauses: list[str] = []
    params: list[Any] = []
    if query:
        like = f'%{query}%'
        clauses.append(
            '(' + ' OR '.join((
                'id_cbu LIKE ?', 'part_number LIKE ?', 'part_name LIKE ?',
                'carro LIKE ?', 'modelo LIKE ?', 'endereco LIKE ?',
                'endereco_origem LIKE ?', 'endereco_destino LIKE ?',
                'observacao LIKE ?', 'usuario LIKE ?',
            )) + ')'
        )
        params.extend([like] * 10)
    if movement_type in MOVEMENT_TYPES:
        clauses.append('tipo = ?')
        params.append(movement_type)
    if reason:
        clauses.append('motivo = ?')
        params.append(reason)
    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''

    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM "{MOVEMENT_TABLE}" {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        pages = max((total + per_page - 1) // per_page, 1)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT movimento_id, id_cbu, tipo, motivo, quantidade, carro, modelo,
                   part_number, part_name, endereco, endereco_origem,
                   endereco_destino, observacao,
                   data_movimentacao, usuario
              FROM "{MOVEMENT_TABLE}"
              {where_sql}
             ORDER BY movimento_id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = []
        for raw_row in cur.fetchall():
            item = dict(raw_row)
            item['data_movimentacao'] = _display_date(item.get('data_movimentacao'), with_time=True)
            items.append(item)
        return {
            'items': items,
            'page': page,
            'pages': pages,
            'per_page': per_page,
            'total': total,
        }
    finally:
        conn.close()


@bp.get('/fqe/estoque-cbu')
@login_required
def fqe_estoque_cbu():
    init_fqe()
    return render_template('fqe/estoque_cbu/estoque.html', system_name='fqe')


@bp.get('/fqe/estoque-cbu/data')
@login_required
def fqe_estoque_cbu_data():
    try:
        return jsonify({'ok': True, **_query_stock(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/estoque-cbu/catalogo')
@login_required
def fqe_estoque_cbu_catalogo():
    try:
        return jsonify({'ok': True, **_query_catalog(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/estoque-cbu/movimentacoes')
@login_required
def fqe_estoque_cbu_movimentacoes():
    try:
        return jsonify({'ok': True, **_query_movements(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/estoque-cbu/historico/<id_cbu>')
@login_required
def fqe_estoque_cbu_historico(id_cbu: str):
    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?',
            (_text(id_cbu),),
        )
        stock_row = cur.fetchone()
        if not stock_row:
            return jsonify({'ok': False, 'error': 'ID CBU não encontrado.'}), 404
        cur.execute(
            f'''
            SELECT movimento_id, id_cbu, tipo, motivo, quantidade, carro, modelo,
                   part_number, part_name, endereco, endereco_origem,
                   endereco_destino, observacao,
                   data_movimentacao, usuario
              FROM "{MOVEMENT_TABLE}"
             WHERE id_cbu = ?
             ORDER BY movimento_id DESC
            ''',
            (_text(id_cbu),),
        )
        movements = []
        for raw_row in cur.fetchall():
            item = dict(raw_row)
            item['data_movimentacao'] = _display_date(item.get('data_movimentacao'), with_time=True)
            movements.append(item)
        stock = dict(stock_row)
        stock['data_entrada'] = _display_date(stock.get('data_entrada'))
        stock['enderecos'] = [
            {
                'endereco': _text(location.get('endereco')),
                'quantidade': int(location.get('quantidade') or 0),
            }
            for location in _stock_locations(cur, _text(stock.get('id_cbu')))
        ]
        return jsonify({'ok': True, 'item': stock, 'movimentacoes': movements})
    finally:
        conn.close()


@bp.get('/fqe/estoque-cbu/entrada')
@login_required
def fqe_estoque_cbu_entrada():
    init_fqe()
    return render_template('fqe/estoque_cbu/entrada.html', system_name='fqe')


@bp.post('/fqe/estoque-cbu/entrada')
@login_required
def fqe_estoque_cbu_entrada_salvar():
    payload = request.get_json(silent=True) or request.form
    carro = _text(payload.get('carro'))
    modelo = _text(payload.get('modelo'))
    part_number = _text(payload.get('part_number'))
    quantidade = _positive_int(payload.get('quantidade'))
    endereco = _address(payload.get('endereco'))
    observacao = _text(payload.get('observacao'))
    if not carro or not modelo or not part_number:
        return jsonify({'ok': False, 'error': 'Selecione carro, modelo e peça.'}), 400
    if quantidade <= 0:
        return jsonify({'ok': False, 'error': 'Informe uma quantidade maior que zero.'}), 400

    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        part = _job_part(cur, carro, modelo, part_number)
        if not part:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'Peça não encontrada no JOB selecionado.'}), 404
        now = brasilia_now()
        id_cbu = _next_cbu_id(cur, now.strftime('%y'))
        part_name = _text(part['part_name']) or _text(part['part_name_eng'])
        cur.execute(
            f'''
            INSERT INTO "{STOCK_TABLE}"
                (id_cbu, part_number, part_name, qtd, data_entrada, endereco, observacao)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ''',
            (id_cbu, _text(part['part_number']), part_name, quantidade, brasilia_date(), endereco, observacao),
        )
        _add_location_quantity(cur, id_cbu, endereco, quantidade)
        cur.execute(
            f'''
            INSERT INTO "{MOVEMENT_TABLE}"
                (id_cbu, tipo, motivo, quantidade, carro, modelo, part_number,
                 part_name, endereco, observacao, data_movimentacao, usuario)
            VALUES (?, 'ENTRADA', '', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                id_cbu, quantidade, carro, modelo, _text(part['part_number']),
                part_name, endereco, observacao, brasilia_timestamp(),
                _text(session.get('username')),
            ),
        )
        conn.commit()
        return jsonify({
            'ok': True,
            'id_cbu': id_cbu,
            'message': f'Entrada {id_cbu} registrada com sucesso.',
            'item': {
                'id_cbu': id_cbu,
                'carro': carro,
                'modelo': modelo,
                'part_number': _text(part['part_number']),
                'part_name': part_name,
                'qtd': quantidade,
                'endereco': endereco,
                'data_entrada': _display_date(brasilia_date()),
            },
        }), 201
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': f'Não foi possível registrar a entrada: {exc}'}), 500
    finally:
        conn.close()


@bp.get('/fqe/estoque-cbu/saida')
@login_required
def fqe_estoque_cbu_saida():
    init_fqe()
    return render_template(
        'fqe/estoque_cbu/saida.html',
        system_name='fqe',
        exit_reasons=sorted(EXIT_REASONS),
    )


@bp.post('/fqe/estoque-cbu/saida')
@login_required
def fqe_estoque_cbu_saida_salvar():
    payload = request.get_json(silent=True) or request.form
    raw_items = payload.get('itens') if isinstance(payload, dict) else None
    if not isinstance(raw_items, list):
        raw_items = [{
            'id_cbu': payload.get('id_cbu'),
            'quantidade': payload.get('quantidade'),
        }]
    requested: dict[str, int] = {}
    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            continue
        id_cbu = _text(raw_item.get('id_cbu')).upper()
        quantity = _positive_int(raw_item.get('quantidade'))
        if id_cbu:
            requested[id_cbu] = requested.get(id_cbu, 0) + quantity
    motivo = _exit_reason(payload.get('motivo'))
    observacao = _text(payload.get('observacao'))
    if not requested:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um ID CBU.'}), 400
    if any(quantity <= 0 for quantity in requested.values()):
        return jsonify({'ok': False, 'error': 'Informe uma quantidade válida para todos os IDs.'}), 400
    if motivo not in EXIT_REASONS:
        return jsonify({
            'ok': False,
            'error': 'Selecione Reparo, Descarte, Devolução ou Envio Pós-Venda.',
        }), 400

    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        changes = []
        for id_cbu, quantity in requested.items():
            cur.execute(
                f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?',
                (id_cbu,),
            )
            stock = cur.fetchone()
            if not stock:
                conn.rollback()
                return jsonify({'ok': False, 'error': f'ID {id_cbu} não encontrado.'}), 404
            available = int(stock['qtd'] or 0)
            if available <= 0:
                conn.rollback()
                return jsonify({'ok': False, 'error': f'O ID {id_cbu} não possui saldo disponível.'}), 409
            if quantity > available:
                conn.rollback()
                return jsonify({
                    'ok': False,
                    'error': f'Quantidade do ID {id_cbu} superior ao saldo disponível ({available}).',
                }), 409
            changes.append((id_cbu, quantity, available - quantity, stock, _movement_entry(cur, id_cbu)))

        movement_time = brasilia_timestamp()
        username = _text(session.get('username'))
        result_items = []
        for id_cbu, quantity, remaining, stock, entry in changes:
            _deduct_location_quantity(cur, stock, quantity)
            cur.execute(
                f'UPDATE "{STOCK_TABLE}" SET qtd = ? WHERE id_cbu = ?',
                (remaining, id_cbu),
            )
            _refresh_master_address(cur, id_cbu)
            cur.execute(
                f'''
                INSERT INTO "{MOVEMENT_TABLE}"
                    (id_cbu, tipo, motivo, quantidade, carro, modelo, part_number,
                     part_name, endereco, observacao, data_movimentacao, usuario)
                VALUES (?, 'SAIDA', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    id_cbu, motivo, quantity,
                    _text(entry['carro']) if entry else '',
                    _text(entry['modelo']) if entry else '',
                    _text(stock['part_number']), _text(stock['part_name']),
                    _text(stock['endereco']), observacao, movement_time, username,
                ),
            )
            result_items.append({'id_cbu': id_cbu, 'quantidade': quantity, 'saldo': remaining})
        conn.commit()
        return jsonify({
            'ok': True,
            'message': f'Saída de {len(result_items)} ID(s) por {motivo} registrada com sucesso.',
            'motivo': motivo,
            'itens': result_items,
            'quantidade': sum(item['quantidade'] for item in result_items),
            'saldo': result_items[0]['saldo'] if len(result_items) == 1 else None,
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': f'Não foi possível registrar a saída: {exc}'}), 500
    finally:
        conn.close()


@bp.get('/fqe/estoque-cbu/movimentacao')
@login_required
def fqe_estoque_cbu_movimentacao():
    init_fqe()
    return render_template('fqe/estoque_cbu/movimentacao.html', system_name='fqe')


@bp.post('/fqe/estoque-cbu/movimentar')
@login_required
def fqe_estoque_cbu_movimentar():
    payload = request.get_json(silent=True) or request.form
    id_cbu = _text(payload.get('id_cbu')).upper()
    source_address = _address(payload.get('endereco_origem'))
    destination_address = _address(payload.get('endereco_destino'))
    quantity = _positive_int(payload.get('quantidade'))
    notes = _text(payload.get('observacao'))

    if not id_cbu:
        return jsonify({'ok': False, 'error': 'Selecione um ID CBU.'}), 400
    if quantity <= 0:
        return jsonify({'ok': False, 'error': 'Informe uma quantidade maior que zero.'}), 400
    if not destination_address:
        return jsonify({'ok': False, 'error': 'Informe o endereço de destino.'}), 400
    if source_address == destination_address:
        return jsonify({'ok': False, 'error': 'O endereço de destino deve ser diferente da origem.'}), 400

    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?', (id_cbu,))
        stock = cur.fetchone()
        if not stock:
            conn.rollback()
            return jsonify({'ok': False, 'error': f'ID {id_cbu} não encontrado.'}), 404
        if int(stock['qtd'] or 0) <= 0:
            conn.rollback()
            return jsonify({'ok': False, 'error': f'O ID {id_cbu} não possui saldo disponível.'}), 409

        _ensure_stock_locations(cur, stock)
        cur.execute(
            f'''
            SELECT localizacao_id, COALESCE(quantidade, 0) AS quantidade
              FROM "{LOCATION_TABLE}"
             WHERE id_cbu = ? AND endereco = ? COLLATE NOCASE
             LIMIT 1
            ''',
            (id_cbu, source_address),
        )
        source = cur.fetchone()
        if not source:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'O endereço de origem não possui saldo para este ID.'}), 409
        available = int(source['quantidade'] or 0)
        if quantity > available:
            conn.rollback()
            return jsonify({
                'ok': False,
                'error': f'Quantidade superior ao saldo da origem ({available}).',
            }), 409

        cur.execute(
            f'''
            UPDATE "{LOCATION_TABLE}"
               SET quantidade = quantidade - ?, atualizado_em = ?
             WHERE localizacao_id = ?
            ''',
            (quantity, brasilia_timestamp(), source['localizacao_id']),
        )
        _add_location_quantity(cur, id_cbu, destination_address, quantity)
        cur.execute(
            f'DELETE FROM "{LOCATION_TABLE}" WHERE id_cbu = ? AND COALESCE(quantidade, 0) <= 0',
            (id_cbu,),
        )
        locations = _refresh_master_address(cur, id_cbu)
        entry = _movement_entry(cur, id_cbu)
        cur.execute(
            f'''
            INSERT INTO "{MOVEMENT_TABLE}"
                (id_cbu, tipo, motivo, quantidade, carro, modelo, part_number,
                 part_name, endereco, endereco_origem, endereco_destino,
                 observacao, data_movimentacao, usuario)
            VALUES (?, 'MOVIMENTACAO', 'Transferência entre endereços', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                id_cbu, quantity,
                _text(entry['carro']) if entry else '',
                _text(entry['modelo']) if entry else '',
                _text(stock['part_number']), _text(stock['part_name']),
                destination_address, source_address, destination_address,
                notes, brasilia_timestamp(), _text(session.get('username')),
            ),
        )
        conn.commit()
        return jsonify({
            'ok': True,
            'message': f'{quantity} peça(s) do ID {id_cbu} movimentada(s) com sucesso.',
            'item': {
                'id_cbu': id_cbu,
                'qtd': int(stock['qtd'] or 0),
                'enderecos': locations,
            },
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': f'Não foi possível movimentar o estoque: {exc}'}), 500
    finally:
        conn.close()


@bp.post('/fqe/estoque-cbu/reenderecar')
@login_required
def fqe_estoque_cbu_reenderecar():
    payload = request.get_json(silent=True) or request.form
    id_cbu = _text(payload.get('id_cbu')).upper()
    destination_address = _address(payload.get('endereco_destino'))
    notes = _text(payload.get('observacao'))

    if not id_cbu:
        return jsonify({'ok': False, 'error': 'Selecione um ID CBU.'}), 400
    if not destination_address:
        return jsonify({'ok': False, 'error': 'Informe o novo endereço.'}), 400

    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?', (id_cbu,))
        stock = cur.fetchone()
        if not stock:
            conn.rollback()
            return jsonify({'ok': False, 'error': f'ID {id_cbu} não encontrado.'}), 404
        total_quantity = int(stock['qtd'] or 0)
        if total_quantity <= 0:
            conn.rollback()
            return jsonify({'ok': False, 'error': f'O ID {id_cbu} não possui saldo disponível.'}), 409

        current_locations = _ensure_stock_locations(cur, stock)
        if len(current_locations) == 1 and _address(current_locations[0].get('endereco')) == destination_address:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'O ID já está integralmente neste endereço.'}), 409
        source_summary = ' | '.join(
            f"{_address(item.get('endereco')) or 'SEM ENDERECO'} ({int(item.get('quantidade') or 0)})"
            for item in current_locations
        )
        cur.execute(f'DELETE FROM "{LOCATION_TABLE}" WHERE id_cbu = ?', (id_cbu,))
        _add_location_quantity(cur, id_cbu, destination_address, total_quantity)
        locations = _refresh_master_address(cur, id_cbu)
        entry = _movement_entry(cur, id_cbu)
        cur.execute(
            f'''
            INSERT INTO "{MOVEMENT_TABLE}"
                (id_cbu, tipo, motivo, quantidade, carro, modelo, part_number,
                 part_name, endereco, endereco_origem, endereco_destino,
                 observacao, data_movimentacao, usuario)
            VALUES (?, 'REENDERECAMENTO', 'Reendereçamento integral', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                id_cbu, total_quantity,
                _text(entry['carro']) if entry else '',
                _text(entry['modelo']) if entry else '',
                _text(stock['part_number']), _text(stock['part_name']),
                destination_address, source_summary, destination_address,
                notes, brasilia_timestamp(), _text(session.get('username')),
            ),
        )
        conn.commit()
        return jsonify({
            'ok': True,
            'message': f'ID {id_cbu} reendereçado integralmente para {destination_address}.',
            'item': {
                'id_cbu': id_cbu,
                'qtd': total_quantity,
                'enderecos': locations,
            },
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': f'Não foi possível reendereçar o estoque: {exc}'}), 500
    finally:
        conn.close()
