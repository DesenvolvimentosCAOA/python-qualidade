"""Regras de negocio de sqe > registros > lancamento (sem HTTP).

Usado pelas rotas em app/routes/sqe/registros/lancamento.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.validacao import primeira_falha
import re
import time


def _normalize_tempo(raw: str) -> str:
    s = (raw or '').strip()
    if not s:
        return ''

    # Already hh:mm:ss
    m_full = re.fullmatch(r"(\d{1,2}):(\d{1,2}):(\d{1,2})", s)
    if m_full:
        h, m, sec = (int(m_full.group(i)) for i in range(1, 4))
        return f"{h:02d}:{m:02d}:{sec:02d}"

    # mm:ss -> assume hours = 00
    m_mmss = re.fullmatch(r"(\d{1,2}):(\d{1,2})", s)
    if m_mmss:
        m_val, sec = (int(m_mmss.group(i)) for i in range(1, 3))
        return f"00:{m_val:02d}:{sec:02d}"

    # Seconds only -> convert
    m_sec = re.fullmatch(r"\d+", s)
    if m_sec:
        total = int(s)
        h, rem = divmod(total, 3600)
        m_val, sec = divmod(rem, 60)
        return f"{h:02d}:{m_val:02d}:{sec:02d}"

    return s


def lancamento_retrabalho_save(corpo_json, *, _current_colaborador, _current_timestamp_br, _normalize_tempo, ensure_input_retrabalho_table, get_conn, resolve_marca_nacional):
    try:
        ensure_input_retrabalho_table()
        payload = corpo_json or {}
        data = _current_timestamp_br()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        qtd = (payload.get('qtd') or '').strip()
        prob = (payload.get('prob') or '').strip()
        tempo = (payload.get('tempo') or '').strip()
        code = (payload.get('code') or '').strip()
        colaborador = _current_colaborador()
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        predio = (payload.get('predio') or '').strip()
        modelo = (payload.get('modelo') or '').strip()
        # PN do Job Allotment Nacional (inclusive peça não cadastrada) é lançado como NACIONAL.
        marca = resolve_marca_nacional(part_number, payload.get('marca')).upper()

        falha = primeira_falha([
            (data, 'Data é obrigatória.'),
            (part_number and part_name, 'Part number e part name são obrigatórios.'),
            (qtd, 'Quantidade é obrigatória.'),
            (code, 'Código é obrigatório.'),
        ])
        if falha:
            return {'ok': False, 'error': falha}, 400

        tempo = _normalize_tempo(tempo)
        created_at_epoch = int(time.time())

        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            # Sem trava de lote/case duplicado: o mesmo lote pode ser lançado mais de uma vez (28/10/2026).
            cur.execute(
                """
                INSERT INTO bd_inputdados_retrabalho (data, part_number, part_name, modelo, marca, qtd, prob, tempo, code, colaborador, lote, lote_case, predio, selected_id, created_at_epoch)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (data, part_number, part_name, modelo, marca, qtd, prob, tempo, code, colaborador, lote, lote_case, predio, payload.get('selected_id') or '', created_at_epoch),
            )
            conn.commit()
        finally:
            conn.close()

        return {'ok': True}, 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500


def lancamento_inspecao_save(corpo_json, *, _current_colaborador, _current_timestamp_br, _normalize_tempo, ensure_input_inspecao_table, get_conn, resolve_marca_nacional):
    try:
        ensure_input_inspecao_table()
        payload = corpo_json or {}
        data = _current_timestamp_br()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        qtd_ok = (payload.get('qtd_ok') or '').strip()
        qtd_ng = (payload.get('qtd_ng') or '').strip()
        qtd_ttl = (payload.get('qtd_ttl') or '').strip()
        tempo = (payload.get('tempo') or '').strip()
        prob = (payload.get('prob') or '').strip()
        code = (payload.get('code') or '').strip()
        colaborador = _current_colaborador()
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        predio = (payload.get('predio') or '').strip()
        modelo = (payload.get('modelo') or '').strip()
        # PN do Job Allotment Nacional (inclusive peça não cadastrada) é lançado como NACIONAL.
        marca = resolve_marca_nacional(part_number, payload.get('marca')).upper()

        falha = primeira_falha([
            (data, 'Data é obrigatória.'),
            (part_number and part_name, 'Part number e part name são obrigatórios.'),
            (code, 'Código é obrigatório.'),
            (qtd_ok != '' and qtd_ng != '', 'Quantidade OK e NG são obrigatórias.'),
        ])
        if falha:
            return {'ok': False, 'error': falha}, 400

        # Calcula total se vier vazio
        if not qtd_ttl:
            try:
                ok_val = int(qtd_ok or 0)
                ng_val = int(qtd_ng or 0)
                qtd_ttl = str(ok_val + ng_val)
            except Exception:
                qtd_ttl = ''

        tempo = _normalize_tempo(tempo)
        created_at_epoch = int(time.time())

        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            # Sem trava de lote/case duplicado: o mesmo lote pode ser lançado mais de uma vez (28/10/2026).
            cur.execute(
                """
                INSERT INTO bd_inputdados_inspecao (data, part_number, part_name, modelo, marca, qtd_ok, qtd_ng, qtd_ttl, tempo, prob, code, colaborador, lote, lote_case, predio, selected_id, created_at_epoch)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (data, part_number, part_name, modelo, marca, qtd_ok, qtd_ng, qtd_ttl, tempo, prob, code, colaborador, lote, lote_case, predio, payload.get('selected_id') or '', created_at_epoch),
            )
            conn.commit()
        finally:
            conn.close()

        return {'ok': True}, 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500
