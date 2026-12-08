"""SQE > Administrativo > Registros: exclusão definitiva de um ID e das evidências (sem HTTP)."""
from __future__ import annotations

from app.common.sql import delete_from_table_if_exists, reset_table_sequence, table_exists


def _bqr_e_tipo(cur, origem: str, rid: int):
    if origem.startswith('id_subpartes'):
        cur.execute(f'SELECT COALESCE("BQR", "") FROM {origem} WHERE id=?', (rid,))
        row = cur.fetchone()
        return (row[0], 'SUB-PARTES') if row else None
    cur.execute(f'SELECT bqr, tipo_id FROM {origem} WHERE id=?', (rid,))
    row = cur.fetchone()
    return (row[0], row[1]) if row else None


def excluir(rid: int, args, *, arquivo: bool, get_conn, remover_evidencias, apagar_na_lista_mestra):
    """Devolve (corpo, status). Na base ativa apaga também a cópia do arquivo."""
    sufixo = '_arquivo' if arquivo else ''
    origem = str(args.get('source') or f'id_ckd{sufixo}').strip().lower()
    if origem not in {f'id_ckd{sufixo}', f'id_subpartes{sufixo}'}:
        return {'ok': False, 'error': 'Origem inválida para exclusão no arquivo.' if arquivo else 'Origem inválida para exclusão.'}, 400
    subpartes = origem.startswith('id_subpartes')
    onde = ' no arquivo' if arquivo else ''

    conn = get_conn()
    try:
        cur = conn.cursor()
        if subpartes and not table_exists(cur, origem):
            rotulo = 'Sub-Partes (arquivo)' if arquivo else 'Sub-Partes'
            return {'ok': False, 'error': f'Tabela de {rotulo} não disponível.'}, 404
        achado = _bqr_e_tipo(cur, origem, rid)
        if not achado:
            return {'ok': False, 'error': ('ID Sub-Parte não encontrado' if subpartes else 'ID não encontrado') + onde}, 404
        bqr, tipo_id = achado

        try:
            folder_removed, folder_path = remover_evidencias(bqr, tipo_id)
        except Exception as exc:
            return {'ok': False, 'error': f'Falha ao remover a pasta de evidências: {exc}'}, 500

        coluna_bqr = '"BQR"' if subpartes else 'bqr'
        cur.execute(f'DELETE FROM {origem} WHERE id=?', (rid,))
        tabelas = [origem]
        if not arquivo:
            delete_from_table_if_exists(cur, f'{origem}_arquivo', f'{coluna_bqr}=?', (bqr,))
            tabelas.append(f'{origem}_arquivo')
        apagar_na_lista_mestra(cur, bqr)
        delete_from_table_if_exists(cur, 'pendencias_sqe', 'bqr=?', (bqr,))
        if origem == 'id_ckd':
            delete_from_table_if_exists(cur, 'relatorios_status', 'rid=?', (rid,))

        for tabela in tabelas:
            if not subpartes or table_exists(cur, tabela):
                reset_table_sequence(cur, tabela)

        conn.commit()
        return {
            'ok': True,
            'deleted': rid,
            'bqr': bqr,
            'source_table': origem,
            'folder_removed': folder_removed,
            'folder_path': folder_path,
        }, 200
    except Exception as exc:
        conn.rollback()
        return {'ok': False, 'error': str(exc)}, 500
    finally:
        conn.close()
