"""Logística > Reclamações > ID: registro de uma reclamação (sem HTTP).

Fluxo: `normalizar` lê o formulário, `validar` aplica as regras e `gravar` reserva o BQR e insere em id_logistica."""
from __future__ import annotations

from app.common.dates import convert_iso_to_br
from app.common.text import normalize_ascii
from app.services.logistica.administrativo.registros_acoes import apagar_status
from app.services.logistica.reclamacoes.id import (
    _brand_code_for_marca,
    _extract_year_from_date,
    _reset_rowid_sequence_if_empty,
    _smallest_missing_positive,
    _used_existing_id_anos,
    _used_existing_prefix_seqs,
)

GRUPOS_DE_FALHA = ('SOLICITANTE 1T', 'SOLICITANTE 2T', 'SOLICITANTE 3T')
# lote_case e local_problema são opcionais
CAMPOS_OBRIGATORIOS = ('data', 'colaborador', 'marca', 'modelo', 'part_number', 'part_name', 'lote', 'origem',
                       'grupo_falha', 'modo_falha', 'predio', 'descricao_problema')
COLUNAS = ('bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador', 'marca', 'modelo', 'part_number', 'part_name', 'qtde',
           'lote', 'lote_case', 'origem', 'grupo_falha', 'modo_falha', 'local_problema', 'predio', 'descricao_problema',
           'Titulo_concatenado', 'created_by', 'status_registro', 'cancelado_em', 'cancelado_por')
_TEXTOS = ('marca', 'modelo', 'part_number', 'part_name', 'lote', 'lote_case', 'origem', 'grupo_falha', 'modo_falha',
           'predio', 'descricao_problema', 'local_problema')


class RegistroInvalido(ValueError):
    """Dado recusado: a mensagem é mostrada ao usuário."""


def normalizar(payload: dict, *, usuario: str, colaborador: str) -> dict:
    """Formulário -> campos limpos, ainda sem conferir nada."""
    registro = {'data': convert_iso_to_br((payload.get('data') or '').strip()), 'created_by': usuario,
                'colaborador': colaborador}
    for campo in _TEXTOS:
        registro[campo] = (payload.get(campo) or '').strip()
    try:
        registro['qtde'] = int(payload.get('qtde') or 0)
    except Exception:
        registro['qtde'] = 0
    tipo = normalize_ascii(payload.get('tipo_id') or payload.get('tipo') or 'Reposição').strip().lower()
    registro['tipo_id'], registro['prefixo'] = ('LOG I', 'LQRI') if tipo == 'melhoria' else ('LOG C', 'LQRC')
    return registro


def validar(registro: dict) -> None:
    for campo in CAMPOS_OBRIGATORIOS:
        if not str(registro[campo] or '').strip():
            raise RegistroInvalido(f'O campo "{campo}" é obrigatório.')
    if registro['qtde'] <= 0:
        raise RegistroInvalido('Quantidade inválida.')
    if registro['grupo_falha'] not in GRUPOS_DE_FALHA:
        raise RegistroInvalido('Grupo de Falha inválido.')


def gravar(registro: dict, *, connect, resolver_marca_nacional, sincronizar_lista_mestra) -> dict:
    """Reserva o BQR e insere em id_logistica na mesma transação."""
    # PN do Job Allotment Nacional (do JOB oficial ou das peças não cadastradas) vira marca NACIONAL (prefixo NBR)
    if resolver_marca_nacional(registro['part_number'], registro['marca']) == 'NACIONAL':
        registro['marca'] = 'NACIONAL'
    codigo = _brand_code_for_marca(registro['marca'])
    prefixo = f"{codigo}-{registro['prefixo']}" if codigo else registro['prefixo']
    ano = _extract_year_from_date(registro['data'])

    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')  # trava de escrita: evita corrida entre envios simultâneos
        _reset_rowid_sequence_if_empty(cur, 'id_logistica')
        id_ano = _smallest_missing_positive(_used_existing_id_anos(cur, ano))
        sequencia = _smallest_missing_positive(_used_existing_prefix_seqs(cur, ano, prefixo))
        bqr = f'{prefixo}-{sequencia}-{ano % 100:02d}'
        valores = dict(registro, bqr=bqr, id_ano=id_ano, ano=ano, status_registro='ATIVO', cancelado_em='',
                       cancelado_por='', Titulo_concatenado=f"{bqr} {registro['part_number']} {registro['part_name']}".strip())
        cur.execute(f"INSERT INTO id_logistica ({','.join(COLUNAS)}) VALUES ({','.join('?' * len(COLUNAS))})",
                    tuple(valores[coluna] for coluna in COLUNAS))
        record_id = int(cur.lastrowid or 0)
        try:
            sincronizar_lista_mestra(cur, {chave: valores[chave] for chave in
                                           ('bqr', 'tipo_id', 'marca', 'part_number', 'part_name', 'qtde')})
        except Exception:
            pass  # a lista mestra não pode impedir o registro da reclamação
        try:
            apagar_status(cur, [record_id])
        except Exception:
            pass
        conn.commit()
    finally:
        conn.close()
    return {'id': id_ano, 'record_id': record_id, 'bqr': bqr}
