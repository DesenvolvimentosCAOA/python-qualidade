"""Regras de negocio de financeiro > custos_scrap (sem HTTP).

Usado pelas rotas em app/routes/financeiro/custos_scrap.py; pode ser testado sem Flask."""
from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: F401
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.common.excel import XLSX_MIMETYPE, texto_seguro

from app.common.text import clean_cell as _clean
from app.schema.schema_financeiro import BRANDS, SCRAP_TABLE, SETTINGS_TABLE
from app.timezone_utils import brasilia_timestamp
from collections import defaultdict

EXPORT_COLUMNS = (
    'Filial', 'Data', 'Modo', 'Part Number', 'Part Name', 'Modelo', 'Quantidade', 'BQRC', 'DMS',
    'Preço Unitário', 'Valor Total', 'Centro de Custo', 'Aliq_IPI', 'IPI', 'Aliq_ICMS',
    'ICMS', 'Aliq_Cofins', 'Aliq_PIS', 'PIS', 'COFINS', 'Custo Taxas',
)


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


def _settings(*, _ensure_schema, get_conn) -> dict[str, dict[str, Any]]:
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


def _load_master_maps(*, get_conn) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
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
                SELECT BQR, Marca, part_number, part_name, Qtde, DMS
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


def _load_automatic_scrap(*, get_conn) -> list[dict[str, Any]]:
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


def _load_totvs_maps(*, get_conn) -> tuple[dict[str, float], dict[str, float]]:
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


def salvar_parametros(payload: dict, usuario: str, *, get_conn, garantir_schema):
    brand = _clean(payload.get('brand')).upper()
    if brand not in BRANDS:
        return {'ok': False, 'error': 'Marca inválida.'}, 400
    try:
        icms = _number(payload.get('aliquota_icms'), 'Alíquota ICMS')
        cofins = _number(payload.get('aliquota_cofins'), 'Alíquota COFINS')
        pis = _number(payload.get('aliquota_pis'), 'Alíquota PIS')
        rate = _number(payload.get('usd_brl_rate'), 'Cotação do dólar')
        quote_date = _iso_date(payload.get('quote_date')) if rate > 0 else ''
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    if any(value > 100 for value in (icms, cofins, pis)):
        return {'ok': False, 'error': 'As alíquotas devem estar entre 0% e 100%.'}, 400
    if rate > 1000:
        return {'ok': False, 'error': 'A cotação deve ser menor que 1.000.'}, 400
    garantir_schema()
    now = brasilia_timestamp()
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
            (brand, icms, cofins, pis, quote_date, rate, now, usuario),
        )
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': f'Parâmetros de {brand.title()} atualizados.'}, 200


def excluir_item(item_id: int, *, get_conn, garantir_schema):
    garantir_schema()
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(f'DELETE FROM {SCRAP_TABLE} WHERE id=?', (item_id,))
        conn.commit()
    finally:
        conn.close()
    if cursor.rowcount <= 0:
        return {'ok': False, 'error': 'BQRC não encontrado.'}, 404
    return {'ok': True, 'message': 'BQRC removido dos custos de Scrap.'}, 200


def exportar(args, *, build_report):
    report = build_report(
        brand=_clean(args.get('brand')),
        start_date=_clean(args.get('start_date')),
        end_date=_clean(args.get('end_date')),
        search=_clean(args.get('q')),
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
        worksheet.append([texto_seguro(item[field]) for field in field_map])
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
    return {
        'path_or_file': output,
        'as_attachment': True,
        'download_name': f'custos_scrap_{report["brand"].lower()}.xlsx',
        'mimetype': XLSX_MIMETYPE,
    }, 200
