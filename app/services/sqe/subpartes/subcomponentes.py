"""Regras de negocio de sqe > subpartes > subcomponentes (sem HTTP).

Usado pelas rotas em app/routes/sqe/subpartes/subcomponentes.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.excel import anexo_xlsx, montar_planilha
from app.services.sqe.subpartes.estoque import _xlsx_text
from app.common.paging import ler_limite
from app.schema.schema_sqe_galpao import (
    TABELA_SUBPARTES,
    TABELA_SUBPARTES_ESTOQUE,
    TABELA_SUBPARTES_EXCLUSOES,
)
from app.services.sqe.subpartes.base import (
    _brand_key_from_any,
    _brand_label,
    _normalize_text,
    _reserved_qty,
    _safe_int,
    _safe_token,
)
from app.timezone_utils import (
    brasilia_timestamp,
)


def _subpartes_facets(cur, table_name: str, marca_filter: str = '', only_positive: bool = False, *, _normalize_text) -> dict:
    """Marcas e modelos distintos para os filtros; modelos restritos à marca escolhida."""
    base_where = 'COALESCE(qtd, 0) > 0' if only_positive else '1 = 1'
    cur.execute(
        f'''
        SELECT DISTINCT TRIM(marca) AS value FROM {table_name}
        WHERE {base_where} AND TRIM(COALESCE(marca, '')) <> ''
        ORDER BY UPPER(TRIM(marca))
        '''
    )
    marcas = [_normalize_text(row['value']) for row in (cur.fetchall() or [])]
    params: list = []
    marca_sql = ''
    if marca_filter:
        marca_sql = 'AND UPPER(TRIM(COALESCE(marca, ""))) = UPPER(?)'
        params.append(marca_filter)
    cur.execute(
        f'''
        SELECT DISTINCT TRIM(modelo) AS value FROM {table_name}
        WHERE {base_where} AND TRIM(COALESCE(modelo, '')) <> '' {marca_sql}
        ORDER BY UPPER(TRIM(modelo))
        ''',
        params,
    )
    modelos = [_normalize_text(row['value']) for row in (cur.fetchall() or [])]
    return {'marcas': marcas, 'modelos': modelos}


def _catalog_stock_qty(cur, row, *, TABELA_SUBPARTES_ESTOQUE):
    # Mesma chave e soma do catálogo: marca + sub_number, inclusive saldos negativos.
    return cur.execute(
        f'SELECT COALESCE(SUM(COALESCE(qtd, 0)), 0) FROM {TABELA_SUBPARTES_ESTOQUE} '
        'WHERE UPPER(COALESCE(marca, \'\')) = UPPER(COALESCE(?, \'\')) '
        'AND UPPER(COALESCE(sub_number, \'\')) = UPPER(COALESCE(?, \'\'))',
        (row['marca'], row['sub_number']),
    ).fetchone()[0]


def subcomponentes_data(args, *, _component_photo_url, _get_conn, _subpartes_facets, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    q = _normalize_text(args.get('q'))
    marca_filter = _normalize_text(args.get('marca'))
    modelo_filter = _normalize_text(args.get('modelo'))
    part_number_filter = _safe_token(args.get('part_number'))
    limit, offset = ler_limite(args, padrao=200, maximo=1000)

    where = []
    params = []
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(s.part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.modelo, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.marca, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like, like, like])
    if marca_filter:
        where.append('UPPER(COALESCE(s.marca, "")) = UPPER(?)')
        params.append(marca_filter)
    if modelo_filter and _normalize_text(args.get('modelo_exato')) == '1':
        where.append('UPPER(TRIM(COALESCE(s.modelo, ""))) = UPPER(?)')
        params.append(modelo_filter)
    elif modelo_filter:
        where.append('UPPER(COALESCE(s.modelo, "")) LIKE UPPER(?)')
        params.append(f'%{modelo_filter}%')
    if part_number_filter:
        # Cadastro: sub-partes já existentes da peça escolhida (part_number gravado via _safe_token).
        where.append('UPPER(TRIM(COALESCE(s.part_number, ""))) = UPPER(?)')
        params.append(part_number_filter)
    where_sql = f"WHERE {' AND '.join(where)}" if where else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} s {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        # Saldo atual somado por marca + sub number (mesma chave das movimentações).
        cur.execute(
            f'''
            SELECT s.rowid as row_id, s.part_number, s.part_name, s.sub_number, s.sub_name, s.modelo, s.marca,
                   COALESCE(e.qtd_estoque, 0) AS qtd_estoque
            FROM {TABELA_SUBPARTES} s
            LEFT JOIN (
                SELECT UPPER(COALESCE(marca, '')) AS marca_key,
                       UPPER(COALESCE(sub_number, '')) AS sub_key,
                       SUM(COALESCE(qtd, 0)) AS qtd_estoque
                FROM {TABELA_SUBPARTES_ESTOQUE}
                GROUP BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            ) e ON e.marca_key = UPPER(COALESCE(s.marca, '')) AND e.sub_key = UPPER(COALESCE(s.sub_number, ''))
            {where_sql}
            ORDER BY UPPER(COALESCE(s.sub_number, '')), UPPER(COALESCE(s.part_number, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
        facets = _subpartes_facets(cur, TABELA_SUBPARTES, marca_filter)
    finally:
        conn.close()

    items = [
        {
            'row_id': _safe_int(row['row_id'], 0),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd_estoque': _safe_int(row['qtd_estoque'], 0),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]
    return {'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset, 'facets': facets}, 200


def subcomponentes_foto(files, form, *, _component_photo_url, _get_conn, _save_photo_file, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    sub_number = _safe_token(form.get('sub_number'))
    marca = _normalize_text(form.get('marca'))
    photo_file = files.get('foto')

    if not sub_number:
        return {'ok': False, 'error': 'Sub Number obrigatorio.'}, 400
    brand_key = _brand_key_from_any(marca)
    if not brand_key:
        return {'ok': False, 'error': 'Marca invalida.'}, 400
    if not photo_file or not getattr(photo_file, 'filename', ''):
        return {'ok': False, 'error': 'Selecione uma foto para upload.'}, 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT sub_number, marca
            FROM {TABELA_SUBPARTES}
            WHERE UPPER(COALESCE(sub_number, '')) = UPPER(?)
              AND UPPER(COALESCE(marca, '')) = UPPER(?)
            LIMIT 1
            ''',
            (sub_number, _brand_label(brand_key)),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return {'ok': False, 'error': 'Subcomponente nao encontrado para a marca informada.'}, 404

    try:
        photo_path = _save_photo_file(photo_file, brand_key, sub_number)
    except Exception as exc:
        return {'ok': False, 'error': f'Falha ao salvar foto: {exc}'}, 400

    return {
        'ok': True,
        'message': 'Foto atualizada com sucesso.',
        'foto_path': photo_path,
        'foto_url': _component_photo_url(_brand_label(brand_key), sub_number),
    }, 200


def subcomponentes_exportar(*, _get_conn, ensure_bd_subpartes_tables):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT part_number, part_name, sub_number, sub_name, modelo, marca
            FROM {TABELA_SUBPARTES}
            ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(part_number, ''))
            '''
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    colunas = ['part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca']
    try:
        stream = montar_planilha([{
            'titulo': 'Subcomponentes',
            'cabecalho': colunas,
            'linhas': [[_xlsx_text(row[c]) for c in colunas] for row in (rows or [])],
        }])
    except ImportError:
        return {'ok': False, 'error': 'openpyxl não instalado.'}, 500
    return anexo_xlsx(stream, 'subcomponentes.xlsx'), 200


def subcomponentes_importar(files, *, _get_conn, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    upload = files.get('file')
    if not upload or not _normalize_text(upload.filename).lower().endswith('.xlsx'):
        return {'ok': False, 'error': 'Envie um arquivo XLSX válido.'}, 400

    try:
        from openpyxl import load_workbook
    except Exception:
        return {'ok': False, 'error': 'openpyxl não instalado.'}, 500

    try:
        wb = load_workbook(upload, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        header_row = next(rows_iter, None)
        if not header_row:
            return {'ok': False, 'error': 'Arquivo sem cabeçalho.'}, 400

        raw_headers = [_normalize_text(col).lower() for col in header_row]
        idx_map = {name: idx for idx, name in enumerate(raw_headers)}
        required = ['part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca']
        missing = [name for name in required if name not in idx_map]
        if missing:
            return {'ok': False, 'error': f'Cabeçalho inválido. Faltando: {", ".join(missing)}'}, 400

        parsed_rows = []
        for row in rows_iter:
            if row is None:
                continue
            # desfaz o apóstrofo que a exportação põe contra fórmulas
            row = [v[1:] if isinstance(v, str) and v.startswith(("'=", "'+", "'-", "'@")) else v for v in row]
            item = {
                'part_number': _safe_token(row[idx_map['part_number']] if idx_map['part_number'] < len(row) else ''),
                'part_name': _normalize_text(row[idx_map['part_name']] if idx_map['part_name'] < len(row) else ''),
                'sub_number': _safe_token(row[idx_map['sub_number']] if idx_map['sub_number'] < len(row) else ''),
                'sub_name': _normalize_text(row[idx_map['sub_name']] if idx_map['sub_name'] < len(row) else ''),
                'modelo': _normalize_text(row[idx_map['modelo']] if idx_map['modelo'] < len(row) else ''),
                'marca': _normalize_text(row[idx_map['marca']] if idx_map['marca'] < len(row) else ''),
            }
            if not item['sub_number']:
                continue
            parsed_rows.append(item)
    except Exception as exc:
        return {'ok': False, 'error': f'Falha ao processar XLSX: {exc}'}, 400

    if not parsed_rows:
        return {'ok': False, 'error': 'Nenhum registro válido encontrado no arquivo.'}, 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        imported = 0
        for item in parsed_rows:
            cur.execute(
                f'SELECT rowid FROM {TABELA_SUBPARTES} WHERE UPPER(COALESCE(sub_number, "")) = UPPER(?) LIMIT 1',
                (item['sub_number'],),
            )
            existing = cur.fetchone()
            if existing:
                cur.execute(
                    f'''
                    UPDATE {TABELA_SUBPARTES}
                    SET part_number = ?, part_name = ?, sub_name = ?, modelo = ?, marca = ?
                    WHERE rowid = ?
                    ''',
                    (
                        item['part_number'],
                        item['part_name'],
                        item['sub_name'],
                        item['modelo'],
                        item['marca'],
                        int(existing['rowid']),
                    ),
                )
            else:
                cur.execute(
                    f'''
                    INSERT INTO {TABELA_SUBPARTES}
                    (part_number, part_name, sub_number, sub_name, modelo, marca)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ''',
                    (
                        item['part_number'],
                        item['part_name'],
                        item['sub_number'],
                        item['sub_name'],
                        item['modelo'],
                        item['marca'],
                    ),
                )
            imported += 1
        conn.commit()
    finally:
        conn.close()

    return {'ok': True, 'message': f'{imported} registro(s) importado(s) com sucesso.'}, 200


def subcomponentes_editar(row_id, corpo_json, *, _get_conn, ensure_bd_subpartes_tables):
    payload = corpo_json
    if not isinstance(payload, dict) or not isinstance(payload.get('sub_name'), str):
        return {'ok': False, 'error': 'Informe o nome do subcomponente.'}, 400
    name = _normalize_text(payload['sub_name'])
    number = _normalize_text(payload.get('sub_number'))
    if not name or len(name) > 200 or not number:
        return {'ok': False, 'error': 'Informe o Sub Number e um nome de 1 a 200 caracteres.'}, 400
    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        row = cur.execute(f'SELECT sub_number, marca FROM {TABELA_SUBPARTES} WHERE rowid = ?', (row_id,)).fetchone()
        if not row or _normalize_text(row['sub_number']).upper() != number.upper():
            return {'ok': False, 'error': 'Subcomponente não encontrado. Atualize a lista.'}, 404
        cur.execute(f'UPDATE {TABELA_SUBPARTES} SET sub_name = ? WHERE rowid = ?', (name, row_id))
        # Atualiza o nome no saldo atual, preservando os nomes registrados no histórico.
        cur.execute(
            f'UPDATE {TABELA_SUBPARTES_ESTOQUE} SET sub_name = ? '
            'WHERE UPPER(COALESCE(marca, \'\')) = UPPER(COALESCE(?, \'\')) '
            'AND UPPER(COALESCE(sub_number, \'\')) = UPPER(COALESCE(?, \'\'))',
            (name, row['marca'], row['sub_number']),
        )
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': 'Nome do subcomponente atualizado.', 'sub_name': name}, 200


def subcomponentes_excluir(row_id, corpo_json, *, _archive_component_photo, _catalog_stock_qty, _get_conn, _session_colaborador_label, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    payload = corpo_json or {}
    sub_number = _normalize_text(payload.get('sub_number'))
    motivo = _normalize_text(payload.get('motivo'))[:300]
    if not sub_number:
        return {'ok': False, 'error': 'Sub Number não informado.'}, 400

    conn = _get_conn()
    archived = ''
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        row = cur.execute(
            f'SELECT rowid AS row_id, part_number, part_name, sub_number, sub_name, modelo, marca FROM {TABELA_SUBPARTES} WHERE rowid = ?',
            (row_id,),
        ).fetchone()
        # O rowid precisa continuar sendo o mesmo Sub Number que a tela mostrou.
        if not row or _normalize_text(row['sub_number']).upper() != sub_number.upper():
            return {'ok': False, 'error': 'Sub-parte não encontrada (a lista pode estar desatualizada). Atualize a página.'}, 404

        saldo = _catalog_stock_qty(cur, row)
        if saldo != 0:
            return {'ok': False, 'error': f"{row['sub_number']} tem saldo de {saldo} un. em estoque. O estoque deve ser 0 para excluir."}, 409
        reservado = _reserved_qty(cur, row['part_number'], row['sub_number'])
        if reservado > 0:
            return {'ok': False, 'error': f"{row['sub_number']} tem pedidos em aberto ({reservado} un. reservadas). Negue ou entregue os pedidos antes de excluir."}, 409

        cur.execute(f'DELETE FROM {TABELA_SUBPARTES} WHERE rowid = ?', (row_id,))
        # Sem outra linha com o mesmo Sub Number e marca, a foto deixa de pertencer a um cadastro ativo.
        still_used = cur.execute(
            f'SELECT 1 FROM {TABELA_SUBPARTES} WHERE UPPER(TRIM(sub_number)) = UPPER(TRIM(?)) AND UPPER(TRIM(marca)) = UPPER(TRIM(?)) LIMIT 1',
            (row['sub_number'], row['marca']),
        ).fetchone()
        brand_key = _brand_key_from_any(row['marca'])
        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES_EXCLUSOES}
            (part_number, part_name, sub_number, sub_name, modelo, marca, motivo, foto_arquivada, excluido_por, excluido_em)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (row['part_number'], row['part_name'], row['sub_number'], row['sub_name'], row['modelo'], row['marca'],
             motivo, '', _session_colaborador_label(), brasilia_timestamp()),
        )
        audit_id = cur.lastrowid
        conn.commit()
        # Só depois da exclusão gravada: arquiva a foto e anota o destino na auditoria.
        if not still_used and brand_key:
            try:
                archived = _archive_component_photo(brand_key, _normalize_text(row['sub_number']))
            except OSError:
                archived = ''  # foto presa por outro processo: fica onde está
            if archived:
                conn.execute(f'UPDATE {TABELA_SUBPARTES_EXCLUSOES} SET foto_arquivada = ? WHERE rowid = ?', (archived, audit_id))
                conn.commit()
    finally:
        conn.close()

    return {'ok': True, 'message': f"Sub-parte {row['sub_number']} excluída do cadastro.", 'foto_arquivada': bool(archived)}, 200


def subcomponentes_limpar(*, _catalog_stock_qty, _get_conn, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        rows = cur.execute(f'SELECT part_number, sub_number, marca FROM {TABELA_SUBPARTES}').fetchall()
        for row in rows:
            if _catalog_stock_qty(cur, row) != 0 or _reserved_qty(cur, row['part_number'], row['sub_number']) > 0:
                return {'ok': False, 'error': 'O catálogo possui componentes com estoque diferente de 0 ou pedidos em aberto. Nenhum registro foi excluído.'}, 409
        cur.execute(f'DELETE FROM {TABELA_SUBPARTES}')
        deleted = int(cur.rowcount or 0)
        conn.commit()
    finally:
        conn.close()

    return {'ok': True, 'message': f'Tabela limpa com sucesso. {deleted} registro(s) removido(s).'}, 200
