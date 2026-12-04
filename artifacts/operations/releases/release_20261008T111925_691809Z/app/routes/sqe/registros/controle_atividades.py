from io import BytesIO
from datetime import datetime

from flask import render_template, jsonify, request, redirect, url_for, send_file
from openpyxl import Workbook

from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe


def _normalized_brand_expr() -> str:
    explicit_upper = "upper(trim(coalesce(marca, '')))"
    explicit_value = "trim(coalesce(marca, ''))"
    model_upper = "upper(trim(coalesce(modelo, '')))"
    return (
        "CASE "
        f"WHEN {explicit_upper} = 'CHERY' THEN 'Chery' "
        f"WHEN {explicit_upper} = 'CHANGAN' THEN 'Changan' "
        f"WHEN {explicit_upper} = 'NACIONAL' THEN 'Nacional' "
        f"WHEN {explicit_value} != '' THEN {explicit_value} "
        f"WHEN {model_upper} LIKE 'T18%' OR {model_upper} LIKE 'T19%' OR {model_upper} LIKE 'T1E%' THEN 'Chery' "
        f"WHEN {model_upper} LIKE 'C928%' OR {model_upper} LIKE 'C655%' OR {model_upper} LIKE 'S202%' OR {model_upper} LIKE 'CS%' OR {model_upper} LIKE 'UNI%' THEN 'Changan' "
        f"WHEN {model_upper} = 'COMUM' OR {model_upper} LIKE '%NACIONAL%' THEN 'Nacional' "
        "ELSE '' END"
    )


def _turno_expr() -> str:
    time_expr = (
        "CASE "
        "WHEN data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9] [0-9][0-9]:[0-9][0-9]*' THEN substr(data,12,5) "
        "WHEN data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]*' THEN substr(data,12,5) "
        "WHEN data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]*' THEN substr(data,12,5) "
        "ELSE '' END"
    )
    minutes_expr = f"(CAST(substr({time_expr},1,2) AS INTEGER) * 60 + CAST(substr({time_expr},4,2) AS INTEGER))"
    return (
        "CASE "
        f"WHEN {time_expr} = '' THEN '' "
        f"WHEN {minutes_expr} BETWEEN 360 AND 948 THEN '1o Turno' "
        f"WHEN {minutes_expr} >= 949 OR {minutes_expr} <= 55 THEN '2o Turno' "
        "ELSE '3o Turno' END"
    )


@bp.route('/sqe/dashboards/controle-atividades')
@login_required
def sq_dashboards_controle_atividades():
    return render_template('dashboards/sqe/controle_atividades.html', system_name='dashboards')


@bp.route('/sqe/registros/controle-atividades')  # legado
@login_required
def sq_registros_controle_atividades_legacy():
    return redirect(url_for('main.sq_dashboards_controle_atividades'), code=302)


@bp.get('/sqe/dashboards/controle-atividades/data')
@login_required
def sq_dashboards_controle_atividades_data():
    tipo = (request.args.get('tipo') or '').strip().lower()
    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo inválido.'}), 400
    start = (request.args.get('start') or '').strip()
    end = (request.args.get('end') or '').strip()
    predio = (request.args.get('predio') or '').strip()
    modelo = (request.args.get('modelo') or '').strip()
    marca = (request.args.get('marca') or '').strip()
    turno = (request.args.get('turno') or '').strip()
    search = (request.args.get('search') or '').strip()
    qtd_field = (request.args.get('qtd_field') or '').strip().lower()
    month = (request.args.get('month') or '').strip()
    year = (request.args.get('year') or '').strip()

    try:
        ensure_tables()
        data = _collect_stats(tipo, start, end, predio, modelo, marca, turno, search, qtd_field, month, year)
        return jsonify({'ok': True, **data})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/dashboards/controle-atividades/export')
@login_required
def sq_dashboards_controle_atividades_export():
    tipo = (request.args.get('tipo') or '').strip().lower()
    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo inválido.'}), 400

    start = (request.args.get('start') or '').strip()
    end = (request.args.get('end') or '').strip()
    predio = (request.args.get('predio') or '').strip()
    modelo = (request.args.get('modelo') or '').strip()
    marca = (request.args.get('marca') or '').strip()
    turno = (request.args.get('turno') or '').strip()
    search = (request.args.get('search') or '').strip()
    qtd_field = (request.args.get('qtd_field') or '').strip().lower()
    month = (request.args.get('month') or '').strip()
    year = (request.args.get('year') or '').strip()

    try:
        ensure_tables()
        rows = _collect_export_rows(tipo, start, end, predio, modelo, marca, turno, search, qtd_field, month, year)
        output = _build_controle_atividades_workbook(tipo, rows)
        return send_file(
            output,
            as_attachment=True,
            download_name=f"controle_atividades_{tipo}.xlsx",
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/controle-atividades/data')  # legado
@login_required
def sq_dashboards_controle_atividades_data_legacy():
    return redirect(url_for('main.sq_dashboards_controle_atividades_data', **request.args), code=302)


def _collect_stats(
    tipo: str,
    start: str,
    end: str,
    predio: str,
    modelo: str,
    marca: str,
    turno: str,
    search: str,
    qtd_field: str = '',
    month: str = '',
    year: str = '',
):
    table = 'bd_inputdados_retrabalho' if tipo == 'retrabalho' else 'bd_inputdados_inspecao'
    conn = get_conn('sqe')
    conn.row_factory = None
    cur = conn.cursor()
    selected_inspecao_qty_expr = _build_inspecao_qty_expr(qtd_field)
    selected_inspecao_qty_label = _build_inspecao_qty_label(qtd_field)
    brand_expr = _normalized_brand_expr()
    turno_expr = _turno_expr()
    inspection_pareto = []

    where = []
    params = []
    date_expr = "date(substr(data,7,4)||'-'||substr(data,4,2)||'-'||substr(data,1,2))"
    if start:
        where.append(f"{date_expr} >= date(?)")
        params.append(start)
    if end:
        where.append(f"{date_expr} <= date(?)")
        params.append(end)
    if year:
        where.append(f"strftime('%Y', {date_expr}) = ?")
        params.append(year)
    if month:
        where.append(f"strftime('%m', {date_expr}) = ?")
        params.append(month.zfill(2))
    if predio:
        where.append("upper(predio) = upper(?)")
        params.append(predio)
    if modelo:
        where.append("upper(modelo) = upper(?)")
        params.append(modelo)
    if marca:
        where.append(f"upper(trim({brand_expr})) = upper(trim(?))")
        params.append(marca)
    if turno:
        where.append(f"upper(trim({turno_expr})) = upper(trim(?))")
        params.append(turno)
    if search:
        like = f"%{search}%"
        where.append(
            "("
            "upper(coalesce(part_number, '')) LIKE upper(?) OR "
            "upper(coalesce(part_name, '')) LIKE upper(?) OR "
            "upper(coalesce(modelo, '')) LIKE upper(?)"
            ")"
        )
        params.extend([like, like, like])
    clause = f"WHERE {' AND '.join(where)}" if where else ''

    cur.execute(f"SELECT COUNT(*) FROM {table} {clause}", params)
    total = cur.fetchone()[0]

    if tipo == 'retrabalho':
        cur.execute(
            f"""
            SELECT {date_expr} AS dia, COUNT(*) AS qtd
            FROM {table}
            {clause}
            GROUP BY {date_expr}
            ORDER BY dia DESC
            LIMIT 90
            """,
            params,
        )
    else:
        cur.execute(
            f"""
            SELECT {date_expr} AS dia, SUM({selected_inspecao_qty_expr}) AS qtd
            FROM {table}
            {clause}
            GROUP BY {date_expr}
            ORDER BY dia DESC
            LIMIT 90
            """,
            params,
        )
    per_day_rows = cur.fetchall()
    per_day = [{'dia': r[0], 'dia_br': _format_date_br(r[0]), 'qtd': r[1]} for r in per_day_rows]

    # peças por dia
    if tipo == 'retrabalho':
        cur.execute(
            f"""
            SELECT {date_expr} AS dia, SUM(CAST(COALESCE(qtd, '0') AS INTEGER)) AS qtd
            FROM {table}
            {clause}
            GROUP BY {date_expr}
            ORDER BY dia DESC
            LIMIT 90
            """,
            params,
        )
    else:
        cur.execute(
            f"""
            SELECT {date_expr} AS dia, SUM({selected_inspecao_qty_expr}) AS qtd
            FROM {table}
            {clause}
            GROUP BY {date_expr}
            ORDER BY dia DESC
            LIMIT 90
            """,
            params,
        )
    per_day_pcs_rows = cur.fetchall()
    per_day_pcs = [{'dia': r[0], 'dia_br': _format_date_br(r[0]), 'qtd': r[1] or 0} for r in per_day_pcs_rows]

    if tipo == 'retrabalho':
        cur.execute(
            f"""
            SELECT strftime('%Y-%W', {date_expr}) AS semana, COUNT(*) AS qtd
            FROM {table}
            {clause}
            GROUP BY strftime('%Y-%W', {date_expr})
            ORDER BY semana DESC
            LIMIT 12
            """,
            params,
        )
    else:
        cur.execute(
            f"""
            SELECT strftime('%Y-%W', {date_expr}) AS semana, SUM({selected_inspecao_qty_expr}) AS qtd
            FROM {table}
            {clause}
            GROUP BY strftime('%Y-%W', {date_expr})
            ORDER BY semana DESC
            LIMIT 12
            """,
            params,
        )
    per_week_rows = cur.fetchall()
    per_week = [{'semana': r[0], 'semana_br': _format_week_br(r[0]), 'qtd': r[1]} for r in per_week_rows]

    if tipo == 'retrabalho':
        cur.execute(
            f"""
            SELECT part_number, part_name, modelo, {brand_expr} AS marca, SUM(CAST(COALESCE(qtd, '0') AS INTEGER)) AS total
            FROM {table}
            {clause}
            GROUP BY part_number, part_name, modelo, {brand_expr}
            HAVING total > 0
            ORDER BY total DESC
            LIMIT 15
            """,
            params,
        )
        total_pecas_expr = "SUM(CAST(COALESCE(qtd, '0') AS INTEGER))"
        qty_expr = "SUM(CAST(COALESCE(qtd, '0') AS INTEGER))"
    else:
        cur.execute(
            f"""
            SELECT
                part_number,
                part_name,
                modelo,
                {brand_expr} AS marca,
                SUM({selected_inspecao_qty_expr}) AS selected_total,
                SUM(COALESCE(CAST(NULLIF(TRIM(qtd_ok), '') AS INTEGER), 0)) AS qtd_ok_total,
                SUM(COALESCE(CAST(NULLIF(TRIM(qtd_ng), '') AS INTEGER), 0)) AS qtd_ng_total,
                SUM(
                    CASE
                        WHEN NULLIF(TRIM(qtd_ttl), '') IS NOT NULL THEN CAST(NULLIF(TRIM(qtd_ttl), '') AS INTEGER)
                        ELSE COALESCE(CAST(NULLIF(TRIM(qtd_ok), '') AS INTEGER), 0) + COALESCE(CAST(NULLIF(TRIM(qtd_ng), '') AS INTEGER), 0)
                    END
                ) AS qtd_total
            FROM {table}
            {clause}
            GROUP BY part_number, part_name, modelo, {brand_expr}
            HAVING selected_total > 0
            ORDER BY selected_total DESC
            LIMIT 15
            """,
            params,
        )
        total_pecas_expr = f"SUM({selected_inspecao_qty_expr})"
        qty_expr = f"SUM({selected_inspecao_qty_expr})"
    part_rows = cur.fetchall()
    if tipo == 'retrabalho':
        part_counts = [
            {
                'part_number': r[0],
                'part_name': r[1],
                'modelo': r[2] or '',
                'marca': r[3] or '',
                'qtd': r[4],
            }
            for r in part_rows
        ]
    else:
        part_counts = [
            {
                'part_number': r[0],
                'part_name': r[1],
                'modelo': r[2] or '',
                'marca': r[3] or '',
                'qtd': r[4] or 0,
                'qtd_ok': r[5] or 0,
                'qtd_ng': r[6] or 0,
                'qtd_total': r[7] or 0,
            }
            for r in part_rows
        ]

        cur.execute(
            f"""
            WITH grouped AS (
                SELECT
                    COALESCE(part_number, '') AS part_number,
                    COALESCE(part_name, '') AS part_name,
                    COALESCE(modelo, '') AS modelo,
                    COALESCE({brand_expr}, '') AS marca,
                    SUM(COALESCE(CAST(NULLIF(TRIM(qtd_ok), '') AS INTEGER), 0)) AS qtd_ok_total,
                    SUM(COALESCE(CAST(NULLIF(TRIM(qtd_ng), '') AS INTEGER), 0)) AS qtd_ng_total,
                    SUM(
                        CASE
                            WHEN NULLIF(TRIM(qtd_ttl), '') IS NOT NULL THEN CAST(NULLIF(TRIM(qtd_ttl), '') AS INTEGER)
                            ELSE COALESCE(CAST(NULLIF(TRIM(qtd_ok), '') AS INTEGER), 0) + COALESCE(CAST(NULLIF(TRIM(qtd_ng), '') AS INTEGER), 0)
                        END
                    ) AS qtd_total
                FROM {table}
                {clause}
                    GROUP BY part_number, part_name, modelo, {brand_expr}
            )
            SELECT
                part_number,
                part_name,
                modelo,
                marca,
                qtd_ok_total,
                qtd_ng_total,
                qtd_total,
                (qtd_ng_total * 100.0 / qtd_total) AS failure_rate_pct
            FROM grouped
            WHERE qtd_total > 0 AND qtd_ng_total > 0
            ORDER BY failure_rate_pct DESC, qtd_ng_total DESC, qtd_total DESC, part_name ASC
            LIMIT 15
            """,
            params,
        )
        pareto_rows = cur.fetchall()
        inspection_pareto = [
            {
                'part_number': r[0],
                'part_name': r[1],
                'modelo': r[2] or '',
                'marca': r[3] or '',
                'qtd_ok': r[4] or 0,
                'qtd_ng': r[5] or 0,
                'qtd_total': r[6] or 0,
                'failure_rate_pct': round(float(r[7] or 0), 2),
            }
            for r in pareto_rows
        ]

    # pecas por turno
    cur.execute(
        f"""
        SELECT
            COALESCE({turno_expr}, '') AS turno,
            {qty_expr} AS qtd
        FROM {table}
        {clause}
        GROUP BY {turno_expr}
        HAVING turno != '' AND qtd > 0
        ORDER BY
            CASE COALESCE({turno_expr}, '')
                WHEN '1o Turno' THEN 1
                WHEN '2o Turno' THEN 2
                WHEN '3o Turno' THEN 3
                ELSE 99
            END
        """,
        params,
    )
    turno_counts = [
        {
            'turno': r[0],
            'qtd': r[1] or 0,
        }
        for r in cur.fetchall()
    ]

    # detalhes por dia para tooltip (IDs e peças)
    cur.execute(
        f"""
        SELECT {date_expr} AS dia,
               COALESCE(selected_id, '') AS id,
               COALESCE(part_name, '') AS part_name,
               COALESCE(modelo, '') AS modelo,
               COALESCE({brand_expr}, '') AS marca,
               COALESCE({turno_expr}, '') AS turno,
               {qty_expr} AS qtd
        FROM {table}
        {clause}
         GROUP BY {date_expr}, selected_id, part_name, modelo, {brand_expr}, {turno_expr}
        ORDER BY dia DESC
        """,
        params,
    )
    per_day_details_rows = cur.fetchall()
    per_day_details = [
        {'dia': r[0], 'id': r[1], 'part_name': r[2], 'modelo': r[3], 'marca': r[4], 'turno': r[5], 'qtd': r[6] or 0}
        for r in per_day_details_rows
    ]

    # detalhes por semana para tooltip (IDs e peças)
    cur.execute(
        f"""
        SELECT strftime('%Y-%W', {date_expr}) AS semana,
               COALESCE(selected_id, '') AS id,
               COALESCE(part_name, '') AS part_name,
               COALESCE(modelo, '') AS modelo,
               COALESCE({brand_expr}, '') AS marca,
               COALESCE({turno_expr}, '') AS turno,
               {qty_expr} AS qtd
        FROM {table}
        {clause}
         GROUP BY strftime('%Y-%W', {date_expr}), selected_id, part_name, modelo, {brand_expr}, {turno_expr}
        ORDER BY semana DESC
        """,
        params,
    )
    per_week_details_rows = cur.fetchall()
    per_week_details = [
        {
            'semana': r[0],
            'id': r[1],
            'part_name': r[2],
            'modelo': r[3],
            'marca': r[4],
            'turno': r[5],
            'qtd': r[6] or 0,
        }
        for r in per_week_details_rows
    ]

    # total de peças no período
    cur.execute(
        f"""
        SELECT {total_pecas_expr} FROM {table} {clause}
        """,
        params,
    )
    row_total_pecas = cur.fetchone()
    total_pecas = row_total_pecas[0] if row_total_pecas and row_total_pecas[0] is not None else 0

    row_qty_expr = selected_inspecao_qty_expr if tipo == 'inspecao' else "CAST(COALESCE(qtd, '0') AS INTEGER)"

    cur.execute(
        f"""
        SELECT {row_qty_expr} AS qtd,
               COALESCE(tempo, '') AS tempo
        FROM {table}
        {clause}
        """,
        params,
    )
    total_seconds = 0.0
    for qty_value, tempo_value in cur.fetchall() or []:
        total_seconds += max(0, _coerce_number(qty_value)) * max(0.0, _parse_tempo_seconds(tempo_value))
    total_horas = round(total_seconds / 3600, 2)
    total_segundos = int(round(total_seconds))

    cur.execute(
        f"""
        SELECT
            COALESCE(part_number, '') AS part_number,
            COALESCE(part_name, '') AS part_name,
            COALESCE(modelo, '') AS modelo,
            COALESCE({brand_expr}, '') AS marca,
            {row_qty_expr} AS qtd,
            COALESCE(tempo, '') AS tempo
        FROM {table}
        {clause}
        """,
        params,
    )
    horas_por_peca_map = {}
    for part_number_value, part_name_value, modelo_value, marca_value, qty_value, tempo_value in cur.fetchall() or []:
        seconds = max(0, _coerce_number(qty_value)) * max(0.0, _parse_tempo_seconds(tempo_value))
        if seconds <= 0:
            continue
        key = (
            (part_number_value or '').strip(),
            (part_name_value or '').strip(),
            (modelo_value or '').strip(),
            (marca_value or '').strip(),
        )
        current = horas_por_peca_map.setdefault(
            key,
            {
                'part_number': key[0],
                'part_name': key[1],
                'modelo': key[2],
                'marca': key[3],
                'segundos': 0,
            },
        )
        current['segundos'] += seconds
    horas_por_peca = sorted(
        (
            {
                **item,
                'segundos': int(round(item['segundos'])),
                'horas': round(item['segundos'] / 3600, 2),
            }
            for item in horas_por_peca_map.values()
        ),
        key=lambda item: item['segundos'],
        reverse=True,
    )[:15]

    # totais do dia (data local)
    today_where = []
    today_params = []
    if predio:
        today_where.append("upper(predio)=upper(?)")
        today_params.append(predio)
    if modelo:
        today_where.append("upper(modelo)=upper(?)")
        today_params.append(modelo)
    if marca:
        today_where.append(f"upper(trim({brand_expr}))=upper(trim(?))")
        today_params.append(marca)
    if turno:
        today_where.append(f"upper(trim({turno_expr}))=upper(trim(?))")
        today_params.append(turno)
    if search:
        like = f"%{search}%"
        today_where.append(
            "("
            "upper(coalesce(part_number, '')) LIKE upper(?) OR "
            "upper(coalesce(part_name, '')) LIKE upper(?) OR "
            "upper(coalesce(modelo, '')) LIKE upper(?)"
            ")"
        )
        today_params.extend([like, like, like])
    today_clause = (" AND " + " AND ".join(today_where)) if today_where else ''

    cur.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {date_expr} = date('now','localtime'){today_clause}",
        today_params,
    )
    total_dia_row = cur.fetchone()
    total_dia = total_dia_row[0] if total_dia_row else 0

    cur.execute(
        f"SELECT {total_pecas_expr} FROM {table} WHERE {date_expr} = date('now','localtime'){today_clause}",
        today_params,
    )
    total_pecas_dia_row = cur.fetchone()
    total_pecas_dia = total_pecas_dia_row[0] if total_pecas_dia_row and total_pecas_dia_row[0] is not None else 0

    # último dia (registros)
    cur.execute(f"SELECT {date_expr} AS dia, COUNT(*) FROM {table} {clause} GROUP BY {date_expr} ORDER BY dia DESC LIMIT 1", params)
    last_day_row = cur.fetchone()
    last_day = {'dia': last_day_row[0], 'dia_br': _format_date_br(last_day_row[0]), 'qtd': last_day_row[1]} if last_day_row else None

    # último dia (peças)
    cur.execute(
        f"""
        SELECT {date_expr} AS dia,
               {total_pecas_expr}
        FROM {table}
        {clause}
        GROUP BY {date_expr}
        ORDER BY dia DESC
        LIMIT 1
        """,
        params,
    )
    last_day_pcs_row = cur.fetchone()
    last_day_pcs = {'dia': last_day_pcs_row[0], 'dia_br': _format_date_br(last_day_pcs_row[0]), 'qtd': last_day_pcs_row[1]} if last_day_pcs_row else None

    avg_daily = round(total / len(per_day), 2) if per_day else 0

    # lista de prédios disponíveis (não filtra pelo período para manter lista completa)
    cur.execute(
        f"""
        SELECT DISTINCT predio FROM {table}
        WHERE predio IS NOT NULL AND TRIM(predio) != ''
        ORDER BY predio
        """
    )
    predios = [r[0] for r in cur.fetchall()]

    cur.execute(
        f"""
        SELECT marca
        FROM (
            SELECT DISTINCT {brand_expr} AS marca
            FROM {table}
            {clause}
        )
        WHERE TRIM(COALESCE(marca, '')) != ''
        ORDER BY
            CASE UPPER(marca)
                WHEN 'CHERY' THEN 1
                WHEN 'CHANGAN' THEN 2
                WHEN 'NACIONAL' THEN 3
                ELSE 99
            END,
            marca
        """,
        params,
    )
    brands = [r[0] for r in cur.fetchall()]

    cur.execute(
        f"""
        SELECT DISTINCT strftime('%Y', {date_expr}) AS ano
        FROM {table}
        WHERE {date_expr} IS NOT NULL
        ORDER BY ano DESC
        """
    )
    years = [r[0] for r in cur.fetchall() if r and r[0]]

    recent_qty = "COALESCE(CAST(NULLIF(TRIM(qtd), '') AS INTEGER), 0)" if tipo == 'retrabalho' else selected_inspecao_qty_expr
    cur.execute(
        f"""
        SELECT data,
               COALESCE(selected_id, ''),
               COALESCE(part_number, ''),
               COALESCE(part_name, ''),
               COALESCE(modelo, ''),
               COALESCE(predio, ''),
               COALESCE({turno_expr}, ''),
               {recent_qty},
               COALESCE(tempo, '')
        FROM {table}
        {clause}
        ORDER BY {date_expr} DESC, id DESC
        LIMIT 40
        """,
        params,
    )
    recent_rows = [
        {
            'data': row[0], 'id': row[1], 'part_number': row[2],
            'part_name': row[3], 'modelo': row[4], 'predio': row[5],
            'turno': row[6], 'qtd': row[7] or 0, 'tempo': row[8],
        }
        for row in cur.fetchall()
    ]

    return {
        'tipo': tipo,
        'selected_qty_field': qtd_field if qtd_field in {'qtd_ok', 'qtd_ng', 'qtd_ttl'} else '',
        'chart_unit_label': selected_inspecao_qty_label if tipo == 'inspecao' else 'Registros',
        'total': total,
        'total_pecas': total_pecas,
        'total_horas': total_horas,
        'total_segundos': total_segundos,
        'total_dia': total_dia,
        'total_pecas_dia': total_pecas_dia,
        'per_day': per_day,
        'per_day_pcs': per_day_pcs,
        'per_week': per_week,
        'per_day_details': per_day_details,
        'per_week_details': per_week_details,
        'last_day': last_day,
        'last_day_pcs': last_day_pcs,
        'avg_daily': avg_daily,
        'part_counts': part_counts,
        'turno_counts': turno_counts,
        'horas_por_peca': horas_por_peca,
        'inspection_pareto': inspection_pareto,
        'recent_rows': recent_rows,
        'predios': predios,
        'brands': brands,
        'years': years,
        'turnos': ['1o Turno', '2o Turno', '3o Turno'],
    }


def _build_dashboard_where(
    start: str,
    end: str,
    predio: str,
    modelo: str,
    marca: str,
    turno: str,
    search: str,
    month: str,
    year: str,
) -> tuple[str, list, str, str, str]:
    date_expr = "date(substr(data,7,4)||'-'||substr(data,4,2)||'-'||substr(data,1,2))"
    brand_expr = _normalized_brand_expr()
    turno_expr = _turno_expr()
    where = []
    params = []

    if start:
        where.append(f"{date_expr} >= date(?)")
        params.append(start)
    if end:
        where.append(f"{date_expr} <= date(?)")
        params.append(end)
    if year:
        where.append(f"strftime('%Y', {date_expr}) = ?")
        params.append(year)
    if month:
        where.append(f"strftime('%m', {date_expr}) = ?")
        params.append(month.zfill(2))
    if predio:
        where.append("upper(predio) = upper(?)")
        params.append(predio)
    if modelo:
        where.append("upper(modelo) = upper(?)")
        params.append(modelo)
    if marca:
        where.append(f"upper(trim({brand_expr})) = upper(trim(?))")
        params.append(marca)
    if turno:
        where.append(f"upper(trim({turno_expr})) = upper(trim(?))")
        params.append(turno)
    if search:
        like = f"%{search}%"
        where.append(
            "("
            "upper(coalesce(part_number, '')) LIKE upper(?) OR "
            "upper(coalesce(part_name, '')) LIKE upper(?) OR "
            "upper(coalesce(modelo, '')) LIKE upper(?)"
            ")"
        )
        params.extend([like, like, like])

    clause = f"WHERE {' AND '.join(where)}" if where else ''
    return clause, params, date_expr, brand_expr, turno_expr


def _collect_export_rows(
    tipo: str,
    start: str,
    end: str,
    predio: str,
    modelo: str,
    marca: str,
    turno: str,
    search: str,
    qtd_field: str,
    month: str,
    year: str,
) -> list[dict]:
    table = 'bd_inputdados_retrabalho' if tipo == 'retrabalho' else 'bd_inputdados_inspecao'
    selected_inspecao_qty_expr = _build_inspecao_qty_expr(qtd_field)
    clause, params, date_expr, brand_expr, turno_expr = _build_dashboard_where(
        start, end, predio, modelo, marca, turno, search, month, year
    )
    conn = get_conn('sqe')
    conn.row_factory = None
    try:
        cur = conn.cursor()
        if tipo == 'retrabalho':
            cur.execute(
                f"""
                SELECT
                    {date_expr} AS data_iso,
                    data,
                    COALESCE({turno_expr}, '') AS turno,
                    COALESCE(selected_id, '') AS selected_id,
                    COALESCE(part_number, '') AS part_number,
                    COALESCE(part_name, '') AS part_name,
                    COALESCE(modelo, '') AS modelo,
                    COALESCE({brand_expr}, '') AS marca,
                    COALESCE(qtd, '') AS qtd,
                    COALESCE(tempo, '') AS tempo,
                    COALESCE(prob, '') AS prob,
                    COALESCE(code, '') AS code,
                    COALESCE(colaborador, '') AS colaborador,
                    COALESCE(lote, '') AS lote,
                    COALESCE(lote_case, '') AS lote_case,
                    COALESCE(predio, '') AS predio
                FROM {table}
                {clause}
                ORDER BY {date_expr} DESC, id DESC
                """,
                params,
            )
        else:
            cur.execute(
                f"""
                SELECT
                    {date_expr} AS data_iso,
                    data,
                    COALESCE({turno_expr}, '') AS turno,
                    COALESCE(selected_id, '') AS selected_id,
                    COALESCE(part_number, '') AS part_number,
                    COALESCE(part_name, '') AS part_name,
                    COALESCE(modelo, '') AS modelo,
                    COALESCE({brand_expr}, '') AS marca,
                    COALESCE(qtd_ok, '') AS qtd_ok,
                    COALESCE(qtd_ng, '') AS qtd_ng,
                    COALESCE(qtd_ttl, '') AS qtd_ttl,
                    {selected_inspecao_qty_expr} AS qtd_selecionada,
                    COALESCE(tempo, '') AS tempo,
                    COALESCE(prob, '') AS prob,
                    COALESCE(code, '') AS code,
                    COALESCE(colaborador, '') AS colaborador,
                    COALESCE(lote, '') AS lote,
                    COALESCE(lote_case, '') AS lote_case,
                    COALESCE(predio, '') AS predio
                FROM {table}
                {clause}
                ORDER BY {date_expr} DESC, id DESC
                """,
                params,
            )
        cols = [c[0] for c in cur.description]
        rows = [dict(zip(cols, row)) for row in cur.fetchall() or []]
    finally:
        conn.close()

    for index, row in enumerate(rows, start=1):
        row['seq'] = index
    return rows


def _build_controle_atividades_workbook(tipo: str, rows: list[dict]) -> BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = 'Controle Atividades'

    if tipo == 'retrabalho':
        headers = ['Seq', 'ID', 'Data', 'Turno', 'Part Number', 'Peca', 'Modelo', 'Marca', 'Qtd', 'Tempo', 'Problema', 'Codigo', 'Colaborador', 'Lote', 'Case', 'Predio']
        ws.append(headers)
        for row in rows:
            excel_date = _coerce_export_date(row.get('data'))
            excel_qtd = _coerce_export_number(row.get('qtd'))
            excel_tempo = _coerce_export_duration(row.get('tempo'))
            ws.append([
                row.get('seq'),
                row.get('selected_id'),
                excel_date if excel_date is not None else row.get('data'),
                row.get('turno'),
                row.get('part_number'),
                row.get('part_name'),
                row.get('modelo'),
                row.get('marca'),
                excel_qtd if excel_qtd is not None else row.get('qtd'),
                excel_tempo if excel_tempo is not None else row.get('tempo'),
                row.get('prob'),
                row.get('code'),
                row.get('colaborador'),
                row.get('lote'),
                row.get('lote_case'),
                row.get('predio'),
            ])
            _format_export_row(ws, ws.max_row, date_col=3, number_cols=[9], duration_col=10)
    else:
        headers = ['Seq', 'ID', 'Data', 'Turno', 'Part Number', 'Peca', 'Modelo', 'Marca', 'Qtd OK', 'Qtd NG', 'Qtd TTL', 'Qtd Selecionada', 'Tempo', 'Problema', 'Codigo', 'Colaborador', 'Lote', 'Case', 'Predio']
        ws.append(headers)
        for row in rows:
            excel_date = _coerce_export_date(row.get('data'))
            excel_tempo = _coerce_export_duration(row.get('tempo'))
            ws.append([
                row.get('seq'),
                row.get('selected_id'),
                excel_date if excel_date is not None else row.get('data'),
                row.get('turno'),
                row.get('part_number'),
                row.get('part_name'),
                row.get('modelo'),
                row.get('marca'),
                _coerce_export_number_or_raw(row.get('qtd_ok')),
                _coerce_export_number_or_raw(row.get('qtd_ng')),
                _coerce_export_number_or_raw(row.get('qtd_ttl')),
                _coerce_export_number_or_raw(row.get('qtd_selecionada')),
                excel_tempo if excel_tempo is not None else row.get('tempo'),
                row.get('prob'),
                row.get('code'),
                row.get('colaborador'),
                row.get('lote'),
                row.get('lote_case'),
                row.get('predio'),
            ])
            _format_export_row(ws, ws.max_row, date_col=3, number_cols=[9, 10, 11, 12], duration_col=13)

    for cell in ws[1]:
        cell.style = 'Headline 4'
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def _format_export_row(ws, row_index: int, date_col: int, number_cols: list[int], duration_col: int) -> None:
    ws.cell(row=row_index, column=date_col).number_format = 'dd/mm/yyyy'
    for column in number_cols:
        ws.cell(row=row_index, column=column).number_format = '0.##'
    ws.cell(row=row_index, column=duration_col).number_format = '[h]:mm:ss'


def _coerce_export_number(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    raw = str(value).strip()
    if not raw:
        return None
    try:
        parsed = float(raw.replace(',', '.'))
    except Exception:
        return None
    return int(parsed) if parsed.is_integer() else parsed


def _coerce_export_number_or_raw(value):
    parsed = _coerce_export_number(value)
    return parsed if parsed is not None else value


def _coerce_export_date(value):
    raw = str(value or '').strip()
    if not raw:
        return None
    for fmt in ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw, fmt).date()
        except Exception:
            continue
    return None


def _coerce_export_duration(value):
    seconds = _parse_tempo_seconds(value)
    if seconds <= 0:
        return None
    return seconds / 86400


def ensure_tables():
    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bd_inputdados_retrabalho (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT,
            part_number TEXT,
            part_name TEXT,
            modelo TEXT,
            marca TEXT,
            qtd TEXT,
            prob TEXT,
            tempo TEXT,
            code TEXT,
            colaborador TEXT,
            lote TEXT,
            lote_case TEXT,
            predio TEXT,
            selected_id TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bd_inputdados_inspecao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data TEXT,
            part_number TEXT,
            part_name TEXT,
            modelo TEXT,
            marca TEXT,
            qtd_ok TEXT,
            qtd_ng TEXT,
            qtd_ttl TEXT,
            tempo TEXT,
            prob TEXT,
            code TEXT,
            colaborador TEXT,
            lote TEXT,
            lote_case TEXT,
            predio TEXT,
            selected_id TEXT
        )
        """
    )
    _ensure_column(cur, 'bd_inputdados_retrabalho', 'modelo', 'TEXT')
    _ensure_column(cur, 'bd_inputdados_inspecao', 'modelo', 'TEXT')
    _ensure_column(cur, 'bd_inputdados_retrabalho', 'marca', 'TEXT')
    _ensure_column(cur, 'bd_inputdados_inspecao', 'marca', 'TEXT')
    conn.commit()
    _migrate_dates(conn, 'bd_inputdados_retrabalho')
    _migrate_dates(conn, 'bd_inputdados_inspecao')


def _ensure_column(cur, table: str, column: str, col_type: str) -> None:
    cur.execute(f"PRAGMA table_info({table})")
    cols = {row[1] for row in cur.fetchall()}
    if column not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def _build_inspecao_qty_expr(qtd_field: str) -> str:
    normalized = (qtd_field or '').strip().lower()
    field_map = {
        'qtd_ok': "COALESCE(CAST(NULLIF(TRIM(qtd_ok), '') AS INTEGER), 0)",
        'qtd_ng': "COALESCE(CAST(NULLIF(TRIM(qtd_ng), '') AS INTEGER), 0)",
        'qtd_ttl': "COALESCE(CAST(NULLIF(TRIM(qtd_ttl), '') AS INTEGER), 0)",
    }
    if normalized in field_map:
        return field_map[normalized]
    return (
        "CASE "
        "WHEN (qtd_ttl IS NOT NULL AND qtd_ttl != '') THEN CAST(qtd_ttl AS INTEGER) "
        "ELSE CAST(COALESCE(qtd_ok, '0') AS INTEGER) + CAST(COALESCE(qtd_ng, '0') AS INTEGER) "
        "END"
    )


def _build_inspecao_qty_label(qtd_field: str) -> str:
    label_map = {
        'qtd_ok': 'QTD OK',
        'qtd_ng': 'QTD NG',
        'qtd_ttl': 'QTD TTL',
    }
    return label_map.get((qtd_field or '').strip().lower(), 'Quantidade')


def _coerce_number(value) -> float:
    try:
        return float(str(value or 0).strip().replace(',', '.'))
    except Exception:
        return 0.0


def _parse_tempo_seconds(value) -> float:
    raw = str(value or '').strip()
    if not raw:
        return 0.0
    normalized = raw.replace(',', '.')
    try:
        number = float(normalized)
        if number <= 0:
            return 0.0
        if number < 1:
            return number * 24 * 3600
        return number
    except Exception:
        pass
    parts = raw.split(':')
    try:
        if len(parts) == 3:
            hours = float(parts[0] or 0)
            minutes = float(parts[1] or 0)
            seconds = float(parts[2].replace(',', '.') or 0)
            return hours * 3600 + minutes * 60 + seconds
        if len(parts) == 2:
            minutes = float(parts[0] or 0)
            seconds = float(parts[1].replace(',', '.') or 0)
            return minutes * 60 + seconds
    except Exception:
        return 0.0
    return 0.0


def _format_date_br(value: str) -> str:
    if not value:
        return ''
    v = value.strip()
    try:
        from datetime import datetime

        if ' ' in v:
            dt = datetime.strptime(v, '%Y-%m-%d %H:%M:%S')
            return dt.strftime('%d/%m/%Y %H:%M')
        dt = datetime.strptime(v, '%Y-%m-%d')
        return dt.strftime('%d/%m/%Y')
    except Exception:
        return v


def _format_week_br(week_code: str) -> str:
    # week_code format: YYYY-WW
    if not week_code or '-' not in week_code:
        return week_code or ''
    try:
        year, week = week_code.split('-')
        return f"Sem {week}/{year}"
    except Exception:
        return week_code


def _convert_iso_to_br(val: str) -> str:
    if not val:
        return ''
    s = str(val).strip()
    if '/' in s:
        return s
    try:
        from datetime import datetime

        dt = datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%d/%m/%Y %H:%M')
    except Exception:
        pass
    try:
        from datetime import datetime

        dt = datetime.strptime(s, '%Y-%m-%d')
        return dt.strftime('%d/%m/%Y')
    except Exception:
        return s


def _migrate_dates(conn, table: str) -> None:
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id, data FROM {table} WHERE data IS NOT NULL")
        rows = cur.fetchall()
        updates = []
        for rid, data in rows:
            new_val = _convert_iso_to_br(data)
            if new_val != data:
                updates.append((new_val, rid))
        if updates:
            cur.executemany(f"UPDATE {table} SET data = ? WHERE id = ?", updates)
            conn.commit()
    except Exception:
        pass
