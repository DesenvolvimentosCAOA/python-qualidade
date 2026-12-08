"""Regras de negocio de fqe > campanhas (sem HTTP).

Usado pelas rotas em app/routes/fqe/campanhas.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
from typing import Any

from app.db_sqlite import get_conn
from app.schema.schema_fqe import CAMPAIGNS_TABLE, VINS_TABLE, ensure_campanhas
from app.common.text import strip_text as _text


LEGACY_TABLE = 'bd_campanhas_reparo_inspecao'  # SQE (somente leitura, para reservar IDs antigos)

# ISO 3779: 17 caracteres, sem I, O e Q.
VIN_PATTERN = re.compile(r'^[A-HJ-NPR-Z0-9]{17}$')

VIN_SUFFIX_PATTERN = re.compile(r'^[A-HJ-NPR-Z0-9]{6,16}$')

CAMPAIGN_ID_PATTERN = re.compile(r'^CAM-\d{3,}-\d{2}$')


def ensure_schema() -> None:
    ensure_campanhas(get_conn)


def parse_vins(raw: Any) -> dict[str, list[str]]:
    """Lista colada (linhas, vírgulas, ponto e vírgula, tabs ou espaços) -> VINs válidos, inválidos e repetidos."""
    valid: list[str] = []
    invalid: list[str] = []
    duplicated: list[str] = []
    seen: set[str] = set()
    for token in re.split(r'[\s,;]+', str(raw or '')):
        vin = token.strip().upper()
        if not vin:
            continue
        if not VIN_PATTERN.fullmatch(vin):
            invalid.append(vin)
        elif vin in seen:
            duplicated.append(vin)
        else:
            seen.add(vin)
            valid.append(vin)
    return {'valid': valid, 'invalid': invalid, 'duplicated': duplicated}


def _next_campaign_id(conn, year: int) -> str:
    suffix = f'{year % 100:02d}'
    numbers = [
        row[0] for row in conn.execute(
            f'SELECT id_campanha FROM {CAMPAIGNS_TABLE} WHERE id_campanha LIKE ?', (f'CAM-%-{suffix}',)
        ).fetchall()
    ]
    legacy = get_conn('sqe')
    try:
        if legacy.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (LEGACY_TABLE,)
        ).fetchone():
            numbers += [
                row[0] for row in legacy.execute(
                    f'SELECT id_campanha FROM {LEGACY_TABLE} WHERE id_campanha LIKE ?', (f'CAM-%-{suffix}',)
                ).fetchall()
            ]
    finally:
        legacy.close()
    highest = 0
    for value in numbers:
        match = re.fullmatch(rf'CAM-(\d+)-{suffix}', _text(value))
        if match:
            highest = max(highest, int(match.group(1)))
    return f'CAM-{highest + 1:03d}-{suffix}'


def _display_datetime(value: Any) -> str:
    raw = _text(value)
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?', raw)
    if not match:
        return raw or '-'
    date_part = f'{match[3]}/{match[2]}/{match[1]}'
    return f'{date_part} {match[4]}:{match[5]}' if match[4] else date_part


def _valid_campaign_id(campaign_id: str) -> bool:
    return bool(CAMPAIGN_ID_PATTERN.fullmatch(_text(campaign_id)))


def _match_vin(conn, campaign_id: str, typed: str) -> tuple[dict | None, str | None]:
    """VIN completo ou final do VIN (6 a 16 caracteres, desde que único na campanha)."""
    vin = typed.strip().upper()
    if VIN_PATTERN.fullmatch(vin):
        row = conn.execute(
            f'SELECT * FROM {VINS_TABLE} WHERE id_campanha = ? AND vin = ?', (campaign_id, vin)
        ).fetchone()
        return (dict(row), None) if row else (None, f'O VIN {vin} não faz parte desta campanha.')
    if VIN_SUFFIX_PATTERN.fullmatch(vin):
        rows = conn.execute(
            f'SELECT * FROM {VINS_TABLE} WHERE id_campanha = ? AND vin LIKE ? LIMIT 2', (campaign_id, f'%{vin}')
        ).fetchall()
        if len(rows) == 1:
            return dict(rows[0]), None
        if not rows:
            return None, f'Nenhum VIN desta campanha termina com {vin}.'
        return None, f'Mais de um VIN termina com {vin}. Digite o VIN completo.'
    return None, 'Digite o VIN completo (17 caracteres) ou os últimos 6 a 16 caracteres.'


def _campaign_summaries(conn, campaign_id: str | None = None, *, _vehicle_image) -> list[dict[str, Any]]:
    where = 'WHERE c.id_campanha = ?' if campaign_id else ''
    rows = conn.execute(f'''
        SELECT c.id_campanha, c.carro, c.versao, c.problema, c.criado_em, c.criado_por,
               COUNT(v.id) AS total,
               SUM(CASE WHEN v.resultado = 'Com problema' THEN 1 ELSE 0 END) AS com_problema,
               SUM(CASE WHEN v.resultado = 'Sem problema' THEN 1 ELSE 0 END) AS sem_problema,
               MAX(v.lancado_em) AS ultimo_lancamento
          FROM {CAMPAIGNS_TABLE} c
          LEFT JOIN {VINS_TABLE} v ON v.id_campanha = c.id_campanha
          {where}
         GROUP BY c.id_campanha
         ORDER BY c.criado_em DESC, c.id_campanha DESC
    ''', (campaign_id,) if campaign_id else ()).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        total = int(item['total'] or 0)
        com = int(item['com_problema'] or 0)
        sem = int(item['sem_problema'] or 0)
        verified = com + sem
        item.update({
            'total': total,
            'com_problema': com,
            'sem_problema': sem,
            'verificados': verified,
            'pendentes': total - verified,
            'progresso': round(verified * 100.0 / total, 1) if total else 0.0,
            'incidencia': round(com * 100.0 / verified, 1) if verified else 0.0,
            'status': 'Concluída' if total and verified == total else 'Em andamento',
            'criado_em_display': _display_datetime(item['criado_em']),
            'ultimo_lancamento_display': _display_datetime(item['ultimo_lancamento']) if item['ultimo_lancamento'] else '-',
            'imagem': _vehicle_image(item['carro'], item['versao']),
        })
        items.append(item)
    return items
