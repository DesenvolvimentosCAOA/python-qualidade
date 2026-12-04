from __future__ import annotations

from io import BytesIO
import unicodedata

from flask import jsonify, render_template, request, send_file, url_for
from openpyxl import Workbook

from app.db_sqlite import get_conn as get_system_conn
from app.routes import bp, login_required
from app.routes.logistica.administrativo.lista_mestra import (
    MASTER_LIST_DEFS,
    _ensure_master_table,
    _find_bqr_detail,
    _get_conn,
    _quote_identifier,
)
from app.routes.sqe.reclamacoes.id import ensure_id_ckd_tables
from .banco_dados import get_nacionais_part_numbers


STATUS_OPTIONS = (
    'Para Enviar',
    'Enviado',
    'Aprovado',
    'Rejeitado',
    'Improcedente',
)

NACIONAIS_REPOSICAO_FIELDS = [
    {'key': 'bqr', 'label': 'BQR', 'type': 'text', 'edit_existing': False},
    {'key': 'status_dms', 'label': 'Status', 'type': 'select', 'options': list(STATUS_OPTIONS), 'edit_existing': True},
    {'key': 'data', 'label': 'Data', 'type': 'text', 'edit_existing': False},
    {'key': 'colaborador', 'label': 'Colaborador', 'type': 'text', 'edit_existing': False},
    {'key': 'versao', 'label': 'Versão', 'type': 'text', 'edit_existing': False},
    {'key': 'part_number', 'label': 'Part Number', 'type': 'text', 'edit_existing': False},
    {'key': 'part_name', 'label': 'Part Name', 'type': 'text', 'edit_existing': False},
    {'key': 'qtde', 'label': 'Qtde', 'type': 'integer', 'edit_existing': False},
    {'key': 'lote', 'label': 'Lote', 'type': 'text', 'edit_existing': False},
    {'key': 'modo_falha', 'label': 'Modo de Falha', 'type': 'text', 'edit_existing': False},
    {'key': 'predio', 'label': 'Prédio', 'type': 'text', 'edit_existing': False},
    {'key': 'descricao', 'label': 'Descrição', 'type': 'textarea', 'edit_existing': False},
    {'key': 'diferenca_ok_ng', 'label': 'Diferença OK NG', 'type': 'text', 'edit_existing': False},
    {'key': 'resultado_aba', 'label': 'Resultado ABA', 'type': 'text', 'edit_existing': False},
    {'key': 'feedback', 'label': 'Feedback', 'type': 'textarea', 'edit_existing': True},
]


def _normalize_pn(value: object) -> str:
    return str(value or '').strip().upper()


def _normalize_token(value: object) -> str:
    raw = str(value or '').strip().upper()
    raw = unicodedata.normalize('NFKD', raw)
    raw = ''.join(ch for ch in raw if not unicodedata.combining(ch))
    return raw


def _is_nacional_brand(value: object) -> bool:
    token = _normalize_token(value)
    return token in {'NACIONAL', 'NAC', 'NACI', 'N'}


def _is_reposicao_tipo(value: object) -> bool:
    token = _normalize_token(value)
    return token.startswith('REPOS')


def _nacionais_reposicao_fields() -> list[dict]:
    return [dict(field) for field in NACIONAIS_REPOSICAO_FIELDS]


def _normalize_bqr_key(value: object) -> str:
    return str(value or '').strip().upper()


def _empty_nacionais_bqr_detail() -> dict:
    return {
        'data': '',
        'colaborador': '',
        'versao': '',
        'part_number': '',
        'part_name': '',
        'qtde': '',
        'lote': '',
        'modo_falha': '',
        'predio': '',
        'descricao': '',
        'diferenca_ok_ng': '',
        'resultado_aba': '',
    }


def _fetch_sqe_bqr_details_map(bqrs: list[str]) -> dict[str, dict]:
    normalized_bqrs = [
        _normalize_bqr_key(value)
        for value in (bqrs or [])
        if _normalize_bqr_key(value)
    ]
    if not normalized_bqrs:
        return {}

    # Preserve order while de-duplicating.
    unique_bqrs = list(dict.fromkeys(normalized_bqrs))
    placeholders = ','.join(['?'] * len(unique_bqrs))
    details_map: dict[str, dict] = {}

    ensure_id_ckd_tables()
    conn = get_system_conn('sqe')
    try:
        cur = conn.cursor()
        for table_name in ('id_ckd', 'id_ckd_arquivo'):
            cur.execute(
                f'''
                SELECT
                    COALESCE(bqr, '') AS bqr,
                    COALESCE(tipo_id, '') AS tipo,
                    COALESCE(marca, '') AS marca,
                    COALESCE(data, '') AS data,
                    COALESCE(colaborador, '') AS colaborador,
                    COALESCE(modelo, '') AS versao,
                    COALESCE(part_number, '') AS part_number,
                    COALESCE(part_name, '') AS part_name,
                    COALESCE(qtde, 0) AS qtde,
                    COALESCE(lote, '') AS lote,
                    COALESCE(modo_falha, '') AS modo_falha,
                    COALESCE(predio, '') AS predio,
                    COALESCE(descricao_problema, '') AS descricao,
                    COALESCE(diferenca_okng, '') AS diferenca_ok_ng,
                    COALESCE(resultado_aba, '') AS resultado_aba
                  FROM {table_name}
                 WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                   AND UPPER(COALESCE(TRIM(bqr), '')) IN ({placeholders})
                 ORDER BY id DESC
                ''',
                unique_bqrs,
            )

            for row in cur.fetchall() or []:
                row_bqr = _normalize_bqr_key(row['bqr'])
                if not row_bqr or row_bqr in details_map:
                    continue
                if not _is_reposicao_tipo(row['tipo']):
                    continue
                if not _is_nacional_brand(row['marca']):
                    continue
                details_map[row_bqr] = {
                    'data': str(row['data'] or '').strip(),
                    'colaborador': str(row['colaborador'] or '').strip(),
                    'versao': str(row['versao'] or '').strip(),
                    'part_number': str(row['part_number'] or '').strip(),
                    'part_name': str(row['part_name'] or '').strip(),
                    'qtde': row['qtde'],
                    'lote': str(row['lote'] or '').strip(),
                    'modo_falha': str(row['modo_falha'] or '').strip(),
                    'predio': str(row['predio'] or '').strip(),
                    'descricao': str(row['descricao'] or '').strip(),
                    'diferenca_ok_ng': str(row['diferenca_ok_ng'] or '').strip(),
                    'resultado_aba': str(row['resultado_aba'] or '').strip(),
                }
    finally:
        conn.close()

    return details_map


def _build_nacionais_reposicao_display_item(item: dict, detail: dict) -> dict:
    resolved_detail = dict(_empty_nacionais_bqr_detail())
    resolved_detail.update(detail or {})

    item_bqr = str(item.get('bqr') or '').strip()
    item_qtde = item.get('qtde')
    detail_qtde = resolved_detail.get('qtde')
    qtde_value = detail_qtde if detail_qtde not in (None, '') else item_qtde

    return {
        'row_id': item.get('row_id'),
        'bqr': item_bqr or str(resolved_detail.get('bqr') or '').strip(),
        'data': str(resolved_detail.get('data') or '').strip(),
        'colaborador': str(resolved_detail.get('colaborador') or '').strip(),
        'versao': str(resolved_detail.get('versao') or '').strip(),
        'part_number': str(resolved_detail.get('part_number') or item.get('part_number') or '').strip(),
        'part_name': str(resolved_detail.get('part_name') or item.get('part_name') or '').strip(),
        'qtde': qtde_value if qtde_value not in (None, '') else '',
        'lote': str(resolved_detail.get('lote') or '').strip(),
        'modo_falha': str(resolved_detail.get('modo_falha') or '').strip(),
        'predio': str(resolved_detail.get('predio') or '').strip(),
        'descricao': str(resolved_detail.get('descricao') or '').strip(),
        'diferenca_ok_ng': str(resolved_detail.get('diferenca_ok_ng') or '').strip(),
        'resultado_aba': str(resolved_detail.get('resultado_aba') or '').strip(),
        'status_dms': _normalize_status_label(item.get('status_dms')),
        'feedback': str(item.get('feedback') or '').strip(),
    }


def _normalize_status_label(value: object) -> str:
    token = _normalize_token(value)
    if not token:
        return 'Para Enviar'
    mapping = {
        'PARAENVIAR': 'Para Enviar',
        'ENVIADO': 'Enviado',
        'APROVADO': 'Aprovado',
        'REJEITADO': 'Rejeitado',
        'IMPROCEDENTE': 'Improcedente',
    }
    return mapping.get(token, 'Para Enviar')


def _list_nacionais_reposicao_rows_from_sqe() -> list[dict]:
    ensure_id_ckd_tables()
    conn = get_system_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT
                id,
                COALESCE(bqr, '') AS bqr,
                COALESCE(tipo_id, '') AS tipo,
                COALESCE(marca, '') AS marca,
                COALESCE(part_number, '') AS part_number,
                COALESCE(part_name, '') AS part_name,
                COALESCE(qtde, 0) AS qtde
              FROM id_ckd
             WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
             ORDER BY id DESC
            ''',
        )
        items: list[dict] = []
        for row in cur.fetchall() or []:
            tipo_val = row['tipo']
            marca_val = row['marca']
            if not _is_reposicao_tipo(tipo_val):
                continue
            if not _is_nacional_brand(marca_val):
                continue
            bqr_val = str(row['bqr'] or '').strip()
            if not bqr_val:
                continue
            items.append(
                {
                    'row_id': f"SQE-{int(row['id'] or 0)}",
                    'bqr': bqr_val,
                    'marca': 'Nacional',
                    'tipo': str(tipo_val or '').strip() or 'REPOSICAO',
                    'part_number': str(row['part_number'] or '').strip(),
                    'part_name': str(row['part_name'] or '').strip(),
                    'qtde': row['qtde'],
                    'dms': '',
                    'status_dms': 'Para Enviar',
                    'feedback': '',
                }
            )
        return items
    finally:
        conn.close()


def _find_bqr_detail_in_sqe(bqr: str) -> dict | None:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        return None
    ensure_id_ckd_tables()
    conn = get_system_conn('sqe')
    try:
        cur = conn.cursor()
        for table_name, source in (('id_ckd', 'SQE Atual'), ('id_ckd_arquivo', 'SQE Arquivo')):
            cur.execute(f'SELECT * FROM {table_name} WHERE bqr = ? LIMIT 1', (target_bqr,))
            row = cur.fetchone()
            if not row:
                continue
            item = dict(row)
            item['fonte_banco'] = source
            return item
        return None
    finally:
        conn.close()


def _resolve_sqe_id_from_row_token(row_token: str) -> int:
    token = str(row_token or '').strip().upper()
    if not token.startswith('SQE-'):
        return 0
    try:
        value = int(token.split('-', 1)[1])
    except Exception:
        return 0
    return value if value > 0 else 0


def _fetch_sqe_nacional_reposicao_item_by_id(sqe_id: int) -> dict:
    ensure_id_ckd_tables()
    conn = get_system_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT
                id,
                COALESCE(bqr, '') AS bqr,
                COALESCE(tipo_id, '') AS tipo,
                COALESCE(marca, '') AS marca,
                COALESCE(part_number, '') AS part_number,
                COALESCE(part_name, '') AS part_name,
                COALESCE(qtde, 0) AS qtde
              FROM id_ckd
             WHERE id = ?
               AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
             LIMIT 1
            ''',
            (sqe_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError('ID SQE não encontrado para atualização.')
        if not _is_reposicao_tipo(row['tipo']):
            raise ValueError('Somente IDs de Reposição podem ser editados nesta tela.')
        if not _is_nacional_brand(row['marca']):
            raise ValueError('Somente IDs Nacionais podem ser editados nesta tela.')
        bqr_value = str(row['bqr'] or '').strip()
        if not bqr_value:
            raise ValueError('BQR inválido para atualização.')
        return {
            'bqr': bqr_value,
            'tipo': str(row['tipo'] or '').strip() or 'REPOSICAO',
            'part_number': str(row['part_number'] or '').strip(),
            'part_name': str(row['part_name'] or '').strip(),
            'qtde': row['qtde'],
        }
    finally:
        conn.close()


def _find_master_row_id_by_bqr(cur, bqr: str) -> int:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        return 0
    table_name = _quote_identifier(MASTER_LIST_DEFS['reposicao']['table_name'])
    cur.execute(
        f'''
        SELECT row_ID
          FROM {table_name}
         WHERE UPPER(COALESCE(TRIM({_quote_identifier('BQR')}), '')) = UPPER(?)
           AND UPPER(COALESCE(TRIM({_quote_identifier('Marca')}), '')) = UPPER('Nacional')
         ORDER BY row_ID DESC
         LIMIT 1
        ''',
        (target_bqr,),
    )
    row = cur.fetchone()
    if not row:
        return 0
    return int(row[0] if not isinstance(row, dict) else row['row_ID'])


def _save_nacionais_status_feedback(payload: dict) -> dict:
    _ensure_master_table('reposicao')

    row_token = str(payload.get('row_id') or '').strip()
    if not row_token:
        raise ValueError('Registro inválido para edição de status/feedback.')

    status_value = _normalize_status_label(payload.get('status_dms'))
    feedback_value = str(payload.get('feedback') or '').strip()

    table_name = _quote_identifier(MASTER_LIST_DEFS['reposicao']['table_name'])
    conn = _get_conn()
    try:
        cur = conn.cursor()
        if row_token.isdigit():
            row_id = int(row_token)
            cur.execute(
                f'''
                SELECT row_ID, {_quote_identifier('Marca')} AS marca
                  FROM {table_name}
                 WHERE row_ID = ?
                 LIMIT 1
                ''',
                (row_id,),
            )
            existing = cur.fetchone()
            if existing is None:
                raise ValueError('Registro não encontrado para atualização.')
            marca_existing = existing['marca'] if isinstance(existing, dict) or hasattr(existing, 'keys') else existing[1]
            if not _is_nacional_brand(marca_existing):
                raise ValueError('Somente registros da marca Nacional podem ser editados nesta tela.')
            cur.execute(
                f'''
                UPDATE {table_name}
                   SET {_quote_identifier('Status DMS')} = ?,
                       {_quote_identifier('Feedback')} = ?
                 WHERE row_ID = ?
                ''',
                (status_value, feedback_value, row_id),
            )
            saved_row_id = row_id
        else:
            sqe_id = _resolve_sqe_id_from_row_token(row_token)
            if sqe_id < 1:
                raise ValueError('Registro inválido para atualização.')
            sqe_item = _fetch_sqe_nacional_reposicao_item_by_id(sqe_id)
            row_id = _find_master_row_id_by_bqr(cur, sqe_item['bqr'])
            if row_id > 0:
                cur.execute(
                    f'''
                    UPDATE {table_name}
                       SET {_quote_identifier('Status DMS')} = ?,
                           {_quote_identifier('Feedback')} = ?,
                           {_quote_identifier('Qtde')} = ?,
                           {_quote_identifier('Part Name')} = ?
                     WHERE row_ID = ?
                    ''',
                    (status_value, feedback_value, sqe_item['qtde'], sqe_item['part_name'], row_id),
                )
                saved_row_id = row_id
            else:
                cur.execute(
                    f'''
                    INSERT INTO {table_name} (
                        {_quote_identifier('BQR')},
                        {_quote_identifier('Marca')},
                        {_quote_identifier('Tipo')},
                        {_quote_identifier('Part Number')},
                        {_quote_identifier('Part Name')},
                        {_quote_identifier('Qtde')},
                        {_quote_identifier('DMS')},
                        {_quote_identifier('Status DMS')},
                        {_quote_identifier('Feedback')}
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''',
                    (
                        sqe_item['bqr'],
                        'Nacional',
                        sqe_item['tipo'],
                        sqe_item['part_number'],
                        sqe_item['part_name'],
                        sqe_item['qtde'],
                        '',
                        status_value,
                        feedback_value,
                    ),
                )
                saved_row_id = int(cur.lastrowid or 0)
        conn.commit()
    finally:
        conn.close()

    items = _list_nacionais_reposicao_rows()
    item = next((row for row in items if str(row.get('row_id')) == str(saved_row_id)), None)
    return {
        'ok': True,
        'row_id': saved_row_id,
        'item': item,
        'status_dms': status_value,
        'feedback': feedback_value,
    }


def _list_nacionais_reposicao_rows() -> list[dict]:
    config = MASTER_LIST_DEFS['reposicao']
    table_name = _quote_identifier(config['table_name'])
    select_fields = []
    for field in config['fields']:
        db_name = field['db']
        if field['key'] == 'row_id':
            select_fields.append(f'{_quote_identifier(db_name)} AS row_id')
        else:
            select_fields.append(f'{_quote_identifier(db_name)} AS {field["key"]}')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {", ".join(select_fields)} FROM {table_name} ORDER BY row_ID DESC')
        items = [dict(row) for row in (cur.fetchall() or [])]
    finally:
        conn.close()

    nacionais_set = get_nacionais_part_numbers([item.get('part_number') for item in items])
    filtered_items = []
    for item in items:
        item_marca = str(item.get('marca') or '').strip()
        pn = _normalize_pn(item.get('part_number'))
        if not (_is_nacional_brand(item_marca) or pn in nacionais_set):
            continue
        # Mantem a marca coerente na visao de Nacionais.
        item['marca'] = 'Nacional'
        if not item.get('tipo'):
            item['tipo'] = 'REPOSICAO'
        item['status_dms'] = _normalize_status_label(item.get('status_dms'))
        filtered_items.append(item)

    existing_bqrs = {
        str(item.get('bqr') or '').strip().upper()
        for item in filtered_items
        if str(item.get('bqr') or '').strip()
    }

    for sqe_item in _list_nacionais_reposicao_rows_from_sqe():
        key = _normalize_bqr_key(sqe_item.get('bqr'))
        if not key or key in existing_bqrs:
            continue
        filtered_items.append(sqe_item)
        existing_bqrs.add(key)

    details_map = _fetch_sqe_bqr_details_map([item.get('bqr') for item in filtered_items])

    normalized_items: list[dict] = []
    for item in filtered_items:
        key = _normalize_bqr_key(item.get('bqr'))
        detail = dict(_empty_nacionais_bqr_detail())
        detail.update(details_map.get(key) or {})
        if not detail.get('bqr'):
            detail['bqr'] = str(item.get('bqr') or '').strip()
        normalized_items.append(_build_nacionais_reposicao_display_item(item, detail))

    return normalized_items


def _export_nacionais_reposicao_rows(rows: list[dict]):
    fields = _nacionais_reposicao_fields()
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'reposicao_nacionais'
    worksheet.append([field['label'] for field in fields])
    for item in rows:
        worksheet.append([item.get(field['key'], '') for field in fields])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()

    return send_file(
        output,
        as_attachment=True,
        download_name='lista_mestra_reposicao_nacionais.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.route('/nacionais/controle/listagem')
@login_required
def nacionais_controle_listagem():
    _ensure_master_table('reposicao')
    return render_template(
        'logistica/administrativo/lista_mestra.html',
        system_name='nacionais',
        section_label='Nacionais · Controle',
        brand_description='Lista Mestra de Reposicao com apenas itens nacionais.',
        page_title='Listagem',
        kind='reposicao',
        brands=['Nacional'],
        fields=_nacionais_reposicao_fields(),
        is_admin=False,
        read_only=False,
        switch_view_url='',
        switch_view_label='',
        data_url=url_for('main.nacionais_controle_listagem_data'),
        save_url=url_for('main.nacionais_controle_listagem_save'),
        delete_url_template='',
        export_url=url_for('main.nacionais_controle_listagem_export'),
        import_url='',
        detail_url=url_for('main.nacionais_controle_listagem_bqr_detail'),
        dms_preview_url='',
        script_filename='js/logistica/administrativo/lista_mestra.js',
    )


@bp.get('/nacionais/controle/listagem/data')
@login_required
def nacionais_controle_listagem_data():
    try:
        _ensure_master_table('reposicao')
        items = _list_nacionais_reposicao_rows()
        return jsonify({'ok': True, 'items': items, 'brand': 'Nacional'})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/nacionais/controle/listagem/save')
@login_required
def nacionais_controle_listagem_save():
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        result = _save_nacionais_status_feedback(payload)
        return jsonify({
            **result,
            'message': 'Status e feedback atualizados com sucesso.',
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/nacionais/controle/listagem/export')
@login_required
def nacionais_controle_listagem_export():
    _ensure_master_table('reposicao')
    rows = _list_nacionais_reposicao_rows()
    return _export_nacionais_reposicao_rows(rows)


@bp.get('/nacionais/controle/listagem/bqr-detail')
@login_required
def nacionais_controle_listagem_bqr_detail():
    try:
        bqr = request.args.get('bqr') or ''
        item = _find_bqr_detail(bqr)
        if not item:
            item = _find_bqr_detail_in_sqe(bqr)
        if not item:
            return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
        return jsonify({'ok': True, 'item': item})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500
