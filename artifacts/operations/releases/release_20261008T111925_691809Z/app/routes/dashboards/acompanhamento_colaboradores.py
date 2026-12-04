"""Daily SQE launch activity by collaborator, read directly from its source tables."""

import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from math import ceil
from pathlib import Path
import unicodedata

from flask import render_template, request

from app.db_sqlite import get_db_path
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now


KINDS = ('inspecao', 'retrabalho', 'amostrais', 'bqr')
KIND_LABELS = {
    'inspecao': 'Inspeção',
    'retrabalho': 'Retrabalho',
    'amostrais': 'Amostrais',
    'bqr': 'BQRs',
}
PAGE_SIZE = 25


def _connect():
    path = Path(get_db_path('sqe')).resolve()
    connection = sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=15)
    connection.row_factory = sqlite3.Row
    return connection


def _day_sql(value):
    return (
        "CASE "
        f"WHEN {value} GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
        f"THEN substr({value},7,4)||'-'||substr({value},4,2)||'-'||substr({value},1,2) "
        f"WHEN {value} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
        f"THEN substr({value},1,10) ELSE NULL END"
    )


def _sources():
    return (
        ('inspecao', 'bd_inputdados_inspecao', 'data', 'colaborador', 'qtd_ttl', 'part_number', 'predio', ''),
        ('retrabalho', 'bd_inputdados_retrabalho', 'data', 'colaborador', 'qtd', 'part_number', 'predio', ''),
        ('amostrais', 'bd_atividades_amostrais', 'data', 'colaborador', 'qtd', 'part_number', 'predio', ''),
        ('bqr', 'id_ckd', "COALESCE(NULLIF(TRIM(emitted_at), ''), data)", 'colaborador', 'qtde', 'bqr', 'predio', "UPPER(TRIM(COALESCE(status_registro, 'ATIVO'))) != 'CANCELADO'"),
        ('bqr', 'id_subpartes', "COALESCE(NULLIF(TRIM(emitted_at), ''), \"Data\")", '"Colaborador"', '"Qtd_Subparte"', '"BQR"', "''", "UPPER(TRIM(COALESCE(status_registro, 'ATIVO'))) != 'CANCELADO'"),
    )


def _person(value):
    return re.sub(r'\s+', ' ', str(value or '').strip()) or 'Não informado'


def _building(value):
    return re.sub(r'\s+', ' ', str(value or '').strip()) or 'Não informado'


def _fold(value):
    plain = unicodedata.normalize('NFKD', str(value or ''))
    return re.sub(r'\s+', ' ', ''.join(char for char in plain if not unicodedata.combining(char))).strip().casefold()


def _person_key(value):
    label = _person(value)
    match = re.match(r'^(\d{1,8})\s*[-–]\s*', label)
    return f'id:{int(match.group(1))}' if match else f'name:{_fold(label)}'


def _read_roster():
    path = Path(get_db_path('core')).resolve()
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=15)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute('SELECT Matricula, Nome, Colaborador, Setor, Cargo FROM usuarios ORDER BY Nome').fetchall()
    people = []
    for row in rows:
        name = _person(row['Colaborador'] or row['Nome'])
        people.append({
            'key': f"id:{int(row['Matricula'])}" if row['Matricula'] is not None else _person_key(name),
            'name': name,
            'bare_name': _person(row['Nome']),
            'sector': str(row['Setor'] or '').strip() or 'Não informado',
            'cargo': str(row['Cargo'] or '').strip() or 'Não informado',
            'registered': True,
        })
    return people


def _identity_resolver(roster):
    indexed = {person['key']: person for person in roster}
    by_name = defaultdict(list)
    for person in roster:
        by_name[_fold(person['bare_name'])].append(person['key'])

    def resolve(value):
        key = _person_key(value)
        if key in indexed:
            return key
        if key.startswith('name:') and len(by_name[key[5:]]) == 1:
            return by_name[key[5:]][0]
        return key

    return resolve


def _quantity(value):
    try:
        return max(0, int(float(str(value or '0').replace(',', '.'))))
    except (TypeError, ValueError):
        return 0


def _period(args, today):
    default_start = today - timedelta(days=29)
    try:
        start = date.fromisoformat(args.get('inicio', default_start.isoformat()))
        end = date.fromisoformat(args.get('fim', today.isoformat()))
    except (TypeError, ValueError):
        raise ValueError('Informe datas válidas para o período.') from None
    if end < start or (end - start).days > 91:
        raise ValueError('Selecione um período de até 92 dias, com a data final após a inicial.')
    return start, end


def _read_launches(connection, start, end):
    launches = []
    seen_bqrs = set()
    for kind, table, date_value, person_value, quantity, reference, building, extra_filter in _sources():
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is None:
            continue
        day = _day_sql(date_value)
        where = f'{day} BETWEEN ? AND ?'
        if extra_filter:
            where += f' AND {extra_filter}'
        rows = connection.execute(
            f'SELECT id, {day} AS day, {person_value} AS person, '
            f'{quantity} AS quantity, {reference} AS reference, {building} AS building '
            f'FROM "{table}" WHERE {where} ORDER BY id DESC',
            (start.isoformat(), end.isoformat()),
        )
        for row in rows:
            try:
                date.fromisoformat(row['day'])
            except (TypeError, ValueError):
                continue
            ref = str(row['reference'] or '').strip()
            if kind == 'bqr' and ref:
                key = ref.casefold()
                if key in seen_bqrs:
                    continue
                seen_bqrs.add(key)
            launches.append({
                'kind': kind,
                'day': row['day'],
                'person': _person(row['person']),
                'building': _building(row['building']),
                'quantity': _quantity(row['quantity']),
                'reference': ref or '—',
                'id': row['id'],
            })
    return launches


def _read_latest_dates(connection, today):
    latest = {}
    buildings = set()
    for _, table, date_value, person_value, _, _, building, extra_filter in _sources():
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is None:
            continue
        day = _day_sql(date_value)
        where = f'{day} <= ?'
        if extra_filter:
            where += f' AND {extra_filter}'
        rows = connection.execute(
            f'SELECT {person_value} AS person, {building} AS building, {day} AS day '
            f'FROM "{table}" WHERE {where}',
            (today.isoformat(),),
        )
        for row in rows:
            try:
                date.fromisoformat(row['day'])
            except (TypeError, ValueError):
                continue
            place = _building(row['building'])
            buildings.add(place)
            key = (_person(row['person']), _fold(place))
            latest[key] = max(latest.get(key, ''), row['day'])
    return latest, sorted(buildings, key=_fold)


def _report(launches, start, end, selected_person='', page=1, *, roster=(), latest=None,
            building='', cargos=(), today=None):
    today = today or end
    latest = latest or {}
    resolve = _identity_resolver(roster)
    people_by_key = {person['key']: dict(person) for person in roster}

    def remember(name):
        key = resolve(name)
        if key not in people_by_key:
            people_by_key[key] = {
                'key': key, 'name': _person(name), 'bare_name': _person(name),
                'sector': 'Histórico', 'cargo': 'Sem cadastro', 'registered': False,
            }
        return key

    for name, _ in latest:
        remember(name)
    for item in launches:
        remember(item['person'])

    people = sorted({person['name'] for person in people_by_key.values()}, key=_fold)
    cargo_options = sorted({person.get('cargo') or 'Não informado' for person in people_by_key.values()}, key=_fold)
    requested_cargos = {_fold(cargo) for cargo in cargos}
    selected_cargos = [cargo for cargo in cargo_options if _fold(cargo) in requested_cargos]
    selected_cargo_keys = {_fold(cargo) for cargo in selected_cargos}
    search = _fold(selected_person.strip())
    visible_keys = {
        key for key, person in people_by_key.items()
        if not search or search in _fold(person['name']) or search in _fold(person['bare_name'])
        if not selected_cargo_keys or _fold(person.get('cargo') or 'Não informado') in selected_cargo_keys
    }
    selected_building = _fold(building)
    launches = [
        item for item in launches
        if remember(item['person']) in visible_keys
        and (not selected_building or _fold(item['building']) == selected_building)
    ]
    latest_by_key = {}
    for (name, place), day in latest.items():
        if selected_building and place != selected_building:
            continue
        key = remember(name)
        latest_by_key[key] = max(latest_by_key.get(key, ''), day)

    span = (end - start).days + 1
    days = [(start + timedelta(days=offset)).isoformat() for offset in range(span)]
    daily = {day: {kind: 0 for kind in KINDS} for day in days}
    totals = {kind: 0 for kind in KINDS}
    by_person = defaultdict(lambda: {kind: 0 for kind in KINDS})
    grouped = {}
    pieces = 0
    for item in launches:
        kind, day = item['kind'], item['day']
        key = resolve(item['person'])
        person = people_by_key[key]['name']
        totals[kind] += 1
        daily[day][kind] += 1
        by_person[person][kind] += 1
        if kind != 'bqr':
            pieces += item['quantity']
        group_key = (day, key)
        if group_key not in grouped:
            grouped[group_key] = {
                'day': day, 'day_label': date.fromisoformat(day).strftime('%d/%m/%Y'),
                'person': person, 'counts': {name: 0 for name in KINDS},
                'total': 0, 'items': [],
            }
        group = grouped[group_key]
        group['counts'][kind] += 1
        group['total'] += 1
        if len(group['items']) < 30:
            group['items'].append(item)

    rows = sorted(grouped.values(), key=lambda row: (row['day'], row['total'], row['person'].casefold()), reverse=True)
    page_count = max(1, ceil(len(rows) / PAGE_SIZE))
    page = min(max(1, page), page_count)
    roster_rows = []
    meter = {'today': 0, 'one_two': 0, 'three_six': 0, 'seven_plus': 0, 'never': 0}
    for key in visible_keys:
        person = people_by_key[key]
        if person['name'] == 'Não informado':
            continue
        last = latest_by_key.get(key)
        gap = max(0, (today - date.fromisoformat(last)).days) if last else None
        if gap is None:
            meter['never'] += 1
        elif gap == 0:
            meter['today'] += 1
        elif gap <= 2:
            meter['one_two'] += 1
        elif gap <= 6:
            meter['three_six'] += 1
        else:
            meter['seven_plus'] += 1
        counts = by_person[person['name']]
        roster_rows.append({
            **person, 'counts': counts, 'total': sum(counts.values()),
            'last': date.fromisoformat(last).strftime('%d/%m/%Y') if last else None,
            'days_without': gap,
        })
    roster_rows.sort(key=lambda item: (item['days_without'] is not None, -(item['days_without'] or 0), _fold(item['name'])))
    active_days = sum(1 for counts in daily.values() if sum(counts.values()))
    daily_max = max((sum(counts.values()) for counts in daily.values()), default=0)
    return {
        'totals': totals,
        'total': sum(totals.values()),
        'unattributed': sum(1 for item in launches if _person(item['person']) == 'Não informado'),
        'pieces': pieces,
        'daily_average': sum(totals.values()) / span,
        'active_days': active_days,
        'collaborators': sum(1 for name, counts in by_person.items()
                             if name != 'Não informado' and sum(counts.values()) > 0),
        'roster_total': len(roster_rows),
        'roster_rows': roster_rows,
        'without_period': sum(1 for person in roster_rows if person['total'] == 0),
        'stale_count': meter['three_six'] + meter['seven_plus'] + meter['never'],
        'meter': meter,
        'focus': roster_rows[0] if len(roster_rows) == 1 else None,
        'days': [{'date': day, 'label': date.fromisoformat(day).strftime('%d/%m'), 'counts': daily[day], 'total': sum(daily[day].values())} for day in days],
        'daily_max': daily_max,
        'rows': rows[(page - 1) * PAGE_SIZE:page * PAGE_SIZE],
        'row_total': len(rows),
        'page': page,
        'page_count': page_count,
        'people': people,
        'cargo_options': cargo_options,
        'selected_cargos': selected_cargos,
    }


@bp.get('/dashboards/acompanhamento-colaboradores')
@login_required
def dashboards_acompanhamento_colaboradores():
    today = brasilia_now().date()
    error = None
    try:
        start, end = _period(request.args, today)
    except ValueError as exc:
        error = str(exc)
        start, end = today - timedelta(days=29), today
    selected_person = str(request.args.get('colaborador') or '').strip()[:100]
    selected_building = str(request.args.get('predio') or '').strip()[:100]
    selected_cargos = [str(cargo).strip()[:100] for cargo in request.args.getlist('cargo')[:30]]
    try:
        page = int(request.args.get('page', 1))
    except (TypeError, ValueError):
        page = 1
    try:
        with closing(_connect()) as connection:
            launches = _read_launches(connection, start, end)
            latest, buildings = _read_latest_dates(connection, today)
        try:
            roster = _read_roster()
        except sqlite3.Error:
            roster = []
        report = _report(launches, start, end, selected_person, page, roster=roster,
                         latest=latest, building=selected_building, cargos=selected_cargos, today=today)
    except sqlite3.Error:
        error = 'Não foi possível carregar os lançamentos. Tente novamente em instantes.'
        buildings = []
        report = _report([], start, end, selected_person, page, building=selected_building,
                         cargos=selected_cargos, today=today)
    return render_template(
        'dashboards/acompanhamento_colaboradores.html',
        system_name='dashboards', start=start.isoformat(), end=end.isoformat(),
        selected_person=selected_person, selected_building=selected_building,
        buildings=buildings, error=error, report=report,
        kinds=KINDS, kind_labels=KIND_LABELS,
    )
