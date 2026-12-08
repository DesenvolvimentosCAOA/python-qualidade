"""SQE > Registros: operações repetidas entre as telas (sem HTTP)."""
from __future__ import annotations

from app.common.excel import (
    XLSX_MIMETYPE,
    Formatado,
    anexo_xlsx,
    coerce_excel_date,
    coerce_excel_duration,
    coerce_excel_number,
    montar_planilha,
    texto_seguro,
)


def excluir_por_id(tabela: str, row_id: int, *, ensure, get_conn):
    """Devolve (corpo, status) da exclusão de um lançamento."""
    try:
        ensure()
        conn = get_conn('sqe')
        try:
            deleted = conn.execute(f'DELETE FROM {tabela} WHERE id = ?', (row_id,)).rowcount
            conn.commit()
        finally:
            conn.close()
        return {'ok': True, 'deleted': deleted}, 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500


def exportar_lancamentos(titulo: str, arquivo: str, colunas, itens, *, formato_data: str, formato_duracao: str):
    """`colunas` = [(cabeçalho, campo, tipo)], tipo None, 'data', 'numero' ou 'tempo'."""
    conversoes = {
        'data': (coerce_excel_date, formato_data),
        'numero': (coerce_excel_number, '0.##'),
        'tempo': (coerce_excel_duration, formato_duracao),
    }

    def celula(item, campo, tipo):
        valor = item.get(campo)
        if tipo:
            converter, formato = conversoes[tipo]
            convertido = converter(valor)
            if convertido is not None:
                return Formatado(convertido, formato)
        return texto_seguro(valor)

    stream = montar_planilha([{
        'titulo': titulo,
        'cabecalho': [cabecalho for cabecalho, _campo, _tipo in colunas],
        'linhas': [[celula(item, campo, tipo) for _cabecalho, campo, tipo in colunas] for item in itens],
    }])
    return anexo_xlsx(stream, arquivo)


__all__ = ['XLSX_MIMETYPE', 'excluir_por_id', 'exportar_lancamentos']
