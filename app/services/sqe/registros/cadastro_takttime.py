"""SQE > Registros: importação da planilha de takttime (sem HTTP)."""
from __future__ import annotations

import io
from openpyxl import load_workbook


def cadastro_upload(form, files, *, ALLOWED_ITEMS, _normalize_header, _translate_pt_to_en, _valid_hhmmss, db_takttime):
    file = files.get('file')
    if not file:
        return {'ok': False, 'error': 'Arquivo não enviado.'}, 400
    if not file.filename.lower().endswith('.xlsx'):
        return {'ok': False, 'error': 'Envie um arquivo .xlsx.'}, 400

    replace = (form.get('replace') or '').lower() in ('1', 'true', 'yes', 'on')

    try:
        data = file.read()
        wb = load_workbook(io.BytesIO(data), data_only=True)
        ws = wb.active
    except Exception:
        return {'ok': False, 'error': 'Não foi possível ler o arquivo.'}, 400

    # Espera cabeçalhos conhecidos
    headers_expected = ['code', 'tipo', 'item', 'conteudo', 'atividade', 'atividade_eng', 'tempo']
    header_row = [_normalize_header(c.value) for c in next(ws.iter_rows(min_row=1, max_row=1)) if str(c.value or '').strip()]
    if header_row[: len(headers_expected)] != headers_expected:
        return {'ok': False, 'error': f'Cabeçalhos inválidos. Esperado: {", ".join(headers_expected)}'}, 400

    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        code, tipo, item, conteudo, atividade, atividade_eng, tempo = [(v or '') for v in row[:7]]
        code = str(code).strip()
        tipo = str(tipo).strip().lower()
        item = str(item).strip()
        conteudo = str(conteudo).strip()
        atividade = str(atividade).strip()
        atividade_eng = str(atividade_eng).strip()

        # Auto-translate if English activity is missing
        if not atividade_eng:
            try:
                atividade_eng = _translate_pt_to_en(atividade)
            except Exception as e:
                return {'ok': False, 'error': f'Tradução indisponível na linha {code or "(sem code)"}: {e}'}, 503
        tempo = str(tempo).strip()

        if not code:
            return {'ok': False, 'error': 'Linha sem code informado.'}, 400
        if tipo not in ('retrabalho', 'inspecao'):
            return {'ok': False, 'error': f'Tipo inválido para {code}.'}, 400
        if item not in ALLOWED_ITEMS:
            return {'ok': False, 'error': f'Item inválido para {code}.'}, 400
        if not atividade:
            return {'ok': False, 'error': f'Atividade obrigatória para {code}.'}, 400
        if not _valid_hhmmss(tempo):
            return {'ok': False, 'error': f'Tempo inválido para {code} (use hh:mm:ss).'}, 400
        rows.append({
            'code': code,
            'tipo': tipo,
            'item': item,
            'conteudo': conteudo,
            'atividade': atividade,
            'atividade_eng': atividade_eng,
            'tempo': tempo,
        })

    try:
        if replace:
            db_takttime.replace_all(rows)
        else:
            db_takttime.bulk_upsert(rows)
    except Exception:
        return {'ok': False, 'error': 'Falha ao gravar dados.'}, 500

    return {'ok': True, 'count': len(rows), 'mode': 'replace' if replace else 'upsert'}, 200
