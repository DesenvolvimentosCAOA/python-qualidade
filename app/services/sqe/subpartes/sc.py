"""SQE > Sub-Partes: regras e consultas de sc (sem HTTP)."""
from __future__ import annotations
from app.common.paging import ler_pagina, page_slice, total_paginas
from app.common.validacao import MSG_QUANTIDADE_ZERO, primeira_falha
import re
from app.schema.schema_sqe_galpao import (
    TABELA_SUBPARTES,
    TABELA_SUBPARTES_ESTOQUE,
    TABELA_SUBPARTES_MOVIMENTACAO,
    TABELA_SUBPARTES_PEDIDOS,
)
from app.services.sqe.subpartes.base import (
    PEDIDO_STATUS_RESERVA,
    _insert_movimentacao,
    _key_sql,
    _normalize_text,
    _pedido_history_append,
    _pedido_status_sql,
    _quote_identifier,
    _safe_int,
    _status_list_sql,
)
from app.services.sqe.subpartes.movimentacoes import (
    _movimentacao_date_expr,
)
from app.timezone_utils import (
    brasilia_timestamp,
)


def sc_gestao_data(args, *, _component_photo_url, _get_conn, _is_basic_user, _iso_date, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return {'ok': False, 'error': 'Usuário de nível básico não pode acessar a gestão de movimentação.'}, 403
    from datetime import date, datetime, timedelta

    hoje = datetime.strptime(brasilia_timestamp()[:10], '%Y-%m-%d').date()
    data_fim = _iso_date(args.get('data_final'), hoje.isoformat())
    data_ini = _iso_date(args.get('data_inicial'), (hoje - timedelta(days=29)).isoformat())
    if data_ini > data_fim:
        data_ini, data_fim = data_fim, data_ini
    dias_parado = max(min(_safe_int(args.get('dias_parado'), 60), 3650), 1)
    limite_parado = (hoje - timedelta(days=dias_parado)).isoformat()

    mov = _quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)
    pn, sn, tipo, qtd, motivo = (_quote_identifier(col) for col in ('Part_Number', 'Sub_Number', 'Tipo', 'Qtd', 'Motivo'))
    data_expr = _movimentacao_date_expr()
    reserva = _status_list_sql(PEDIDO_STATUS_RESERVA)
    sql = f'''
        WITH keys AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk FROM {TABELA_SUBPARTES_ESTOQUE} WHERE COALESCE(qtd, 0) > 0
            UNION SELECT {_key_sql(pn)}, {_key_sql(sn)} FROM {mov}
            UNION SELECT {_key_sql('part_number')}, {_key_sql('sub_number')} FROM {TABELA_SUBPARTES_PEDIDOS}
                  WHERE {_pedido_status_sql()} IN ({reserva})
        ),
        est AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk, SUM(COALESCE(qtd, 0)) AS saldo,
                   COUNT(1) AS enderecos, MAX(marca) AS marca, MAX(modelo) AS modelo, MAX(part_name) AS part_name,
                   MAX(sub_name) AS sub_name
            FROM {TABELA_SUBPARTES_ESTOQUE} WHERE COALESCE(qtd, 0) > 0 GROUP BY 1, 2
        ),
        res AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk,
                   SUM(MAX(COALESCE(quantidade, 0) - COALESCE(qtd_entregue, 0), 0)) AS reservado, COUNT(1) AS pedidos
            FROM {TABELA_SUBPARTES_PEDIDOS} WHERE {_pedido_status_sql()} IN ({reserva}) GROUP BY 1, 2
        ),
        mov_all AS (
            SELECT {_key_sql(pn)} AS pk, {_key_sql(sn)} AS sk,
                   SUM(CASE WHEN UPPER({tipo}) = 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS ent_total,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_total,
                   MAX({data_expr}) AS ultima, MAX({_quote_identifier('Part_Name')}) AS part_name,
                   MAX({_quote_identifier('Sub_Name')}) AS sub_name
            FROM {mov} GROUP BY 1, 2
        ),
        mov_per AS (
            SELECT {_key_sql(pn)} AS pk, {_key_sql(sn)} AS sk,
                   SUM(CASE WHEN UPPER({tipo}) = 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS ent_p,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_p,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' AND UPPER({motivo}) = 'REPARO' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_reparo,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' AND UPPER({motivo}) = 'DESCARTE' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_descarte,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' AND UPPER({motivo}) = 'ENTREGA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_entrega
            FROM {mov} WHERE {data_expr} BETWEEN ? AND ? GROUP BY 1, 2
        ),
        cat AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk, MAX(part_name) AS part_name,
                   MAX(sub_name) AS sub_name, MAX(modelo) AS modelo, MAX(marca) AS marca
            FROM {TABELA_SUBPARTES} GROUP BY 1, 2
        )
        SELECT k.pk AS part_number, k.sk AS sub_number,
               COALESCE(cat.sub_name, est.sub_name, ma.sub_name, '') AS sub_name,
               COALESCE(cat.part_name, est.part_name, ma.part_name, '') AS part_name,
               COALESCE(cat.modelo, est.modelo, '') AS modelo, COALESCE(cat.marca, est.marca, '') AS marca,
               COALESCE(est.saldo, 0) AS saldo, COALESCE(est.enderecos, 0) AS enderecos,
               COALESCE(res.reservado, 0) AS reservado, COALESCE(res.pedidos, 0) AS pedidos,
               COALESCE(ma.ent_total, 0) AS ent_total, COALESCE(ma.sai_total, 0) AS sai_total, COALESCE(ma.ultima, '') AS ultima,
               COALESCE(mp.ent_p, 0) AS ent_p, COALESCE(mp.sai_p, 0) AS sai_p, COALESCE(mp.sai_reparo, 0) AS sai_reparo,
               COALESCE(mp.sai_descarte, 0) AS sai_descarte, COALESCE(mp.sai_entrega, 0) AS sai_entrega
        FROM keys k
        LEFT JOIN est ON est.pk = k.pk AND est.sk = k.sk
        LEFT JOIN res ON res.pk = k.pk AND res.sk = k.sk
        LEFT JOIN mov_all ma ON ma.pk = k.pk AND ma.sk = k.sk
        LEFT JOIN mov_per mp ON mp.pk = k.pk AND mp.sk = k.sk
        LEFT JOIN cat ON cat.pk = k.pk AND cat.sk = k.sk
        WHERE k.sk <> ''
    '''
    conn = _get_conn()
    try:
        cur = conn.cursor()
        rows = cur.execute(sql, (data_ini, data_fim)).fetchall() or []
        pedidos_fila = cur.execute(
            f'''SELECT COUNT(1) AS total FROM {TABELA_SUBPARTES_PEDIDOS}
                WHERE {_pedido_status_sql()} = 'APROVADO' AND COALESCE(quantidade, 0) > COALESCE(qtd_entregue, 0)'''
        ).fetchone()['total']
    finally:
        conn.close()

    marca_filter = _normalize_text(args.get('marca')).upper()
    query = _normalize_text(args.get('q')).upper()
    alerta = _normalize_text(args.get('alerta')).lower()
    items = []
    for row in rows:
        saldo = _safe_int(row['saldo'], 0)
        reservado = _safe_int(row['reservado'], 0)
        ultima = _normalize_text(row['ultima'])
        diferenca = saldo - (_safe_int(row['ent_total'], 0) - _safe_int(row['sai_total'], 0))
        dias_sem_mov = (hoje - date.fromisoformat(ultima)).days if re.fullmatch(r'\d{4}-\d{2}-\d{2}', ultima) else None
        item = {
            'part_number': _normalize_text(row['part_number']), 'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']), 'part_name': _normalize_text(row['part_name']),
            'modelo': _normalize_text(row['modelo']), 'marca': _normalize_text(row['marca']),
            'saldo': saldo, 'enderecos': _safe_int(row['enderecos'], 0), 'reservado': reservado,
            'disponivel': max(saldo - reservado, 0), 'pedidos': _safe_int(row['pedidos'], 0),
            'entradas_total': _safe_int(row['ent_total'], 0), 'saidas_total': _safe_int(row['sai_total'], 0),
            'entradas_periodo': _safe_int(row['ent_p'], 0), 'saidas_periodo': _safe_int(row['sai_p'], 0),
            'saidas_reparo': _safe_int(row['sai_reparo'], 0), 'saidas_descarte': _safe_int(row['sai_descarte'], 0),
            'saidas_entrega': _safe_int(row['sai_entrega'], 0),
            'ultima_movimentacao': ultima, 'dias_sem_movimento': dias_sem_mov,
            'diferenca': diferenca,
            'alerta_divergencia': diferenca != 0,
            'alerta_parado': saldo > 0 and (not ultima or ultima < limite_parado),
            'alerta_critico': reservado > saldo,
        }
        item['foto_url'] = _component_photo_url(item['marca'], item['sub_number'])
        if marca_filter and item['marca'].upper() != marca_filter:
            continue
        if query and query not in ' '.join((item['part_number'], item['sub_number'], item['sub_name'], item['part_name'], item['modelo'])).upper():
            continue
        flags = {'divergencia': item['alerta_divergencia'], 'parado': item['alerta_parado'], 'critico': item['alerta_critico']}
        if alerta == 'qualquer' and not any(flags.values()):
            continue
        if alerta in flags and not flags[alerta]:
            continue
        items.append(item)

    summary = {
        'itens': len(items),
        'saldo': sum(item['saldo'] for item in items),
        'reservado': sum(item['reservado'] for item in items),
        'disponivel': sum(item['disponivel'] for item in items),
        'entradas_periodo': sum(item['entradas_periodo'] for item in items),
        'saidas_periodo': sum(item['saidas_periodo'] for item in items),
        'divergencias': sum(1 for item in items if item['alerta_divergencia']),
        'parados': sum(1 for item in items if item['alerta_parado']),
        'criticos': sum(1 for item in items if item['alerta_critico']),
        'pedidos_aguardando_retirada': _safe_int(pedidos_fila, 0),
    }
    sort = _normalize_text(args.get('sort')) or 'alerta'
    sorters = {
        'alerta': lambda item: (not item['alerta_critico'], not item['alerta_divergencia'], not item['alerta_parado'], -item['saldo'], item['sub_number']),
        'saldo_desc': lambda item: (-item['saldo'], item['sub_number']),
        'saidas_desc': lambda item: (-item['saidas_periodo'], item['sub_number']),
        'parado_desc': lambda item: (-(item['dias_sem_movimento'] if item['dias_sem_movimento'] is not None else 10**6) if item['saldo'] else 0, item['sub_number']),
        'sub': lambda item: item['sub_number'],
    }
    items.sort(key=sorters.get(sort, sorters['alerta']))
    page, per_page = ler_pagina(args)
    total = len(items)
    marcas = sorted({_normalize_text(row['marca']) for row in rows if _normalize_text(row['marca'])}, key=str.upper)
    return {
        'ok': True, 'items': page_slice(items, page, per_page)['items'], 'total': total, 'page': page,
        'per_page': per_page, 'total_pages': total_paginas(total, per_page), 'summary': summary,
        'periodo': {'data_inicial': data_ini, 'data_final': data_fim}, 'dias_parado': dias_parado,
        'facets': {'marcas': marcas},
    }, 200


def sc_gestao_pedidos(*, _component_photo_url, _get_conn, _is_basic_user, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return {'ok': False, 'error': 'Usuário de nível básico não pode atender pedidos.'}, 403
    conn = _get_conn()
    try:
        cur = conn.cursor()
        pedidos = cur.execute(
            f'''
            SELECT rowid AS pedido_id, {_quote_identifier('Colaborador')} AS colaborador, part_number, part_name,
                   sub_number, sub_name, COALESCE(quantidade, 0) AS quantidade, COALESCE(qtd_entregue, 0) AS qtd_entregue,
                   created_at, updated_at, historico
            FROM {TABELA_SUBPARTES_PEDIDOS}
            WHERE {_pedido_status_sql()} = 'APROVADO' AND COALESCE(quantidade, 0) > COALESCE(qtd_entregue, 0)
            ORDER BY rowid
            '''
        ).fetchall() or []
        enderecos: dict[tuple[str, str], list[dict]] = {}
        for row in pedidos:
            key = (_normalize_text(row['part_number']).upper(), _normalize_text(row['sub_number']).upper())
            if key in enderecos:
                continue
            enderecos[key] = [
                {'estoque_id': _safe_int(est['estoque_id'], 0), 'endereco': _normalize_text(est['endereco']),
                 'qtd': _safe_int(est['qtd'], 0), 'data_entrada': _normalize_text(est['data_entrada']),
                 'marca': _normalize_text(est['marca'])}
                for est in cur.execute(
                    f'''
                    SELECT rowid AS estoque_id, endereco, COALESCE(qtd, 0) AS qtd, data_entrada, marca
                    FROM {TABELA_SUBPARTES_ESTOQUE}
                    WHERE {_key_sql('part_number')} = ? AND {_key_sql('sub_number')} = ? AND COALESCE(qtd, 0) > 0
                    ORDER BY COALESCE(data_entrada, ''), UPPER(COALESCE(endereco, ''))
                    ''',
                    key,
                ).fetchall() or []
            ]
    finally:
        conn.close()

    items = []
    for row in pedidos:
        key = (_normalize_text(row['part_number']).upper(), _normalize_text(row['sub_number']).upper())
        addresses = enderecos.get(key, [])
        items.append({
            'pedido_id': _safe_int(row['pedido_id'], 0), 'colaborador': _normalize_text(row['colaborador']),
            'part_number': _normalize_text(row['part_number']), 'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']), 'sub_name': _normalize_text(row['sub_name']),
            'quantidade': _safe_int(row['quantidade'], 0), 'qtd_entregue': _safe_int(row['qtd_entregue'], 0),
            'qtd_a_entregar': _safe_int(row['quantidade'], 0) - _safe_int(row['qtd_entregue'], 0),
            'created_at': _normalize_text(row['created_at']), 'updated_at': _normalize_text(row['updated_at']),
            'historico': _normalize_text(row['historico']),
            'saldo_atual': sum(addr['qtd'] for addr in addresses), 'enderecos': addresses,
            'foto_url': _component_photo_url(addresses[0]['marca'] if addresses else '', _normalize_text(row['sub_number'])),
        })
    return {'ok': True, 'items': items, 'total': len(items)}, 200


def sc_gestao_atender(pedido_id, corpo_json, *, _get_conn, _is_basic_user, _session_colaborador_label, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return {'ok': False, 'error': 'Usuário de nível básico não pode atender pedidos.'}, 403
    payload = corpo_json or {}
    estoque_id = _safe_int(payload.get('estoque_id'), 0)
    qtd = _safe_int(payload.get('qtd'), 0)
    falha = primeira_falha([
        (estoque_id > 0, 'Escolha o endereço de onde a peça vai sair.'),
        (qtd > 0, MSG_QUANTIDADE_ZERO),
    ])
    if falha:
        return {'ok': False, 'error': falha}, 400

    colaborador = _session_colaborador_label()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        pedido = cur.execute(
            f'''
            SELECT rowid AS pedido_id, part_number, part_name, sub_number, sub_name, COALESCE(quantidade, 0) AS quantidade,
                   COALESCE(qtd_entregue, 0) AS qtd_entregue, {_pedido_status_sql()} AS status, historico
            FROM {TABELA_SUBPARTES_PEDIDOS} WHERE rowid = ? LIMIT 1
            ''',
            (pedido_id,),
        ).fetchone()
        if not pedido:
            return {'ok': False, 'error': 'Pedido não encontrado.'}, 404
        if pedido['status'] != 'APROVADO':
            return {'ok': False, 'error': f"Só pedidos aprovados podem ser atendidos (pedido #{pedido_id} está {pedido['status']})."}, 409
        a_entregar = _safe_int(pedido['quantidade'], 0) - _safe_int(pedido['qtd_entregue'], 0)
        if qtd > a_entregar:
            return {'ok': False, 'error': f'Faltam entregar {a_entregar} un. neste pedido.'}, 400
        estoque = cur.execute(
            f'''
            SELECT rowid AS estoque_id, part_number, part_name, sub_number, sub_name, COALESCE(qtd, 0) AS qtd, endereco
            FROM {TABELA_SUBPARTES_ESTOQUE} WHERE rowid = ? LIMIT 1
            ''',
            (estoque_id,),
        ).fetchone()
        same_item = estoque and (
            _normalize_text(estoque['part_number']).upper() == _normalize_text(pedido['part_number']).upper()
            and _normalize_text(estoque['sub_number']).upper() == _normalize_text(pedido['sub_number']).upper()
        )
        if not same_item:
            return {'ok': False, 'error': 'O endereço escolhido não tem esta sub-parte.'}, 409
        if qtd > _safe_int(estoque['qtd'], 0):
            return {'ok': False, 'error': f"O endereço {estoque['endereco']} tem só {estoque['qtd']} un."}, 409

        restante = _safe_int(estoque['qtd'], 0) - qtd
        if restante > 0:
            cur.execute(f'UPDATE {TABELA_SUBPARTES_ESTOQUE} SET qtd = ? WHERE rowid = ?', (restante, estoque_id))
        else:
            cur.execute(f'DELETE FROM {TABELA_SUBPARTES_ESTOQUE} WHERE rowid = ?', (estoque_id,))
        _insert_movimentacao(
            cur, tipo='Saída', part_number=_normalize_text(estoque['part_number']), part_name=_normalize_text(estoque['part_name']),
            sub_number=_normalize_text(estoque['sub_number']), sub_name=_normalize_text(estoque['sub_name']),
            endereco=_normalize_text(estoque['endereco']), motivo='Entrega', origem=f'Pedido #{pedido_id}',
            qtd=qtd, colaborador=colaborador, pedido_id=pedido_id,
        )
        entregue = _safe_int(pedido['qtd_entregue'], 0) + qtd
        concluido = entregue >= _safe_int(pedido['quantidade'], 0)
        history = _pedido_history_append(_normalize_text(pedido['historico']), colaborador,
                                         f"Entrega de {qtd} un. (endereço {_normalize_text(estoque['endereco'])})",
                                         'pedido entregue' if concluido else f'faltam {a_entregar - qtd} un.')
        cur.execute(
            f'''
            UPDATE {TABELA_SUBPARTES_PEDIDOS}
            SET qtd_entregue = ?, status = ?, historico = ?, updated_at = ?, updated_by = ?
            WHERE rowid = ?
            ''',
            (entregue, 'ENTREGUE' if concluido else 'APROVADO', history, brasilia_timestamp(), colaborador, pedido_id),
        )
        conn.commit()
    finally:
        conn.close()

    message = (f'Pedido #{pedido_id} entregue.' if concluido
               else f'Entrega parcial registrada no pedido #{pedido_id}: faltam {a_entregar - qtd} un.')
    return {'ok': True, 'message': message, 'concluido': concluido, 'qtd_a_entregar': a_entregar - qtd}, 200
