"""Acompanhamento de inspetores e recuperadores: horas apontadas, lançamentos e acessos.

Horas apontadas por tipo de lançamento (não é registro de ponto/presença):
  * Inspeção e Retrabalho: quantidade × tempo padrão por peça do código da atividade (coluna ``tempo``, HH:MM:SS),
    a mesma regra de Custos Não Qualidade;
  * Rotas: tempo cronometrado entre início e encerramento (``tempo_gasto``, horas). Rota em andamento ou
    encerrada automaticamente por esquecimento não soma horas;
  * Atendimento a Linha: tempo informado pelo inspetor (``tempo_gasto_min``, minutos).
Acessos vêm de ``user_access_daily`` (login e navegação, desde out/2026) e o último acesso de ``user_sessions``.
"""

import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from statistics import median
import unicodedata

from flask import render_template, request

from app.db_sqlite import SQE_ATENDIMENTO_LINHA_TABLE, SQE_ROTAS_ATIVIDADES_TABLE, get_db_path
from app.routes import bp, login_required
from app.routes.sqe.registros.rotas_atividades import AUTO_CLOSE_STATUS
from app.timezone_utils import brasilia_now


KINDS = ('inspecao', 'retrabalho', 'rota', 'atendimento', 'amostrais', 'bqr')
KIND_LABELS = {
    'inspecao': 'Inspeções',
    'retrabalho': 'Retrabalhos',
    'rota': 'Rotas',
    'atendimento': 'Atend. Linha',
    'amostrais': 'Amostrais',
    'bqr': 'BQRs',
}
# Tipos que somam horas; STD_KINDS dependem do tempo padrão por peça.
TIMED_KINDS = ('inspecao', 'retrabalho', 'rota', 'atendimento')
STD_KINDS = ('inspecao', 'retrabalho')
# Resultados do Atendimento a Linha que confirmam um problema real.
PROCEDENTES = ('Problema Fornecedor', 'Problema Processo')
ROLES = (
    ('inspetor', 'Inspetores', 'Inspetor', 'inspetor'),
    ('recuperador', 'Recuperadores', 'Recuperador', 'recuperador'),
)
ROLE_LABELS = {key: singular for key, _, singular, _ in ROLES}
TURNO_OPTIONS = ('1°', '2°', '3°', 'ADM', '12*36')
NO_TURNO = 'Sem turno'
# Um único lançamento acima de um turno de 12 h indica quantidade ou tempo padrão provavelmente errados:
# fica sinalizado e visível no detalhe, mas não soma horas (nem entra em peças/h).
ATYPICAL_SECONDS = 12 * 3600
ITEMS_LIMIT = 80  # lançamentos recentes por pessoa enviados ao detalhe
SORTS = {
    'horas': 'Mais horas',
    'sem_acesso': 'Mais dias sem acesso',
    'lancamentos': 'Mais lançamentos',
    'sem_lancamento': 'Mais dias sem lançamento',
    'rotas': 'Mais rotas',
    'atendimentos': 'Mais atendimentos',
    'nome': 'Nome',
}

# Colunas opcionais por tabela: tempo padrão por peça, quantidades OK/NG, tempo medido e situação.
EXTRA_COLUMNS = {
    'bd_inputdados_inspecao': {'tempo': 'tempo', 'ok': 'qtd_ok', 'ng': 'qtd_ng'},
    'bd_inputdados_retrabalho': {'tempo': 'tempo'},
    SQE_ROTAS_ATIVIDADES_TABLE: {'ng': 'qtd_ng', 'horas': 'tempo_gasto', 'fim': 'data_fim', 'status': 'status', 'detalhe': 'part_number'},
    SQE_ATENDIMENTO_LINHA_TABLE: {'minutos': 'tempo_gasto_min', 'status': 'resultado_inspecao'},
}


def _connect(bind='sqe'):
    path = Path(get_db_path(bind)).resolve()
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
        ('rota', SQE_ROTAS_ATIVIDADES_TABLE, "COALESCE(NULLIF(TRIM(data_inicio), ''), data)", 'colaborador', 'COALESCE(qtd_ok, 0) + COALESCE(qtd_ng, 0)', 'id_rota', 'predio', ''),
        ('atendimento', SQE_ATENDIMENTO_LINHA_TABLE, 'data', 'colaborador', '1', 'peca_inspecionada', 'predio', ''),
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


def _role_of(cargo):
    folded = _fold(cargo)
    for key, _, _, token in ROLES:
        if token in folded:
            return key
    return ''


def _read_roster():
    """Somente inspetores e recuperadores do cadastro de Usuários."""
    with closing(_connect('core')) as connection:
        columns = {str(row[1]).lower() for row in connection.execute('PRAGMA table_info(usuarios)')}
        turno = 'Turno' if 'turno' in columns else "''"
        rows = connection.execute(
            f'SELECT Matricula, Nome, Colaborador, Setor, Cargo, {turno} AS Turno FROM usuarios ORDER BY Nome'
        ).fetchall()
    people = []
    for row in rows:
        role = _role_of(row['Cargo'])
        if not role or row['Matricula'] is None:
            continue
        people.append({
            'key': f"id:{int(row['Matricula'])}",
            'matricula': int(row['Matricula']),
            'name': _person(row['Colaborador'] or row['Nome']),
            'bare_name': _person(row['Nome']),
            'sector': str(row['Setor'] or '').strip() or 'Não informado',
            'cargo': str(row['Cargo'] or '').strip(),
            'role': role,
            'turno': str(row['Turno'] or '').strip(),
        })
    return people


def _read_access(start, end):
    """Acessos por dia no período (user_access_daily) e último acesso conhecido (todas as fontes)."""
    daily = defaultdict(dict)
    last = {}
    tracked_since = None
    with closing(_connect('core')) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'user_access_daily' in tables:
            for row in connection.execute(
                'SELECT matricula, dia, logins, hits FROM user_access_daily WHERE dia BETWEEN ? AND ?',
                (start.isoformat(), end.isoformat()),
            ):
                daily[int(row['matricula'])][row['dia']] = {'logins': int(row['logins'] or 0), 'hits': int(row['hits'] or 0)}
            for row in connection.execute('SELECT matricula, MAX(last_seen) AS last FROM user_access_daily GROUP BY matricula'):
                last[int(row['matricula'])] = str(row['last'] or '')
            first = connection.execute('SELECT MIN(dia) FROM user_access_daily').fetchone()[0]
            tracked_since = first or None
        if 'user_sessions' in tables:
            for row in connection.execute('SELECT matricula, last_seen FROM user_sessions'):
                value = str(row['last_seen'] or '')
                if value and value > last.get(int(row['matricula']), ''):
                    last[int(row['matricula'])] = value
    return {'daily': dict(daily), 'last': last, 'tracked_since': tracked_since}


def _quantity(value):
    try:
        return max(0, int(float(str(value or '0').replace(',', '.'))))
    except (TypeError, ValueError):
        return 0


def _decimal(value):
    try:
        number = float(str(value if value is not None else '').strip().replace(',', '.') or 0)
    except (TypeError, ValueError):
        return 0.0
    return number if number > 0 else 0.0


def _seconds(value):
    """Tempo padrão por peça (HH:MM:SS, MM:SS ou segundos), mesma leitura de Custos Não Qualidade."""
    text = str(value or '').strip()
    if not text:
        return 0
    parts = text.split(':')
    try:
        if len(parts) == 3:
            hours, minutes, secs = (int(float(part or 0)) for part in parts)
            return max(0, hours * 3600 + minutes * 60 + secs)
        if len(parts) == 2:
            minutes, secs = (int(float(part or 0)) for part in parts)
            return max(0, minutes * 60 + secs)
        return max(0, int(float(text.replace(',', '.'))))
    except (TypeError, ValueError):
        return 0


def _clock(value):
    """Minutos do dia a partir de 'DD/MM/YYYY HH:MM' ou 'YYYY-MM-DD HH:MM'; None sem horário."""
    match = re.search(r'[ T](\d{1,2}):(\d{2})', str(value or ''))
    if not match:
        return None
    hours, minutes = int(match.group(1)), int(match.group(2))
    return hours * 60 + minutes if hours < 24 and minutes < 60 else None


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


def _table_columns(connection, table):
    return {str(row[1]).lower() for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _read_launches(connection, start, end):
    launches = []
    seen_bqrs = set()
    for kind, table, date_value, person_value, quantity, reference, building, extra_filter in _sources():
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is None:
            continue
        columns = _table_columns(connection, table)
        extras = {alias: (column if column.lower() in columns else 'NULL')
                  for alias, column in EXTRA_COLUMNS.get(table, {}).items()}
        extra_select = ''.join(f', {column} AS x_{alias}' for alias, column in extras.items())
        day = _day_sql(date_value)
        where = f'{day} BETWEEN ? AND ?'
        if extra_filter:
            where += f' AND {extra_filter}'
        rows = connection.execute(
            f'SELECT id, {day} AS day, {date_value} AS raw_date, {person_value} AS person, '
            f'{quantity} AS quantity, {reference} AS reference, {building} AS building{extra_select} '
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
            qty = _quantity(row['quantity'])
            ok = _quantity(row['x_ok']) if 'ok' in extras else 0
            ng = _quantity(row['x_ng']) if 'ng' in extras else 0
            if kind == 'inspecao' and qty == 0:
                qty = ok + ng
            unit = _seconds(row['x_tempo']) if 'tempo' in extras else 0
            status = str(row['x_status'] or '').strip() if 'status' in extras else ''
            state, seconds = '', 0
            if kind in STD_KINDS:
                seconds = unit * qty
            elif kind == 'rota':
                if not str(row['x_fim'] or '').strip():
                    state = 'andamento'
                elif status == AUTO_CLOSE_STATUS:
                    state = 'auto'  # esquecida aberta: as horas automáticas não são trabalho medido
                else:
                    seconds = round(_decimal(row['x_horas']) * 3600)
            elif kind == 'atendimento':
                seconds = round(_decimal(row['x_minutos']) * 60)
            launches.append({
                'kind': kind,
                'day': row['day'],
                'person': _person(row['person']),
                'building': _building(row['building']),
                'quantity': qty,
                'reference': ref or '—',
                'detail': str(row['x_detalhe'] or '').strip() if 'detalhe' in extras else '',
                'status': status,
                'state': state,
                'id': row['id'],
                'clock': _clock(row['raw_date']),
                'unit_seconds': unit,
                'seconds': seconds,
                'ng': ng,
            })
    return launches


def _read_buildings(connection):
    places = set()
    for _, table, _, _, _, _, building, _ in _sources():
        if building == "''":
            continue
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is None:
            continue
        places.update(_building(row[0]) for row in connection.execute(f'SELECT DISTINCT {building} FROM "{table}"'))
    return sorted(places, key=_fold)


def _identity_resolver(roster):
    indexed = {person['key'] for person in roster}
    by_name = defaultdict(list)
    for person in roster:
        by_name[_fold(person['bare_name'])].append(person['key'])

    def resolve(value):
        key = _person_key(value)
        if key in indexed:
            return key
        if key.startswith('name:') and len(by_name[key[5:]]) == 1:
            return by_name[key[5:]][0]
        return None

    return resolve


def _access_tone(days):
    if days is None:
        return 'never'
    if days == 0:
        return 'today'
    if days <= 2:
        return 'recent'
    if days <= 6:
        return 'warning'
    return 'stale'


def _new_person(person, days):
    return {
        **person,
        'role_label': ROLE_LABELS[person['role']],
        'counts': {kind: 0 for kind in KINDS},
        'seconds': {kind: 0 for kind in TIMED_KINDS},
        'pieces': {kind: 0 for kind in ('inspecao', 'retrabalho', 'rota', 'amostrais')},
        'timed_pieces': {kind: 0 for kind in TIMED_KINDS},
        'timed_launches': {kind: 0 for kind in TIMED_KINDS},
        'ng': 0, 'missing_std': 0, 'atypical': 0,
        'rota_ng': 0, 'rota_ng_routes': 0, 'rota_open': 0, 'rota_auto': 0, 'procedentes': 0,
        'launch_days': set(), 'windows': defaultdict(lambda: [None, None]),
        'daily': {day: {'seconds': 0, 'counts': {kind: 0 for kind in KINDS}, 'logins': 0, 'access': False} for day in days},
        'items': [],
    }


def _finish_person(p, today, span):
    hours = sum(p['seconds'].values()) / 3600
    kind_hours = {kind: p['seconds'][kind] / 3600 for kind in TIMED_KINDS}
    insp_hours = kind_hours['inspecao']
    rew_hours = kind_hours['retrabalho']
    active_days = len(p['launch_days'])
    rota_pieces = p['pieces']['rota']
    atendimentos = p['counts']['atendimento']
    measured_atend = p['timed_launches']['atendimento']
    windows = [end - begin for begin, end in p['windows'].values() if begin is not None and end is not None]
    last_access = p.get('last_access_raw') or ''
    last_access_day = None
    try:
        last_access_day = date.fromisoformat(last_access[:10]) if last_access else None
    except ValueError:
        last_access_day = None
    days_without = max(0, (today - last_access_day).days) if last_access_day else None
    last_launch = max(p['launch_days']) if p['launch_days'] else None
    inspected = p['pieces']['inspecao']
    return {
        'key': p['key'], 'matricula': p['matricula'], 'name': p['name'], 'bare_name': p['bare_name'],
        'role': p['role'], 'role_label': p['role_label'], 'turno': p['turno'], 'cargo': p['cargo'],
        'counts': p['counts'], 'launches': sum(p['counts'].values()),
        'hours': hours, 'insp_hours': insp_hours, 'rew_hours': rew_hours, 'kind_hours': kind_hours,
        'mix': [{'kind': kind, 'pct': round(kind_hours[kind] / hours * 100, 1)} for kind in TIMED_KINDS if kind_hours[kind]] if hours else [],
        'active_days': active_days, 'days_without_launch': span - active_days,
        'hours_per_day': hours / active_days if active_days else None,
        'window_minutes': sum(windows) / len(windows) if windows else None,
        'inspected': inspected, 'ng': p['ng'], 'ng_pct': p['ng'] / inspected * 100 if inspected else None,
        'insp_rate': p['timed_pieces']['inspecao'] / insp_hours if insp_hours else None,
        'reworked': p['pieces']['retrabalho'],
        'rew_rate': p['timed_pieces']['retrabalho'] / rew_hours if rew_hours else None,
        'samples_pieces': p['pieces']['amostrais'],
        'rota_pieces': rota_pieces, 'rota_ng': p['rota_ng'], 'rota_ng_routes': p['rota_ng_routes'],
        'rota_ng_pct': p['rota_ng'] / rota_pieces * 100 if rota_pieces else None,
        'rota_open': p['rota_open'], 'rota_auto': p['rota_auto'],
        'procedentes': p['procedentes'], 'procedentes_pct': p['procedentes'] / atendimentos * 100 if atendimentos else None,
        'atend_avg_min': p['seconds']['atendimento'] / 60 / measured_atend if measured_atend else None,
        'atend_measured': measured_atend,
        'missing_std': p['missing_std'], 'atypical': p['atypical'],
        'access_days': sum(1 for day in p['daily'].values() if day['access']),
        'logins': sum(day['logins'] for day in p['daily'].values()),
        'last_access': (last_access_day.strftime('%d/%m/%Y') + (f' {last_access[11:16]}' if len(last_access) >= 16 else '')) if last_access_day else None,
        'days_without_access': days_without,
        'access_tone': _access_tone(days_without),
        'last_launch': date.fromisoformat(last_launch).strftime('%d/%m/%Y') if last_launch else None,
        'daily': [
            {'date': day, 'label': date.fromisoformat(day).strftime('%d/%m'), 'weekday': 'STQQSSD'[date.fromisoformat(day).weekday()],
             'hours': values['seconds'] / 3600, 'counts': values['counts'], 'logins': values['logins'], 'access': values['access']}
            for day, values in p['daily'].items()
        ],
        'items': sorted(p['items'], key=lambda item: (item['day'], item['clock'] or 0), reverse=True)[:ITEMS_LIMIT],
    }


def _cargo_key(value):
    return _fold(value) or 'nao informado'


def _report(launches, start, end, *, roster=(), access=None, today=None, role='', turno='', building='',
            search='', sort='horas', cargos=()):
    today = today or end
    access = access or {'daily': {}, 'last': {}, 'tracked_since': None}
    span = (end - start).days + 1
    days = [(start + timedelta(days=offset)).isoformat() for offset in range(span)]
    role = role if role in ROLE_LABELS else ''
    turno = turno if turno in TURNO_OPTIONS or turno == NO_TURNO else ''
    sort = sort if sort in SORTS else 'horas'
    folded_search = _fold(search)
    selected_building = _fold(building)
    # Cargos do cadastro (multisseleção); vazio = todos os cargos de inspetor/recuperador.
    cargo_options = sorted({person['cargo'] or 'Não informado' for person in roster}, key=_fold)
    available_cargos = {_cargo_key(option): option for option in cargo_options}
    selected_cargos = [available_cargos[key] for key in dict.fromkeys(_cargo_key(c) for c in cargos or ()) if key in available_cargos]
    cargo_keys = {_cargo_key(c) for c in selected_cargos}

    def visible(person):
        if role and person['role'] != role:
            return False
        if cargo_keys and _cargo_key(person['cargo']) not in cargo_keys:
            return False
        if turno == NO_TURNO and person['turno']:
            return False
        if turno and turno != NO_TURNO and person['turno'] != turno:
            return False
        return not folded_search or folded_search in _fold(person['name']) or folded_search in _fold(person['bare_name'])

    roster = [person for person in roster if visible(person)]
    resolve = _identity_resolver(roster)
    people = {person['key']: _new_person(person, days) for person in roster}
    for person in people.values():
        person['last_access_raw'] = access['last'].get(person['matricula'], '')
        for day, values in access['daily'].get(person['matricula'], {}).items():
            if day in person['daily']:
                person['daily'][day]['logins'] = values['logins']
                person['daily'][day]['access'] = bool(values['logins'] or values['hits'])

    daily_team = {day: {'seconds': {kind: 0 for kind in TIMED_KINDS}, 'counts': {kind: 0 for kind in KINDS}, 'people_access': 0}
                  for day in days}
    missing_std = atypical = not_counted = 0
    for item in launches:
        if selected_building and _fold(item['building']) != selected_building:
            continue
        key = resolve(item['person'])
        if key is None:
            continue
        p = people[key]
        kind, day = item['kind'], item['day']
        p['counts'][kind] += 1
        p['launch_days'].add(day)
        p['daily'][day]['counts'][kind] += 1
        daily_team[day]['counts'][kind] += 1
        if item.get('clock') is not None:
            window = p['windows'][day]
            window[0] = item['clock'] if window[0] is None else min(window[0], item['clock'])
            window[1] = item['clock'] if window[1] is None else max(window[1], item['clock'])
        counted = 0
        flag = ''
        if kind in p['pieces']:
            p['pieces'][kind] += item['quantity']
        if kind == 'inspecao':
            p['ng'] += item.get('ng', 0)
        elif kind == 'rota':
            p['rota_ng'] += item.get('ng', 0)
            p['rota_ng_routes'] += item.get('status') == 'NG'
            p['rota_open'] += item.get('state') == 'andamento'
            p['rota_auto'] += item.get('state') == 'auto'
        elif kind == 'atendimento':
            p['procedentes'] += item.get('status') in PROCEDENTES
        if kind in TIMED_KINDS:
            if kind in STD_KINDS and not item.get('unit_seconds'):
                p['missing_std'] += 1
                missing_std += 1
                flag = 'sem tempo'
            elif item.get('state') == 'andamento':
                flag = 'em andamento'
            elif item.get('state') == 'auto':
                not_counted += 1
                flag = 'encerrada auto.'
            elif item['seconds'] > ATYPICAL_SECONDS:
                p['atypical'] += 1
                atypical += 1
                flag = 'atípico'
            else:
                counted = item['seconds']
                p['seconds'][kind] += counted
                p['timed_pieces'][kind] += item['quantity']
                p['timed_launches'][kind] += 1
                p['daily'][day]['seconds'] += counted
                daily_team[day]['seconds'][kind] += counted
        p['items'].append({**item, 'counted_hours': counted / 3600, 'flag': flag})

    for person in people.values():
        for day, values in person['daily'].items():
            if values['access']:
                daily_team[day]['people_access'] += 1

    cards = [_finish_person(person, today, span) for person in people.values()]
    max_hours = max((card['hours'] for card in cards), default=0)
    for card in cards:
        card['bar'] = round(card['hours'] / max_hours * 100, 1) if max_hours else 0
    sorters = {
        'horas': lambda c: (-c['hours'], -c['launches'], _fold(c['name'])),
        'sem_acesso': lambda c: (c['days_without_access'] is not None, -(c['days_without_access'] or 0), _fold(c['name'])),
        'lancamentos': lambda c: (-c['launches'], -c['hours'], _fold(c['name'])),
        'sem_lancamento': lambda c: (-c['days_without_launch'], _fold(c['name'])),
        'rotas': lambda c: (-c['counts']['rota'], -c['hours'], _fold(c['name'])),
        'atendimentos': lambda c: (-c['counts']['atendimento'], -c['hours'], _fold(c['name'])),
        'nome': lambda c: _fold(c['name']),
    }
    cards.sort(key=sorters[sort])

    def team(group):
        hours = sum(card['hours'] for card in group)
        inspected = sum(card['inspected'] for card in group)
        ng = sum(card['ng'] for card in group)
        rota_pieces = sum(card['rota_pieces'] for card in group)
        rota_ng = sum(card['rota_ng'] for card in group)
        atendimentos = sum(card['counts']['atendimento'] for card in group)
        procedentes = sum(card['procedentes'] for card in group)
        kind_hours = {kind: sum(card['kind_hours'][kind] for card in group) for kind in TIMED_KINDS}
        measured_atend = sum(card['atend_measured'] for card in group)
        per_day = [card['hours_per_day'] for card in group if card['hours_per_day']]
        return {
            'people': len(group),
            'with_launch': sum(1 for card in group if card['launches']),
            'hours': hours,
            'insp_hours': kind_hours['inspecao'],
            'rew_hours': kind_hours['retrabalho'],
            'kind_hours': kind_hours,
            'median_hours_per_day': median(per_day) if per_day else None,
            'counts': {kind: sum(card['counts'][kind] for card in group) for kind in KINDS},
            'inspected': inspected, 'ng': ng, 'ng_pct': ng / inspected * 100 if inspected else None,
            'reworked': sum(card['reworked'] for card in group),
            'rota_pieces': rota_pieces, 'rota_ng': rota_ng, 'rota_ng_pct': rota_ng / rota_pieces * 100 if rota_pieces else None,
            'rota_ng_routes': sum(card['rota_ng_routes'] for card in group),
            'rota_open': sum(card['rota_open'] for card in group),
            'rota_auto': sum(card['rota_auto'] for card in group),
            'procedentes': procedentes, 'procedentes_pct': procedentes / atendimentos * 100 if atendimentos else None,
            'atend_avg_min': kind_hours['atendimento'] * 60 / measured_atend if measured_atend else None,
            'access_today': sum(1 for card in group if card['days_without_access'] == 0),
            'access_stale': sum(1 for card in group if card['access_tone'] in ('warning', 'stale', 'never')),
            'never_access': sum(1 for card in group if card['days_without_access'] is None),
            'logins': sum(card['logins'] for card in group),
            'access_days': sum(card['access_days'] for card in group),
            'avg_access_days': (sum(card['access_days'] for card in group) / len(group)) if group else None,
        }

    max_team_seconds = max((sum(values['seconds'].values()) for values in daily_team.values()), default=0)
    return {
        'span': span,
        'cards': cards,
        'team': team(cards),
        'roles': [{'key': key, 'label': label, 'team': team([card for card in cards if card['role'] == key])}
                  for key, label, _, _ in ROLES],
        'missing_std': missing_std,
        'atypical': atypical,
        'not_counted': not_counted,
        'days': [{
            'date': day, 'label': date.fromisoformat(day).strftime('%d/%m'),
            'seconds': values['seconds'], 'total_seconds': sum(values['seconds'].values()),
            'counts': values['counts'], 'people_access': values['people_access'],
        } for day, values in daily_team.items()],
        'max_team_seconds': max_team_seconds,
        'tracked_since': access.get('tracked_since'),
        'selected_role': role, 'selected_turno': turno, 'sort': sort,
        'turno_options': list(TURNO_OPTIONS) + [NO_TURNO],
        'cargo_options': cargo_options, 'selected_cargos': selected_cargos,
    }


def _fmt_hours(hours):
    """Horas decimais em 'H h MM' (ex.: 7 h 05); '—' para None."""
    if hours is None:
        return '—'
    minutes = int(round(hours * 60))
    return f'{minutes // 60} h {minutes % 60:02d}'


def _fmt_num(value, digits=0):
    if value is None:
        return '—'
    text = f'{value:,.{digits}f}'
    return text.replace(',', 'X').replace('.', ',').replace('X', '.')


def _fmt_date(value):
    try:
        return date.fromisoformat(str(value)[:10]).strftime('%d/%m/%Y')
    except (TypeError, ValueError):
        return ''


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
    filters = {
        'role': str(request.args.get('funcao') or '').strip()[:20],
        'turno': str(request.args.get('turno') or '').strip()[:20],
        'building': str(request.args.get('predio') or '').strip()[:100],
        'search': str(request.args.get('colaborador') or '').strip()[:100],
        'sort': str(request.args.get('ordem') or 'horas').strip()[:20],
        'cargos': [str(value).strip()[:60] for value in request.args.getlist('cargo')[:20] if str(value).strip()],
    }
    buildings = []
    try:
        with closing(_connect('sqe')) as connection:
            launches = _read_launches(connection, start, end)
            buildings = _read_buildings(connection)
    except sqlite3.Error:
        launches = []
        error = 'Não foi possível carregar os lançamentos. Tente novamente em instantes.'
    try:
        roster = _read_roster()
        access = _read_access(start, end)
    except sqlite3.Error:
        roster, access = [], None
        error = error or 'Não foi possível carregar o cadastro de usuários.'
    report = _report(launches, start, end, roster=roster, access=access, today=today, **filters)
    presets = [(label, (today - timedelta(days=size - 1)).isoformat(), today.isoformat())
               for label, size in (('Hoje', 1), ('7 dias', 7), ('30 dias', 30), ('90 dias', 90))]
    return render_template(
        'dashboards/acompanhamento_colaboradores.html',
        system_name='dashboards', start=start.isoformat(), end=end.isoformat(),
        start_label=start.strftime('%d/%m/%Y'), end_label=end.strftime('%d/%m/%Y'),
        today_label=today.strftime('%d/%m/%Y'),
        filters=filters, buildings=buildings, error=error, report=report, presets=presets,
        kinds=KINDS, kind_labels=KIND_LABELS, timed_kinds=TIMED_KINDS, sorts=SORTS, roles=ROLES,
        atypical_hours=ATYPICAL_SECONDS // 3600,
        fmt_hours=_fmt_hours, fmt_num=_fmt_num, fmt_date=_fmt_date,
    )
