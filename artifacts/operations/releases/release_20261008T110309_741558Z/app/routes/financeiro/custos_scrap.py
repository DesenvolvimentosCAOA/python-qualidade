from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
from typing import Any

from flask import jsonify, render_template, request, send_file, session
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp


SYSTEM_KEY = 'financeiro'
MENU_NAME = 'Custos - Não Qualidade'
PAGE_NAME = 'Custos - Scrap'
SCRAP_TABLE = 'financeiro_scrap_items'
SETTINGS_TABLE = 'financeiro_scrap_settings'
DEFAULT_BRANCH = '2010022001'
DEFAULT_COST_CENTER = '33640177MA'
BRANDS = ('CHERY', 'CHANGAN')
EXPORT_COLUMNS = (
    'Filial', 'Data', 'Modo', 'Part Number', 'Part Name', 'Modelo', 'Quantidade', 'BQRC', 'DMS',
    'Preço Unitário', 'Valor Total', 'Centro de Custo', 'Aliq_IPI', 'IPI', 'Aliq_ICMS',
    'ICMS', 'Aliq_Cofins', 'Aliq_PIS', 'PIS', 'COFINS', 'Custo Taxas',
)


def _clean(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _key(value: Any) -> str:
    return ''.join(_clean(value).upper().split())


def _number(value: Any, field_name: str = 'Valor') -> float:
    if value is None or _clean(value) == '':
        return 0.0
    if isinstance(value, (int, float)):
        parsed = float(value)
    else:
        raw = _clean(value).replace('R$', '').replace('US$', '').replace('%', '').replace(' ', '')
        if ',' in raw and '.' in raw:
            if raw.rfind(',') > raw.rfind('.'):
                raw = raw.replace('.', '').replace(',', '.')
            else:
                raw = raw.replace(',', '')
        elif ',' in raw:
            raw = raw.replace(',', '.')
        try:
            parsed = float(raw)
        except ValueError:
            raise ValueError(f'{field_name} inválido.') from None
    if parsed < 0 or parsed > 1_000_000_000:
        raise ValueError(f'{field_name} fora do intervalo permitido.')
    return parsed


def _iso_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    raw = _clean(value)
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(raw[:10], pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f'Data de scrap inválida: {raw or "vazia"}.')


def _display_date(value: Any) -> str:
    try:
        return datetime.strptime(_clean(value)[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        return _clean(value)


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    message = 'Você não possui permissão para alterar os custos de Scrap.' if interact else 'Acesso não autorizado.'
    return jsonify({'ok': False, 'error': message}), 403


def _ensure_schema() -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {SCRAP_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bqrc TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    data_scrap TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {SETTINGS_TABLE} (
                    brand TEXT PRIMARY KEY,
                    aliquota_icms REAL NOT NULL DEFAULT 0,
                    aliquota_cofins REAL NOT NULL DEFAULT 0,
                    aliquota_pis REAL NOT NULL DEFAULT 0,
                    quote_date TEXT NOT NULL DEFAULT '',
                    usd_brl_rate REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            for brand in BRANDS:
                conn.execute(
                    f'INSERT OR IGNORE INTO {SETTINGS_TABLE} (brand) VALUES (?)',
                    (brand,),
                )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{SCRAP_TABLE}_data ON {SCRAP_TABLE}(data_scrap)'
            )
            conn.commit()
        finally:
            conn.close()


def _settings() -> dict[str, dict[str, Any]]:
    _ensure_schema()
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(f'SELECT * FROM {SETTINGS_TABLE}').fetchall()
    finally:
        conn.close()
    result = {}
    for row in rows:
        item = dict(row)
        result[_clean(item['brand']).upper()] = {
            'aliquota_icms': float(item.get('aliquota_icms') or 0),
            'aliquota_cofins': float(item.get('aliquota_cofins') or 0),
            'aliquota_pis': float(item.get('aliquota_pis') or 0),
            'quote_date': _clean(item.get('quote_date')),
            'quote_date_display': _display_date(item.get('quote_date')),
            'usd_brl_rate': float(item.get('usd_brl_rate') or 0),
            'updated_at': _clean(item.get('updated_at')),
            'updated_by': _clean(item.get('updated_by')),
        }
    return result


def _load_master_maps() -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
    conn = get_conn('sqe')
    master: dict[str, list[dict[str, Any]]] = defaultdict(list)
    model_by_bqr: dict[str, str] = {}
    try:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bd_sqe_lm_reposicao'"
        ).fetchone()
        if table_exists:
            rows = conn.execute(
                '''
                SELECT BQR, Marca, [Part Number], [Part Name], Qtde, DMS
                  FROM bd_sqe_lm_reposicao
                 WHERE TRIM(COALESCE(BQR, '')) <> ''
                '''
            ).fetchall()
            for row in rows:
                item = dict(row)
                master[_key(item.get('BQR'))].append(item)
        for table in ('id_ckd', 'id_ckd_arquivo'):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone()
            if not exists:
                continue
            for row in conn.execute(
                f'''SELECT bqr, modelo FROM "{table}"
                     WHERE TRIM(COALESCE(bqr, '')) <> ''
                     ORDER BY rowid DESC'''
            ).fetchall():
                model_by_bqr.setdefault(_key(row['bqr']), _clean(row['modelo']))
    finally:
        conn.close()
    return dict(master), model_by_bqr


def _load_automatic_scrap() -> list[dict[str, Any]]:
    """Read live warehouse disposals so returned outputs disappear automatically."""
    conn = get_conn('sqe')
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bd_galpao_saidas'"
        ).fetchone()
        if not exists:
            return []
        rows = conn.execute(
            '''
            SELECT id, bqr, part_number, qtde, data_saida
              FROM bd_galpao_saidas
             WHERE UPPER(TRIM(COALESCE(tipo_saida, ''))) = 'DESCARTE'
               AND TRIM(COALESCE(bqr, '')) <> ''
             ORDER BY id DESC
            '''
        ).fetchall()
    finally:
        conn.close()

    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        item = dict(row)
        try:
            scrap_date = _iso_date(item.get('data_saida'))
        except ValueError:
            continue
        bqrc = _clean(item.get('bqr'))
        part_number = _clean(item.get('part_number'))
        group_key = (_key(bqrc), _key(part_number), scrap_date)
        quantity = max(int(item.get('qtde') or 0), 0)
        if group_key not in grouped:
            grouped[group_key] = {
                'id': f'galpao-{int(item["id"])}',
                'source_ids': [int(item['id'])],
                'bqrc': bqrc,
                'data_scrap': scrap_date,
                'part_number': part_number,
                'quantity': quantity,
                'source': 'automatico',
            }
        else:
            grouped[group_key]['quantity'] += quantity
            grouped[group_key]['source_ids'].append(int(item['id']))
    return list(grouped.values())


def _load_totvs_maps() -> tuple[dict[str, float], dict[str, float]]:
    conn = get_conn('financeiro')
    prices: dict[str, float] = {}
    ipi_rates: dict[str, float] = {}
    try:
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if 'bd_pecas_sb9' in tables:
            for row in conn.execute('SELECT Produto, Valor_Unitario FROM bd_pecas_sb9').fetchall():
                product = _key(row['Produto'])
                if product:
                    prices[product] = float(row['Valor_Unitario'] or 0)
        if 'bd_pecas_sb1' in tables:
            for row in conn.execute(
                'SELECT Produto, MAX(COALESCE(Aliq_IPI, 0)) AS Aliq_IPI '
                'FROM bd_pecas_sb1 GROUP BY UPPER(TRIM(Produto))'
            ).fetchall():
                product = _key(row['Produto'])
                if product:
                    ipi_rates[product] = float(row['Aliq_IPI'] or 0)
    finally:
        conn.close()

    return prices, ipi_rates


def _build_report(
    *,
    brand: str = '',
    start_date: str = '',
    end_date: str = '',
    search: str = '',
) -> dict[str, Any]:
    _ensure_schema()
    settings_map = _settings()
    master_map, model_map = _load_master_maps()
    prices, ipi_rates = _load_totvs_maps()
    conn = get_conn('financeiro')
    try:
        imported = [dict(row) for row in conn.execute(
            f'SELECT * FROM {SCRAP_TABLE} ORDER BY data_scrap DESC, id DESC'
        ).fetchall()]
    finally:
        conn.close()

    selected_brand = _clean(brand).upper()
    if selected_brand not in BRANDS:
        selected_brand = BRANDS[0]

    automatic_candidates = _load_automatic_scrap()
    automatic_entries: list[dict[str, Any]] = []
    automatic_without_dms = 0
    for candidate in automatic_candidates:
        candidate_bqr = _key(candidate.get('bqrc'))
        candidate_part = _key(candidate.get('part_number'))
        master_rows = master_map.get(candidate_bqr, [])
        matching_rows = [
            row for row in master_rows
            if not candidate_part or _key(row.get('Part Number')) == candidate_part
        ]
        if any(_clean(row.get('DMS')) for row in matching_rows):
            automatic_entries.append(candidate)
            continue
        candidate_brands = {
            'CHANGAN' if 'CHANGAN' in _clean(row.get('Marca')).upper() else 'CHERY'
            for row in matching_rows
            if _clean(row.get('Marca'))
        }
        if selected_brand in candidate_brands:
            automatic_without_dms += 1

    automatic_bqrc = {_key(item.get('bqrc')) for item in automatic_entries}
    manual_entries = [
        {
            **item,
            'source': 'manual',
            'part_number': '',
            'quantity': None,
        }
        for item in imported
        if _key(item.get('bqrc')) not in automatic_bqrc
    ]
    source_entries = [*automatic_entries, *manual_entries]

    setting = settings_map.get(selected_brand, {})
    icms_rate = float(setting.get('aliquota_icms') or 0)
    cofins_rate = float(setting.get('aliquota_cofins') or 0)
    pis_rate = float(setting.get('aliquota_pis') or 0)
    query = _clean(search).casefold()

    items: list[dict[str, Any]] = []
    unresolved: list[str] = []
    for imported_item in source_entries:
        iso_date = _clean(imported_item.get('data_scrap'))
        if start_date and iso_date < start_date:
            continue
        if end_date and iso_date > end_date:
            continue
        bqr_key = _key(imported_item.get('bqrc'))
        master_rows = master_map.get(bqr_key, [])
        if not master_rows:
            unresolved.append(_clean(imported_item.get('bqrc')))
            continue
        for master in master_rows:
            source = _clean(imported_item.get('source')).lower()
            source_part = _key(imported_item.get('part_number'))
            if source == 'automatico':
                if not _clean(master.get('DMS')):
                    continue
                if source_part and _key(master.get('Part Number')) != source_part:
                    continue
            row_brand = _clean(master.get('Marca')).upper()
            normalized_brand = 'CHANGAN' if 'CHANGAN' in row_brand else 'CHERY' if 'CHERY' in row_brand else row_brand
            if normalized_brand != selected_brand:
                continue
            part_number = _clean(master.get('Part Number'))
            part_key = _key(part_number)
            quantity = (
                max(int(imported_item.get('quantity') or 0), 0)
                if source == 'automatico'
                else max(int(master.get('Qtde') or 0), 0)
            )
            unit_price = float(prices.get(part_key, 0))
            total_value = unit_price * quantity
            ipi_rate = float(ipi_rates.get(part_key, 0))
            ipi = total_value * ipi_rate / 100
            icms = total_value * icms_rate / 100
            pis = total_value * pis_rate / 100
            cofins = total_value * cofins_rate / 100
            taxes = ipi + icms + pis + cofins
            item = {
                'id': imported_item['id'],
                'source': source,
                'source_label': 'Automatico' if source == 'automatico' else 'Manual',
                'delete_allowed': source == 'manual',
                'filial': DEFAULT_BRANCH,
                'data': _display_date(iso_date),
                'data_iso': iso_date,
                'part_number': part_number,
                'part_name': _clean(master.get('Part Name')),
                'modelo': model_map.get(bqr_key, ''),
                'quantidade': quantity,
                'bqrc': _clean(imported_item.get('bqrc')),
                'dms': _clean(master.get('DMS')),
                'preco_unitario': round(unit_price, 6),
                'valor_total': round(total_value, 6),
                'centro_custo': DEFAULT_COST_CENTER,
                'aliq_ipi': round(ipi_rate, 4),
                'ipi': round(ipi, 6),
                'aliq_icms': round(icms_rate, 4),
                'icms': round(icms, 6),
                'aliq_cofins': round(cofins_rate, 4),
                'aliq_pis': round(pis_rate, 4),
                'pis': round(pis, 6),
                'cofins': round(cofins, 6),
                'custo_taxas': round(taxes, 6),
                'missing_sb9': part_key not in prices,
                'missing_sb1': part_key not in ipi_rates,
            }
            if query and not any(
                query in _clean(item.get(field)).casefold()
                for field in ('bqrc', 'part_number', 'part_name', 'modelo', 'dms')
            ):
                continue
            items.append(item)

    items.sort(key=lambda item: (item['data_iso'], item['bqrc'], item['part_number']), reverse=True)

    totals = {
        'records': len(items),
        'bqrc': len({item['bqrc'].upper() for item in items}),
        'quantity': sum(item['quantidade'] for item in items),
        'base_brl': round(sum(item['valor_total'] for item in items), 2),
        'ipi_brl': round(sum(item['ipi'] for item in items), 2),
        'icms_brl': round(sum(item['icms'] for item in items), 2),
        'pis_brl': round(sum(item['pis'] for item in items), 2),
        'cofins_brl': round(sum(item['cofins'] for item in items), 2),
        'taxes_brl': round(sum(item['custo_taxas'] for item in items), 2),
        'missing_sb9': sum(1 for item in items if item['missing_sb9']),
        'missing_sb1': sum(1 for item in items if item['missing_sb1']),
        'unresolved': len(set(unresolved)),
        'manual_bqrc': len({item['bqrc'].upper() for item in items if item['source'] == 'manual'}),
        'automatic_bqrc': len({item['bqrc'].upper() for item in items if item['source'] == 'automatico'}),
        'automatic_without_dms': automatic_without_dms,
    }
    rate = float(setting.get('usd_brl_rate') or 0)
    for field in ('ipi', 'icms', 'pis', 'cofins', 'taxes'):
        totals[f'{field}_usd'] = round(totals[f'{field}_brl'] / rate, 2) if rate > 0 else 0.0
    return {
        'items': items,
        'summary': totals,
        'settings': setting,
        'dms_numbers': sorted({item['dms'] for item in items if item['dms']}),
        'unresolved_bqrc': sorted(set(unresolved)),
        'brand': selected_brand,
    }


def _read_import(file_storage) -> tuple[dict[str, str], int]:
    try:
        workbook = load_workbook(file_storage, read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError('Não foi possível ler o arquivo XLSX.') from exc
    worksheet = workbook.active
    headers: dict[str, int] = {}
    header_row = 0
    for row_number, values in enumerate(worksheet.iter_rows(min_row=1, max_row=10, values_only=True), start=1):
        current = {_key(value): index for index, value in enumerate(values) if _clean(value)}
        bqrc_position = current.get('BQRC')
        if bqrc_position is None:
            bqrc_position = current.get('BQR')
        date_position = current.get('DATA')
        if date_position is None:
            date_position = current.get('DATASCRAP')
        if bqrc_position is not None and date_position is not None:
            headers = {'bqrc': bqrc_position, 'date': date_position}
            header_row = row_number
            break
    if not headers:
        workbook.close()
        raise ValueError('A planilha deve possuir as colunas BQRC e Data.')
    incoming: dict[str, str] = {}
    duplicates = 0
    for values in worksheet.iter_rows(min_row=header_row + 1, values_only=True):
        bqrc = _clean(values[headers['bqrc']] if headers['bqrc'] < len(values) else '')
        if not bqrc:
            continue
        scrap_date = _iso_date(values[headers['date']] if headers['date'] < len(values) else '')
        normalized = _key(bqrc)
        if normalized in incoming:
            duplicates += 1
        incoming[normalized] = scrap_date
    workbook.close()
    if not incoming:
        raise ValueError('Nenhum BQRC válido foi encontrado na planilha.')
    master_map, _models = _load_master_maps()
    missing = [key for key in incoming if key not in master_map]
    valid = {key: value for key, value in incoming.items() if key in master_map}
    if not valid:
        raise ValueError('Nenhum BQRC da planilha foi encontrado na Lista Mestra de Reposição atual.')

    now = brasilia_timestamp()
    username = _clean(session.get('username') or session.get('user_id'))
    conn = get_conn('financeiro')
    inserted = updated = unchanged = 0
    try:
        existing = {
            _key(row['bqrc']): dict(row)
            for row in conn.execute(f'SELECT * FROM {SCRAP_TABLE}').fetchall()
        }
        for normalized, scrap_date in valid.items():
            master_bqrc = _clean(master_map[normalized][0].get('BQR'))
            current = existing.get(normalized)
            if current is None:
                conn.execute(
                    f'''INSERT INTO {SCRAP_TABLE}
                        (bqrc, data_scrap, created_at, created_by, updated_at, updated_by)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                    (master_bqrc, scrap_date, now, username, now, username),
                )
                inserted += 1
            elif _clean(current.get('data_scrap')) != scrap_date:
                conn.execute(
                    f'''UPDATE {SCRAP_TABLE}
                           SET data_scrap=?, updated_at=?, updated_by=?
                         WHERE id=?''',
                    (scrap_date, now, username, current['id']),
                )
                updated += 1
            else:
                unchanged += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        'inserted': inserted,
        'updated': updated,
        'unchanged': unchanged,
        'duplicates': duplicates,
        'missing': len(missing),
        'missing_bqrc': missing[:30],
    }, len(valid)


@bp.get('/financeiro/custos-nao-qualidade/scrap')
@login_required
def financeiro_custos_scrap():
    _ensure_schema()
    profile, permissions = get_profile_and_permissions()
    can_edit = user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, True)
    return render_template(
        'financeiro/custos_scrap.html',
        system_name=SYSTEM_KEY,
        can_edit=can_edit,
    )


@bp.get('/financeiro/custos-nao-qualidade/scrap/data')
@login_required
def financeiro_custos_scrap_data():
    guard = _access_guard()
    if guard is not None:
        return guard
    brand = _clean(request.args.get('brand'))
    start_date = _clean(request.args.get('start_date'))
    end_date = _clean(request.args.get('end_date'))
    try:
        if start_date:
            start_date = _iso_date(start_date)
        if end_date:
            end_date = _iso_date(end_date)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    report = _build_report(
        brand=brand,
        start_date=start_date,
        end_date=end_date,
        search=_clean(request.args.get('q')),
    )
    return jsonify({'ok': True, 'brands': list(BRANDS), **report})


@bp.put('/financeiro/custos-nao-qualidade/scrap/settings')
@login_required
def financeiro_custos_scrap_settings():
    guard = _access_guard(interact=True)
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or {}
    brand = _clean(payload.get('brand')).upper()
    if brand not in BRANDS:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400
    try:
        icms = _number(payload.get('aliquota_icms'), 'Alíquota ICMS')
        cofins = _number(payload.get('aliquota_cofins'), 'Alíquota COFINS')
        pis = _number(payload.get('aliquota_pis'), 'Alíquota PIS')
        rate = _number(payload.get('usd_brl_rate'), 'Cotação do dólar')
        quote_date = _iso_date(payload.get('quote_date')) if rate > 0 else ''
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if any(value > 100 for value in (icms, cofins, pis)):
        return jsonify({'ok': False, 'error': 'As alíquotas devem estar entre 0% e 100%.'}), 400
    if rate > 1000:
        return jsonify({'ok': False, 'error': 'A cotação deve ser menor que 1.000.'}), 400
    _ensure_schema()
    now = brasilia_timestamp()
    username = _clean(session.get('username') or session.get('user_id'))
    conn = get_conn('financeiro')
    try:
        conn.execute(
            f'''
            INSERT INTO {SETTINGS_TABLE}
                (brand, aliquota_icms, aliquota_cofins, aliquota_pis, quote_date,
                 usd_brl_rate, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(brand) DO UPDATE SET
                aliquota_icms=excluded.aliquota_icms,
                aliquota_cofins=excluded.aliquota_cofins,
                aliquota_pis=excluded.aliquota_pis,
                quote_date=excluded.quote_date,
                usd_brl_rate=excluded.usd_brl_rate,
                updated_at=excluded.updated_at,
                updated_by=excluded.updated_by
            ''',
            (brand, icms, cofins, pis, quote_date, rate, now, username),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': f'Parâmetros de {brand.title()} atualizados.'})


@bp.post('/financeiro/custos-nao-qualidade/scrap/import')
@login_required
def financeiro_custos_scrap_import():
    guard = _access_guard(interact=True)
    if guard is not None:
        return guard
    file_storage = request.files.get('file')
    if not file_storage or not _clean(file_storage.filename):
        return jsonify({'ok': False, 'error': 'Selecione um arquivo XLSX.'}), 400
    if not file_storage.filename.lower().endswith(('.xlsx', '.xlsm')):
        return jsonify({'ok': False, 'error': 'Use um arquivo XLSX ou XLSM.'}), 400
    _ensure_schema()
    try:
        result, valid_count = _read_import(file_storage)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    return jsonify({
        'ok': True,
        **result,
        'message': (
            f'{valid_count} BQRC processado(s): {result["inserted"]} novo(s), '
            f'{result["updated"]} atualizado(s) e {result["unchanged"]} idêntico(s).'
        ),
    })


@bp.delete('/financeiro/custos-nao-qualidade/scrap/items/<int:item_id>')
@login_required
def financeiro_custos_scrap_delete(item_id: int):
    guard = _access_guard(interact=True)
    if guard is not None:
        return guard
    _ensure_schema()
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(f'DELETE FROM {SCRAP_TABLE} WHERE id=?', (item_id,))
        conn.commit()
    finally:
        conn.close()
    if cursor.rowcount <= 0:
        return jsonify({'ok': False, 'error': 'BQRC não encontrado.'}), 404
    return jsonify({'ok': True, 'message': 'BQRC removido dos custos de Scrap.'})


@bp.get('/financeiro/custos-nao-qualidade/scrap/template')
@login_required
def financeiro_custos_scrap_template():
    guard = _access_guard()
    if guard is not None:
        return guard
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Scrap'
    worksheet.append(['BQRC', 'Data'])
    worksheet.append(['CG-BQRC-1-26', '31/03/2026'])
    for cell in worksheet[1]:
        cell.font = Font(color='FFFFFF', bold=True)
        cell.fill = PatternFill('solid', fgColor='1F2937')
        cell.alignment = Alignment(horizontal='center')
    worksheet.column_dimensions['A'].width = 24
    worksheet.column_dimensions['B'].width = 16
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name='template_custos_scrap.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.get('/financeiro/custos-nao-qualidade/scrap/export')
@login_required
def financeiro_custos_scrap_export():
    guard = _access_guard()
    if guard is not None:
        return guard
    report = _build_report(
        brand=_clean(request.args.get('brand')),
        start_date=_clean(request.args.get('start_date')),
        end_date=_clean(request.args.get('end_date')),
        search=_clean(request.args.get('q')),
    )
    field_map = (
        'filial', 'data', 'source_label', 'part_number', 'part_name', 'modelo', 'quantidade', 'bqrc', 'dms',
        'preco_unitario', 'valor_total', 'centro_custo', 'aliq_ipi', 'ipi', 'aliq_icms',
        'icms', 'aliq_cofins', 'aliq_pis', 'pis', 'cofins', 'custo_taxas',
    )
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Scrap Cost'
    worksheet.freeze_panes = 'A2'
    worksheet.append(list(EXPORT_COLUMNS))
    for cell in worksheet[1]:
        cell.font = Font(color='FFFFFF', bold=True)
        cell.fill = PatternFill('solid', fgColor='1F2937')
    for item in report['items']:
        worksheet.append([item[field] for field in field_map])
    if report['items']:
        ref = f'A1:{get_column_letter(len(EXPORT_COLUMNS))}{len(report["items"]) + 1}'
        table = Table(displayName='TabelaScrapCost', ref=ref)
        table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
        worksheet.add_table(table)
    for index, column in enumerate(EXPORT_COLUMNS, start=1):
        worksheet.column_dimensions[get_column_letter(index)].width = min(max(len(column) + 3, 14), 28)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'custos_scrap_{report["brand"].lower()}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
