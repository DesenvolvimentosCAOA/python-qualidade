from io import BytesIO
from datetime import datetime

from flask import render_template, jsonify, request, send_file
from flask import session
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.routes.sqe.registros.lancamento import _current_colaborador, _current_timestamp_br
from app.routes.banco_dados.job_carros_model import (
    JOB_COLUMNS,
    get_job_process_availability,
    list_version_tables,
    resolve_job_row_identity,
)
from app.routes.sqe.registros.turnos import turno_from_datetime_text


MODEL_TABLE_PREFIX = {
    'changan': {
        's202': 'job_changan_s202_',
        'c928': 'job_changan_c928_',
        'c655': 'job_changan_c655_',
    },
    'chery': {
        'tiggo5': 'job_chery_tiggo5_',
        'tiggo7': 'job_chery_tiggo7_',
        'tiggo8': 'job_chery_tiggo8_',
    },
}

NC_JOB_TABLE = {
    'changan': 'job_nc_changan',
    'chery': 'job_nc_chery',
}


def _job_identity_key(value: object) -> str:
    return ''.join(char for char in str(value or '').strip().lower() if char.isalnum())


def _matching_nc_job_rows(cur, marca: str, modelo: str, versao: str) -> list[dict]:
    table_name = NC_JOB_TABLE.get(marca)
    if not table_name:
        return []

    cur.execute(f'SELECT {", ".join(JOB_COLUMNS)} FROM "{table_name}"')
    expected_model = _job_identity_key(modelo)
    expected_versions = {
        _job_identity_key(versao),
        _job_identity_key(f'{modelo} {versao}'),
    }

    items = []
    for row in cur.fetchall():
        item = resolve_job_row_identity(dict(row), table_name=table_name)
        if _job_identity_key(item.get('marca')) != _job_identity_key(marca):
            continue
        if _job_identity_key(item.get('carro')) != expected_model:
            continue
        if _job_identity_key(item.get('versao')) not in expected_versions:
            continue
        items.append(item)
    return items


@bp.route('/sqe/registros/amostrais')
@login_required
def sq_registros_amostrais():
    ensure_amostrais_table()
    return render_template('sqe/registros/amostrais.html', system_name='sqe')


@bp.route('/sqe/registros/amostrais/registros')
@login_required
def sq_registros_amostrais_registros():
    ensure_amostrais_table()
    return render_template('sqe/registros/amostrais_registros.html', system_name='sqe')


@bp.route('/sqe/dashboards/amostrais-kpis')
@login_required
def sq_dashboards_amostrais_kpis():
    ensure_amostrais_table()
    return render_template('dashboards/sqe/amostrais_kpis.html', system_name='dashboards')


@bp.delete('/sqe/registros/amostrais/<int:row_id>')
@login_required
def sq_registros_amostrais_delete(row_id: int):
    if not _is_admin():
        return jsonify({'ok': False, 'error': 'Acesso negado'}), 403
    try:
        ensure_amostrais_table()
        conn = get_conn('sqe')
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_atividades_amostrais WHERE id = ?", (row_id,))
        conn.commit()
        return jsonify({'ok': True, 'deleted': cur.rowcount})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/amostrais/data')
@login_required
def sq_registros_amostrais_data():
    try:
        ensure_amostrais_table()
        items = _fetch_amostrais()
        return jsonify({'ok': True, 'items': items})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/amostrais/exportar')
@login_required
def sq_registros_amostrais_export():
    try:
        ensure_amostrais_table()
        items = _filter_amostrais(_fetch_amostrais(), request.args)
        output = _build_amostrais_workbook(items)
        filename = f'amostrais_registros_{datetime.now():%Y%m%d_%H%M%S}.xlsx'
        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/amostrais/job_versoes')
@login_required
def sq_registros_amostrais_job_versoes():
    marca = _normalize_brand_key(request.args.get('marca', ''))
    modelo = _normalize_model_key(request.args.get('modelo', ''))
    prefix = _resolve_job_prefix(marca, modelo)
    if not prefix:
        return jsonify({'ok': True, 'items': []})

    allowed = set(list_version_tables())
    version_process = {
        str(version.get('table_name') or ''): version
        for brand in (get_job_process_availability().get('brands') or [])
        for car in (brand.get('cars') or [])
        for version in (car.get('versions') or [])
    }
    table_names = sorted([name for name in allowed if name.startswith(prefix)])
    items = [
        {
            'key': name[len(prefix):],
            'label': name[len(prefix):].replace('_', ' '),
            'status': (version_process.get(name) or {}).get('status', 'producao'),
            'status_label': (version_process.get(name) or {}).get('status_label', 'Produção'),
        }
        for name in table_names
        if name[len(prefix):]
    ]
    return jsonify({'ok': True, 'items': items})


@bp.get('/sqe/registros/amostrais/job_pecas')
@login_required
def sq_registros_amostrais_job_pecas():
    marca = _normalize_brand_key(request.args.get('marca', ''))
    modelo = _normalize_model_key(request.args.get('modelo', ''))
    versao = (request.args.get('versao') or '').strip()
    prefix = _resolve_job_prefix(marca, modelo)
    if not prefix or not versao:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos'}), 400

    table_name = f'{prefix}{versao}'
    allowed = set(list_version_tables())
    if table_name not in allowed:
        return jsonify({'ok': False, 'error': 'Tabela da versão não encontrada'}), 404

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT
                seq, data_it, predio, aps, titulo_op, part_number,
                part_name_eng, part_name, versao, estacao, lado,
                grupo_envio, range, qtd_carro, imagem_url, grau_peca
            FROM "{table_name}"
            '''
        )
        rows = [dict(row) for row in cur.fetchall()]
        nc_rows = _matching_nc_job_rows(cur, marca, modelo, versao)
    finally:
        conn.close()

    items = rows
    known_part_numbers = {
        _job_identity_key(item.get('part_number'))
        for item in items
        if _job_identity_key(item.get('part_number'))
    }
    for item in nc_rows:
        part_number_key = _job_identity_key(item.get('part_number'))
        if part_number_key and part_number_key in known_part_numbers:
            continue
        items.append({column: item.get(column) for column in JOB_COLUMNS})
        if part_number_key:
            known_part_numbers.add(part_number_key)

    # PN do Job Allotment Nacional: lote livre (sem regra de lote por marca) no lançamento amostral.
    try:
        from app.routes.nacionais.banco_dados import get_nacionais_part_numbers

        nacionais = get_nacionais_part_numbers([item.get('part_number') for item in items])
    except Exception:
        nacionais = set()
    for item in items:
        item['is_nacional'] = str(item.get('part_number') or '').strip().upper() in nacionais

    return jsonify({'ok': True, 'items': items, 'table': table_name})


@bp.post('/sqe/registros/amostrais')
@login_required
def sq_registros_amostrais_create():
    try:
        ensure_amostrais_table()
        payload = request.get_json(silent=True) or {}
        data = _current_timestamp_br()
        colaborador = _current_colaborador()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        predio = (payload.get('predio') or '').strip()
        qtd = str(payload.get('qtd') if payload.get('qtd') is not None else '').strip()
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        qtd_ng = str(payload.get('qtd_ng') if payload.get('qtd_ng') is not None else '').strip()
        problema = (payload.get('problema') or '').strip()
        tipo = (payload.get('tipo') or 'Amostral').strip()

        required = [
            ('part_number', part_number),
            ('part_name', part_name),
            ('predio', predio),
        ]
        for field, value in required:
            if not value:
                return jsonify({'ok': False, 'error': f'Campo obrigatório: {field}'}), 400

        try:
            qtd_value = int(qtd or 0)
            qtd_ng_value = int(qtd_ng or 0)
        except (TypeError, ValueError):
            return jsonify({
                'ok': False,
                'error': 'Quantidade e QTD NG devem ser numeros inteiros.',
            }), 400
        if qtd_value < 0 or qtd_ng_value < 0:
            return jsonify({
                'ok': False,
                'error': 'Quantidade e QTD NG nao podem ser negativas.',
            }), 400
        if qtd_value == 0 and qtd_ng_value == 0:
            return jsonify({
                'ok': False,
                'error': 'Informe uma quantidade ou uma QTD NG maior que zero.',
            }), 400
        qtd = str(qtd_value)
        qtd_ng = str(qtd_ng_value)
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO bd_atividades_amostrais
                    (data, part_number, part_name, predio, qtd, lote, lote_case, qtd_ng, problema, tipo, colaborador)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data,
                    part_number,
                    part_name,
                    predio,
                    qtd,
                    lote,
                    lote_case,
                    qtd_ng,
                    problema,
                    tipo,
                    colaborador,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return jsonify({'ok': True, 'id': cur.lastrowid})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


def _fetch_amostrais():
    conn = get_conn('sqe')
    conn.row_factory = None
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            id,
            data,
            part_number,
            part_name,
            predio,
            qtd,
            lote,
            lote_case,
            qtd_ng,
            problema,
            tipo,
            colaborador
        FROM bd_atividades_amostrais
        ORDER BY id DESC
        """
    )
    rows = cur.fetchall()
    cols = [c[0] for c in cur.description]
    items = [dict(zip(cols, r)) for r in rows]
    for idx, item in enumerate(items, start=1):
        item['seq'] = idx
        item['data_br'] = _format_date_br(item.get('data'))
        item['turno'] = turno_from_datetime_text(item.get('data'))
    return items


def _filter_amostrais(items, args):
    search = str(args.get('search') or '').strip().casefold()
    predio = str(args.get('predio') or '').strip().casefold()
    turno = str(args.get('turno') or '').strip().casefold()
    tipo = str(args.get('tipo') or '').strip().casefold()
    date_start = str(args.get('date_start') or '').strip()
    date_end = str(args.get('date_end') or '').strip()

    def trabalho(item):
        raw = str(item.get('tipo') or item.get('trabalho') or '').strip()
        key = raw.casefold()
        if not key or key == 'amostral' or 'inspe' in key:
            return 'Inspeção'
        if 'retrabalho' in key:
            return 'Retrabalho'
        return raw or 'Inspeção'

    filtered = []
    for item in items or []:
        if predio and str(item.get('predio') or '').strip().casefold() != predio:
            continue
        if turno and str(item.get('turno') or '').strip().casefold() != turno:
            continue
        if tipo and trabalho(item).casefold() != tipo:
            continue
        date_key = _date_key(item.get('data_br') or item.get('data'))
        if date_start and (not date_key or date_key < date_start):
            continue
        if date_end and (not date_key or date_key > date_end):
            continue
        if search:
            searchable = (
                item.get('part_number'), item.get('part_name'), item.get('predio'),
                item.get('lote'), item.get('lote_case'), item.get('tipo'),
                item.get('turno'), item.get('colaborador'), item.get('problema'),
            )
            if not any(search in str(value or '').casefold() for value in searchable):
                continue
        exported = dict(item)
        exported['trabalho_label'] = trabalho(item)
        filtered.append(exported)
    return filtered


def _date_key(value):
    raw = str(value or '').strip()
    for pattern in ('%d/%m/%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw[:10], pattern).strftime('%Y-%m-%d')
        except ValueError:
            continue
    return ''


def _excel_text(value):
    text = str(value if value is not None else '')
    return f"'{text}" if text.startswith(('=', '+', '-', '@')) else text


def _excel_number(value):
    try:
        return int(str(value or '0').strip())
    except (TypeError, ValueError):
        return 0


def _build_amostrais_workbook(items):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Registros Amostrais'
    headers = [
        '#', 'Trabalho', 'Data', 'Turno', 'Part Number', 'Peça', 'Prédio',
        'Qtd', 'Qtd NG', 'Lote', 'Case', 'Problema', 'Tipo', 'Colaborador',
    ]
    worksheet.append(headers)

    for index, item in enumerate(items or [], start=1):
        worksheet.append([
            index,
            _excel_text(item.get('trabalho_label') or item.get('tipo') or 'Inspeção'),
            _excel_text(item.get('data_br') or _format_date_br(item.get('data'))),
            _excel_text(item.get('turno')),
            _excel_text(item.get('part_number')),
            _excel_text(item.get('part_name')),
            _excel_text(item.get('predio')),
            _excel_number(item.get('qtd')),
            _excel_number(item.get('qtd_ng')),
            _excel_text(item.get('lote')),
            _excel_text(item.get('lote_case')),
            _excel_text(item.get('problema')),
            _excel_text(item.get('tipo')),
            _excel_text(item.get('colaborador')),
        ])

    header_fill = PatternFill('solid', fgColor='17365D')
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(vertical='center')
    worksheet.freeze_panes = 'A2'
    worksheet.auto_filter.ref = worksheet.dimensions
    worksheet.row_dimensions[1].height = 24
    widths = [8, 15, 20, 13, 20, 32, 18, 10, 10, 18, 18, 38, 16, 24]
    for index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(index)].width = width
    for row in worksheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=cell.column in (6, 12, 14))
    if items:
        table = Table(displayName='TabelaRegistrosAmostrais', ref=worksheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name='TableStyleMedium2', showFirstColumn=False,
            showLastColumn=False, showRowStripes=True, showColumnStripes=False,
        )
        worksheet.add_table(table)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def _format_date_br(value: str) -> str:
    if not value:
        return ''
    v = value.strip()
    try:
        if ' ' in v:
            from datetime import datetime

            dt = datetime.strptime(v, '%Y-%m-%d %H:%M:%S')
            return dt.strftime('%d/%m/%Y %H:%M')
        else:
            from datetime import datetime

            dt = datetime.strptime(v, '%Y-%m-%d')
            return dt.strftime('%d/%m/%Y')
    except Exception:
        return v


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


def _migrate_dates(conn) -> None:
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, data FROM bd_atividades_amostrais WHERE data IS NOT NULL")
        rows = cur.fetchall()
        updates = []
        for rid, data in rows:
            new_val = _convert_iso_to_br(data)
            if new_val != data:
                updates.append((new_val, rid))
        if updates:
            cur.executemany("UPDATE bd_atividades_amostrais SET data = ? WHERE id = ?", updates)
            conn.commit()
    except Exception:
        pass


def ensure_amostrais_table():
    init_sqe()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_atividades_amostrais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                predio TEXT,
                qtd TEXT,
                lote TEXT,
                lote_case TEXT,
                qtd_ng TEXT,
                problema TEXT,
                tipo TEXT,
                colaborador TEXT
            )
            """
        )
        _ensure_columns(conn)
        conn.commit()
        _migrate_dates(conn)
    finally:
        conn.close()


def _ensure_columns(conn) -> None:
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(bd_atividades_amostrais)")
    cols = {row[1] for row in cur.fetchall()}
    expected = [
        ('qtd_ng', 'TEXT'),
        ('problema', 'TEXT'),
    ]
    for col, col_type in expected:
        if col not in cols:
            cur.execute(f"ALTER TABLE bd_atividades_amostrais ADD COLUMN {col} {col_type}")
    conn.commit()


# Garante tabela ao importar
ensure_amostrais_table()


def _is_admin() -> bool:
    return session.get('perfil') == 'Administrador' or session.get('username') == '0000000'


def _normalize_brand_key(value: str) -> str:
    v = (value or '').strip().lower()
    if 'changan' in v:
        return 'changan'
    if 'chery' in v:
        return 'chery'
    return ''


def _normalize_model_key(value: str) -> str:
    v = (value or '').strip().lower().replace(' ', '')
    if v in ('s202', 'c928', 'c655'):
        return v
    if v in ('tiggo5', 'tiggo7', 'tiggo8'):
        return v
    if v == 'tiggo05':
        return 'tiggo5'
    if v == 'tiggo07':
        return 'tiggo7'
    if v == 'tiggo08':
        return 'tiggo8'
    return ''


def _resolve_job_prefix(brand_key: str, model_key: str) -> str:
    return MODEL_TABLE_PREFIX.get(brand_key, {}).get(model_key, '')
