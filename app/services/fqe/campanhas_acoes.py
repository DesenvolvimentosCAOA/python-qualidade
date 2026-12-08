"""Regras de negocio de fqe > campanhas: cadastro, lista de VINs e lançamento por VIN (sem HTTP).

Usado pelas rotas em app/routes/fqe/campanhas.py; pode ser testado sem Flask.
`get_conn`, `ensure_schema`, `agora`, `usuario`, `catalogo_versoes` e `resumos` vêm da rota (os testes trocam esses nomes lá).
Cada função devolve (corpo, status)."""
from __future__ import annotations

from typing import Any

from app.schema.schema_fqe import CAMPAIGNS_TABLE, LAUNCHES_TABLE, VINS_TABLE
from app.services.fqe.campanhas import (
    _display_datetime,
    _match_vin,
    _next_campaign_id,
    _text,
    _valid_campaign_id,
    parse_vins,
)

RESULTS = ('Com problema', 'Sem problema')
PENDING = 'Pendente'
MAX_VINS = 5000
PAGE_SIZE = 50


def _erro(message: str, status: int = 400, **extra):
    return {'ok': False, 'error': message, **extra}, status


def criar(payload: dict, *, get_conn, ensure_schema, agora, usuario, catalogo_versoes):
    carro = _text(payload.get('carro'))
    versao = _text(payload.get('versao'))
    problema = ' '.join(_text(payload.get('problema')).split())[:2000]
    if not carro or not versao or versao not in catalogo_versoes(carro):
        return _erro('Selecione um modelo e uma versão do catálogo FQE.')
    if not problema:
        return _erro('Descreva o problema a ser investigado.')
    vins = parse_vins(payload.get('vins'))
    if vins['invalid']:
        return _erro(
            f'{len(vins["invalid"])} VIN(s) inválido(s). Cada VIN deve ter 17 caracteres (sem I, O e Q).',
            invalid=vins['invalid'][:50],
        )
    if not vins['valid']:
        return _erro('Informe a lista de VINs da campanha.')
    if len(vins['valid']) > MAX_VINS:
        return _erro(f'Uma campanha aceita até {MAX_VINS} VINs por cadastro.')

    ensure_schema()
    now = agora()
    conn = get_conn('fqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        campaign_id = _next_campaign_id(conn, now.year)
        conn.execute(
            f'INSERT INTO {CAMPAIGNS_TABLE} (id_campanha, carro, versao, problema, criado_em, criado_por) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (campaign_id, carro, versao, problema, now.isoformat(timespec='seconds'), usuario),
        )
        conn.executemany(
            f'INSERT INTO {VINS_TABLE} (id_campanha, vin) VALUES (?, ?)',
            [(campaign_id, vin) for vin in vins['valid']],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        'ok': True,
        'id_campanha': campaign_id,
        'total_vins': len(vins['valid']),
        'duplicados_ignorados': len(vins['duplicated']),
        'message': f'Campanha {campaign_id} cadastrada com {len(vins["valid"])} VIN(s).',
    }, 201


def listar_vins(campaign_id: str, args, *, get_conn, ensure_schema, resumos):
    if not _valid_campaign_id(campaign_id):
        return _erro('Campanha não encontrada.', 404)
    status = _text(args.get('status'))
    query = _text(args.get('q')).upper()[:17]
    page = max(1, min(args.get('page', 1, type=int) or 1, 100000))
    ensure_schema()
    conn = get_conn('fqe')
    try:
        summary = resumos(conn, campaign_id)
        if not summary:
            return _erro('Campanha não encontrada.', 404)
        where = ['id_campanha = ?']
        params: list[Any] = [campaign_id]
        if status == PENDING:
            where.append("resultado = ''")
        elif status in RESULTS:
            where.append('resultado = ?')
            params.append(status)
        if query:
            where.append('vin LIKE ?')
            params.append(f'%{query}%')
        where_sql = ' AND '.join(where)
        total = conn.execute(f'SELECT COUNT(*) FROM {VINS_TABLE} WHERE {where_sql}', params).fetchone()[0]
        rows = conn.execute(
            f'''SELECT vin, resultado, observacao, lancado_em, lancado_por FROM {VINS_TABLE}
                 WHERE {where_sql}
                 ORDER BY CASE WHEN resultado = '' THEN 1 ELSE 0 END, lancado_em DESC, vin
                 LIMIT ? OFFSET ?''',
            (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
        ).fetchall()
    finally:
        conn.close()
    items = [{
        **dict(row),
        'resultado': row['resultado'] or PENDING,
        'lancado_em_display': _display_datetime(row['lancado_em']) if row['lancado_em'] else '-',
    } for row in rows]
    return {
        'ok': True, 'campaign': summary[0], 'items': items, 'total': total,
        'page': page, 'pages': max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE),
    }, 200


def lancar_vin(campaign_id: str, payload: dict, *, get_conn, ensure_schema, agora, usuario, resumos):
    if not _valid_campaign_id(campaign_id):
        return _erro('Campanha não encontrada.', 404)
    resultado = _text(payload.get('resultado'))
    if resultado not in RESULTS:
        return _erro('Informe se o VIN tem o problema.')
    observacao = ' '.join(_text(payload.get('observacao')).split())[:1000]
    confirm_change = str(payload.get('confirmar_alteracao') or '').lower() in {'1', 'true', 'sim'}
    ensure_schema()
    now = agora().isoformat(timespec='seconds')
    user = usuario
    conn = get_conn('fqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        if not conn.execute(f'SELECT 1 FROM {CAMPAIGNS_TABLE} WHERE id_campanha = ?', (campaign_id,)).fetchone():
            conn.rollback()
            return _erro('Campanha não encontrada.', 404)
        row, message = _match_vin(conn, campaign_id, _text(payload.get('vin')))
        if not row:
            conn.rollback()
            return _erro(message, 404, in_campaign=False)
        previous = row['resultado'] or ''
        if previous and previous != resultado and not confirm_change:
            conn.rollback()
            return _erro(
                f'O VIN {row["vin"]} já foi lançado como "{previous}" em '
                f'{_display_datetime(row["lancado_em"])}. Confirme para alterar.',
                409, needs_confirmation=True, vin=row['vin'], resultado_atual=previous,
            )
        conn.execute(
            f'UPDATE {VINS_TABLE} SET resultado = ?, observacao = ?, lancado_em = ?, lancado_por = ? WHERE id = ?',
            (resultado, observacao or None, now, user, row['id']),
        )
        conn.execute(
            f'INSERT INTO {LAUNCHES_TABLE} (id_campanha, vin, resultado, resultado_anterior, observacao, lancado_em, lancado_por) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (campaign_id, row['vin'], resultado, previous or None, observacao or None, now, user),
        )
        conn.commit()
        summary = resumos(conn, campaign_id)[0]
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()
    action = 'alterado para' if previous and previous != resultado else 'lançado como'
    return {
        'ok': True, 'vin': row['vin'], 'resultado': resultado, 'campaign': summary,
        'message': f'VIN {row["vin"]} {action} "{resultado}".',
    }, 200
