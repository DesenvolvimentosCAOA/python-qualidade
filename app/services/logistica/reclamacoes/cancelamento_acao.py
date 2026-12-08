"""Logística > Reclamações > Cancelamento: gravação da ação sobre um registro do Atual (sem HTTP)."""
from __future__ import annotations

from app.common.reclamacoes import CANCEL_ACTION_CANCELAR, CANCEL_ACTION_FIELD_VALUES, CANCEL_ACTION_LABELS

# ao cancelar, todos estes campos recebem o texto da ação
_CAMPOS_CANCELADOS = ('lote', 'lote_case', 'origem', 'modo_falha', 'local_problema', 'predio', 'descricao_problema')


def ja_cancelado(row) -> bool:
    return str(row['status_registro'] or 'ATIVO').strip().upper() == 'CANCELADO'


def _cancelar(cur, row, texto, agora, usuario, marcar_lista_mestra) -> None:
    campos = ', '.join(f'{campo}=?' for campo in _CAMPOS_CANCELADOS)
    cur.execute(
        f"UPDATE id_logistica SET tipo_id='CANCELADO', qtde=0, {campos}, Titulo_concatenado = bqr || ' ' || ?, "
        "status_registro='CANCELADO', cancelado_em=?, cancelado_por=? WHERE id=?",
        (*[texto] * len(_CAMPOS_CANCELADOS), texto, agora, usuario, row['id']))
    try:
        marcar_lista_mestra(cur, row['bqr'])
    except Exception:
        pass  # a lista mestra não pode impedir o cancelamento


def _registrar_texto(cur, row, texto) -> None:
    com_diferenca = any(str(col[1] or '') == 'diferenca_okng' for col in cur.execute('PRAGMA table_info(id_logistica)').fetchall())
    if com_diferenca:
        cur.execute('UPDATE id_logistica SET descricao_problema=?, diferenca_okng=? WHERE id=?', (texto, texto, row['id']))
    else:
        cur.execute('UPDATE id_logistica SET descricao_problema=? WHERE id=?', (texto, row['id']))


def aplicar(row, acao: str, *, usuario: str, agora: str, connect, marcar_lista_mestra) -> dict:
    """Grava a ação e devolve o resumo do registro depois dela."""
    texto = CANCEL_ACTION_FIELD_VALUES.get(acao, 'Cancelado')
    conn = connect()
    try:
        cur = conn.cursor()
        if acao == CANCEL_ACTION_CANCELAR:
            _cancelar(cur, row, texto, agora, usuario, marcar_lista_mestra)
        else:
            _registrar_texto(cur, row, texto)
        conn.commit()
    finally:
        conn.close()
    return {
        'bqr': row['bqr'],
        'status_registro': 'CANCELADO' if acao == CANCEL_ACTION_CANCELAR else (row['status_registro'] or 'ATIVO'),
        'action': acao,
        'action_label': CANCEL_ACTION_LABELS.get(acao, 'Cancelar'),
    }
