"""Regras de negocio de banco_dados > impacto_manufatura > base (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/impacto_manufatura/base.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any

from app.common.text import cell_text as _cell_value
from app.common.sql import quote_identifier as _quote


SOURCE_DEFS = {
    'body': {
        'label': 'Body',
        'table': 'BD_Impacto_Body',
        'columns': ['ID', 'Data', 'Inspetor', 'Barcode', 'Modelo', 'Barreira', 'Peça', 'Posição', 'Problema', 'Estação', 'Reparo Realizado', 'Intervalo', 'Criticidade'],
    },
    'fa': {
        'label': 'FA',
        'table': 'BD_Impacto_FA',
        'columns': [
            'Data', 'Inspetor', 'VIN/BARCODE', 'Modelo', 'Barreira', 'Peça',
            'Posição', 'Problema', 'Estação', 'Reparador', 'Reparo Realizado',
            'Descrição do Reparo', 'Status', 'Criticidade',
        ],
    },
    'fai': {
        'label': 'FAI',
        'table': 'BD_Impacto_FAI',
        'columns': ['ID', 'Data', 'Inspetor', 'VIN/Barcode', 'Modelo', 'Barreira', 'Peça', 'Posição', 'Problema', 'Estação', 'Reparo Realizado', 'Intervalo', 'Criticidade'],
    },
    'paint': {
        'label': 'Paint',
        'table': 'BD_Impacto_Paint',
        'columns': ['Inspetor', 'Barreira', 'Barcode', 'Modelo', 'Data', 'Peça', 'Posição', 'Problema', 'Resp', 'Criticidade'],
    },
    'pdi': {
        'label': 'PDI',
        'table': 'BD_Impacto_PDI',
        'columns': ['Data', 'Inspetor', 'VIN/Barcode', 'Modelo', 'Barreira', 'Peça', 'Posição', 'Problema', 'Estação', 'Reparo Realizado', 'Criticidade', 'Status', 'Data Liberação', 'Bateria', 'Serial'],
    },
}


def _normalize_header(value: Any) -> str:
    text = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'[^a-z0-9]+', '', text)


def _normalize_impacto_date_value(value: Any) -> str:
    raw = _cell_value(value)
    match = re.match(
        r'^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})(?P<suffix>.*)$',
        raw,
    )
    if not match:
        return raw
    try:
        parsed = date(
            int(match.group('year')),
            int(match.group('month')),
            int(match.group('day')),
        )
        swapped = date(parsed.year, parsed.day, parsed.month)
    except ValueError:
        return raw
    today = date.today()
    if parsed > today and swapped <= today and parsed.month != parsed.day:
        return f'{swapped.isoformat()}{match.group("suffix")}'
    return raw


def _impacto_version_from_model(value: Any) -> str:
    model = _normalize_header(value)
    if 'tiggo5x' in model or 'tiggo5' in model:
        return 'T19'
    if 'tiggo7' in model:
        return 'T1E'
    if 'tiggo83' in model or 'tiggo8' in model:
        return 'T18'
    if 'unit' in model:
        return 'S202'
    if 'cs75' in model:
        return 'C928'
    if 'cs55' in model:
        return 'C655'
    return ''


def _format_impacto_datetime(value: Any) -> str:
    raw = _normalize_impacto_date_value(value)
    if not raw:
        return ''

    if re.fullmatch(r'\d{4,5}(?:[.,]\d+)?', raw):
        try:
            excel_datetime = datetime(1899, 12, 30) + timedelta(days=float(raw.replace(',', '.')))
            return excel_datetime.strftime('%d/%m/%Y %H:%M:%S')
        except (ValueError, OverflowError):
            pass

    date_match = re.search(
        r'(?P<date>\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})'
        r'(?:[T\s]+(?P<time>\d{2}:\d{2}(?::\d{2})?))?',
        raw,
    )
    if not date_match:
        return raw
    date_text = date_match.group('date')
    time_text = date_match.group('time') or '00:00:00'
    if len(time_text) == 5:
        time_text += ':00'
    for date_format in ('%d/%m/%Y', '%Y-%m-%d'):
        try:
            parsed = datetime.strptime(f'{date_text} {time_text}', f'{date_format} %H:%M:%S')
            return parsed.strftime('%d/%m/%Y %H:%M:%S')
        except ValueError:
            continue
    return raw


def _source_def(source_key: str) -> dict:
    key = str(source_key or '').strip().lower()
    if key not in SOURCE_DEFS:
        raise KeyError('Origem SGQ inválida.')
    return SOURCE_DEFS[key]


MENU_NAME = 'Impacto Manuftura'


PAGE_NAME = 'Dados SGQ'


PARADAS_PAGE_NAME = 'Paradas de Linha'


MASTER_TABLE = 'BD_Impacto_Master'


MASTER_MAP_TABLE = 'BD_Impacto_Master_Map'


PARADAS_TABLE = 'bd_impacto_paradas_linha'


SOURCE_DEDUPE_COLUMN = '__dedupe_key'


MASTER_COLUMNS = [
    'Origem', 'Data', 'Turno', 'Inspetor', 'Barreira', 'Barcode', 'Modelo', 'Peça',
    'Problema', 'Posição', 'Estação', 'Criticidade', 'Status', 'Versão', 'Part Number', 'Part Name', 'BQR',
    'Status Melhoria', 'BP',
]


MASTER_SYNC_COLUMNS = ['Origem', 'Data', 'Turno', 'Inspetor', 'Barreira', 'Barcode', 'Modelo', 'Peça', 'Problema', 'Posição', 'Estação', 'Criticidade', 'Status', 'Versão']


MASTER_EDITABLE_COLUMNS = ['Part Number', 'Part Name', 'BQR', 'Status Melhoria', 'BP']


PARADAS_COLUMNS = [
    'Tipo',
    'Data',
    'Turno',
    'Horário',
    'Estacao',
    'Linha',
    'Tempo',
    'Responsável',
    'Líder',
    'Descricao',
    'Status',
    'Categoria',
    'Modelo',
    'Part_Number',
    'Part_Name',
    'BQR',
    'Status_Melhoria',
    'BP',
]


PARADAS_VALIDATION_COLUMNS = (
    'Modelo',
    'Part_Number',
    'Part_Name',
    'BQR',
    'Status_Melhoria',
    'BP',
)


PARADAS_IDENTITY_COLUMNS = [
    column for column in PARADAS_COLUMNS
    if column not in PARADAS_VALIDATION_COLUMNS and column != 'Turno'
]


MASTER_DISPOSITIONS = {
    'melhoria', 'improcedente', 'outro_responsavel', 'falha_pontual', 'liberacao_qa',
}


MASTER_RESPONSIBLE_BUILDINGS = {
    'FAI', 'Paint', 'Trim', 'Body', 'Logistica', 'PCP', 'Engenharia', 'CBU', 'QA', 'SMALL',
}


MASTER_FILTER_COLUMNS = {
    'origem': 'Origem',
    'modelo': 'Modelo',
    'barreira': 'Barreira',
    'criticidade': 'Criticidade',
    'status': 'Status',
    'status_melhoria': 'Status Melhoria',
}


MASTER_UNEVALUATED_LABEL = 'Não Avaliado'


SOURCE_FILTER_COLUMNS = {
    'modelo': 'Modelo',
    'barreira': 'Barreira',
    'criticidade': 'Criticidade',
}


IMPACTO_JOB_VERSIONS = ('T19', 'T1E', 'T18', 'S202', 'C928', 'C655')


IMPACTO_JOB_TABLE_PREFIXES = {
    'T19': 'job_chery_tiggo5_t19_',
    'T1E': 'job_chery_tiggo7_t1e_',
    'T18': 'job_chery_tiggo8_t18_',
    'S202': 'job_changan_s202_',
    'C928': 'job_changan_c928_',
    'C655': 'job_changan_c655_',
}


IMPACTO_NC_JOB_SOURCES = {
    'T19': ('job_nc_chery', 'tiggo5'),
    'T1E': ('job_nc_chery', 'tiggo7'),
    'T18': ('job_nc_chery', 'tiggo8'),
    'S202': ('job_nc_changan', 's202'),
    'C928': ('job_nc_changan', 'c928'),
    'C655': ('job_nc_changan', 'c655'),
}
