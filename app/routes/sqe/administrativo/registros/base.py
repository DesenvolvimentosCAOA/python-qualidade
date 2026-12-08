"""SQE > Administrativo > Registros: base.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
import sqlite3
from app.routes.sqe.reclamacoes.id import DB_PATH as SQE_DB_PATH

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


DB_PATH = SQE_DB_PATH


DATE_SQL_EXPR = (
    "CASE "
    "WHEN data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
    "THEN substr(data,7,4)||'-'||substr(data,4,2)||'-'||substr(data,1,2) "
    "WHEN data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
    "THEN substr(data,1,10) "
    "ELSE '' END"
)


LIST_COLUMNS = (
    'id', 'bqr', 'tipo_id', 'data', 'colaborador', 'marca', 'modelo', 'part_number',
    'part_name', 'qtde', 'teste_aba', 'resultado_aba', 'status_registro', 'id_ano', 'ano', 'source_table'
)


TABLE_LABELS = {
    'id_ckd': 'atual',
    'id_ckd_arquivo': 'arquivo',
}


SORT_COLUMNS = {
    'id': 'id',
    'id_ano': 'IFNULL(id_ano, 0)',
    'bqr': 'UPPER(COALESCE(bqr, ""))',
    'tipo_id': 'UPPER(COALESCE(tipo_id, ""))',
    'data': DATE_SQL_EXPR,
    'colaborador': 'UPPER(COALESCE(colaborador, ""))',
    'marca': 'UPPER(COALESCE(marca, ""))',
    'modelo': 'UPPER(COALESCE(modelo, ""))',
    'part_number': 'UPPER(COALESCE(part_number, ""))',
    'part_name': 'UPPER(COALESCE(part_name, ""))',
    'qtde': 'IFNULL(qtde, 0)',
    'status_registro': 'UPPER(COALESCE(status_registro, ""))',
}


CANONICAL_TYPES = ('REPOSIÇÃO', 'MELHORIA', 'SUB-PARTE')


SQLITE_BUSY_TIMEOUT_MS = 15000


SQLITE_BUSY_RETRIES = 3


SQLITE_BUSY_RETRY_SLEEP_SECONDS = 0.35


BRAND_DISPLAY = {
    'chery': 'Chery',
    'changan': 'Changan',
    'hyundai': 'Hyundai',
    'nacional': 'Nacional',
    'caoa': 'CAOA',
}


BRAND_CODES = {
    'chery': 'CH',
    'changan': 'CG',
    'hyundai': 'HY',
    'nacional': 'NBR',
}


HEADER_ALIASES = {
    'id': 'id',
    'rid': 'id',
    'bqr': 'bqr',
    'codigo': 'bqr',
    'codigo_id': 'bqr',
    'tipo': 'tipo_id',
    'tipo_id': 'tipo_id',
    'data': 'data',
    'colaborador': 'colaborador',
    'usuario': 'colaborador',
    'marca': 'marca',
    'modelo': 'modelo',
    'versao': 'modelo',
    'part_number': 'part_number',
    'partnumber': 'part_number',
    'pn': 'part_number',
    'part_name': 'part_name',
    'partname': 'part_name',
    'nome_peca': 'part_name',
    'peca': 'part_name',
    'qtde': 'qtde',
    'qtd': 'qtde',
    'quantidade': 'qtde',
    'lote': 'lote',
    'lote_case': 'lote_case',
    'case': 'lote_case',
    'origem': 'origem',
    'grupo_falha': 'grupo_falha',
    'modo_falha': 'modo_falha',
    'local_problema': 'local_problema',
    'predio': 'predio',
    'descricao_problema': 'descricao_problema',
    'descricao': 'descricao_problema',
    'diferenca_okng': 'diferenca_okng',
    'impacto': 'impacto',
    'teste_aba': 'teste_aba',
    'resultado_aba': 'resultado_aba',
    'contencao': 'contencao',
    'reparo': 'reparo',
    'titulo_concatenado': 'titulo_concatenado',
    'status': 'status_registro',
    'status_registro': 'status_registro',
    'ano': 'ano',
    'id_ano': 'id_ano',
}


EDITABLE_BQR_FIELDS = (
    'data',
    'colaborador',
    'marca',
    'modelo',
    'part_number',
    'part_name',
    'qtde',
    'lote',
    'lote_case',
    'origem',
    'grupo_falha',
    'modo_falha',
    'local_problema',
    'predio',
    'descricao_problema',
    'diferenca_okng',
    'impacto',
    'teste_aba',
    'resultado_aba',
    'contencao',
    'reparo',
)


EDITABLE_BQR_INTEGER_FIELDS = {'qtde'}


SUBPARTES_EDIT_FIELD_MAP = {
    'data': 'Data',
    'colaborador': 'Colaborador',
    'marca': 'Marca',
    'modelo': 'Modelo',
    'part_number': 'part_number',
    'part_name': 'part_name',
    'qtde': 'Qtd_Subparte',
    'lote': 'Lote',
    'descricao_problema': 'Motivo',
}


GALPAO_EDIT_TABLES = {
    'bd_galpao_estoque': {'part_number': 'part_number', 'part_name': 'part_name', 'qtde': 'qtde'},
    'bd_galpao_saidas': {'part_number': 'part_number', 'part_name': 'part_name', 'qtde': 'qtde'},
    'bd_galpao_idmov': {'part_number': 'part_number', 'part_name': 'part_name', 'qtde': 'qtd', 'modelo': 'modelo', 'marca': 'marca', 'colaborador': 'colaborador', 'data': 'data'},
}


def _is_locked_error(exc: Exception) -> bool:
    message = str(exc or '').lower()
    return 'database is locked' in message or 'database schema is locked' in message


def _get_conn():
    conn = sqlite3.connect(_pkg.DB_PATH, timeout=SQLITE_BUSY_TIMEOUT_MS / 1000)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(f'PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}')
    except Exception:
        pass
    return conn
