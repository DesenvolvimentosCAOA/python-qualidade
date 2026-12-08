"""Regras de negocio de usuarios > chamados: listar, abrir, conversar, marcar visto e gestão do administrador (sem HTTP).

Usado pelas rotas em app/routes/usuarios/chamados.py; pode ser testado sem Flask.
`get_conn`, `user`, `admin` e os auxiliares que os testes trocam na rota (`find_user`, `read_attachments`, `anexo_dir`,
`serialize`, `history_by_ticket`) vêm da rota. As permissões (403) ficam na rota. Cada função devolve (corpo, status)."""
from __future__ import annotations

import os
import shutil
import sqlite3
import uuid

from app.schema.schema_chamados import ATTACH_TABLE, BIND, HISTORY_TABLE, READ_TABLE, TABLE
from app.services.usuarios.chamados import (
    PRIORIDADES,
    TIPOS,
    WAITING,
    _clean,
    _is_participant,
    _is_valid_date,
    _log,
    _mark_seen,
    _unread_ids,
)
from app.timezone_utils import brasilia_date, brasilia_isoformat

STATUS = {
    'ABERTO': 'Aberto',
    'EM_ANDAMENTO': 'Em andamento',
    'AGUARDANDO_INFO': 'Aguardando informações',
    'FINALIZADO': 'Finalizado',
}
MAX_TITULO = 150
MAX_AREA = 120
MIN_DESCRICAO = 10
MAX_DESCRICAO = 3000
MAX_RESPOSTA = 2000
MIN_TEXTO = 3
MAX_ABERTOS_POR_USUARIO = 20
MAX_LISTA_GESTAO = 1000

_ORDERS = {
    'data_desc': 'aberto_em DESC, id DESC',
    'data_asc': 'aberto_em ASC, id ASC',
    'previsao': "CASE WHEN previsao_fim = '' THEN 1 ELSE 0 END, previsao_fim ASC, id DESC",
    'urgencia': (
        "CASE prioridade WHEN 'GESTAO' THEN 0 WHEN 'URGENTE' THEN 1 WHEN 'ALTA' THEN 2 WHEN 'MEDIA' THEN 3 ELSE 4 END, "
        'aberto_em ASC, id ASC'
    ),
}


def listar_do_usuario(args, user: dict, *, get_conn, history_by_ticket, serialize):
    """Chamados do próprio usuário: os que ele pediu e os que alguém abriu em nome dele (o administrador vê os dos outros na Gestão)."""
    status = _clean(args.get('status')).upper()
    sql = f'SELECT * FROM {TABLE} WHERE (solicitante = ? OR aberto_por = ?)'
    params: list = [user['id'], user['id']]
    if status in STATUS:
        sql += ' AND status = ?'
        params.append(status)
    sql += ' ORDER BY CASE WHEN status = ? THEN 0 ELSE 1 END, id DESC LIMIT 300'
    params.append(WAITING)                                   # chamados que esperam o usuário vêm primeiro
    conn = get_conn(BIND)
    try:
        rows = conn.execute(sql, params).fetchall()
        history = history_by_ticket(conn, [int(r['id']) for r in rows])
        unread = _unread_ids(conn, user['id'], False)
        items = [serialize(r, history.get(int(r['id']), []), unread) for r in rows]
        counts = {key: 0 for key in STATUS}
        for row in conn.execute(
            f'SELECT status, COUNT(*) AS n FROM {TABLE} WHERE (solicitante = ? OR aberto_por = ?) GROUP BY status',
            (user['id'], user['id']),
        ).fetchall():
            counts[row['status']] = int(row['n'])
    finally:
        conn.close()
    for entry in items:
        entry['eu'] = user['id']
    return {'ok': True, 'items': items, 'counts': counts}, 200


def criar(body: dict, user: dict, *, get_conn, find_user):
    tipo = _clean(body.get('tipo')).upper()
    prioridade = _clean(body.get('prioridade')).upper()
    titulo = _clean(body.get('titulo'))
    area = _clean(body.get('area'))
    descricao = _clean(body.get('descricao'))
    para_usuario = _clean(body.get('para_usuario'))

    if tipo not in TIPOS:
        return {'ok': False, 'error': 'Escolha o tipo de solicitação.'}, 400
    if prioridade not in PRIORIDADES:
        return {'ok': False, 'error': 'Escolha a prioridade.'}, 400
    if not titulo or len(titulo) > MAX_TITULO:
        return {'ok': False, 'error': f'Informe um título de até {MAX_TITULO} caracteres.'}, 400
    if len(area) > MAX_AREA:
        return {'ok': False, 'error': f'A tela/área aceita até {MAX_AREA} caracteres.'}, 400
    if len(descricao) < MIN_DESCRICAO or len(descricao) > MAX_DESCRICAO:
        return {'ok': False, 'error': f'Descreva o chamado ({MIN_DESCRICAO} a {MAX_DESCRICAO} caracteres).'}, 400

    if not user['id']:
        return {'ok': False, 'error': 'Sessão inválida.'}, 401

    # Abrir em nome de outra pessoa: ela vira o solicitante (recebe o atendimento) e quem abriu continua participando.
    target = user
    if para_usuario and para_usuario != user['id']:
        found = find_user(para_usuario)
        if not found:
            return {'ok': False, 'error': 'Usuário informado não encontrado.'}, 400
        target = found

    conn = get_conn(BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        open_count = conn.execute(
            f"SELECT COUNT(*) FROM {TABLE} WHERE solicitante = ? AND status <> 'FINALIZADO'", (target['id'],)
        ).fetchone()[0]
        if open_count >= MAX_ABERTOS_POR_USUARIO:
            conn.rollback()
            who = 'Você já tem' if target is user else f"{target['nome'] or target['id']} já tem"
            return {
                'ok': False,
                'error': f'{who} {open_count} chamados não finalizados. Aguarde o atendimento antes de abrir outro.',
            }, 429
        now = brasilia_isoformat()
        cur = conn.execute(
            f'''
            INSERT INTO {TABLE} (tipo, prioridade, status, titulo, descricao, area, solicitante,
                                 solicitante_nome, solicitante_setor, aberto_por, aberto_por_nome,
                                 aberto_em, atualizado_em, atualizado_por)
            VALUES (?, ?, 'ABERTO', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (tipo, prioridade, titulo, descricao, area, target['id'], target['nome'], target['setor'],
             user['id'], user['nome'], now, now, user['id']),
        )
        chamado_id = int(cur.lastrowid)
        detalhe = f'{TIPOS[tipo]} · prioridade {PRIORIDADES[prioridade]}'
        if target is not user:
            detalhe += f" · aberto por {user['nome'] or user['id']} para {target['nome'] or target['id']}"
        _log(conn, chamado_id, 'ABERTURA', detalhe, user['id'])
        _mark_seen(conn, chamado_id, user['id'])
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        return {'ok': False, 'error': 'Não foi possível registrar o chamado agora. Tente novamente.'}, 500
    finally:
        conn.close()
    return {'ok': True, 'id': chamado_id}, 201


def responder(chamado_id: int, form, files, user: dict, admin: bool, *, get_conn, read_attachments, anexo_dir, history_by_ticket, serialize):
    """Conversa do chamado (multipart: texto + arquivos), como em um helpdesk.

    - Solicitante/quem abriu em nome dele: responde a qualquer momento enquanto não estiver finalizado.
      Se o chamado aguardava informações, a resposta o devolve ao status anterior.
    - Administrador: responde ao solicitante; com `pedir_info=1` pede informações/evidências
      (status Aguardando informações) e pode anexar arquivos de apoio.
    Cada mensagem notifica a outra parte (sino) até ela abrir o chamado.
    """
    texto = _clean(form.get('texto'))
    pedir_info = admin and form.get('pedir_info') in ('1', 'true', 'on')
    if len(texto) < MIN_TEXTO or len(texto) > MAX_RESPOSTA:
        return {'ok': False, 'error': f'Escreva a mensagem ({MIN_TEXTO} a {MAX_RESPOSTA} caracteres).'}, 400
    attachments, error = read_attachments(files.getlist('arquivos'))
    if error:
        return {'ok': False, 'error': error}, 400

    saved_paths: list[str] = []
    conn = get_conn(BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute(f'SELECT * FROM {TABLE} WHERE id = ?', (chamado_id,)).fetchone()
        if not row or not (admin or _is_participant(row, user['id'])):
            conn.rollback()
            return {'ok': False, 'error': 'Chamado não encontrado.'}, 404
        if row['status'] == 'FINALIZADO' and not admin:
            conn.rollback()
            return {'ok': False, 'error': 'Este chamado já foi finalizado. Abra um novo chamado se precisar.'}, 409
        if row['status'] == 'FINALIZADO' and pedir_info:
            conn.rollback()
            return {'ok': False, 'error': 'Reabra o chamado (mude o status) antes de pedir informações.'}, 409

        now = brasilia_isoformat()
        folder = anexo_dir(chamado_id)
        evento = 'SOLICITACAO' if pedir_info else ('MENSAGEM' if admin else 'RESPOSTA')
        history_id = _log(conn, chamado_id, evento, texto, user['id'])
        for item in attachments:
            os.makedirs(folder, exist_ok=True)
            stored = f'{uuid.uuid4().hex}{item["ext"]}'
            path = os.path.join(folder, stored)
            with open(path, 'wb') as handle:
                handle.write(item['data'])
            saved_paths.append(path)
            conn.execute(
                f'INSERT INTO {ATTACH_TABLE} (chamado_id, historico_id, nome_original, arquivo, mime, tamanho, enviado_por, enviado_em) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                (chamado_id, history_id, item['nome'], stored, item['ext'][1:], len(item['data']), user['id'], now),
            )
        if pedir_info:
            if row['status'] != WAITING:
                conn.execute(
                    f"UPDATE {TABLE} SET status = ?, status_anterior = ?, finalizado_em = '' WHERE id = ?",
                    (WAITING, row['status'], chamado_id),
                )
                _log(conn, chamado_id, 'STATUS', f"{STATUS[row['status']]} → {STATUS[WAITING]}", user['id'])
            conn.execute(
                f"UPDATE {TABLE} SET pedido_info = ?, respondido_em = '', atualizado_em = ?, atualizado_por = ? WHERE id = ?",
                (texto, now, user['id'], chamado_id),
            )
        elif admin:
            conn.execute(
                f"UPDATE {TABLE} SET respondido_em = '', atualizado_em = ?, atualizado_por = ? WHERE id = ?",
                (now, user['id'], chamado_id),
            )
        elif row['status'] == WAITING:
            back_to = row['status_anterior'] if row['status_anterior'] in STATUS and row['status_anterior'] != WAITING else 'ABERTO'
            conn.execute(
                f"UPDATE {TABLE} SET status = ?, status_anterior = '', pedido_info = '', respondido_em = ?, "
                'atualizado_em = ?, atualizado_por = ? WHERE id = ?',
                (back_to, now, now, user['id'], chamado_id),
            )
            _log(conn, chamado_id, 'STATUS', f'{STATUS[WAITING]} → {STATUS[back_to]} (resposta do solicitante)', user['id'])
        else:
            conn.execute(
                f'UPDATE {TABLE} SET respondido_em = ?, atualizado_em = ?, atualizado_por = ? WHERE id = ?',
                (now, now, user['id'], chamado_id),
            )
        _mark_seen(conn, chamado_id, user['id'])
        conn.commit()
        updated = conn.execute(f'SELECT * FROM {TABLE} WHERE id = ?', (chamado_id,)).fetchone()
        item = serialize(updated, history_by_ticket(conn, [chamado_id]).get(chamado_id, []))
    except (sqlite3.Error, OSError):
        conn.rollback()
        for path in saved_paths:                              # não deixa arquivo órfão se o registro falhou
            try:
                os.remove(path)
            except OSError:
                pass
        return {'ok': False, 'error': 'Não foi possível enviar a mensagem agora. Tente novamente.'}, 500
    finally:
        conn.close()
    return {'ok': True, 'item': item}, 200


def marcar_visto(chamado_id: int, user: dict, admin: bool, *, get_conn):
    """Marca o chamado como lido para o usuário atual (apaga a notificação dele)."""
    conn = get_conn(BIND)
    try:
        row = conn.execute(f'SELECT solicitante, aberto_por FROM {TABLE} WHERE id = ?', (chamado_id,)).fetchone()
        if not row or not (admin or _is_participant(row, user['id'])):
            return {'ok': False, 'error': 'Chamado não encontrado.'}, 404
        _mark_seen(conn, chamado_id, user['id'])
        conn.commit()
    finally:
        conn.close()
    return {'ok': True}, 200


def buscar_usuarios(consulta, user_id: str, *, ensure_usuarios, db_path):
    """Busca de usuários (nome ou matrícula) para abrir um chamado em nome de outra pessoa."""
    q = _clean(consulta)
    if len(q) < 2:
        return {'ok': True, 'items': []}, 200
    ensure_usuarios()
    like = f'%{q}%'
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            'SELECT Matricula, Nome, Setor FROM usuarios WHERE (Nome LIKE ? OR CAST(Matricula AS TEXT) LIKE ?) '
            'AND CAST(Matricula AS TEXT) <> ? ORDER BY Nome LIMIT 15',
            (like, like, user_id),
        ).fetchall()
    finally:
        conn.close()
    return {'ok': True, 'items': [
        {'id': str(r[0]), 'nome': _clean(r[1]), 'setor': _clean(r[2])} for r in rows
    ]}, 200


def gestao_listar(args, user_id: str, *, get_conn, history_by_ticket, serialize):
    where: list[str] = []
    params: list = []

    status = _clean(args.get('status')).upper()
    if status == 'PENDENTES':                       # padrão do administrador: tudo que ainda não terminou
        where.append("status <> 'FINALIZADO'")
    elif status == 'RESPONDIDOS':                   # o usuário respondeu e o administrador ainda não tratou
        where.append("respondido_em <> '' AND status <> 'FINALIZADO'")
    elif status in STATUS:
        where.append('status = ?')
        params.append(status)
    for field in ('tipo', 'prioridade'):
        value = _clean(args.get(field)).upper()
        if value:
            where.append(f'{field} = ?')              # `field` vem de tupla fixa do código
            params.append(value)
    de, ate = _clean(args.get('de')), _clean(args.get('ate'))
    if de and _is_valid_date(de):
        where.append('substr(aberto_em, 1, 10) >= ?')
        params.append(de)
    if ate and _is_valid_date(ate):
        where.append('substr(aberto_em, 1, 10) <= ?')
        params.append(ate)
    q = _clean(args.get('q'))
    if q:
        like = f'%{q}%'
        where.append('(titulo LIKE ? OR descricao LIKE ? OR area LIKE ? OR solicitante LIKE ? OR solicitante_nome LIKE ? OR aberto_por_nome LIKE ?)')
        params.extend([like] * 6)
    order = _ORDERS.get(_clean(args.get('ordem')), _ORDERS['data_desc'])

    sql = f'SELECT * FROM {TABLE}'
    if where:
        sql += ' WHERE ' + ' AND '.join(where)
    sql += f' ORDER BY {order} LIMIT {MAX_LISTA_GESTAO}'     # ORDER BY vem do dicionário _ORDERS

    conn = get_conn(BIND)
    try:
        rows = conn.execute(sql, params).fetchall()
        history = history_by_ticket(conn, [int(r['id']) for r in rows])
        unread = _unread_ids(conn, user_id, True)
        items = [serialize(r, history.get(int(r['id']), []), unread) for r in rows]
        summary = {
            'nao_lidos': len(unread),
            'por_status': {key: 0 for key in STATUS},
            'por_tipo': {key: 0 for key in TIPOS},
            'por_prioridade': {key: 0 for key in PRIORIDADES},
            'urgentes_abertos': 0,
            'atrasados': 0,
            'respondidos': 0,
        }
        today = brasilia_date()
        for row in conn.execute(f'SELECT status, tipo, prioridade, previsao_fim, respondido_em FROM {TABLE}').fetchall():
            summary['por_status'][row['status']] = summary['por_status'].get(row['status'], 0) + 1
            if row['status'] == 'FINALIZADO':
                continue
            summary['por_tipo'][row['tipo']] = summary['por_tipo'].get(row['tipo'], 0) + 1
            summary['por_prioridade'][row['prioridade']] = summary['por_prioridade'].get(row['prioridade'], 0) + 1
            if row['prioridade'] == 'URGENTE':
                summary['urgentes_abertos'] += 1
            if row['previsao_fim'] and row['previsao_fim'] < today:
                summary['atrasados'] += 1
            if row['respondido_em']:
                summary['respondidos'] += 1
    finally:
        conn.close()
    return {'ok': True, 'items': items, 'summary': summary, 'truncated': len(items) >= MAX_LISTA_GESTAO}, 200


def gestao_atualizar(chamado_id: int, body: dict, admin: dict, *, get_conn, history_by_ticket, serialize):

    conn = get_conn(BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute(f'SELECT * FROM {TABLE} WHERE id = ?', (chamado_id,)).fetchone()
        if not row:
            conn.rollback()
            return {'ok': False, 'error': 'Chamado não encontrado.'}, 404

        changes: dict[str, str] = {}
        events: list[tuple[str, str]] = []

        if 'status' in body:
            status = _clean(body.get('status')).upper()
            if status not in STATUS:
                conn.rollback()
                return {'ok': False, 'error': 'Status inválido.'}, 400
            mensagem = _clean(body.get('mensagem'))
            if status == WAITING:
                # Devolver ao solicitante exige dizer o que falta (informação e/ou evidência).
                if len(mensagem) < MIN_TEXTO or len(mensagem) > MAX_RESPOSTA:
                    conn.rollback()
                    return {
                        'ok': False,
                        'error': f'Explique ao solicitante o que você precisa ({MIN_TEXTO} a {MAX_RESPOSTA} caracteres).',
                    }, 400
                if status != row['status'] or mensagem != row['pedido_info']:
                    changes['status'] = status
                    changes['pedido_info'] = mensagem
                    changes['finalizado_em'] = ''
                    if row['status'] != WAITING:
                        changes['status_anterior'] = row['status']
                    events.append(('SOLICITACAO', mensagem))
                    if status != row['status']:
                        events.append(('STATUS', f"{STATUS[row['status']]} → {STATUS[status]}"))
            elif status != row['status']:
                changes['status'] = status
                changes['finalizado_em'] = brasilia_isoformat() if status == 'FINALIZADO' else ''
                if row['status'] == WAITING:                 # saiu da espera: limpa o pedido pendente
                    changes['pedido_info'] = ''
                    changes['status_anterior'] = ''
                events.append(('STATUS', f"{STATUS[row['status']]} → {STATUS[status]}"))
        if 'prioridade' in body:
            prioridade = _clean(body.get('prioridade')).upper()
            if prioridade not in PRIORIDADES:
                conn.rollback()
                return {'ok': False, 'error': 'Prioridade inválida.'}, 400
            if prioridade != row['prioridade']:
                changes['prioridade'] = prioridade
                events.append(('PRIORIDADE', f"{PRIORIDADES[row['prioridade']]} → {PRIORIDADES[prioridade]}"))
        if 'tipo' in body:
            tipo = _clean(body.get('tipo')).upper()
            if tipo not in TIPOS:
                conn.rollback()
                return {'ok': False, 'error': 'Tipo inválido.'}, 400
            if tipo != row['tipo']:
                changes['tipo'] = tipo
                events.append(('TIPO', f"{TIPOS[row['tipo']]} → {TIPOS[tipo]}"))
        if 'previsao_fim' in body:
            previsao = _clean(body.get('previsao_fim'))
            if previsao and not _is_valid_date(previsao):
                conn.rollback()
                return {'ok': False, 'error': 'Previsão inválida (use uma data).'}, 400
            if previsao != row['previsao_fim']:
                changes['previsao_fim'] = previsao
                events.append(('PREVISAO', f"Previsão: {previsao or 'sem data'}"))
        if 'resposta' in body:
            resposta = _clean(body.get('resposta'))
            if len(resposta) > MAX_RESPOSTA:
                conn.rollback()
                return {'ok': False, 'error': f'O parecer aceita até {MAX_RESPOSTA} caracteres.'}, 400
            if resposta != row['resposta']:
                changes['resposta'] = resposta
                events.append(('PARECER', resposta or '(parecer removido)'))

        if not changes:
            conn.rollback()
            return {'ok': True, 'changed': False, 'item': serialize(row)}, 200

        if row['respondido_em']:                              # o administrador já tratou a resposta do usuário
            changes['respondido_em'] = ''
        changes['atualizado_em'] = brasilia_isoformat()
        changes['atualizado_por'] = admin['id']
        assignments = ', '.join(f'{column} = ?' for column in changes)    # colunas só vêm das chaves acima
        conn.execute(f'UPDATE {TABLE} SET {assignments} WHERE id = ?', [*changes.values(), chamado_id])
        for evento, detalhe in events:
            _log(conn, chamado_id, evento, detalhe, admin['id'])
        conn.commit()
        updated = conn.execute(f'SELECT * FROM {TABLE} WHERE id = ?', (chamado_id,)).fetchone()
        history = history_by_ticket(conn, [chamado_id]).get(chamado_id, [])
        item = serialize(updated, history)
    except sqlite3.Error:
        conn.rollback()
        return {'ok': False, 'error': 'Não foi possível salvar agora. Tente novamente.'}, 500
    finally:
        conn.close()
    return {'ok': True, 'changed': True, 'item': item}, 200


def excluir_chamado(chamado_id: int, *, get_conn, anexo_dir):
    """Apaga o chamado, o histórico, as marcas de leitura e os anexos (banco e arquivos). Só o administrador chama."""
    conn = get_conn(BIND)
    try:
        if conn.execute(f'SELECT 1 FROM {TABLE} WHERE id = ?', (chamado_id,)).fetchone() is None:
            return {'ok': False, 'error': 'Chamado não encontrado.'}, 404
        for tabela, coluna in ((ATTACH_TABLE, 'chamado_id'), (HISTORY_TABLE, 'chamado_id'), (READ_TABLE, 'chamado_id'), (TABLE, 'id')):
            conn.execute(f'DELETE FROM {tabela} WHERE {coluna} = ?', (chamado_id,))   # nomes fixos do código
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        return {'ok': False, 'error': 'Não foi possível excluir agora. Tente novamente.'}, 500
    finally:
        conn.close()
    shutil.rmtree(anexo_dir(chamado_id), ignore_errors=True)   # pasta do próprio chamado (instance/chamados_anexos/<id>)
    return {'ok': True}, 200


def localizar_anexo(anexo_id: int, user_id: str, admin: bool, *, get_conn):
    """Anexo (chamado_id, arquivo) para quem participa do chamado ou é administrador; None se não existir ou não puder ver."""
    conn = get_conn(BIND)
    try:
        row = conn.execute(
            f'SELECT a.chamado_id, a.arquivo, c.solicitante, c.aberto_por FROM {ATTACH_TABLE} a '
            f'JOIN {TABLE} c ON c.id = a.chamado_id WHERE a.id = ?',
            (anexo_id,),
        ).fetchone()
    finally:
        conn.close()
    if not row or not (_is_participant(row, user_id) or admin):
        return None
    return row
