"""Logística > Administrativo > Registros: detalhe, arquivamento e exclusão de IDs (sem HTTP).

Usado por app/routes/logistica/administrativo/registros.py. Cada função devolve (corpo, status)."""
from __future__ import annotations

from app.common.sql import delete_from_table_if_exists, reset_table_sequence
from app.common.text import int_or_default
from app.services.logistica.administrativo.registros import _archive_record
from app.services.logistica.administrativo.relatorios import STATUS_TABLE


def apagar_status(cur, rids: list[int]) -> None:
    """Remove o status de relatório dos IDs; a tabela pode ainda não existir."""
    if not rids:
        return
    try:
        cur.execute(f"DELETE FROM {STATUS_TABLE} WHERE rid IN ({','.join('?' * len(rids))})", rids)
    except Exception:
        pass


def detalhar(rid: int, *, arquivo: bool, get_conn, montar_item):
    tabela = 'id_logistica_arquivo' if arquivo else 'id_logistica'
    conn = get_conn()
    try:
        row = conn.execute(f'SELECT * FROM {tabela} WHERE id=?', (rid,)).fetchone()
    finally:
        conn.close()
    if not row:
        return {'ok': False, 'error': 'ID não encontrado no arquivo' if arquivo else 'ID não encontrado'}, 404
    return {'ok': True, 'item': montar_item(row)}, 200


def excluir(rid: int, *, arquivo: bool, get_conn, remover_evidencias, apagar_na_lista_mestra):
    """Apaga o ID, a pasta de evidências e o que depende dele. Na base ativa apaga também a cópia do arquivo."""
    tabela = 'id_logistica_arquivo' if arquivo else 'id_logistica'
    conn = get_conn()
    try:
        cur = conn.cursor()
        row = cur.execute(f'SELECT id, bqr, tipo_id FROM {tabela} WHERE id=?', (rid,)).fetchone()
        if not row:
            return {'ok': False, 'error': 'ID não encontrado no arquivo' if arquivo else 'ID não encontrado'}, 404
        bqr, tipo_id = row['bqr'], row['tipo_id']
        try:
            pasta_removida, pasta = remover_evidencias(bqr, tipo_id)
        except Exception as exc:
            return {'ok': False, 'error': f'Falha ao remover a pasta de evidências: {exc}'}, 500

        cur.execute(f'DELETE FROM {tabela} WHERE id=?', (rid,))
        if not arquivo:
            cur.execute('DELETE FROM id_logistica_arquivo WHERE bqr=?', (bqr,))
        try:
            apagar_na_lista_mestra(cur, [bqr])
        except Exception:
            pass
        delete_from_table_if_exists(cur, 'pendencias_logistica', 'bqr=?', (bqr,))
        if not arquivo:  # o status de relatório é indexado pelo id de id_logistica, não pelo do arquivo
            apagar_status(cur, [rid])
        for nome in (['id_logistica_arquivo'] if arquivo else ['id_logistica', 'id_logistica_arquivo']):
            reset_table_sequence(cur, nome)
        conn.commit()
        return {'ok': True, 'deleted': rid, 'bqr': bqr, 'folder_removed': pasta_removida, 'folder_path': pasta}, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': str(exc)}, 500
    finally:
        conn.close()


def arquivar(rid: int, *, get_conn):
    conn = get_conn()
    try:
        cur = conn.cursor()
        resultado = _archive_record(cur, rid)
        if not resultado.get('ok'):
            return resultado, 404
        apagar_status(cur, [rid])
        reset_table_sequence(cur, 'id_logistica')
        conn.commit()
        return resultado, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': str(exc)}, 500
    finally:
        conn.close()


def arquivar_em_lote(payload, *, get_conn):
    """`ids` do corpo: positivos, sem repetir. Os que não existem voltam em `missing`."""
    ids = list(dict.fromkeys(i for i in (int_or_default(bruto, 0) for bruto in payload.get('ids') or []) if i > 0))
    if not ids:
        return {'ok': False, 'error': 'Nenhum ID válido foi informado.'}, 400
    conn = get_conn()
    try:
        cur = conn.cursor()
        arquivados, ausentes = [], []
        for rid in ids:
            resultado = _archive_record(cur, rid)
            if resultado.get('ok'):
                arquivados.append(resultado)
            else:
                ausentes.append({'id': rid, 'error': resultado.get('error') or 'ID não encontrado.'})
        apagar_status(cur, [i for i in (int(item.get('removed_id') or 0) for item in arquivados) if i > 0])
        reset_table_sequence(cur, 'id_logistica')
        conn.commit()
        return {'ok': True, 'archived': arquivados, 'missing': ausentes, 'archived_count': len(arquivados)}, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': str(exc)}, 500
    finally:
        conn.close()
