"""Correção de Part Number e Quantidade de um BQR a partir das Pendências (SQE e Logística).

A correção vale para todas as bases em que o BQR aparece:
- SQE: Registros (id_ckd/arquivo e Sub-partes), Listas Mestras (reposição/melhoria e arquivos) e Galpão
  (estoque, saídas e movimentações) — mesma rotina da edição em Administrativo › Registros.
- Logística: Registros (id_logistica/arquivo) e Listas Mestras LOG, no banco de Logística, e o Galpão,
  que fica no banco SQE (BQRs de Logística também são coletados para o estoque).

A troca de peça segue o fluxo Marca › Carro › Versão › Peça; o servidor confere a peça na tabela JOB
escolhida e mantém a coerência com o prefixo do BQR (NBR só aceita PN nacional e vice-versa).
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path

PART_FIELDS = ('part_number', 'part_name', 'modelo')
MAX_QTDE = 100_000
_JOB_TABLE_RE = re.compile(r'^[A-Za-z0-9_]{1,80}$')


class CorrectionError(ValueError):
    """Correção recusada por regra de negócio (mensagem pronta para o usuário)."""


def _fold(value) -> str:
    plain = unicodedata.normalize('NFKD', str(value or ''))
    return ''.join(ch for ch in plain if not unicodedata.combining(ch)).strip().lower()


def brand_key(marca) -> str:
    folded = _fold(marca)
    for key in ('chery', 'changan', 'hyundai', 'nacional'):
        if folded.startswith(key[:4]):
            return key
    return ''


def bqr_is_nacional(bqr) -> bool:
    return str(bqr or '').strip().upper().startswith('NBR')


def _clean(value, limit: int = 200) -> str:
    return re.sub(r'\s+', ' ', str(value or '')).strip()[:limit]


def _part_exists_in_tables(part_number: str, tables: list[str]) -> bool:
    """Confere a peça nas tabelas JOB/NC informadas (somente leitura, só tabelas permitidas)."""
    from app.routes.banco_dados.api import DB_PATH as BANCO_DADOS_DB_PATH, _allowed_tables

    allowed = set(_allowed_tables())
    valid = [table for table in tables if _JOB_TABLE_RE.match(table or '') and table in allowed]
    if not valid:
        return False
    path = Path(BANCO_DADOS_DB_PATH).resolve()
    with closing(sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True, timeout=15)) as conn:
        for table in valid:
            columns = {str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}")')}
            if 'part_number' not in columns:
                continue
            found = conn.execute(
                f'SELECT 1 FROM "{table}" WHERE UPPER(TRIM(part_number)) = UPPER(TRIM(?)) LIMIT 1',
                (part_number,),
            ).fetchone()
            if found:
                return True
    return False


def _is_pn_nacional(part_number: str) -> bool:
    from app.routes.sqe.reclamacoes.id import _is_pn_nacional as sqe_is_pn_nacional

    return sqe_is_pn_nacional(part_number)


def build_updates(payload: dict, record: dict, pending_fields: set[str]) -> dict:
    """Valida a correção pedida e devolve os campos a gravar.

    `record` precisa de 'bqr' e 'marca'; `pending_fields` são os itens de "Informações incoerentes" da
    pendência aberta (só eles podem ser corrigidos aqui).
    """
    updates: dict = {}
    part = payload.get('part') if isinstance(payload.get('part'), dict) else None
    if part is not None:
        if 'part_number' not in pending_fields:
            raise CorrectionError('A pendência deste ID não pede correção do Part Number.')
        part_number = _clean(part.get('part_number'), 80)
        part_name = _clean(part.get('part_name'))
        modelo = _clean(part.get('modelo'), 120)
        if not part_number or not part_name or not modelo:
            raise CorrectionError('Selecione marca, carro, versão e peça antes de salvar.')
        tables = [str(table or '').strip() for table in (part.get('tables') or []) if str(table or '').strip()][:6]
        if not _part_exists_in_tables(part_number, tables):
            raise CorrectionError('A peça escolhida não foi encontrada no JOB da versão selecionada.')
        nacional = _is_pn_nacional(part_number)
        if bqr_is_nacional(record.get('bqr')) and not nacional:
            raise CorrectionError('Este BQR é nacional (NBR): escolha uma peça cadastrada no Job Allotment Nacional.')
        if not bqr_is_nacional(record.get('bqr')):
            if nacional:
                raise CorrectionError('A peça escolhida é nacional e geraria outro BQR (NBR). Cancele este ID e abra um novo.')
            record_brand = brand_key(record.get('marca'))
            chosen_brand = brand_key(part.get('marca'))
            if record_brand and chosen_brand != record_brand:
                raise CorrectionError(f'O BQR é da marca {str(record.get("marca") or "").upper()}: escolha uma peça dessa marca.')
        updates.update({'part_number': part_number, 'part_name': part_name, 'modelo': modelo})

    if 'qtde' in payload and payload.get('qtde') not in (None, ''):
        if 'qtde' not in pending_fields:
            raise CorrectionError('A pendência deste ID não pede correção da Quantidade.')
        try:
            qtde = int(str(payload.get('qtde')).strip())
        except (TypeError, ValueError):
            raise CorrectionError('Quantidade inválida.') from None
        if qtde <= 0 or qtde > MAX_QTDE:
            raise CorrectionError('A quantidade deve ser maior que zero.')
        updates['qtde'] = qtde

    if not updates:
        raise CorrectionError('Nada para corrigir: escolha a peça ou informe a quantidade.')
    return updates


def apply_sqe(bqr: str, updates: dict) -> dict:
    """Grava a correção de um BQR SQE em todas as bases (uma transação no banco SQE)."""
    from app.routes.sqe.administrativo import registros

    conn = registros._get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        totals = registros._update_bqr_information(cur, bqr, updates)
        conn.commit()
        return totals
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_LOG_RECORD_MAP = {'part_number': 'part_number', 'part_name': 'part_name', 'modelo': 'modelo', 'qtde': 'qtde'}
_LOG_MASTER_MAP = {'part_number': 'Part Number', 'part_name': 'Part Name', 'qtde': 'Qtde'}
_LOG_TABLES = ('id_logistica', 'id_logistica_arquivo')
_LOG_MASTER_TABLES = ('bd_log_lm_reposicao', 'bd_log_lm_reposicao_arquivo', 'bd_log_lm_melhoria', 'bd_log_lm_melhoria_arquivo')


def apply_logistica(bqr: str, updates: dict) -> dict:
    """Grava a correção de um BQR de Logística: registros e listas mestras (banco LOG) e Galpão (banco SQE).

    As duas transações só são confirmadas depois que as duas atualizações deram certo.
    """
    from app.routes.logistica.reclamacoes.id import _get_conn as log_conn
    from app.routes.sqe.administrativo import registros

    target = str(bqr or '').strip()
    if not target:
        raise CorrectionError('BQR inválido.')
    payload = {**updates, '_bqr': target}
    totals = {table: 0 for table in (*_LOG_TABLES, 'listas_mestras', 'galpao')}
    log = log_conn()
    sqe = registros._get_conn()
    try:
        log_cur = log.cursor()
        log_cur.execute('BEGIN IMMEDIATE')
        for table in _LOG_TABLES:
            totals[table] += registros._update_by_bqr(log_cur, table, 'bqr', _LOG_RECORD_MAP, payload)
            if {'part_number', 'part_name'} & set(updates) and 'Titulo_concatenado' in registros._table_columns(log_cur, table):
                log_cur.execute(
                    f'UPDATE "{table}" SET Titulo_concatenado = TRIM(COALESCE(bqr, \'\') || \' \' || COALESCE(part_number, \'\') '
                    f'|| \' \' || COALESCE(part_name, \'\')) WHERE UPPER(TRIM(COALESCE(bqr, \'\'))) = UPPER(TRIM(?))',
                    (target,),
                )
        for table in _LOG_MASTER_TABLES:
            totals['listas_mestras'] += registros._update_by_bqr(log_cur, table, 'BQR', _LOG_MASTER_MAP, payload)

        sqe_cur = sqe.cursor()
        sqe_cur.execute('BEGIN IMMEDIATE')
        totals['galpao'] = registros._update_galpao_for_bqr(sqe_cur, target, updates)
        log.commit()
        sqe.commit()
    except Exception:
        log.rollback()
        sqe.rollback()
        raise
    finally:
        log.close()
        sqe.close()
    totals['total'] = sum(totals.values())
    return totals
