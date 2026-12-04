"""Previsão de ocorrências de qualidade (Testes DEV › KPI de Previsão).

Princípios:
  - Cada série é prevista separadamente (BQRs SQE, peças em BQRs, Impacto Manufatura, Paradas);
    unidades diferentes não são somadas.
  - Meses sem cobertura de dados (ex.: migração do legado para o sistema atual) NÃO são tratados
    como zero: o modelo usa o trecho contínuo mais recente com dados.
  - O modelo de cada série é escolhido por backtest (previsão de meses que já aconteceram) e a
    página mostra o erro real medido; a faixa de previsão vem desses erros.
  - O mês corrente é estimado como "observado até hoje + previsão para os dias restantes".
  - Por Part Number: taxa mensal ponderada (meses recentes pesam mais) -> probabilidade de ocorrer
    no próximo mês (Poisson), com o acerto do ranking medido no último mês fechado.
Somente leitura: os dados vêm do índice do motor de detecção (app/detection_engine.py).
"""
from __future__ import annotations

import math
from calendar import monthrange
from collections import defaultdict
from datetime import date

from app import detection_engine as de

MONTHS = ('jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez')
SERIES = {
    'sqe': {'label': 'BQRs SQE', 'unit': 'BQRs', 'sources': de.SOURCE_GROUPS['sqe'], 'measure': 'count'},
    'sqe_pecas': {'label': 'Peças em BQRs SQE', 'unit': 'peças', 'sources': de.SOURCE_GROUPS['sqe'], 'measure': 'qtde'},
    'impacto': {'label': 'Impacto Manufatura', 'unit': 'registros', 'sources': de.SOURCE_GROUPS['impacto'], 'measure': 'count'},
    'paradas': {'label': 'Paradas de Linha', 'unit': 'paradas', 'sources': de.SOURCE_GROUPS['paradas'], 'measure': 'count'},
}
MODEL_LABELS = {
    'media3': 'Média dos últimos 3 meses',
    'media6': 'Média dos últimos 6 meses',
    'holt': 'Tendência amortecida (Holt)',
    'sazonal': 'Sazonal (mesmo mês do ano anterior × nível atual)',
}
HISTORY_MONTHS = 24
HORIZON = 3                 # meses após o corrente
BACKTEST_MAX = 6
COVERAGE_RATIO = 0.15       # mês com menos de 15% da mediana recente = sem cobertura de dados
PN_WINDOW = 6               # meses fechados usados na taxa por PN
PN_HALF_LIFE = 2.0          # meses
PN_TOP = 20
BACKTEST_PN = 4             # meses fechados usados para medir o acerto do ranking
Z80 = 1.2816


# ---------------------------------------------------------------------------------------------- meses

def month_key(day: date) -> str:
    return f'{day.year:04d}-{day.month:02d}'


def shift(key: str, months: int) -> str:
    year, month = (int(part) for part in key.split('-'))
    absolute = year * 12 + month - 1 + months
    return f'{absolute // 12:04d}-{absolute % 12 + 1:02d}'


def label(key: str) -> str:
    year, month = (int(part) for part in key.split('-'))
    return f'{MONTHS[month - 1]}/{str(year)[-2:]}'


def monthly_values(index: de.DetectionIndex, series: str) -> dict[str, float]:
    meta = SERIES[series]
    values: dict[str, float] = defaultdict(float)
    for occ in index.occurrences:
        if occ.date and occ.source in meta['sources']:
            values[month_key(occ.date)] += occ.qtde if meta['measure'] == 'qtde' else 1
    return values


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def usable_segment(values: dict[str, float], last_complete: str) -> list[tuple[str, float]]:
    """Trecho contínuo mais recente com cobertura de dados, terminando no último mês fechado."""
    recent = [values.get(shift(last_complete, -i), 0.0) for i in range(12)]
    reference = _median([v for v in recent if v > 0])
    if reference <= 0:
        return []
    segment = []
    key = last_complete
    while values.get(key, 0.0) >= COVERAGE_RATIO * reference:
        segment.append((key, values.get(key, 0.0)))
        key = shift(key, -1)
    return list(reversed(segment))


# ---------------------------------------------------------------------------------------------- modelos

def _mean_last(train: list[float], k: int) -> float:
    window = train[-k:]
    return sum(window) / len(window)


def _holt(train: list[float], steps: int) -> list[float]:
    """Holt com tendência amortecida (phi=0.9); alfa/beta escolhidos pelo menor erro 1 passo no treino."""
    if len(train) < 3:
        return [train[-1]] * steps
    phi = 0.9
    best = None
    for alpha in (0.2, 0.4, 0.6, 0.8):
        for beta in (0.05, 0.15, 0.3):
            level, trend, sse = train[0], train[1] - train[0], 0.0
            for value in train[1:]:
                forecast = level + phi * trend
                sse += (value - forecast) ** 2
                new_level = alpha * value + (1 - alpha) * forecast
                trend = beta * (new_level - level) + (1 - beta) * phi * trend
                level = new_level
            if best is None or sse < best[0]:
                best = (sse, level, trend)
    _sse, level, trend = best
    out, damp = [], 0.0
    for step in range(1, steps + 1):
        damp += phi ** step
        out.append(max(0.0, level + damp * trend))
    return out


def _seasonal(values: dict[str, float], train_keys: list[str], targets: list[str]) -> list[float] | None:
    """Mesmo mês do ano anterior × (nível dos últimos 3 meses / nível dos mesmos meses um ano antes)."""
    recent = train_keys[-3:]
    if len(recent) < 3:
        return None
    before = [values.get(shift(key, -12), 0.0) for key in recent]
    if min(before) <= 0:
        return None
    ratio = sum(values.get(key, 0.0) for key in recent) / sum(before)
    out = []
    for target in targets:
        base = values.get(shift(target, -12), 0.0)
        if base <= 0:
            return None
        out.append(max(0.0, base * ratio))
    return out


def model_forecast(name: str, values: dict[str, float], train: list[tuple[str, float]], targets: list[str]) -> list[float] | None:
    series = [value for _key, value in train]
    if not series:
        return None
    if name == 'media3':
        return [_mean_last(series, 3)] * len(targets)
    if name == 'media6':
        return [_mean_last(series, 6)] * len(targets) if len(series) >= 6 else None
    if name == 'holt':
        return _holt(series, len(targets))
    if name == 'sazonal':
        return _seasonal(values, [key for key, _v in train], targets)
    raise ValueError(name)


def backtest(values: dict[str, float], segment: list[tuple[str, float]]) -> dict:
    """Previsão 1 passo à frente dos últimos meses fechados; erro WAPE por modelo."""
    points = min(BACKTEST_MAX, len(segment) - 3)
    if points < 2:
        return {'points': 0, 'models': {}}
    results: dict[str, dict] = {}
    for name in MODEL_LABELS:
        rows, ok = [], True
        for position in range(len(segment) - points, len(segment)):
            key, actual = segment[position]
            predicted = model_forecast(name, values, segment[:position], [key])
            if predicted is None:
                ok = False
                break
            rows.append({'key': key, 'label': label(key), 'actual': actual, 'forecast': round(predicted[0], 1)})
        if not ok:
            continue
        total = sum(row['actual'] for row in rows)
        errors = [abs(row['forecast'] - row['actual']) for row in rows]
        results[name] = {
            'wape': round(sum(errors) / total * 100, 1) if total else None,
            'ape': sorted(abs(row['forecast'] - row['actual']) / row['actual'] for row in rows if row['actual'] > 0),
            'rows': rows,
        }
    return {'points': points, 'models': results}


def _interval(value: float, ape: list[float], step: int) -> tuple[float, float]:
    """Faixa ~80%: percentil 80 dos erros percentuais do backtest (ou Poisson, se houver poucos pontos)."""
    poisson = Z80 * math.sqrt(max(value, 1.0)) * math.sqrt(step)  # piso: variação natural de contagens
    if len(ape) >= 3:
        q80 = ape[min(len(ape) - 1, math.ceil(0.8 * len(ape)) - 1)]
        spread = max(value * q80 * math.sqrt(step), poisson)
    else:
        spread = poisson
    return max(0.0, value - spread), value + spread


def select_and_forecast(values: dict[str, float], segment: list[tuple[str, float]], targets: list[str]):
    """Escolhe o modelo de menor erro no backtest que consegue prever todos os alvos e devolve a previsão."""
    tested = backtest(values, segment)
    candidates = {name: info for name, info in tested['models'].items() if info['wape'] is not None}
    for name in sorted(candidates, key=lambda n: candidates[n]['wape']) + ['media3']:
        predicted = model_forecast(name, values, segment, targets)
        if predicted is not None:  # sazonal pode não ter o mesmo mês do ano anterior para algum alvo
            return tested, candidates, name, predicted
    return tested, candidates, 'media3', [0.0] * len(targets)


# ---------------------------------------------------------------------------------------------- série

def forecast_series(index: de.DetectionIndex, series: str, today: date) -> dict:
    meta = SERIES[series]
    values = monthly_values(index, series)
    current = month_key(today)
    last_complete = shift(current, -1)
    segment = usable_segment(values, last_complete)
    segment_keys = {key for key, _v in segment}
    days_in_month = monthrange(today.year, today.month)[1]
    elapsed = today.day
    observed_now = values.get(current, 0.0)

    history = []
    for i in range(HISTORY_MONTHS, 0, -1):
        key = shift(current, -i)
        value = values.get(key, 0.0)
        status = 'ok' if key in segment_keys or (value > 0 and key < (segment[0][0] if segment else current)) else 'sem_dados'
        history.append({'key': key, 'label': label(key), 'value': round(value), 'status': status})

    payload = {'key': series, 'label': meta['label'], 'unit': meta['unit'], 'history': history,
               'segmento': {'de': label(segment[0][0]), 'ate': label(segment[-1][0]), 'meses': len(segment)} if segment else None}
    if len(segment) < 2:
        payload.update(model=None, nowcast=None, forecast=[], aviso='Histórico insuficiente para prever esta série.')
        return payload

    targets = [current] + [shift(current, step) for step in range(1, HORIZON + 1)]
    tested, candidates, chosen, predicted = select_and_forecast(values, segment, targets)
    ape = candidates.get(chosen, {}).get('ape', [])

    remaining = (days_in_month - elapsed) / days_in_month
    nowcast_value = observed_now + predicted[0] * remaining
    low, high = _interval(predicted[0] * remaining, ape, 1)
    forecast = []
    for step, (key, value) in enumerate(zip(targets[1:], predicted[1:]), start=1):
        f_low, f_high = _interval(value, ape, step)
        forecast.append({'key': key, 'label': label(key), 'value': round(value), 'low': round(f_low), 'high': round(f_high)})

    last3 = [value for _key, value in segment[-3:]]
    mean3 = sum(last3) / len(last3)
    payload.update(
        model={
            'key': chosen, 'label': MODEL_LABELS[chosen],
            'wape': candidates.get(chosen, {}).get('wape'),
            'validado': bool(candidates),
            'pontos_backtest': tested['points'],
            'backtest': candidates.get(chosen, {}).get('rows', []),
            'comparacao': sorted(({'key': n, 'label': MODEL_LABELS[n], 'wape': info['wape']} for n, info in candidates.items()),
                                 key=lambda item: item['wape']),
        },
        nowcast={'key': current, 'label': label(current), 'observado': round(observed_now), 'projecao': round(nowcast_value),
                 'low': round(observed_now + low), 'high': round(observed_now + high),
                 'dias_decorridos': elapsed, 'dias_mes': days_in_month},
        forecast=forecast,
        media_3m=round(mean3, 1),
        delta_pct=round((forecast[0]['value'] - mean3) / mean3 * 100) if mean3 else None,
        trimestre=sum(item['value'] for item in forecast),
        aviso='' if candidates else 'Histórico curto: previsão sem validação por backtest.',
    )
    return payload


# ---------------------------------------------------------------------------------------------- por PN

def _weights() -> list[float]:
    return [0.5 ** (age / PN_HALF_LIFE) for age in range(PN_WINDOW)]


def _binomial_tail(k: int, n: int) -> float:
    """P(X >= k) para X ~ Binomial(n, 0.5)."""
    return sum(math.comb(n, i) for i in range(k, n + 1)) / (2 ** n) if n else 1.0


def _pn_counts(index: de.DetectionIndex, sources: set[str]) -> tuple[dict, dict]:
    counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    meta: dict[str, dict] = {}
    for occ in index.occurrences:
        if not (occ.date and occ.pn and occ.source in sources):
            continue
        counts[occ.pn][month_key(occ.date)] += 1
        info = meta.setdefault(occ.pn, {'part_number': occ.part_number, 'part_name': occ.part_name, 'last': occ})
        if occ.date > info['last'].date or (occ.date == info['last'].date and occ.bqr and not info['last'].bqr):
            info['last'] = occ
        if not info['part_name'] and occ.part_name:
            info['part_name'] = occ.part_name
    return counts, meta


def _prior(counts: dict, last_complete: str) -> tuple[float, float]:
    """Gamma(alfa, beta) ajustada por momentos às taxas mensais dos PNs ativos (empirical Bayes)."""
    rates = [sum(monthly.get(shift(last_complete, -age), 0) for age in range(PN_WINDOW)) / PN_WINDOW
             for monthly in counts.values() if any(monthly.get(shift(last_complete, -age)) for age in range(PN_WINDOW))]
    if not rates:
        return 0.0, 1.0
    mean = sum(rates) / len(rates)
    variance = sum((rate - mean) ** 2 for rate in rates) / len(rates)
    extra = max(variance - mean / PN_WINDOW, 1e-6)  # desconta a variação de Poisson
    beta = mean / extra
    return mean * beta, beta


def _rate(monthly: dict[str, int], last_complete: str, prior: tuple[float, float]) -> float:
    """Taxa mensal esperada: contagens recentes pesam mais (meia-vida) e PNs com pouco histórico
    são puxados para a média geral (evita superestimar quem teve um surto isolado)."""
    weights = _weights()
    numerator = sum(w * monthly.get(shift(last_complete, -age), 0) for age, w in enumerate(weights))
    alpha, beta = prior
    return (numerator + alpha) / (sum(weights) + beta)


def part_forecast(index: de.DetectionIndex, series: str, today: date, limit: int = 50) -> dict:
    sources = SERIES[series]['sources']
    counts, meta = _pn_counts(index, sources)
    current = month_key(today)
    last_complete = shift(current, -1)
    window_keys = [shift(last_complete, -age) for age in range(PN_WINDOW)]

    prior = _prior(counts, last_complete)
    items = []
    for pn, monthly in counts.items():
        if not any(monthly.get(key) for key in window_keys):
            continue
        rate = _rate(monthly, last_complete, prior)
        recent = sum(monthly.get(shift(last_complete, -age), 0) for age in range(3))
        previous = sum(monthly.get(shift(last_complete, -age), 0) for age in range(3, 6))
        n = recent + previous
        trend = 'estavel'
        if n >= 4:
            if _binomial_tail(recent, n) < 0.05:
                trend = 'alta'
            elif _binomial_tail(previous, n) < 0.05:
                trend = 'queda'
        info = meta[pn]
        last = info['last']
        items.append({
            'part_number': info['part_number'], 'part_name': info['part_name'],
            'esperado': round(rate, 2), 'probabilidade': round((1 - math.exp(-rate)) * 100),
            'ultimos_3m': recent, 'anteriores_3m': previous, 'mes_atual': monthly.get(current, 0),
            'tendencia': trend, 'ultima': last.date.strftime('%d/%m/%Y'), 'ultimo_bqr': last.bqr,
            'serie_meses': [monthly.get(key, 0) for key in reversed(window_keys)],
        })
    items.sort(key=lambda item: (item['esperado'], item['ultimos_3m'], item['mes_atual']), reverse=True)

    # Acerto do ranking: a mesma regra, rodada com os dados disponíveis em cada um dos últimos
    # BACKTEST_PN meses fechados, prevendo o mês seguinte (que já aconteceu).
    hits = predicted = actual = top_total = active_total = evaluated = 0
    months = []
    for back in range(BACKTEST_PN, 0, -1):
        target = shift(last_complete, -(back - 1))
        close = shift(target, -1)
        prior_bt = _prior(counts, close)
        ranking = sorted(((_rate(m, close, prior_bt), m.get(target, 0)) for m in counts.values()
                          if any(m.get(shift(close, -age)) for age in range(PN_WINDOW))), reverse=True)
        top = ranking[:PN_TOP]
        month_hits = sum(1 for _rate_value, real in top if real > 0)
        hits += month_hits
        top_total += len(top)
        predicted += sum(rate for rate, _real in top)
        actual += sum(real for _rate_value, real in top)
        active_total += sum(1 for _rate_value, real in ranking if real > 0)
        evaluated += len(ranking)
        months.append({'mes': label(target), 'acertos': month_hits, 'top': len(top)})
    backtest_info = {
        'meses': months, 'acertos': hits, 'top': top_total,
        'precisao_pct': round(hits / top_total * 100) if top_total else None,
        'taxa_base_pct': round(active_total / evaluated * 100) if evaluated else None,
        'calibracao_pct': round(actual / predicted * 100) if predicted else None,
    }
    return {'serie': series, 'label': SERIES[series]['label'], 'mes_previsto': label(shift(current, 1)),
            'total_pns': len(items), 'items': items[:limit], 'backtest': backtest_info,
            'janela_meses': PN_WINDOW, 'meia_vida_meses': PN_HALF_LIFE}


def build_overview(index: de.DetectionIndex, today: date) -> dict:
    return {
        'referencia': today.strftime('%d/%m/%Y'),
        'mes_atual': label(month_key(today)),
        'proximo_mes': label(shift(month_key(today), 1)),
        'series': [forecast_series(index, key, today) for key in SERIES],
    }
