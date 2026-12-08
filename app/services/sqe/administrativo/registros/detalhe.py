"""SQE > Administrativo > Registros: detalhe de um ID, na base ativa ou no arquivo (sem HTTP)."""
from __future__ import annotations

from app.common.sql import table_exists

# Sub-Partes com os mesmos nomes de campo do id_ckd.
SELECT_SUBPARTES = '''
    SELECT
        id,
        COALESCE("BQR", '') AS bqr,
        'SUB-PARTES' AS tipo_id,
        COALESCE("Data", '') AS data,
        COALESCE("Colaborador", '') AS colaborador,
        COALESCE("Marca", '') AS marca,
        COALESCE("Modelo", '') AS modelo,
        COALESCE("part_number", '') AS part_number,
        COALESCE("part_name", '') AS part_name,
        COALESCE("Qtd_Subparte", 0) AS qtde,
        COALESCE("Lote", '') AS lote,
        COALESCE("Motivo", '') AS descricao_problema,
        COALESCE("sub_number", '') AS sub_number,
        COALESCE("sub_name", '') AS sub_name,
        id AS id_ano,
        CASE
          WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
          THEN CAST(substr("Data", 7, 4) AS INTEGER)
          WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
          THEN CAST(substr("Data", 1, 4) AS INTEGER)
          ELSE 0
        END AS ano,
        {status} AS status_registro,
        '{tabela}' AS source_table
      FROM {tabela}
     WHERE id=?
'''


def _buscar(cur, origem: str, rid: int):
    if origem.startswith('id_subpartes'):
        status = "'ATIVO'" if origem.endswith('_arquivo') else "COALESCE(status_registro, 'ATIVO')"
        cur.execute(SELECT_SUBPARTES.format(status=status, tabela=origem), (rid,))
    else:
        cur.execute(f'SELECT *, "{origem}" AS source_table FROM {origem} WHERE id=?', (rid,))
    return cur.fetchone()


def detalhar(rid: int, args, *, arquivo: bool, get_conn, part_name_eng=None):
    """Devolve (corpo, status)."""
    sufixo = '_arquivo' if arquivo else ''
    origem = str(args.get('source') or f'id_ckd{sufixo}').strip().lower()
    if origem not in {f'id_ckd{sufixo}', f'id_subpartes{sufixo}'}:
        return {'ok': False, 'error': 'Origem inválida para detalhes do arquivo.' if arquivo else 'Origem inválida para detalhes.'}, 400

    conn = get_conn()
    try:
        cur = conn.cursor()
        if origem.startswith('id_subpartes') and not table_exists(cur, origem):
            rotulo = 'Sub-Partes (arquivo)' if arquivo else 'Sub-Partes'
            return {'ok': False, 'error': f'Tabela de {rotulo} não disponível.'}, 404
        row = _buscar(cur, origem, rid)
        if not row:
            return {'ok': False, 'error': 'ID não encontrado no arquivo' if arquivo else 'ID não encontrado'}, 404
        item = dict(row)
        if part_name_eng:
            item['part_name_eng'] = part_name_eng(item.get('part_number') or '') or ''
        return {'ok': True, 'item': item}, 200
    finally:
        conn.close()
