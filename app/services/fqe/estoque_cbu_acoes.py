"""Regras de negocio de fqe > estoque_cbu: histórico, entrada, saída, movimentação e reendereçamento (sem HTTP).

Usado pelas rotas em app/routes/fqe/estoque_cbu.py; pode ser testado sem Flask.
`get_conn`, `garantir_schema`, os relógios (`agora`, `hoje`, `timestamp`) e `usuario` vêm da rota (os testes trocam esses nomes lá).
Cada função devolve (corpo, status)."""
from __future__ import annotations

from app.common.text import cell_text as _text
from app.services.fqe.estoque_cbu import (
    LOCATION_TABLE,
    MOVEMENT_TABLE,
    STOCK_TABLE,
    _add_location_quantity,
    _address,
    _deduct_location_quantity,
    _display_date,
    _ensure_stock_locations,
    _exit_reason,
    _job_part,
    _movement_entry,
    _next_cbu_id,
    _positive_int,
    _refresh_master_address,
    _stock_locations,
)

EXIT_REASONS = {'Reparo', 'Descarte', 'Devolução', 'Envio Pós-Venda'}


def historico(id_cbu: str, *, get_conn, garantir_schema):
    garantir_schema()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?',
            (_text(id_cbu),),
        )
        stock_row = cur.fetchone()
        if not stock_row:
            return {'ok': False, 'error': 'ID CBU não encontrado.'}, 404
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
        return {'ok': True, 'item': stock, 'movimentacoes': movements}, 200
    finally:
        conn.close()


def registrar_entrada(payload, *, get_conn, garantir_schema, agora, hoje, timestamp, usuario):
    carro = _text(payload.get('carro'))
    modelo = _text(payload.get('modelo'))
    part_number = _text(payload.get('part_number'))
    quantidade = _positive_int(payload.get('quantidade'))
    endereco = _address(payload.get('endereco'))
    observacao = _text(payload.get('observacao'))
    if not carro or not modelo or not part_number:
        return {'ok': False, 'error': 'Selecione carro, modelo e peça.'}, 400
    if quantidade <= 0:
        return {'ok': False, 'error': 'Informe uma quantidade maior que zero.'}, 400

    garantir_schema()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        part = _job_part(cur, carro, modelo, part_number)
        if not part:
            conn.rollback()
            return {'ok': False, 'error': 'Peça não encontrada no JOB selecionado.'}, 404
        now = agora()
        id_cbu = _next_cbu_id(cur, now.strftime('%y'))
        part_name = _text(part['part_name']) or _text(part['part_name_eng'])
        cur.execute(
            f'''
            INSERT INTO "{STOCK_TABLE}"
                (id_cbu, part_number, part_name, qtd, data_entrada, endereco, observacao)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ''',
            (id_cbu, _text(part['part_number']), part_name, quantidade, hoje(), endereco, observacao),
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
                part_name, endereco, observacao, timestamp(),
                usuario,
            ),
        )
        conn.commit()
        return {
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
                'data_entrada': _display_date(hoje()),
            },
        }, 201
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': f'Não foi possível registrar a entrada: {exc}'}, 500
    finally:
        conn.close()


def registrar_saida(payload, *, get_conn, garantir_schema, timestamp, usuario):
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
        return {'ok': False, 'error': 'Selecione ao menos um ID CBU.'}, 400
    if any(quantity <= 0 for quantity in requested.values()):
        return {'ok': False, 'error': 'Informe uma quantidade válida para todos os IDs.'}, 400
    if motivo not in EXIT_REASONS:
        return {
            'ok': False,
            'error': 'Selecione Reparo, Descarte, Devolução ou Envio Pós-Venda.',
        }, 400

    garantir_schema()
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
                return {'ok': False, 'error': f'ID {id_cbu} não encontrado.'}, 404
            available = int(stock['qtd'] or 0)
            if available <= 0:
                conn.rollback()
                return {'ok': False, 'error': f'O ID {id_cbu} não possui saldo disponível.'}, 409
            if quantity > available:
                conn.rollback()
                return {
                    'ok': False,
                    'error': f'Quantidade do ID {id_cbu} superior ao saldo disponível ({available}).',
                }, 409
            changes.append((id_cbu, quantity, available - quantity, stock, _movement_entry(cur, id_cbu)))

        movement_time = timestamp()
        username = usuario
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
        return {
            'ok': True,
            'message': f'Saída de {len(result_items)} ID(s) por {motivo} registrada com sucesso.',
            'motivo': motivo,
            'itens': result_items,
            'quantidade': sum(item['quantidade'] for item in result_items),
            'saldo': result_items[0]['saldo'] if len(result_items) == 1 else None,
        }, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': f'Não foi possível registrar a saída: {exc}'}, 500
    finally:
        conn.close()


def movimentar(payload, *, get_conn, garantir_schema, timestamp, usuario):
    id_cbu = _text(payload.get('id_cbu')).upper()
    source_address = _address(payload.get('endereco_origem'))
    destination_address = _address(payload.get('endereco_destino'))
    quantity = _positive_int(payload.get('quantidade'))
    notes = _text(payload.get('observacao'))

    if not id_cbu:
        return {'ok': False, 'error': 'Selecione um ID CBU.'}, 400
    if quantity <= 0:
        return {'ok': False, 'error': 'Informe uma quantidade maior que zero.'}, 400
    if not destination_address:
        return {'ok': False, 'error': 'Informe o endereço de destino.'}, 400
    if source_address == destination_address:
        return {'ok': False, 'error': 'O endereço de destino deve ser diferente da origem.'}, 400

    garantir_schema()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?', (id_cbu,))
        stock = cur.fetchone()
        if not stock:
            conn.rollback()
            return {'ok': False, 'error': f'ID {id_cbu} não encontrado.'}, 404
        if int(stock['qtd'] or 0) <= 0:
            conn.rollback()
            return {'ok': False, 'error': f'O ID {id_cbu} não possui saldo disponível.'}, 409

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
            return {'ok': False, 'error': 'O endereço de origem não possui saldo para este ID.'}, 409
        available = int(source['quantidade'] or 0)
        if quantity > available:
            conn.rollback()
            return {
                'ok': False,
                'error': f'Quantidade superior ao saldo da origem ({available}).',
            }, 409

        cur.execute(
            f'''
            UPDATE "{LOCATION_TABLE}"
               SET quantidade = quantidade - ?, atualizado_em = ?
             WHERE localizacao_id = ?
            ''',
            (quantity, timestamp(), source['localizacao_id']),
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
                notes, timestamp(), usuario,
            ),
        )
        conn.commit()
        return {
            'ok': True,
            'message': f'{quantity} peça(s) do ID {id_cbu} movimentada(s) com sucesso.',
            'item': {
                'id_cbu': id_cbu,
                'qtd': int(stock['qtd'] or 0),
                'enderecos': locations,
            },
        }, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': f'Não foi possível movimentar o estoque: {exc}'}, 500
    finally:
        conn.close()


def reenderecar(payload, *, get_conn, garantir_schema, timestamp, usuario):
    id_cbu = _text(payload.get('id_cbu')).upper()
    destination_address = _address(payload.get('endereco_destino'))
    notes = _text(payload.get('observacao'))

    if not id_cbu:
        return {'ok': False, 'error': 'Selecione um ID CBU.'}, 400
    if not destination_address:
        return {'ok': False, 'error': 'Informe o novo endereço.'}, 400

    garantir_schema()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(f'SELECT * FROM "{STOCK_TABLE}" WHERE id_cbu = ?', (id_cbu,))
        stock = cur.fetchone()
        if not stock:
            conn.rollback()
            return {'ok': False, 'error': f'ID {id_cbu} não encontrado.'}, 404
        total_quantity = int(stock['qtd'] or 0)
        if total_quantity <= 0:
            conn.rollback()
            return {'ok': False, 'error': f'O ID {id_cbu} não possui saldo disponível.'}, 409

        current_locations = _ensure_stock_locations(cur, stock)
        if len(current_locations) == 1 and _address(current_locations[0].get('endereco')) == destination_address:
            conn.rollback()
            return {'ok': False, 'error': 'O ID já está integralmente neste endereço.'}, 409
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
                notes, timestamp(), usuario,
            ),
        )
        conn.commit()
        return {
            'ok': True,
            'message': f'ID {id_cbu} reendereçado integralmente para {destination_address}.',
            'item': {
                'id_cbu': id_cbu,
                'qtd': total_quantity,
                'enderecos': locations,
            },
        }, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': f'Não foi possível reendereçar o estoque: {exc}'}, 500
    finally:
        conn.close()
