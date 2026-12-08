"""SQE > Sub-Partes: regras e consultas de controle_bqrs (sem HTTP)."""
from __future__ import annotations
from app.common.excel import anexo_xlsx, montar_planilha
from app.services.sqe.subpartes.estoque import _xlsx_text
from app.common.paging import faixa, ler_pagina, total_paginas
import mimetypes
from app.services.sqe.subpartes.base import (
    _safe_int,
    _subpartes_bqr_date_expr,
    _subpartes_bqr_query_parts,
)
from app.timezone_utils import (
    brasilia_timestamp,
)
from pathlib import (
    Path,
)


def controle_bqrs_data(args, *, _ensure_subpartes_bqr_tables, _get_conn):
    _ensure_subpartes_bqr_tables()
    page, per_page = ler_pagina(args, minimo=10, maximo=100)
    join_sql, where_sql, params = _subpartes_bqr_query_parts(args)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) AS total,
                   COALESCE(SUM(COALESCE(s."Qtd_Subparte", 0)), 0) AS quantidade,
                   SUM(CASE WHEN UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) = 'ATIVO' THEN 1 ELSE 0 END) AS ativos,
                   SUM(CASE WHEN UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) = 'CANCELADO' THEN 1 ELSE 0 END) AS cancelados,
                   SUM(CASE WHEN COALESCE(p.pendencia_status, '') = 'ABERTA' THEN 1 ELSE 0 END) AS pendentes
              FROM id_subpartes s
              {join_sql}
              {where_sql}
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = int(summary_row['total'] or 0)
        total_pages = total_paginas(total, per_page)
        page = min(page, total_pages)
        offset = (page - 1) * per_page

        cur.execute(
            f'''
            SELECT s.id,
                   COALESCE(s."BQR", '') AS bqr,
                   COALESCE(s."part_number", '') AS part_number,
                   COALESCE(s."part_name", '') AS part_name,
                   COALESCE(s."Modelo", '') AS modelo,
                   COALESCE(s."sub_number", '') AS sub_number,
                   COALESCE(s."sub_name", '') AS sub_name,
                   COALESCE(s."Qtd_Subparte", 0) AS quantidade,
                   COALESCE(s."Lote", '') AS lote,
                   COALESCE(s."Motivo", '') AS motivo,
                   COALESCE(s."Data", '') AS data,
                   COALESCE(s."Marca", '') AS marca,
                   COALESCE(s."Colaborador", '') AS colaborador,
                   COALESCE(s.created_by, '') AS created_by,
                   UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) AS status,
                   COALESCE(s.cancelado_em, '') AS cancelado_em,
                   COALESCE(s.cancelado_por, '') AS cancelado_por,
                   COALESCE(s.emitted_at, '') AS emitted_at,
                   COALESCE(p.pendencia_status, '') AS pendencia_status,
                   COALESCE(p.tipo_pendencia, '') AS tipo_pendencia,
                   COALESCE(p.item_pendencia, '') AS item_pendencia
              FROM id_subpartes s
              {join_sql}
              {where_sql}
             ORDER BY {_subpartes_bqr_date_expr()} DESC, s.id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        rows = cur.fetchall()

        cur.execute(
            '''
            SELECT DISTINCT COALESCE("Marca", '') AS value
              FROM id_subpartes
             WHERE TRIM(COALESCE("Marca", '')) <> ''
             ORDER BY UPPER("Marca")
            '''
        )
        brands = [row['value'] for row in cur.fetchall()]
        cur.execute(
            '''
            SELECT DISTINCT COALESCE("Modelo", '') AS value
              FROM id_subpartes
             WHERE TRIM(COALESCE("Modelo", '')) <> ''
             ORDER BY UPPER("Modelo")
            '''
        )
        models = [row['value'] for row in cur.fetchall()]
        cur.execute(
            '''
            SELECT DISTINCT COALESCE(ano, 0) AS value
              FROM id_subpartes
             WHERE COALESCE(ano, 0) > 0
             ORDER BY ano DESC
            '''
        )
        years = [int(row['value']) for row in cur.fetchall()]
    finally:
        conn.close()

    return {
        'ok': True,
        'items': [dict(row) for row in rows],
        'summary': {
            'total': total,
            'quantidade': int(summary_row['quantidade'] or 0),
            'ativos': int(summary_row['ativos'] or 0),
            'cancelados': int(summary_row['cancelados'] or 0),
            'pendentes': int(summary_row['pendentes'] or 0),
        },
        'filters': {
            'brands': brands,
            'models': models,
            'years': years,
        },
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': total_pages,
            'start': faixa(total, offset, per_page)[0],
            'end': faixa(total, offset, per_page)[1],
        },
    }, 200


def controle_bqrs_detail(record_id, *, SUBPARTE_EVIDENCE_GROUP_META, _detect_evidence_group, _ensure_subpartes_bqr_tables, _fetch_pendencia_by_bqr, _format_file_size, _get_conn, _resolve_evidence_target_dir, url_for):
    _ensure_subpartes_bqr_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT id,
                   COALESCE("BQR", '') AS bqr,
                   'SUB-PARTES' AS tipo_id,
                   COALESCE(id_ano, id) AS id_ano,
                   COALESCE(ano, 0) AS ano,
                   COALESCE("Data", '') AS data,
                   COALESCE("Colaborador", '') AS colaborador,
                   COALESCE(created_by, '') AS created_by,
                   COALESCE("Marca", '') AS marca,
                   COALESCE("Modelo", '') AS modelo,
                   COALESCE("part_number", '') AS part_number,
                   COALESCE("part_name", '') AS part_name,
                   COALESCE("sub_number", '') AS sub_number,
                   COALESCE("sub_name", '') AS sub_name,
                   COALESCE("Qtd_Subparte", 0) AS qtde,
                   COALESCE("Lote", '') AS lote,
                   COALESCE("Motivo", '') AS descricao_problema,
                   UPPER(COALESCE(NULLIF(TRIM(status_registro), ''), 'ATIVO')) AS status_registro,
                   COALESCE(cancelado_em, '') AS cancelado_em,
                   COALESCE(cancelado_por, '') AS cancelado_por,
                   COALESCE(emitted_at, '') AS emitted_at
              FROM id_subpartes
             WHERE id = ?
            ''',
            (record_id,),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return {'ok': False, 'error': 'BQR de Subparte não encontrado.'}, 404


    record = dict(row)
    folder_path, tipo_dir = _resolve_evidence_target_dir(record['bqr'], record['tipo_id'])
    groups = {
        key: {'key': key, 'label': label, 'items': []}
        for key, label in SUBPARTE_EVIDENCE_GROUP_META
    }
    total_evidence = 0
    folder = Path(folder_path)
    try:
        files = sorted((path for path in folder.iterdir() if path.is_file()), key=lambda path: path.name.lower()) if folder.is_dir() else []
    except OSError:
        files = []

    for file_path in files:
        group_key = _detect_evidence_group(file_path.name)
        if group_key not in groups:
            group_key = 'evidencias'
        mime_type, _encoding = mimetypes.guess_type(file_path.name)
        kind = 'file'
        if (mime_type or '').startswith('image/'):
            kind = 'image'
        elif (mime_type or '').startswith('video/'):
            kind = 'video'
        groups[group_key]['items'].append({
            'name': file_path.name,
            'size': _format_file_size(file_path.stat().st_size),
            'kind': kind,
            'url': url_for(
                'main.sq_subpartes_controle_bqrs_evidence_file',
                record_id=record_id,
                filename=file_path.name,
            ),
        })
        total_evidence += 1

    return {
        'ok': True,
        'record': record,
        'evidence': {
            'total': total_evidence,
            'available': True,
            'tipo_dir': tipo_dir,
            'groups': [
                {
                    'key': group['key'],
                    'label': group['label'],
                    'count': len(group['items']),
                    'items': group['items'],
                }
                for group in groups.values()
            ],
        },
        'pendencia': _fetch_pendencia_by_bqr(record['bqr']),
    }, 200


def controle_bqrs_exportar(args, *, _ensure_subpartes_bqr_tables, _get_conn):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    _ensure_subpartes_bqr_tables()
    join_sql, where_sql, params = _subpartes_bqr_query_parts(args)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COALESCE(s."BQR", '') AS bqr,
                   UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) AS status,
                   COALESCE(s."Data", '') AS data,
                   COALESCE(s."Marca", '') AS marca,
                   COALESCE(s."Modelo", '') AS modelo,
                   COALESCE(s."part_number", '') AS part_number,
                   COALESCE(s."part_name", '') AS part_name,
                   COALESCE(s."sub_number", '') AS sub_number,
                   COALESCE(s."sub_name", '') AS sub_name,
                   COALESCE(s."Qtd_Subparte", 0) AS quantidade,
                   COALESCE(s."Lote", '') AS lote,
                   COALESCE(s."Motivo", '') AS motivo,
                   COALESCE(s."Colaborador", '') AS colaborador,
                   COALESCE(p.pendencia_status, '') AS pendencia,
                   COALESCE(s.cancelado_em, '') AS cancelado_em,
                   COALESCE(s.cancelado_por, '') AS cancelado_por
              FROM id_subpartes s
              {join_sql}
              {where_sql}
             ORDER BY {_subpartes_bqr_date_expr()} DESC, s.id DESC
            ''',
            params,
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    headers = [
        'BQR', 'Status', 'Data', 'Marca', 'Modelo', 'Part Number', 'Part Name',
        'Sub Number', 'Sub Name', 'Quantidade', 'Lote', 'Motivo', 'Colaborador',
        'Pendência', 'Cancelado em', 'Cancelado por',
    ]
    try:
        output = montar_planilha([{
            'titulo': 'BQRs de Subparte',
            'cabecalho': headers,
            'linhas': [[_xlsx_text(v) if isinstance(v, str) else v for v in (row[key] for key in row.keys())] for row in rows],
            'estilo': 'destaque',
            'larguras': [18, 14, 13, 13, 16, 20, 32, 22, 32, 12, 18, 48, 32, 15, 21, 28],
        }])
    except ImportError:
        return {'ok': False, 'error': 'openpyxl não instalado.'}, 500
    filename = f'controle_bqrs_subparte_{brasilia_timestamp().replace("/", "-").replace(":", "-").replace(" ", "_")}.xlsx'
    return anexo_xlsx(output, filename), 200
