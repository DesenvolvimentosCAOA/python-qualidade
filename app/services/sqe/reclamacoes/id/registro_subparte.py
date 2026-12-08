"""SQE > Reclamações > ID: solicitação de sub-parte (sem HTTP)."""
from __future__ import annotations

import re

from app.common.dates import convert_iso_to_br
from app.timezone_utils import brasilia_now, brasilia_year

MARCAS_ACEITAS = {'CH', 'CG'}
_TEXTOS = ('marca', 'modelo', 'part_number', 'part_name', 'sub_number', 'sub_name', 'lote', 'motivo')
# (campo, mensagem), na ordem em que são conferidos; qtd_subparte exige número maior que zero
_OBRIGATORIOS = (
    ('part_number', 'Part Number é obrigatório.'),
    ('part_name', 'Part Name é obrigatório.'),
    ('modelo', 'Modelo é obrigatório.'),
    ('sub_number', 'Sub Number é obrigatório.'),
    ('sub_name', 'Sub Name é obrigatório.'),
    ('qtd_subparte', 'Qtd_Subparte deve ser maior que zero.'),
    ('lote', 'Lote é obrigatório.'),
    ('motivo', 'Motivo é obrigatório.'),
)
_COLUNAS = ('"BQR"', '"part_number"', '"part_name"', '"Modelo"', '"sub_number"', '"sub_name"', '"Qtd_Subparte"',
            '"Lote"', '"Motivo"', '"Data"', '"Marca"', '"Colaborador"', 'id_ano', 'ano', 'created_by',
            'status_registro', 'cancelado_em', 'cancelado_por', 'emitted_at')


class SubparteInvalida(ValueError):
    """Dado recusado: a mensagem é mostrada ao usuário."""


def normalizar(payload: dict, *, codigo_da_marca) -> dict:
    """Formulário -> campos limpos e validados. Sem data, usa hoje."""
    registro = {'data': (convert_iso_to_br((payload.get('data') or '').strip())
                         or brasilia_now().strftime('%d/%m/%Y'))}
    for campo in _TEXTOS:
        registro[campo] = (payload.get(campo) or '').strip()
    try:
        registro['qtd_subparte'] = int(payload.get('qtd_subparte') or 0)
    except Exception:
        registro['qtd_subparte'] = 0
    for campo, mensagem in _OBRIGATORIOS:
        valor = registro[campo]
        if (valor <= 0) if campo == 'qtd_subparte' else not valor:
            raise SubparteInvalida(mensagem)
    codigo = re.sub(r'[^A-Z0-9]+', '', (payload.get('brand_code') or '').strip().upper())
    registro['codigo_marca'] = codigo or codigo_da_marca(registro['marca'])
    if registro['codigo_marca'] not in MARCAS_ACEITAS:
        raise SubparteInvalida('Solicitação de Sub-Parte aceita apenas marcas Chery/Changan.')
    return registro


def gravar(registro: dict, *, created_by: str, colaborador: str, connect, proximo_bqr, sequencia_do_bqr) -> dict:
    """Reserva o BQR '<marca>-SP' e insere em id_subpartes na mesma transação."""
    emitido_em = brasilia_now().strftime('%d/%m/%Y %H:%M:%S')
    try:
        ano = int((registro['data'] or '').split('/')[-1])
    except Exception:
        ano = brasilia_year()
    prefixo = f"{registro['codigo_marca']}-SP"
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        bqr = proximo_bqr(cur, prefixo, ano)
        valores = (bqr, registro['part_number'], registro['part_name'], registro['modelo'], registro['sub_number'],
                   registro['sub_name'], registro['qtd_subparte'], registro['lote'], registro['motivo'],
                   registro['data'], registro['marca'], colaborador, sequencia_do_bqr(bqr, prefixo), ano, created_by,
                   'ATIVO', '', '', emitido_em)
        cur.execute(f"INSERT INTO id_subpartes ({', '.join(_COLUNAS)}) VALUES ({', '.join('?' * len(_COLUNAS))})",
                    valores)
        record_id = int(cur.lastrowid or 0)
        conn.commit()
    finally:
        conn.close()
    return {'record_id': record_id, 'bqr': bqr}
