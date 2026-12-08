"""SQE > Reclamações > Cancelamento: regras da ação sobre um registro do Atual (sem HTTP)."""
from __future__ import annotations

from app.common.reclamacoes import CANCEL_ACTION_CANCELAR, CANCEL_ACTION_FIELD_VALUES, CANCEL_ACTION_LABELS

# ao cancelar um registro CKD, todos estes campos recebem o texto da ação
_CAMPOS_CKD_CANCELADOS = ('lote', 'lote_case', 'origem', 'grupo_falha', 'modo_falha', 'local_problema', 'predio',
                          'descricao_problema', 'diferenca_okng', 'impacto', 'teste_aba', 'resultado_aba', 'contencao',
                          'reparo')


def tabela_do_registro(row) -> str:
    return (row['source_table'] or 'id_ckd').strip().lower()


def ja_cancelado(row) -> bool:
    return (row['status_registro'] or 'ATIVO').strip().upper() == 'CANCELADO'


def relatorio_gerado(row, *, connect) -> bool:
    """Só registros de id_ckd têm relatório."""
    if tabela_do_registro(row) != 'id_ckd':
        return False
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute('SELECT generated_at, generated_count FROM relatorios_status WHERE rid=?', (row['id'],))
        status = cur.fetchone()
    finally:
        conn.close()
    return bool(status and ((status['generated_at'] or '').strip() or int(status['generated_count'] or 0) > 0))


def motivo_da_recusa(acao: str, *, relatorio: bool, admin: bool, gerencia_todos, dono) -> str:
    """'' quando a ação é permitida. `gerencia_todos` e `dono` são funções, consultadas só se necessário."""
    if relatorio and acao == CANCEL_ACTION_CANCELAR and not admin:
        return 'A ação Cancelar só pode ser feita antes da geração do relatório.'
    if admin or gerencia_todos() or dono():
        return ''
    return 'Você não tem permissão para cancelar este ID.'


def _gravar_subparte(cur, row, acao, texto, agora, usuario) -> None:
    if acao == CANCEL_ACTION_CANCELAR:
        cur.execute('UPDATE id_subpartes SET status_registro=\'CANCELADO\', cancelado_em=?, cancelado_por=?, '
                    '"Qtd_Subparte"=0, "Motivo"=? WHERE id=?', (agora, usuario, texto, row['id']))
    else:
        cur.execute('UPDATE id_subpartes SET "Motivo"=? WHERE id=?', (texto, row['id']))


def _gravar_ckd(cur, row, acao, texto, agora, usuario, marcar_lista_mestra) -> None:
    if acao != CANCEL_ACTION_CANCELAR:
        cur.execute('UPDATE id_ckd SET descricao_problema=?, diferenca_okng=? WHERE id=?', (texto, texto, row['id']))
        return
    campos = ', '.join(f'{campo}=?' for campo in _CAMPOS_CKD_CANCELADOS)
    cur.execute(f"UPDATE id_ckd SET tipo_id='CANCELADO', qtde=0, {campos}, status_registro='CANCELADO', "
                'cancelado_em=?, cancelado_por=? WHERE id=?',
                (*[texto] * len(_CAMPOS_CKD_CANCELADOS), agora, usuario, row['id']))
    try:
        marcar_lista_mestra(cur, row['bqr'])
    except Exception:
        pass  # a lista mestra não pode impedir o cancelamento


def aplicar(row, acao: str, *, usuario: str, agora: str, connect, marcar_lista_mestra) -> dict:
    """Grava a ação e devolve o resumo do registro depois dela."""
    texto = CANCEL_ACTION_FIELD_VALUES.get(acao, 'Cancelado')
    conn = connect()
    try:
        cur = conn.cursor()
        if tabela_do_registro(row) == 'id_subpartes':
            _gravar_subparte(cur, row, acao, texto, agora, usuario)
        else:
            _gravar_ckd(cur, row, acao, texto, agora, usuario, marcar_lista_mestra)
        conn.commit()
    finally:
        conn.close()
    return {
        'bqr': row['bqr'],
        'status_registro': 'CANCELADO' if acao == CANCEL_ACTION_CANCELAR else (row['status_registro'] or 'ATIVO'),
        'action': acao,
        'action_label': CANCEL_ACTION_LABELS.get(acao, 'Cancelar'),
        'source_table': row['source_table'] or 'id_ckd',
    }
