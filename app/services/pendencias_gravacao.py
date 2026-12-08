"""Reclamações > Pendências: leitura e gravação da tabela de pendências de um sistema (sem HTTP).

Compartilhado por SQE (pendencias_sqe) e Logística (pendencias_logistica): `Pendencias(tabela)`."""
from __future__ import annotations

import json

from app.common.reclamacoes import PENDENCIA_TYPE_INFO
from app.timezone_utils import brasilia_timestamp

_COLUNAS = ('bqr', 'tipo_pendencia', 'item_pendencia', 'pendencias_json', 'comentario', 'colaborador', 'status',
            'data_abertura', 'data_fechamento')


def preparar(entradas: list[dict], *, resumir) -> dict:
    """Entradas já normalizadas -> campos a gravar e o resumo devolvido ao navegador."""
    resumo = resumir(entradas)
    return {
        'tipo_pendencia': resumo['tipo_pendencia'],
        'item_pendencia': resumo['item_pendencia'],
        'pendencias_json': json.dumps(entradas, ensure_ascii=True),
        'pendencias': resumo['pendencias'],
    }


def _inserir(cur, tabela: str, valores: dict) -> None:
    cur.execute(f"INSERT INTO {tabela} ({', '.join(_COLUNAS)}) VALUES ({', '.join('?' * len(_COLUNAS))})",
                tuple(valores[coluna] for coluna in _COLUNAS))


def bqrs_da_consulta(texto: str) -> list[str]:
    """'A, B,A' -> ['A', 'B'] (sem vazios nem repetidos, na ordem informada)."""
    return list(dict.fromkeys(item.strip() for item in (texto or '').split(',') if item.strip()))


def aberta(linha) -> bool:
    return bool(linha) and str(linha['status'] or '').strip().upper() == 'ABERTA'


def campos_de_informacao(entradas: list[dict]) -> set[str]:
    """Campos que a pendência aberta pede para corrigir."""
    return {item for entrada in entradas if entrada.get('tipo_pendencia') == PENDENCIA_TYPE_INFO
            for item in entrada.get('itens_pendencia') or []}


class Pendencias:
    """Operações sobre a tabela de pendências de um sistema."""

    def __init__(self, tabela: str):
        self.tabela = tabela

    def abrir(self, bqr: str, dados: dict, *, comentario: str, colaborador: str, connect) -> None:
        """Nova pendência ABERTA. Já existir uma para o BQR é erro do banco (chave)."""
        conn = connect()
        try:
            _inserir(conn.cursor(), self.tabela,
                     dict(dados, bqr=bqr, comentario=comentario, colaborador=colaborador, status='ABERTA',
                          data_abertura=brasilia_timestamp(), data_fechamento=None))
            conn.commit()
        finally:
            conn.close()

    def salvar(self, bqr: str, dados: dict, *, comentario: str, colaborador: str, status: str, connect) -> None:
        """Cria ou atualiza. A data de abertura não muda; a de fechamento só existe com status FECHADA."""
        conn = connect()
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT status FROM {self.tabela} WHERE bqr=?', (bqr,))
            existe = cur.fetchone() is not None
            agora = brasilia_timestamp()
            valores = dict(dados, bqr=bqr, comentario=comentario, colaborador=colaborador, status=status,
                           data_abertura=agora, data_fechamento=agora if status == 'FECHADA' else None)
            if existe:
                campos = [coluna for coluna in _COLUNAS if coluna not in ('bqr', 'data_abertura')]
                cur.execute(f"UPDATE {self.tabela} SET {', '.join(f'{c}=?' for c in campos)} WHERE bqr=?",
                            (*[valores[c] for c in campos], bqr))
            else:
                _inserir(cur, self.tabela, valores)
            conn.commit()
        finally:
            conn.close()

    def buscar(self, bqr: str, *, connect):
        conn = connect()
        try:
            return conn.execute(f'SELECT * FROM {self.tabela} WHERE bqr=?', (bqr,)).fetchone()
        finally:
            conn.close()

    def situacao_por_bqr(self, bqrs: list[str], *, connect, montar) -> dict:
        if not bqrs:
            return {}
        conn = connect()
        try:
            linhas = conn.execute(
                f'SELECT bqr, tipo_pendencia, item_pendencia, pendencias_json, status FROM {self.tabela} '
                f"WHERE bqr IN ({','.join('?' * len(bqrs))})", tuple(bqrs)).fetchall()
        finally:
            conn.close()
        situacoes = {bqr: {'bqr': bqr, 'status': '', 'has_open': False, 'pendencias': [], 'resumo': ''} for bqr in bqrs}
        for linha in linhas:
            situacoes[linha['bqr']] = montar(linha)
        return situacoes
