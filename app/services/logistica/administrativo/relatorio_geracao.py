"""Logística > Administrativo > Relatórios: planilha do relatório de um ID (sem HTTP)."""
from __future__ import annotations

from io import BytesIO

from app.common.excel import abrir_modelo, anexo_xlsx
from app.services.logistica.administrativo.relatorios import _canonical_log_tipo
from app.services.sqe.administrativo.relatorios import _fmt_date_ddmmyyyy
from app.timezone_utils import brasilia_date_br


def _registro(rid: int, *, get_conn):
    """(item, None) ou (None, (corpo, status)) quando o ID não existe ou está cancelado."""
    conn = get_conn()
    try:
        row = conn.execute('SELECT * FROM id_logistica WHERE id=?', (rid,)).fetchone()
    finally:
        conn.close()
    if not row:
        return None, ({'ok': False, 'error': 'ID not found'}, 404)
    item = dict(row)
    if str(item.get('status_registro') or '').strip().upper() == 'CANCELADO':
        return None, ({'ok': False, 'error': 'Nao e permitido gerar relatorio para ID cancelado.'}, 409)
    return item, None


def _celulas(item, payload, *, tipo_id, titulo, part_number, part_name, cargo_emissor_en, predio_en, origem_en, perfil_logado) -> dict:
    """Valor de cada célula do modelo."""
    claim = tipo_id == 'LOG C'
    return {
        'B3': item.get('marca') or '',
        'B2': titulo,
        'C3': 'LOGISTIC REPORT - CLAIM' if claim else 'LOGISTIC REPORT - IMPROVEMENT',
        'G4': item.get('bqr') or '',
        'C5': part_number,
        'C6': part_name,
        'C7': item.get('modelo') or '',
        'E5': item.get('lote') or '',
        'E6': item.get('lote_case') or '',
        'E7': item.get('qtde') or '',
        'E8': cargo_emissor_en,
        'E9': predio_en,
        'E10': origem_en,
        'G5': _fmt_date_ddmmyyyy(item.get('data') or '') or (item.get('data') or ''),
        'G6': brasilia_date_br(),
        'E11': (payload.get('modo_falha') or item.get('modo_falha') or '').strip(),
        'E12': (payload.get('descricao_problema') or item.get('descricao_problema') or '').strip(),
        'C18': 'FULL PART REQUEST' if claim else 'WE REQUEST THE IMPROVEMENT REPORT AND BREAK POINT',
        'G21': perfil_logado.get('cargo') or '',
        'G22': perfil_logado.get('nome') or '',
    }


def _nome_do_arquivo(rid: int, titulo: str, part_number: str) -> str:
    def seguro(texto) -> str:
        return str(texto or '').replace('/', '-').replace('\\', '-').replace(' ', '_')

    nome = '_'.join(parte for parte in (seguro(titulo or f'ID{rid}'), seguro(part_number)) if parte) + '.xlsx'
    return f'logistica_report_{rid}.xlsx' if nome == '.xlsx' else nome


def gerar_xlsx(rid: int, corpo_json, *, get_conn, caminho_modelo, traduzir, part_name_eng, perfil_do_usuario,
               perfil_logado, coletar_imagens, inserir_imagens, marcar_gerado, registrar):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    payload = corpo_json or {}
    item, recusa = _registro(rid, get_conn=get_conn)
    if recusa:
        return recusa

    tipo_id = _canonical_log_tipo(item.get('tipo_id') or '')
    bqr = item.get('bqr') or ''
    part_number = item.get('part_number') or ''
    part_name = part_name_eng(part_number) or item.get('part_name') or ''
    titulo = ' '.join(p for p in (bqr, part_number, part_name) if str(p or '').strip()).strip()
    cargo_emissor_en = traduzir(perfil_do_usuario(item.get('created_by') or '').get('cargo') or '', source='auto', target='en')
    predio_en = traduzir(item.get('predio') or '', source='auto', target='en')
    origem_en = traduzir(item.get('origem') or '', source='auto', target='en')

    wb, ws = abrir_modelo(caminho_modelo(), ('logistica', 'relatorio', 'report'))
    celulas = _celulas(item, payload, tipo_id=tipo_id, titulo=titulo, part_number=part_number, part_name=part_name,
                       cargo_emissor_en=cargo_emissor_en, predio_en=predio_en, origem_en=origem_en,
                       perfil_logado=perfil_logado())
    for celula, valor in celulas.items():
        try:
            ws[celula] = valor
        except Exception:
            pass

    imagens = coletar_imagens(bqr, item.get('tipo_id') or '')
    for linha in (13, 14):
        ws.row_dimensions[linha].height = max(float(ws.row_dimensions[linha].height or 0), 110.0)

    saida = BytesIO()
    registrar('info', 'Relatorio da Logistica iniciando save do workbook', rid=rid, bqr=bqr, image_placements=len(imagens))
    wb.save(saida)
    caminho_aba = str(getattr(ws, 'path', '') or '').lstrip('/')
    conteudo = inserir_imagens(saida.getvalue(), caminho_aba, imagens)
    registrar('info', 'Relatorio da Logistica workbook salvo com sucesso', rid=rid, bqr=bqr, output_size=len(conteudo), sheet_path=caminho_aba)
    marcar_gerado(rid)
    return anexo_xlsx(BytesIO(conteudo), _nome_do_arquivo(rid, titulo, part_number)), 200
