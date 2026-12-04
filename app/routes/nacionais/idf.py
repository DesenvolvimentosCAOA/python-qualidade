"""Nacionais › Fechamento IDF › Bases IDF: importação e conferência das bases do IDF nacional.

Regras em app/idf_nacional.py. Visualizar exige acesso à página; importar e corrigir correspondências (POST)
exigem Interagir (enforce_page_access) e são checados de novo aqui.
"""
from __future__ import annotations

from flask import jsonify, render_template, request, session

from app import idf_nacional as idf
from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

SYSTEM_KEY = 'nacionais'
MENU_NAME = 'Fechamento IDF'
PAGE_NAME = 'Bases IDF'
MAX_FILES = 20


def _allowed(interact: bool) -> bool:
    profile, permissions = get_profile_and_permissions()
    return user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact)


def _denied():
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta ação.'}), 403


def _user() -> str:
    return str(session.get('username') or '')


def _now() -> str:
    return brasilia_now().strftime('%Y-%m-%d %H:%M:%S')


def _year() -> int:
    try:
        value = int(request.args.get('ano') or 0)
    except ValueError:
        value = 0
    return value if 2000 <= value <= 2100 else brasilia_now().year


@bp.get('/nacionais/fechamento-idf/bases')
@login_required
def nacionais_idf_bases():
    return render_template('nacionais/idf/bases.html', system_name='nacionais', can_edit=_allowed(True),
                           ano=brasilia_now().year, bases=idf.BASES)


@bp.get('/nacionais/fechamento-idf/bases/resumo')
@login_required
def nacionais_idf_bases_resumo():
    if not _allowed(False):
        return _denied()
    return jsonify({'ok': True, **idf.resumo_bases(_year())})


@bp.post('/nacionais/fechamento-idf/bases/importar')
@login_required
def nacionais_idf_bases_importar():
    if not _allowed(True):
        return _denied()
    files = [item for item in request.files.getlist('files') if item and item.filename]
    if not files:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um arquivo.'}), 400
    if len(files) > MAX_FILES:
        return jsonify({'ok': False, 'error': f'Envie no máximo {MAX_FILES} arquivos por vez.'}), 400
    confirmed = set(request.form.getlist('confirmar'))
    user, now = _user(), _now()
    results = []
    for item in files:
        name = item.filename.replace('\\', '/').rsplit('/', 1)[-1]
        content = item.read(idf.MAX_FILE_BYTES + 1)
        try:
            result = idf.importar_arquivo(name, content, user, now, confirmar_reducao=name in confirmed)
        except Exception as exc:  # um arquivo com erro não interrompe os demais
            result = {'arquivo': name, 'status': 'erro', 'mensagem': f'Falha inesperada: {exc}', 'avisos': []}
        results.append(result)
    return jsonify({'ok': True, 'resultados': results})


@bp.post('/nacionais/fechamento-idf/bases/correspondencia')
@login_required
def nacionais_idf_bases_correspondencia():
    if not _allowed(True):
        return _denied()
    payload = request.get_json(silent=True) or {}
    nome = str(payload.get('nome') or '').strip()
    chave = str(payload.get('fornecedor') or '').strip()
    try:
        idf.salvar_alias(nome, chave, _user(), _now())
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    return jsonify({'ok': True})
