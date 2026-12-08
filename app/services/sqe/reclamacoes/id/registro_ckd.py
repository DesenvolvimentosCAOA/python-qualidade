"""SQE > Reclamações > ID: registro de uma reclamação CKD (sem HTTP).

Fluxo: `normalizar` lê o formulário, `validar` aplica as regras e `gravar` reserva o BQR e insere em id_ckd."""
from __future__ import annotations

import re
import unicodedata

from app.common.dates import convert_iso_to_br
from app.timezone_utils import brasilia_now, brasilia_year

IMPACTO_PADRAO = ('Esta não conformidade não atende os parâmetros de Qualidade Assegurada garantidos pela CAOA, '
                  'e trás riscos de insatisfação de nossos clientes pela sua dimensão, posição e impacto.')
CONTENCAO_LABELS = {
    'pontual_sem_acao': 'A falha foi pontual, e nenhuma ação extra foi realizada no processo',
    'acoes_tomadas_inspecao_contem': 'Ações foram tomadas, peças extras inspecionadas e/ou adicionado contenção',
    'tentativa_reparo_sem_sucesso': 'Houve tentativa de reparo, porém sem sucesso.',
    'tentativa_reparo_sucesso': 'Houve tentativa de reparo, e foi bem-sucedida.',
}
REPARO_LABELS = {
    'nao_sem_possibilidade': 'Não, sem possibilidade de reparo.',
    'sim_porem_sem_sucesso': 'Sim, porém sem sucesso.',
    'sim_porem_com_sucesso': 'Sim, e foi bem-sucedido.',
}
BRAND_CODES = {'chery': 'CH', 'changan': 'CG', 'hyundai': 'HY', 'nacional': 'NBR'}
# lote_case e predio são opcionais; resultado_aba só é exigido quando teste_aba = SIM
CAMPOS_OBRIGATORIOS = ('data', 'colaborador', 'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote', 'origem',
                       'grupo_falha', 'modo_falha', 'local_problema', 'descricao_problema', 'diferenca_okng',
                       'teste_aba', 'contencao', 'reparo')
COLUNAS = ('bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador', 'created_by', 'status_registro', 'cancelado_em',
           'cancelado_por', 'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote', 'lote_case', 'origem',
           'grupo_falha', 'modo_falha', 'local_problema', 'predio', 'descricao_problema', 'diferenca_okng', 'impacto',
           'teste_aba', 'resultado_aba', 'contencao', 'reparo', 'titulo_concatenado', 'emitted_at')
_TEXTOS = ('marca', 'modelo', 'part_number', 'part_name', 'lote', 'lote_case', 'origem', 'grupo_falha', 'modo_falha',
           'local_problema', 'predio', 'descricao_problema', 'diferenca_okng', 'resultado_aba')


class RegistroInvalido(ValueError):
    """Dado recusado: a mensagem é mostrada ao usuário."""


def tipo_e_prefixo(valor: str) -> tuple[str, str]:
    tipo = (valor or 'Reposição').strip().lower()
    if tipo == 'melhoria':
        return 'MELHORIA', 'BQRI'
    if tipo in ('sub-parte', 'subparte', 'sub_parte'):
        return 'SUB-PARTE', 'SPR'
    return 'REPOSIÇÃO', 'BQRC'


def codigo_da_marca(marca: str) -> str:
    normalizada = unicodedata.normalize('NFD', str(marca or '')).encode('ascii', 'ignore').decode('ascii')
    return BRAND_CODES.get(normalizada.strip().lower(), '')


def montar_prefixo(codigo_marca: str, base: str) -> str:
    marca = re.sub(r'[^A-Z0-9]+', '', (codigo_marca or '').strip().upper())
    base = re.sub(r'[^A-Z0-9]+', '', (base or '').strip().upper())
    if not marca:
        return base
    if marca == 'NBR' and base == 'BR':
        return 'NBR'
    return f'{marca}-{base}' if base else marca


def normalizar(payload: dict) -> dict:
    """Formulário -> campos limpos. Confere quantidade e Part Number antes de qualquer consulta."""
    registro = {'data': convert_iso_to_br((payload.get('data') or '').strip())}
    for campo in _TEXTOS:
        registro[campo] = (payload.get(campo) or '').strip()
    try:
        registro['qtde'] = int(payload.get('qtde') or 0)
    except Exception:
        registro['qtde'] = 0
    if registro['qtde'] <= 0:
        raise RegistroInvalido('Quantidade inválida')
    if not registro['part_number']:
        raise RegistroInvalido('Part Number é obrigatório')

    registro['tipo_id'], registro['prefixo'] = tipo_e_prefixo(payload.get('tipo_id') or payload.get('tipo'))
    registro['codigo_marca'] = (payload.get('brand_code') or '').strip().upper() or codigo_da_marca(registro['marca'])
    registro['teste_aba'] = (payload.get('teste_aba') or '').strip().upper()
    contencao = (payload.get('contencao') or '').strip()
    reparo = (payload.get('reparo') or '').strip()
    registro['contencao'] = CONTENCAO_LABELS.get(contencao, contencao)
    registro['reparo'] = REPARO_LABELS.get(reparo, reparo)
    registro['impacto'] = IMPACTO_PADRAO
    if registro['teste_aba'] == 'SIM' and not registro['resultado_aba']:
        raise RegistroInvalido('Resultado do Teste ABA é obrigatório quando o teste for SIM')
    return registro


def validar(registro: dict) -> None:
    """Campos obrigatórios, na ordem do formulário (o colaborador já deve estar preenchido)."""
    for campo in CAMPOS_OBRIGATORIOS:
        valor = registro[campo]
        if campo != 'qtde' and not (isinstance(valor, str) and valor.strip()):
            raise RegistroInvalido(f'O campo "{campo}" é obrigatório')


def aplicar_regra_nacional(registro: dict) -> None:
    """PN nacional (job_nacionais): só Reposição, com marca e prefixo fixos."""
    if registro['tipo_id'] != 'REPOSIÇÃO':
        raise RegistroInvalido('Para PN Nacional, apenas o tipo Reposição é permitido.')
    registro.update(prefixo='BR', marca='NACIONAL', codigo_marca='NBR')


def ano_do_registro(data: str) -> int:
    try:
        partes = (data or '').split('/')
        return int(partes[2]) if len(partes) == 3 else brasilia_year()
    except Exception:
        return brasilia_year()


def gravar(registro: dict, *, connect, reservar_numeros, sincronizar_lista_mestra) -> dict:
    """Reserva o BQR e insere em id_ckd na mesma transação. O arquivo é alimentado por comando administrativo."""
    ano = ano_do_registro(registro['data'])
    prefixo = montar_prefixo(registro['codigo_marca'], registro['prefixo'])
    emitido_em = brasilia_now().strftime('%Y-%m-%d %H:%M:%S')
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')  # trava de escrita: evita corrida entre envios simultâneos
        id_ano, sequencia = reservar_numeros(cur, ano, prefixo)  # menor número livre do ano e do prefixo
        bqr = f'{prefixo}-{sequencia}-{ano % 100:02d}'
        valores = dict(registro, bqr=bqr, id_ano=id_ano, ano=ano, status_registro='ATIVO', cancelado_em='',
                       cancelado_por='', emitted_at=emitido_em,
                       titulo_concatenado=f"{bqr} {registro['part_number']} {registro['part_name']}".strip())
        cur.execute(
            f"INSERT INTO id_ckd ({','.join(COLUNAS)}) VALUES ({','.join('?' * len(COLUNAS))})",
            tuple(valores[coluna] for coluna in COLUNAS),
        )
        record_id = int(cur.lastrowid or 0)
        try:
            sincronizar_lista_mestra(cur, {chave: valores[chave] for chave in
                                           ('bqr', 'tipo_id', 'marca', 'part_number', 'part_name', 'qtde')})
        except Exception:
            pass  # a lista mestra não pode impedir o registro da reclamação
        conn.commit()
    finally:
        conn.close()
    return {'id': id_ano, 'record_id': record_id, 'bqr': bqr}
