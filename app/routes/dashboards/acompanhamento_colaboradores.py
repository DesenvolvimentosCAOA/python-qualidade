"""Acompanhamento de inspetores e recuperadores: horas apontadas, lançamentos e acessos.

Horas apontadas por tipo de lançamento (não é registro de ponto/presença):
  * Inspeção e Retrabalho: quantidade × tempo padrão por peça do código da atividade (coluna ``tempo``, HH:MM:SS),
    a mesma regra de Custos Não Qualidade;
  * Rotas: tempo cronometrado entre início e encerramento (``tempo_gasto``, horas). Rota em andamento ou
    encerrada automaticamente por esquecimento não soma horas;
  * Atendimento a Linha: tempo informado pelo inspetor (``tempo_gasto_min``, minutos).
Acessos vêm de ``user_access_daily`` (login e navegação, desde out/2026) e o último acesso de ``user_sessions``.
"""

import sqlite3
from pathlib import Path

from flask import render_template, request

from app.db_sqlite import SQE_ATENDIMENTO_LINHA_TABLE, SQE_ROTAS_ATIVIDADES_TABLE, get_db_path
from app.routes import bp, login_required
from app.routes.sqe.registros.rotas_atividades import AUTO_CLOSE_STATUS
from app.timezone_utils import brasilia_now
from app.services.dashboards.acompanhamento_colaboradores import (
    ROLES,
    TIMED_KINDS,
    _fmt_date,
    _fmt_hours,
    _fmt_num,
    _period,  # noqa: F401 (usado pelos testes)
    _read_buildings,
)
from app.services.dashboards import acompanhamento_colaboradores as _servico
from app.services.dashboards import acompanhamento_pagina as _pagina
from app.services.dashboards.acompanhamento_colaboradores import KINDS, SORTS


KIND_LABELS = {
    'inspecao': 'Inspeções',
    'retrabalho': 'Retrabalhos',
    'rota': 'Rotas',
    'atendimento': 'Atend. Linha',
    'amostrais': 'Amostrais',
    'bqr': 'BQRs',
}
# Resultados do Atendimento a Linha que confirmam um problema real.
ROLE_LABELS = {key: singular for key, _, singular, _ in ROLES}
# Um único lançamento acima de um turno de 12 h indica quantidade ou tempo padrão provavelmente errados:
# fica sinalizado e visível no detalhe, mas não soma horas (nem entra em peças/h).
ATYPICAL_SECONDS = 12 * 3600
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


def _read_roster():
    return _servico._read_roster(_connect=_connect)


def _read_access(start, end):
    return _servico._read_access(start, end, _connect=_connect)


def _read_launches(connection, start, end):
    return _servico._read_launches(
        connection,
        start,
        end,
        AUTO_CLOSE_STATUS=AUTO_CLOSE_STATUS,
        EXTRA_COLUMNS=EXTRA_COLUMNS)


def _new_person(person, days):
    return _servico._new_person(person, days, ROLE_LABELS=ROLE_LABELS)


def _report(launches, start, end, *, roster=(), access=None, today=None, role='', turno='', building='',
            search='', sort='horas', cargos=()):
    return _servico._report(
        launches,
        start,
        end,
        roster=roster,
        access=access,
        today=today,
        role=role,
        turno=turno,
        building=building,
        search=search,
        sort=sort,
        cargos=cargos,
        ATYPICAL_SECONDS=ATYPICAL_SECONDS,
        ROLE_LABELS=ROLE_LABELS,
        _new_person=_new_person)


@bp.get('/dashboards/acompanhamento-colaboradores')
@login_required
def dashboards_acompanhamento_colaboradores():
    today = brasilia_now().date()
    page = _pagina.preparar_pagina(
        request.args, today, connect=_connect, read_launches=_read_launches, read_buildings=_read_buildings,
        read_roster=_read_roster, read_access=_read_access, build_report=_report)
    start, end = page['start'], page['end']
    return render_template(
        'dashboards/acompanhamento_colaboradores.html',
        system_name='dashboards', start=start.isoformat(), end=end.isoformat(),
        start_label=start.strftime('%d/%m/%Y'), end_label=end.strftime('%d/%m/%Y'),
        today_label=today.strftime('%d/%m/%Y'),
        filters=page['filters'], buildings=page['buildings'], error=page['error'], report=page['report'],
        presets=page['presets'],
        kinds=KINDS, kind_labels=KIND_LABELS, timed_kinds=TIMED_KINDS, sorts=SORTS, roles=ROLES,
        atypical_hours=ATYPICAL_SECONDS // 3600,
        fmt_hours=_fmt_hours, fmt_num=_fmt_num, fmt_date=_fmt_date,
    )
