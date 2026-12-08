"""SQE > Administrativo > Relatórios: planilha do relatório e ZIP dos vídeos de um ID (sem HTTP)."""
from __future__ import annotations

from io import BytesIO

from app.common.excel import abrir_modelo, anexo_xlsx
from app.services.sqe.administrativo.relatorios import (
    _fmt_date_ddmmyyyy,
    _fmt_date_en,
    _is_melhoria_report,
    _is_reposicao_report,
    _report_base_name,
    _report_build_videos_zip,
    _report_concat_header,
)
from app.timezone_utils import brasilia_date_br

CAMPOS_TRADUZIDOS = (
    'tipo_id', 'marca', 'modelo', 'part_name', 'grupo_falha', 'modo_falha',
    'descricao_problema', 'diferenca_okng', 'impacto', 'contencao', 'reparo',
    'origem', 'local_problema', 'predio', 'resultado_aba',
)


def _registro(rid: int, acao: str, *, get_conn):
    """(item, None) ou (None, (corpo, status)) quando o ID não existe ou está cancelado."""
    conn = get_conn()
    try:
        row = conn.execute('SELECT * FROM id_ckd WHERE id=?', (rid,)).fetchone()
    finally:
        conn.close()
    if not row:
        return None, ({'ok': False, 'error': 'ID not found'}, 404)
    item = dict(row)
    if str(item.get('status_registro') or '').strip().upper() == 'CANCELADO':
        return None, ({'ok': False, 'error': f'Nao e permitido {acao} para ID cancelado.'}, 409)
    return item, None


def videos_zip(rid: int, *, get_conn, coletar_videos):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    item, recusa = _registro(rid, 'baixar videos', get_conn=get_conn)
    if recusa:
        return recusa
    conteudo = _report_build_videos_zip(coletar_videos(item))
    if not conteudo:
        return {'ok': False, 'error': 'Nenhuma evidencia de video encontrada para este ID.'}, 404
    return dict(path_or_file=BytesIO(conteudo), as_attachment=True,
                download_name=f'{_report_base_name(item)}_videos.zip', mimetype='application/zip'), 200


def _abrir_modelo(caminho: str):
    """Workbook do modelo (ou em branco) e a aba do relatório."""
    wb, ws = abrir_modelo(caminho, ('relatorio', 'report'))
    if not ws.title:
        ws.title = 'Report'
    return wb, ws


def _celulas(item: dict, original: dict, tipo_relatorio: str, *, part_name_eng, perfil, cargo_en) -> dict:
    """Valor de cada célula do modelo; `item` já está traduzido."""
    texto = {campo: str(item.get(campo) or '') for campo in ('local_problema', 'predio', 'modo_falha', 'impacto', 'contencao', 'reparo')}
    pn = item.get('part_number') or ''
    bqr = item.get('bqr') or ''
    qtde = item.get('qtde') or ''
    data = item.get('data') or ''
    pn_eng = part_name_eng(pn) or ''
    usuario = perfil()
    cargo = cargo_en() or (usuario.get('cargo') or '').strip()
    reposicao = _is_reposicao_report(tipo_relatorio)
    melhoria = _is_melhoria_report(tipo_relatorio)
    try:
        qtde = int(qtde) if str(qtde).isdigit() else qtde
    except Exception:
        pass
    return {
        'B2': _report_concat_header(bqr, pn, pn_eng or original.get('part_name') or item.get('part_name') or ''),
        'B3': item.get('marca') or '',
        'C3': 'QUALITY REPORT - CLAIM' if reposicao else ('QUALITY REPORT - IMPROVEMENT' if melhoria else ''),
        'G4': bqr,
        'C5': pn,
        'C6': pn_eng,
        'C7': item.get('modelo') or '',
        'G5': _fmt_date_ddmmyyyy(data) or data,
        'G6': brasilia_date_br(),
        'E5': item.get('lote') or '',
        'E6': item.get('lote_case') or '',
        'E7': qtde,
        'E8': 'INSPECTOR',
        'E9': texto['predio'],
        'E10': texto['local_problema'],
        'E11': item.get('descricao_problema') or '',
        'E12': pn_eng.strip() + (' ' if pn_eng and texto['modo_falha'] else '') + texto['modo_falha'],
        'E13': item.get('diferenca_okng') or '',
        'E14': texto['impacto'],
        'E15': item.get('resultado_aba') or '',
        'E16': texto['contencao'],
        'E17': texto['reparo'],
        'C23': ('FULL PART REQUEST' if reposicao
                else '8D CONTAINING ROOT CAUSE, CONTAINING ACTIONS, DEFINITIVE ACTIONS AND BREAKPOINT BATCH' if melhoria else ''),
        'G26': cargo,
        'G27': (usuario.get('nome') or '').strip(),
    }


def gerar_xlsx(rid: int, corpo_json, *, get_conn, caminho_modelo, traduzir, part_name_eng, perfil, cargo_en,
               coletar_videos, coletar_imagens, inserir_imagens, marcar_gerado):
    """Devolve (corpo, status); com status 200: {'anexo': argumentos de send_file, 'tem_videos': bool}."""
    payload = corpo_json or {}
    item, recusa = _registro(rid, 'gerar relatorio', get_conn=get_conn)
    if recusa:
        return recusa

    saida = dict(item)
    if 'data' in saida:
        saida['data'] = _fmt_date_en(saida.get('data'))
    # textos revisados na tela valem sobre os gravados
    for campo in ('descricao_problema', 'diferenca_okng', 'resultado_aba'):
        valor = (payload.get(campo) or '').strip()
        if valor:
            saida[campo] = valor

    campos = [c for c in CAMPOS_TRADUZIDOS if saida.get(c) is not None and str(saida.get(c)).strip() != '']
    if campos:
        saida.update(zip(campos, traduzir([str(saida[c]) for c in campos], source='auto', target='en')))

    wb, ws = _abrir_modelo(caminho_modelo())
    tipo_relatorio = item.get('tipo_id') or payload.get('tipoRelatorio') or 'TECHNICAL REPORT'
    for celula, valor in _celulas(saida, item, tipo_relatorio, part_name_eng=part_name_eng, perfil=perfil, cargo_en=cargo_en).items():
        try:
            ws[celula] = valor
        except Exception:
            pass

    videos = coletar_videos(item)
    imagens = coletar_imagens(item, ws)
    buf = BytesIO()
    wb.save(buf)
    conteudo = inserir_imagens(buf.getvalue(), str(getattr(ws, 'path', '') or '').lstrip('/'), imagens)
    marcar_gerado(rid)
    return {'anexo': anexo_xlsx(BytesIO(conteudo), f'{_report_base_name(item)}.xlsx'), 'tem_videos': bool(videos)}, 200
