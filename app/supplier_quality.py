"""PPM e Índice de Fornecedor — internacional (Testes DEV).

Fornecedor = marca/montadora (Chery, Changan, Hyundai). Somente leitura dos dados de origem;
a única gravação é o ajuste de produção / peças por veículo feito na página de PPM.

PPM = peças com defeito (qtde dos BQRs SQE) ÷ peças fornecidas × 1.000.000
      peças fornecidas ≈ veículos produzidos no mês × peças por veículo
  - veículos produzidos: ajuste da página, senão Financeiro › Parada de Linha (ttl_produced);
  - peças por veículo (marca): ajuste da página, senão média entre as versões do JOB Master da
    soma de qtd_carro (linha sem quantidade conta 1 peça);
  - por PN: veículos × qtd_carro do PN (máximo entre as versões; ausente = 1). A produção é da marca
    inteira, então PNs exclusivos de um modelo ficam com PPM subestimado (aproximação declarada).

Índice (0–100, maior é melhor) = média ponderada de componentes com nota 0–100:
  PPM, BQRs por 1.000 veículos, reincidência, aceite do fornecedor no DMS e melhorias concluídas.
  Componentes sem dado no período ficam fora e os pesos restantes são redistribuídos.
"""
from __future__ import annotations

import os
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from typing import Any

from app.db_sqlite import get_conn, get_db_path, get_schema_lock

BRANDS = ('CHERY', 'CHANGAN', 'HYUNDAI')
BRAND_LABELS = {'CHERY': 'Chery', 'CHANGAN': 'Changan', 'HYUNDAI': 'Hyundai'}
QTDE_MAX_VALID = 5000          # quantidade acima disso num único BQR é tratada como erro de digitação
RECURRENCE_DAYS = 180
PRODUCTION_TABLE = 'bd_testes_dev_ppm_producao'
BRAND_TABLE = 'bd_testes_dev_ppm_marca'
MONTHS = ('jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez')

# Componentes do índice: peso padrão e como virar nota 0–100.
#   'faixa': (bom, ruim) — valor <= bom vale 100, >= ruim vale 0, linear no meio.
#   'taxa': já é um percentual em que 100% = ótimo.
COMPONENTS = {
    'ppm': {'label': 'PPM', 'peso': 35, 'tipo': 'faixa', 'faixa': (25.0, 150.0), 'unidade': 'PPM'},
    'bqr_mil': {'label': 'BQRs por 1.000 veículos', 'peso': 15, 'tipo': 'faixa', 'faixa': (10.0, 60.0), 'unidade': 'BQR/mil'},
    'reincidencia': {'label': 'Reincidência', 'peso': 20, 'tipo': 'faixa', 'faixa': (10.0, 50.0), 'unidade': '%'},
    'dms': {'label': 'Aceite do fornecedor (DMS)', 'peso': 15, 'tipo': 'taxa', 'unidade': '%'},
    'melhorias': {'label': 'Melhorias concluídas', 'peso': 15, 'tipo': 'taxa', 'unidade': '%'},
}
CLASSES = (('A', 80), ('B', 60), ('C', 0))


# ---------------------------------------------------------------------------------------------- utilidades

def norm(value: Any) -> str:
    text = unicodedata.normalize('NFKD', str(value or '').strip().upper()).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9]+', ' ', text)).strip()


def norm_pn(value: Any) -> str:
    return re.sub(r'[^A-Z0-9]', '', norm(value))


def parse_date(value: Any) -> date | None:
    match = re.match(r'^(\d{1,4})[-/.](\d{1,2})[-/.](\d{1,4})', str(value or '').strip())
    if not match:
        return None
    a, b, c = match.groups()
    try:
        parsed = date(int(a), int(b), int(c)) if len(a) == 4 else date(int(c), int(b), int(a))
    except ValueError:
        return None
    return parsed if 2000 <= parsed.year <= 2100 else None


def month_key(day: date) -> str:
    return f'{day.year:04d}-{day.month:02d}'


def shift(key: str, months: int) -> str:
    year, month = (int(part) for part in key.split('-'))
    absolute = year * 12 + month - 1 + months
    return f'{absolute // 12:04d}-{absolute % 12 + 1:02d}'


def month_label(key: str) -> str:
    year, month = (int(part) for part in key.split('-'))
    return f'{MONTHS[month - 1]}/{str(year)[-2:]}'


def period_keys(today: date, months: int) -> list[str]:
    """Últimos N meses FECHADOS (o mês corrente fica fora por estar incompleto)."""
    last = shift(month_key(today), -1)
    return [shift(last, -offset) for offset in range(months - 1, -1, -1)]


def brand_of(value: Any) -> str:
    text = norm(value)
    return next((brand for brand in BRANDS if brand in text), '')


def _number(value: Any) -> float | None:
    try:
        number = float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return None
    return number if number == number else None


def _table_exists(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def _columns(conn, name: str) -> set[str]:
    return {row[1] for row in conn.execute(f'PRAGMA table_info("{name}")')}


# ---------------------------------------------------------------------------------------------- tabelas de ajuste

def ensure_tables() -> None:
    with get_schema_lock('banco_dados'):
        conn = get_conn('banco_dados')
        try:
            conn.execute(f'''CREATE TABLE IF NOT EXISTS {PRODUCTION_TABLE} (
                marca TEXT NOT NULL, ano INTEGER NOT NULL, mes INTEGER NOT NULL, veiculos INTEGER NOT NULL,
                atualizado_em TEXT, atualizado_por TEXT, PRIMARY KEY (marca, ano, mes))''')
            conn.execute(f'''CREATE TABLE IF NOT EXISTS {BRAND_TABLE} (
                marca TEXT PRIMARY KEY, pecas_por_veiculo REAL NOT NULL, atualizado_em TEXT, atualizado_por TEXT)''')
            conn.commit()
        finally:
            conn.close()


def save_production(marca: str, year: int, month: int, vehicles: int | None, user: str, now: str) -> None:
    """Grava (ou remove, quando vehicles é None) o ajuste de produção do mês."""
    ensure_tables()
    conn = get_conn('banco_dados')
    try:
        if vehicles is None:
            conn.execute(f'DELETE FROM {PRODUCTION_TABLE} WHERE marca=? AND ano=? AND mes=?', (marca, year, month))
        else:
            conn.execute(f'''INSERT INTO {PRODUCTION_TABLE} (marca, ano, mes, veiculos, atualizado_em, atualizado_por)
                             VALUES (?, ?, ?, ?, ?, ?)
                             ON CONFLICT(marca, ano, mes) DO UPDATE SET veiculos=excluded.veiculos,
                                 atualizado_em=excluded.atualizado_em, atualizado_por=excluded.atualizado_por''',
                         (marca, year, month, vehicles, now, user))
        conn.commit()
    finally:
        conn.close()


def save_pieces_per_vehicle(marca: str, pieces: float | None, user: str, now: str) -> None:
    ensure_tables()
    conn = get_conn('banco_dados')
    try:
        if pieces is None:
            conn.execute(f'DELETE FROM {BRAND_TABLE} WHERE marca=?', (marca,))
        else:
            conn.execute(f'''INSERT INTO {BRAND_TABLE} (marca, pecas_por_veiculo, atualizado_em, atualizado_por) VALUES (?, ?, ?, ?)
                             ON CONFLICT(marca) DO UPDATE SET pecas_por_veiculo=excluded.pecas_por_veiculo,
                                 atualizado_em=excluded.atualizado_em, atualizado_por=excluded.atualizado_por''',
                         (marca, pieces, now, user))
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------------------------- carga

def _load_bqrs() -> tuple[list[dict], dict]:
    rows: list[dict] = []
    discarded = Counter()
    conn = get_conn('sqe')
    try:
        for table in ('id_ckd', 'id_ckd_arquivo'):
            if not _table_exists(conn, table):
                continue
            cols = _columns(conn, table)
            pick = lambda col: f'"{col}"' if col in cols else "''"  # noqa: E731
            for (bqr, data, marca, modelo, pn, name, qtde, modo, tipo, status) in conn.execute(
                f'''SELECT {pick('bqr')}, {pick('data')}, {pick('marca')}, {pick('modelo')}, {pick('part_number')},
                           {pick('part_name')}, {pick('qtde')}, {pick('modo_falha')}, {pick('tipo_id')}, {pick('status_registro')}
                      FROM "{table}"'''
            ):
                brand = brand_of(marca)
                if not brand or any('CANCEL' in str(v or '').upper() for v in (status, tipo, modo)):
                    continue
                day = parse_date(data)
                if not day:
                    discarded['sem_data'] += 1
                    continue
                qty = _number(qtde)
                if qty is None or qty < 0 or qty > QTDE_MAX_VALID:
                    discarded['qtde_invalida'] += 1
                    qty = None
                rows.append({
                    'bqr': str(bqr or '').strip(), 'bqr_n': norm(bqr), 'date': day, 'month': month_key(day), 'brand': brand,
                    'modelo': str(modelo or '').strip(), 'part_number': str(pn or '').strip(), 'pn': norm_pn(pn),
                    'part_name': str(name or '').strip(), 'qtde': qty, 'modo': norm(modo),
                    'tipo': 'MELHORIA' if 'MELHORIA' in norm(tipo) else 'REPOSICAO',
                })
    finally:
        conn.close()
    return rows, dict(discarded)


def _load_improvements() -> dict[str, dict]:
    result: dict[str, dict] = {}
    conn = get_conn('sqe')
    try:
        for table in ('bd_sqe_lm_melhoria_arquivo', 'bd_sqe_lm_melhoria'):
            if not _table_exists(conn, table):
                continue
            cols = _columns(conn, table)
            if 'BQR' not in cols or 'Status Melhoria' not in cols:
                continue
            for bqr, status in conn.execute(f'SELECT "BQR", "Status Melhoria" FROM "{table}"'):
                if norm(bqr):
                    result[norm(bqr)] = {'status': str(status or '').strip()}
    finally:
        conn.close()
    return result


def _load_dms_status() -> dict[str, str]:
    """Status DMS do fornecedor por BQR, pela mesma regra da lista mestra de reposição."""
    from app.routes.logistica.administrativo.lista_mestra import _lookup_audit_map, _resolve_reposicao_dynamic_values

    conn = get_conn('sqe')
    try:
        if not _table_exists(conn, 'bd_sqe_lm_reposicao'):
            return {}
        rows = conn.execute('SELECT "BQR", "DMS" FROM bd_sqe_lm_reposicao').fetchall()
    finally:
        conn.close()
    audit_map = _lookup_audit_map([row[1] for row in rows])
    return {norm(bqr): _resolve_reposicao_dynamic_values(dms, audit_map)['status_dms'] for bqr, dms in rows if norm(bqr)}


def _master_pieces() -> tuple[dict[str, float], dict[tuple[str, str], float]]:
    """Peças por veículo por marca (média das versões) e qtd_carro por (marca, PN)."""
    per_version: dict[tuple[str, str], float] = defaultdict(float)
    version_rows: Counter = Counter()
    per_pn: dict[tuple[str, str], float] = {}
    conn = get_conn('banco_dados')
    try:
        if not _table_exists(conn, 'Master'):
            return {}, {}
        for marca, versao, pn, qtd in conn.execute('SELECT marca, versao, part_number, qtd_carro FROM Master'):
            brand = brand_of(marca)
            if not brand:
                continue
            quantity = _number(qtd)
            quantity = quantity if quantity and quantity > 0 else 1.0
            key = (brand, norm(versao))
            per_version[key] += quantity
            version_rows[key] += 1
            pn_key = (brand, norm_pn(pn))
            per_pn[pn_key] = max(per_pn.get(pn_key, 0.0), quantity)
    finally:
        conn.close()
    by_brand: dict[str, list[float]] = defaultdict(list)
    for (brand, _versao), total in per_version.items():
        if version_rows[(brand, _versao)] >= 100:  # versões com poucas linhas são deltas, não um veículo completo
            by_brand[brand].append(total)
    return {brand: sum(totals) / len(totals) for brand, totals in by_brand.items()}, per_pn


def _load_production() -> tuple[dict[tuple[str, str], dict], dict[str, dict]]:
    """Produção (marca, mês) e peças/veículo (marca), com a origem de cada valor."""
    ensure_tables()
    production: dict[tuple[str, str], dict] = {}
    conn = get_conn('financeiro')
    try:
        if _table_exists(conn, 'financeiro_line_stop_monthly_inputs'):
            for marca, year, month, produced in conn.execute(
                    'SELECT brand, year, month, ttl_produced FROM financeiro_line_stop_monthly_inputs'):
                brand = brand_of(marca)
                value = _number(produced)
                if brand and value and value > 0:
                    production[(brand, f'{int(year):04d}-{int(month):02d}')] = {'veiculos': int(value), 'origem': 'financeiro'}
    finally:
        conn.close()
    overrides: dict[str, dict] = {}
    conn = get_conn('banco_dados')
    try:
        for marca, year, month, vehicles, when, who in conn.execute(
                f'SELECT marca, ano, mes, veiculos, atualizado_em, atualizado_por FROM {PRODUCTION_TABLE}'):
            production[(marca, f'{int(year):04d}-{int(month):02d}')] = {
                'veiculos': int(vehicles), 'origem': 'ajuste', 'atualizado_em': when, 'atualizado_por': who}
        for marca, pieces, when, who in conn.execute(
                f'SELECT marca, pecas_por_veiculo, atualizado_em, atualizado_por FROM {BRAND_TABLE}'):
            overrides[marca] = {'pecas_por_veiculo': float(pieces), 'atualizado_em': when, 'atualizado_por': who}
    finally:
        conn.close()
    return production, overrides


COVERAGE_RATIO = 0.15


def sqe_coverage(bqrs: list[dict]) -> set[str]:
    """Meses em que o SQE tem dados: pelo menos 15% da mediana mensal (todas as marcas internacionais).
    Meses abaixo disso (ex.: migração do legado) não contam como "zero defeito"."""
    per_month = Counter(row['month'] for row in bqrs)
    if not per_month:
        return set()
    ordered = sorted(per_month.values())
    median = ordered[len(ordered) // 2]
    return {key for key, count in per_month.items() if count >= COVERAGE_RATIO * median}


# ---------------------------------------------------------------------------------------------- cache

_CACHE: dict[str, Any] = {'signature': None, 'data': None}
_LOCK = threading.Lock()


def _signature() -> tuple:
    parts = []
    for bind in ('sqe', 'banco_dados', 'financeiro'):
        try:
            stat = os.stat(get_db_path(bind))
            parts.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            parts.append((0, 0))
    return tuple(parts)


def load_data() -> dict:
    signature = _signature()
    if _CACHE['signature'] == signature and _CACHE['data'] is not None:
        return _CACHE['data']
    with _LOCK:
        if _CACHE['signature'] != signature or _CACHE['data'] is None:
            bqrs, discarded = _load_bqrs()
            master_brand, master_pn = _master_pieces()
            _CACHE['data'] = {
                'bqrs': bqrs, 'descartados': discarded, 'master_marca': master_brand, 'master_pn': master_pn,
                'melhorias': _load_improvements(), 'dms': _load_dms_status(), 'cobertura': sqe_coverage(bqrs),
            }
            _CACHE['signature'] = signature
    return _CACHE['data']


def _with_production(data: dict) -> dict:
    # Produção e ajustes são lidos a cada chamada: mudam pela própria página e são tabelas pequenas.
    production, overrides = _load_production()
    pieces = {}
    for brand in BRANDS:
        if brand in overrides:
            pieces[brand] = {'valor': overrides[brand]['pecas_por_veiculo'], 'origem': 'ajuste', **overrides[brand]}
        elif brand in data['master_marca']:
            pieces[brand] = {'valor': round(data['master_marca'][brand], 1), 'origem': 'job_master'}
        else:
            pieces[brand] = {'valor': None, 'origem': 'sem_dado'}
    return {**data, 'producao': production, 'pecas': pieces}


# ---------------------------------------------------------------------------------------------- PPM

def _ppm(defects: float, supplied: float) -> float | None:
    return round(defects / supplied * 1_000_000, 1) if supplied > 0 else None


def build_ppm(today: date, months: int = 6, brand_filter: str = '', tipo: str = '') -> dict:
    data = _with_production(load_data())
    keys = period_keys(today, months)
    trend_keys = period_keys(today, 12)
    brands = [b for b in BRANDS if not brand_filter or b == brand_filter]
    rows = [r for r in data['bqrs'] if r['brand'] in brands and (not tipo or r['tipo'] == tipo)]

    by_brand_month: dict[tuple[str, str], dict] = defaultdict(lambda: {'pecas': 0.0, 'bqrs': 0})
    for row in rows:
        bucket = by_brand_month[(row['brand'], row['month'])]
        bucket['bqrs'] += 1
        bucket['pecas'] += row['qtde'] or 0

    summary = []
    for brand in brands:
        if not any(r['brand'] == brand and r['month'] in keys for r in rows) and not any((brand, k) in data['producao'] for k in keys):
            continue  # marca sem BQR nem produção no período (ex.: Hyundai, só no legado)
        per_piece = data['pecas'][brand]['valor']
        months_out = []
        for key in trend_keys:
            prod = data['producao'].get((brand, key))
            bucket = by_brand_month.get((brand, key), {'pecas': 0.0, 'bqrs': 0})
            has_sqe = key in data['cobertura']
            supplied = prod['veiculos'] * per_piece if prod and per_piece and has_sqe else 0
            months_out.append({'key': key, 'label': month_label(key), 'pecas_defeito': round(bucket['pecas']),
                               'bqrs': bucket['bqrs'], 'veiculos': prod['veiculos'] if prod else None, 'dados_sqe': has_sqe,
                               'origem_producao': prod['origem'] if prod else '', 'ppm': _ppm(bucket['pecas'], supplied) if supplied else None})
        in_period = [m for m in months_out if m['key'] in keys]
        covered = [m for m in in_period if m['veiculos'] and m['dados_sqe']]
        defects = sum(m['pecas_defeito'] for m in covered)
        vehicles = sum(m['veiculos'] for m in covered)
        summary.append({
            'marca': brand, 'label': BRAND_LABELS[brand],
            'pecas_por_veiculo': data['pecas'][brand],
            'meses': months_out,
            'periodo': {
                'pecas_defeito': sum(m['pecas_defeito'] for m in in_period), 'bqrs': sum(m['bqrs'] for m in in_period),
                'pecas_defeito_cobertas': defects, 'veiculos': vehicles,
                'pecas_fornecidas': round(vehicles * per_piece) if per_piece else None,
                'ppm': _ppm(defects, vehicles * per_piece) if vehicles and per_piece else None,
                'meses_com_producao': len(covered), 'meses': len(in_period),
            },
        })

    # PPM por Part Number no período (só meses com produção da marca).
    vehicles_by_brand = {s['marca']: s['periodo']['veiculos'] for s in summary}
    covered_months = {(s['marca'], m['key']) for s in summary for m in s['meses'] if m['key'] in keys and m['veiculos'] and m['dados_sqe']}
    parts: dict[tuple[str, str], dict] = {}
    for row in rows:
        if (row['brand'], row['month']) not in covered_months or not row['pn']:
            continue
        item = parts.setdefault((row['brand'], row['pn']), {
            'marca': row['brand'], 'part_number': row['part_number'], 'part_name': row['part_name'],
            'pecas_defeito': 0.0, 'bqrs': 0, 'ultimo_bqr': row['bqr'], 'ultima': row['date'], 'modelos': set()})
        item['pecas_defeito'] += row['qtde'] or 0
        item['bqrs'] += 1
        if row['modelo']:
            item['modelos'].add(row['modelo'])
        if row['date'] >= item['ultima']:
            item['ultima'], item['ultimo_bqr'] = row['date'], row['bqr']
    part_rows = []
    for (brand, pn), item in parts.items():
        qtd = data['master_pn'].get((brand, pn))
        supplied = vehicles_by_brand.get(brand, 0) * (qtd or 1.0)
        part_rows.append({
            **{k: v for k, v in item.items() if k not in ('modelos', 'ultima')},
            'pecas_defeito': round(item['pecas_defeito']), 'qtd_por_veiculo': qtd, 'no_job': qtd is not None,
            'pecas_fornecidas': round(supplied), 'ppm': _ppm(item['pecas_defeito'], supplied),
            'ultima': item['ultima'].strftime('%d/%m/%Y'), 'modelos': sorted(item['modelos'])[:4],
        })
    part_rows.sort(key=lambda r: (r['ppm'] or 0, r['pecas_defeito']), reverse=True)
    return {
        'periodo': {'meses': [month_label(k) for k in keys], 'de': month_label(keys[0]), 'ate': month_label(keys[-1])},
        'marcas': summary, 'pns': part_rows[:200], 'total_pns': len(part_rows),
        'descartados': data['descartados'], 'qtde_max_valida': QTDE_MAX_VALID,
    }


def production_grid(today: date, months: int = 12) -> dict:
    data = _with_production(load_data())
    keys = period_keys(today, months)
    return {
        'meses': [{'key': k, 'label': month_label(k)} for k in keys],
        'marcas': [{
            'marca': brand, 'label': BRAND_LABELS[brand], 'pecas_por_veiculo': data['pecas'][brand],
            'pecas_job_master': round(data['master_marca'][brand], 1) if brand in data['master_marca'] else None,
            'valores': [{**(data['producao'].get((brand, k)) or {'veiculos': None, 'origem': ''}), 'key': k} for k in keys],
        } for brand in BRANDS],
    }


# ---------------------------------------------------------------------------------------------- índice

def component_score(key: str, value: float | None, bands: dict | None = None) -> float | None:
    if value is None:
        return None
    meta = COMPONENTS[key]
    if meta['tipo'] == 'taxa':
        return round(max(0.0, min(100.0, value)), 1)
    good, bad = (bands or {}).get(key) or meta['faixa']
    if value <= good:
        return 100.0
    if value >= bad:
        return 0.0
    return round(100 * (bad - value) / (bad - good), 1)


def classify(score: float | None) -> str:
    if score is None:
        return '—'
    return next(label for label, minimum in CLASSES if score >= minimum)


def _history(data: dict, brand: str) -> dict:
    history: dict[tuple[str, str], list[date]] = defaultdict(list)
    for r in data['bqrs']:
        if r['brand'] == brand and r['pn'] and r['modo']:
            history[(r['pn'], r['modo'])].append(r['date'])
    return history


def _brand_components(data: dict, brand: str, keys: list[str], history: dict | None = None) -> dict:
    keyset = {k for k in keys if k in data['cobertura']}  # meses sem dados do SQE ficam fora
    rows = [r for r in data['bqrs'] if r['brand'] == brand and r['month'] in keyset]
    per_piece = data['pecas'][brand]['valor']
    covered = [k for k in keys if (brand, k) in data['producao'] and k in keyset]
    vehicles = sum(data['producao'][(brand, k)]['veiculos'] for k in covered)
    covered_rows = [r for r in rows if r['month'] in set(covered)]
    defects = sum(r['qtde'] or 0 for r in covered_rows)

    # Reincidência: mesmo PN + mesmo modo de falha nos RECURRENCE_DAYS anteriores (mesma marca).
    history = history if history is not None else _history(data, brand)
    repeated = 0
    eligible = 0
    for r in rows:
        if not (r['pn'] and r['modo']):
            continue
        eligible += 1
        if any(0 < (r['date'] - d).days <= RECURRENCE_DAYS for d in history[(r['pn'], r['modo'])]):
            repeated += 1

    sent = agreed = 0
    for r in rows:
        if r['tipo'] != 'REPOSICAO':
            continue
        status = data['dms'].get(r['bqr_n'])
        if not status or status in ('PARA ENVIAR', 'CANCELADO'):
            continue
        sent += 1
        if status == 'Agreed':
            agreed += 1

    improvements = [data['melhorias'][r['bqr_n']] for r in rows if r['tipo'] == 'MELHORIA' and r['bqr_n'] in data['melhorias']]
    valid_improvements = [i for i in improvements if 'IMPROCED' not in norm(i['status'])]
    concluded = sum(1 for i in valid_improvements if 'CONCLU' in norm(i['status']))

    values = {
        'ppm': _ppm(defects, vehicles * per_piece) if vehicles and per_piece else None,
        'bqr_mil': round(len(covered_rows) / vehicles * 1000, 2) if vehicles else None,
        'reincidencia': round(repeated / eligible * 100, 1) if eligible else None,
        'dms': round(agreed / sent * 100, 1) if sent else None,
        'melhorias': round(concluded / len(valid_improvements) * 100, 1) if valid_improvements else None,
    }
    detail = {
        'ppm': f'{defects:,.0f} peças com defeito em {vehicles:,} veículos'.replace(',', '.') if vehicles else 'sem produção no período',
        'bqr_mil': f'{len(covered_rows)} BQRs nos meses com produção' if vehicles else 'sem produção no período',
        'reincidencia': f'{repeated} de {eligible} BQRs repetiram PN + modo de falha' if eligible else 'sem BQRs',
        'dms': f'{agreed} de {sent} reposições enviadas aceitas' if sent else 'nenhuma reposição enviada',
        'melhorias': f'{concluded} de {len(valid_improvements)} melhorias concluídas' if valid_improvements else 'sem melhorias no período',
    }
    return {'values': values, 'detail': detail, 'bqrs': len(rows), 'meses_com_producao': len(covered),
            'meses_com_dados': len(keyset)}


def compute_index(values: dict, weights: dict | None = None, bands: dict | None = None) -> dict:
    weights = weights or {k: meta['peso'] for k, meta in COMPONENTS.items()}
    parts = []
    total_weight = sum(weights.get(k, 0) for k in COMPONENTS if values.get(k) is not None)
    score = 0.0
    for key, meta in COMPONENTS.items():
        sub = component_score(key, values.get(key), bands)
        weight = weights.get(key, 0)
        effective = weight / total_weight * 100 if sub is not None and total_weight else 0
        if sub is not None and total_weight:
            score += sub * weight / total_weight
        parts.append({'key': key, 'label': meta['label'], 'valor': values.get(key), 'nota': sub,
                      'peso': weight, 'peso_efetivo': round(effective, 1), 'unidade': meta['unidade']})
    final = round(score, 1) if total_weight else None
    return {'indice': final, 'classe': classify(final), 'componentes': parts}


def build_index(today: date, months: int = 6) -> dict:
    data = _with_production(load_data())
    keys = period_keys(today, months)
    previous_keys = [shift(k, -months) for k in keys]
    brands = []
    for brand in BRANDS:
        if not any(r['brand'] == brand and r['month'] in keys for r in data['bqrs']):
            continue  # sem BQR no período (ex.: Hyundai, só no legado)
        history = _history(data, brand)
        current = _brand_components(data, brand, keys, history)
        previous = _brand_components(data, brand, previous_keys, history)
        index_now = compute_index(current['values'])
        index_before = compute_index(previous['values']) if previous['meses_com_dados'] else {'indice': None}
        monthly = []
        for key in period_keys(today, 12):
            month_values = _brand_components(data, brand, [key], history)
            value = compute_index(month_values['values'])['indice'] if month_values['meses_com_dados'] else None
            monthly.append({'key': key, 'label': month_label(key), 'indice': value, 'sem_dados': not month_values['meses_com_dados'],
                            'valores': month_values['values']})
        brands.append({
            'marca': brand, 'label': BRAND_LABELS[brand], **index_now,
            'detalhes': current['detail'], 'valores': current['values'],
            'valores_anteriores': previous['values'],
            'indice_anterior': index_before['indice'], 'bqrs': current['bqrs'],
            'meses_com_producao': current['meses_com_producao'], 'meses_com_dados': current['meses_com_dados'],
            'meses': len(keys), 'mensal': monthly,
        })
    brands.sort(key=lambda b: (b['indice'] is None, -(b['indice'] or 0)))
    return {
        'periodo': {'de': month_label(keys[0]), 'ate': month_label(keys[-1]), 'meses': len(keys),
                    'anterior': {'de': month_label(previous_keys[0]), 'ate': month_label(previous_keys[-1])}},
        'marcas': brands,
        'componentes': {k: {'label': m['label'], 'peso': m['peso'], 'tipo': m['tipo'], 'faixa': m.get('faixa'), 'unidade': m['unidade']}
                        for k, m in COMPONENTS.items()},
        'ordem': list(COMPONENTS),  # jsonify ordena chaves; a ordem de exibição vai explícita
        'classes': [{'classe': c, 'minimo': m} for c, m in CLASSES],
    }
