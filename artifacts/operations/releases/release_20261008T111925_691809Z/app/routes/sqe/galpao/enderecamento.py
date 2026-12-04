from __future__ import annotations

from flask import jsonify, redirect, render_template, request, url_for

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from .estoque import TABLE_NAME as ESTOQUE_TABLE_NAME, ensure_bd_galpao_estoque_table


LIST_COLUMNS = (
    'id',
    'bqr',
    'part_number',
    'part_name',
    'qtde',
    'tipo',
    'coletado',
    'data_coleta',
    'endereco',
    'obs_transferencia',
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


def _first_value(value: object) -> object:
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value


def _base_template_context() -> dict:
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'unico', 'multiplo', 'reunico', 'remultiplo'}:
        initial_mode = ''
    return {
        'system_name': 'sqe',
        'initial_mode': initial_mode,
    }


def _query_items(args, reenderecar: bool = False) -> dict:
    ensure_bd_galpao_estoque_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    query = _normalize_text(args.get('q'))

    if reenderecar:
        where_clause = (
            "WHERE COALESCE(TRIM(endereco), '') <> '' "
            "AND UPPER(COALESCE(TRIM(coletado), '')) = 'SIM' "
            "AND COALESCE(TRIM(bqr), '') <> ''"
        )
    else:
        where_clause = "WHERE COALESCE(TRIM(endereco), '') = '' AND COALESCE(TRIM(bqr), '') <> ''"
    params: list[object] = []
    if query:
        like = f'%{query}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(tipo, "")',
            'COALESCE(coletado, "")',
            'COALESCE(data_coleta, "")',
            'COALESCE(endereco, "")',
            'COALESCE(obs_transferencia, "")',
        )
        where_clause += ' AND (' + ' OR '.join(f'{column} LIKE ?' for column in searchable) + ')'
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) AS total FROM {ESTOQUE_TABLE_NAME} {where_clause}', params)
        row = cur.fetchone()
        total = int((dict(row).get('total') if row else 0) or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT {", ".join(LIST_COLUMNS)}
              FROM {ESTOQUE_TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = [dict(row) for row in (cur.fetchall() or [])]
        return {
            'items': items,
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _query_pendentes(args) -> dict:
    return _query_items(args, reenderecar=False)


def _query_reenderecaveis(args) -> dict:
    return _query_items(args, reenderecar=True)


def _apply_endereco(ids: list[int], endereco: str, allow_readdress: bool = False) -> int:
    ensure_bd_galpao_estoque_table()
    target_ids = [int(value) for value in ids if int(value) > 0]
    if not target_ids:
        raise ValueError('Selecione ao menos um BQR para endereçar.')
    address_value = _normalize_text(endereco)
    if not address_value:
        raise ValueError('Informe o nome do endereço.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        updated = 0
        for rid in target_ids:
            if allow_readdress:
                where_extra = (
                    "AND COALESCE(TRIM(endereco), '') <> '' "
                    "AND UPPER(COALESCE(TRIM(coletado), '')) = 'SIM'"
                )
            else:
                where_extra = "AND COALESCE(TRIM(endereco), '') = ''"
            cur.execute(
                f'''
                UPDATE {ESTOQUE_TABLE_NAME}
                   SET endereco = ?
                 WHERE id = ?
                   AND COALESCE(TRIM(bqr), '') <> ''
                   {where_extra}
                ''',
                (address_value, rid),
            )
            updated += int(cur.rowcount or 0)
        conn.commit()
        if updated < 1:
            if allow_readdress:
                raise ValueError('Nenhum item coletado/endereçado foi atualizado com o novo endereço.')
            raise ValueError('Nenhum item pendente foi atualizado com o endereço informado.')
        return updated
    finally:
        conn.close()


@bp.route('/sqe/galpao/enderecamento')
@login_required
def sq_galpao_enderecamento():
    ensure_bd_galpao_estoque_table()
    return render_template('sqe/galpao/enderecamento.html', **_base_template_context())


@bp.route('/sqe/galpao/enderecamento/unico')
@login_required
def sq_galpao_enderecamento_unico():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='unico'))


@bp.route('/sqe/galpao/enderecamento/multiplo')
@login_required
def sq_galpao_enderecamento_multiplo():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='multiplo'))


@bp.route('/sqe/galpao/enderecamento/reenderecar-unico')
@login_required
def sq_galpao_enderecamento_reenderecar_unico():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='reunico'))


@bp.route('/sqe/galpao/enderecamento/reenderecar-multiplo')
@login_required
def sq_galpao_enderecamento_reenderecar_multiplo():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='remultiplo'))


@bp.get('/sqe/galpao/enderecamento/pendentes')
@login_required
def sq_galpao_enderecamento_pendentes():
    try:
        return jsonify({'ok': True, **_query_pendentes(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/enderecamento/reenderecaveis')
@login_required
def sq_galpao_enderecamento_reenderecaveis():
    try:
        return jsonify({'ok': True, **_query_reenderecaveis(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/enderecamento/save')
@login_required
def sq_galpao_enderecamento_save():
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        rid = int(payload.get('id') or 0)
        updated = _apply_endereco([rid], _first_value(payload.get('endereco')), allow_readdress=False)
        return jsonify({'ok': True, 'updated': updated, 'message': 'Endereço salvo com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/enderecamento/save-bulk')
@login_required
def sq_galpao_enderecamento_save_bulk():
    payload = request.get_json(silent=True) or request.form.to_dict(flat=False)
    raw_ids = payload.get('ids') or []
    if not isinstance(raw_ids, list):
        raw_ids = [raw_ids]
    try:
        normalized_ids = []
        seen: set[int] = set()
        for value in raw_ids:
            rid = int(value)
            if rid < 1 or rid in seen:
                continue
            seen.add(rid)
            normalized_ids.append(rid)
        updated = _apply_endereco(normalized_ids, _first_value(payload.get('endereco')), allow_readdress=False)
        return jsonify({'ok': True, 'updated': updated, 'message': f'{updated} item(ns) endereçado(s) com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/enderecamento/reenderecar')
@login_required
def sq_galpao_enderecamento_reenderecar():
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        rid = int(payload.get('id') or 0)
        updated = _apply_endereco([rid], _first_value(payload.get('endereco')), allow_readdress=True)
        return jsonify({'ok': True, 'updated': updated, 'message': 'Reendereçamento salvo com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/sqe/galpao/enderecamento/reenderecar-bulk')
@login_required
def sq_galpao_enderecamento_reenderecar_bulk():
    payload = request.get_json(silent=True) or request.form.to_dict(flat=False)
    raw_ids = payload.get('ids') or []
    if not isinstance(raw_ids, list):
        raw_ids = [raw_ids]
    try:
        normalized_ids = []
        seen: set[int] = set()
        for value in raw_ids:
            rid = int(value)
            if rid < 1 or rid in seen:
                continue
            seen.add(rid)
            normalized_ids.append(rid)
        updated = _apply_endereco(normalized_ids, _first_value(payload.get('endereco')), allow_readdress=True)
        return jsonify({'ok': True, 'updated': updated, 'message': f'{updated} item(ns) reendereçado(s) com sucesso.'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
