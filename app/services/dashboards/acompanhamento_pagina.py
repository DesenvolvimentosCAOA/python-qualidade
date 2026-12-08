"""Regras de negocio de dashboards > acompanhamento de colaboradores: dados da página (sem HTTP).

Usado pela rota em app/routes/dashboards/acompanhamento_colaboradores.py; pode ser testado sem Flask."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import timedelta

from app.services.dashboards.acompanhamento_colaboradores import _period


def preparar_pagina(args, today, *, connect, read_launches, read_buildings, read_roster, read_access, build_report) -> dict:
    """Dados da página Acompanhamento de Colaboradores: período, filtros, prédios, relatório e atalhos de período."""
    error = None
    try:
        start, end = _period(args, today)
    except ValueError as exc:
        error = str(exc)
        start, end = today - timedelta(days=29), today
    filters = {
        'role': str(args.get('funcao') or '').strip()[:20],
        'turno': str(args.get('turno') or '').strip()[:20],
        'building': str(args.get('predio') or '').strip()[:100],
        'search': str(args.get('colaborador') or '').strip()[:100],
        'sort': str(args.get('ordem') or 'horas').strip()[:20],
        'cargos': [str(value).strip()[:60] for value in args.getlist('cargo')[:20] if str(value).strip()],
    }
    buildings = []
    try:
        with closing(connect('sqe')) as connection:
            launches = read_launches(connection, start, end)
            buildings = read_buildings(connection)
    except sqlite3.Error:
        launches = []
        error = 'Não foi possível carregar os lançamentos. Tente novamente em instantes.'
    try:
        roster = read_roster()
        access = read_access(start, end)
    except sqlite3.Error:
        roster, access = [], None
        error = error or 'Não foi possível carregar o cadastro de usuários.'
    report = build_report(launches, start, end, roster=roster, access=access, today=today, **filters)
    presets = [(label, (today - timedelta(days=size - 1)).isoformat(), today.isoformat())
               for label, size in (('Hoje', 1), ('7 dias', 7), ('30 dias', 30), ('90 dias', 90))]
    return {
        'start': start, 'end': end, 'filters': filters, 'buildings': buildings,
        'error': error, 'report': report, 'presets': presets,
    }
