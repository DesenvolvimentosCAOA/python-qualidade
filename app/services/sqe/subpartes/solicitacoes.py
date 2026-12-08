"""SQE > Sub-Partes: regras e consultas de solicitacoes (sem HTTP)."""
from __future__ import annotations
from app.common.paging import ler_pagina, total_paginas
from app.common.validacao import MSG_QUANTIDADE_ZERO, primeira_falha
from app.schema.schema_sqe_galpao import (
    TABELA_SUBPARTES_ESTOQUE,
    TABELA_SUBPARTES_PEDIDOS,
)
from app.services.sqe.subpartes.base import (
    _normalize_text,
    _pedido_history_append,
    _quote_identifier,
    _reserva_join,
    _reserved_qty,
    _safe_int,
    _status_list_sql,
    _stock_qty,
)
from app.services.sqe.subpartes.estoque import (
    _subpartes_estoque_where,
)
from app.timezone_utils import (
    brasilia_timestamp,
)


def solicitar_estoque(args, *, ESTOQUE_GROUP_COLUMNS, _alias_estoque_where, _component_photo_url, _get_conn, _subpartes_facets, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    page, per_page = ler_pagina(args, maximo=100)
    where_sql, params = _subpartes_estoque_where(args)
    group_cols = ', '.join(f'e.{col.strip()}' for col in ESTOQUE_GROUP_COLUMNS.split(','))
    conn = _get_conn()
    try:
        cur = conn.cursor()
        base = f'''
            FROM {TABELA_SUBPARTES_ESTOQUE} e
            {_alias_estoque_where(where_sql)}
            GROUP BY {group_cols}
        '''
        cur.execute(f'SELECT COUNT(1) AS total FROM (SELECT 1 {base})', params)
        total = _safe_int(cur.fetchone()['total'], 0)
        cur.execute(
            f'''
            SELECT g.*, COALESCE(res.reservado, 0) AS reservado, COALESCE(res.pedidos_reserva, 0) AS pedidos_reserva
            FROM (
                SELECT {group_cols}, SUM(COALESCE(e.qtd, 0)) AS qtd_estoque, COUNT(1) AS enderecos
                {base}
            ) g
            {_reserva_join('g')}
            ORDER BY UPPER(COALESCE(g.marca, '')), UPPER(COALESCE(g.sub_number, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, per_page, (page - 1) * per_page],
        )
        rows = cur.fetchall() or []
        facets = _subpartes_facets(cur, TABELA_SUBPARTES_ESTOQUE, _normalize_text(args.get('marca')), only_positive=True)
    finally:
        conn.close()

    items = [
        {
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd_estoque': _safe_int(row['qtd_estoque'], 0),
            'qtd_reservada': _safe_int(row['reservado'], 0),
            # Disponível para pedir = estoque - quantidade reservada por pedidos ainda não entregues.
            'qtd_disponivel': max(_safe_int(row['qtd_estoque'], 0) - _safe_int(row['reservado'], 0), 0),
            'enderecos': _safe_int(row['enderecos'], 0),
            'pedidos_abertos': _safe_int(row['pedidos_reserva'], 0),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in rows
    ]
    return {
        'ok': True, 'items': items, 'total': total, 'page': page, 'per_page': per_page,
        'total_pages': total_paginas(total, per_page), 'facets': facets,
    }, 200


def solicitar_pedido(*, _get_conn, _session_colaborador_label, payload, respond, session):
    part_number = _normalize_text(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    sub_number = _normalize_text(payload.get('sub_number'))
    sub_name = _normalize_text(payload.get('sub_name'))
    quantidade = _safe_int(payload.get('quantidade'), 0)

    falha = primeira_falha([
        (part_number and sub_number, 'Part Number e Sub Number são obrigatórios para solicitar.'),
        (quantidade > 0, MSG_QUANTIDADE_ZERO),
    ])
    if falha:
        return respond(False, falha, 400)

    user_name = _normalize_text(session.get('username'))
    collaborator = _session_colaborador_label()
    now = brasilia_timestamp()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')  # dois pedidos simultâneos não disputam o mesmo saldo
        stock = _stock_qty(cur, part_number, sub_number)
        reservado = _reserved_qty(cur, part_number, sub_number)
        available = max(stock - reservado, 0)
        if stock <= 0:
            return respond(False, 'Não existe estoque disponível para esta sub-parte no momento.', 409)
        if available <= 0:
            return respond(False, f'Todo o saldo ({stock} un.) já está reservado para outros pedidos.', 409)
        if quantidade > available:
            return respond(False, f'Disponível para pedido: {available} un. ({reservado} un. já reservadas em outros pedidos).', 409)

        history = _pedido_history_append('', collaborator, 'Pedido criado', f'quantidade {quantidade}')
        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES_PEDIDOS}
            ({_quote_identifier('Colaborador')}, part_number, part_name, sub_number, sub_name, quantidade, status, historico, solicitante_user, created_at, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (collaborator, part_number, part_name, sub_number, sub_name, quantidade, 'PENDENTE', history,
             user_name, now, now, collaborator),
        )
        pedido_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    return respond(True, 'Pedido de solicitação aberto com sucesso.', view='pedidos', pedido_id=pedido_id)


def pedidos_data(args, *, PEDIDO_STATUS_ALLOWED, PEDIDO_STATUS_OPEN, _get_conn, can_manage, can_view_all, ensure_bd_subpartes_tables, session):
    ensure_bd_subpartes_tables()
    scope_all = can_view_all and _normalize_text(args.get('escopo')).lower() != 'meus'
    user_name = _normalize_text(session.get('username'))
    page, per_page = ler_pagina(args)
    status_filter = _normalize_text(args.get('status')).upper()
    status_expr = "UPPER(COALESCE(NULLIF(TRIM(status), ''), 'PENDENTE'))"

    where: list[str] = []
    params: list = []
    if not scope_all:
        where.append('COALESCE(solicitante_user, "") = ?')
        params.append(user_name)
    query = _normalize_text(args.get('q'))
    if query:
        like = f'%{query}%'
        columns = (_quote_identifier('Colaborador'), 'part_number', 'part_name', 'sub_number', 'sub_name', 'status', 'CAST(rowid AS TEXT)')
        where.append('(' + ' OR '.join(f'UPPER(COALESCE({col}, "")) LIKE UPPER(?)' for col in columns) + ')')
        params.extend([like] * len(columns))
    base_where = f"WHERE {' AND '.join(where)}" if where else ''
    list_where, list_params = base_where, list(params)
    if status_filter in PEDIDO_STATUS_ALLOWED:
        list_where = f"{base_where} {'AND' if base_where else 'WHERE'} {status_expr} = ?"
        list_params.append(status_filter)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {status_expr} AS status, COUNT(1) AS total FROM {TABELA_SUBPARTES_PEDIDOS} {base_where} GROUP BY 1', params)
        counts = {status: 0 for status in sorted(PEDIDO_STATUS_ALLOWED)}
        for row in cur.fetchall() or []:
            counts[_normalize_text(row['status'])] = _safe_int(row['total'], 0)
        cur.execute(f'SELECT COUNT(1) AS total FROM {TABELA_SUBPARTES_PEDIDOS} {list_where}', list_params)
        total = _safe_int(cur.fetchone()['total'], 0)
        cur.execute(
            f'''
            SELECT ped.*, COALESCE(est.qtd, 0) AS qtd_estoque_atual
            FROM (
                SELECT rowid AS pedido_id, {_quote_identifier('Colaborador')} AS colaborador, part_number, part_name,
                       sub_number, sub_name, quantidade, COALESCE(qtd_entregue, 0) AS qtd_entregue,
                       {status_expr} AS status, historico, created_at, updated_at,
                       updated_by, solicitante_user
                FROM {TABELA_SUBPARTES_PEDIDOS}
                {list_where}
                ORDER BY CASE WHEN {status_expr} IN ({_status_list_sql(PEDIDO_STATUS_OPEN)}) THEN 0
                              WHEN {status_expr} = 'APROVADO' THEN 1 ELSE 2 END,
                         rowid DESC
                LIMIT ? OFFSET ?
            ) ped
            LEFT JOIN (
                SELECT UPPER(COALESCE(part_number, '')) AS part_key, UPPER(COALESCE(sub_number, '')) AS sub_key,
                       SUM(COALESCE(qtd, 0)) AS qtd
                FROM {TABELA_SUBPARTES_ESTOQUE}
                GROUP BY UPPER(COALESCE(part_number, '')), UPPER(COALESCE(sub_number, ''))
            ) est ON est.part_key = UPPER(COALESCE(ped.part_number, '')) AND est.sub_key = UPPER(COALESCE(ped.sub_number, ''))
            ''',
            [*list_params, per_page, (page - 1) * per_page],
        )
        rows = cur.fetchall() or []
    finally:
        conn.close()

    items = [
        {
            'pedido_id': _safe_int(row['pedido_id'], 0),
            'colaborador': _normalize_text(row['colaborador']),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'quantidade': _safe_int(row['quantidade'], 0),
            'status': _normalize_text(row['status']) or 'PENDENTE',
            'historico': _normalize_text(row['historico']),
            'created_at': _normalize_text(row['created_at']),
            'updated_at': _normalize_text(row['updated_at']),
            'updated_by': _normalize_text(row['updated_by']),
            'qtd_estoque_atual': _safe_int(row['qtd_estoque_atual'], 0),
            'qtd_entregue': _safe_int(row['qtd_entregue'], 0),
            'qtd_a_entregar': max(_safe_int(row['quantidade'], 0) - _safe_int(row['qtd_entregue'], 0), 0),
            'is_open': (_normalize_text(row['status']) or 'PENDENTE') in PEDIDO_STATUS_OPEN,
            # Aprovado sem nenhuma entrega ainda pode ser negado (libera a reserva).
            'can_cancel': (_normalize_text(row['status']) == 'APROVADO' and _safe_int(row['qtd_entregue'], 0) == 0),
        }
        for row in rows
    ]
    return {
        'ok': True, 'items': items, 'total': total, 'page': page, 'per_page': per_page,
        'total_pages': total_paginas(total, per_page), 'counts': counts,
        'escopo': 'todos' if scope_all else 'meus',
        'can_view_all': can_view_all, 'can_manage': can_manage,
    }, 200


def pedidos_status(pedido_id, *, PEDIDO_STATUS_MANUAL, PEDIDO_STATUS_OPEN, _get_conn, _session_colaborador_label, payload, respond):
    new_status = _normalize_text(payload.get('status')).upper()
    observacao = _normalize_text(payload.get('observacao'))[:500]
    if new_status not in PEDIDO_STATUS_MANUAL:
        return respond(False, 'Status inválido para atualização.', 400)

    editor = _session_colaborador_label()
    now = brasilia_timestamp()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(
            f'SELECT status, historico, COALESCE(qtd_entregue, 0) AS qtd_entregue FROM {TABELA_SUBPARTES_PEDIDOS} WHERE rowid = ? LIMIT 1',
            (pedido_id,),
        )
        row = cur.fetchone()
        if not row:
            return respond(False, 'Pedido não encontrado.', 404)

        current_status = _normalize_text(row['status']).upper() or 'PENDENTE'
        # Pendente/Aguardando: qualquer decisão. Aprovado sem entrega: só pode ser negado (cancela a reserva).
        # Negado e Entregue são finais.
        cancel_approved = current_status == 'APROVADO' and new_status == 'NEGADO' and _safe_int(row['qtd_entregue'], 0) == 0
        if current_status not in PEDIDO_STATUS_OPEN and not cancel_approved:
            if current_status == 'APROVADO':
                message = (f'O pedido #{pedido_id} já foi aprovado' + (' e teve entrega registrada' if _safe_int(row['qtd_entregue'], 0) else '')
                           + '; só um aprovado sem entrega pode ser negado.')
            else:
                message = f'O pedido #{pedido_id} já foi finalizado ({current_status}) e não pode mudar de status.'
            return respond(False, message, 409)

        history = _pedido_history_append(
            _normalize_text(row['historico']),
            editor,
            f'Status alterado de {current_status} para {new_status}',
            observacao,
        )
        cur.execute(
            f'''
            UPDATE {TABELA_SUBPARTES_PEDIDOS}
            SET status = ?, historico = ?, updated_at = ?, updated_by = ?
            WHERE rowid = ?
            ''',
            (new_status, history, now, editor, pedido_id),
        )
        conn.commit()
    finally:
        conn.close()

    return respond(True, 'Status do pedido atualizado com sucesso.', status_novo=new_status)
