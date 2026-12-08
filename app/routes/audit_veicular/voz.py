"""Auditoria › defeitos falados: transcrição neste computador (opcional) e rascunhos para completar depois no carro."""
from __future__ import annotations

from flask import jsonify, request

from app.routes import bp, login_required
from app.services.audit_veicular import consultas, voz
from app.services.audit_veicular.regras import RegraErro

from . import base

AVISO_VOZ = 'A voz não está instalada neste computador. Rode: python scripts/instalar_voz_audit.py (e pip install faster-whisper).'


@bp.get('/auditoria/api/voz/status')
@login_required
def auditoria_api_voz_status():
    ok = voz.disponivel()
    return jsonify({'ok': True, 'disponivel': ok, 'motivo': '' if ok else (voz.motivo() or AVISO_VOZ)})


@bp.post('/auditoria/api/voz/transcrever')
@login_required
def auditoria_api_voz_transcrever():
    if not voz.disponivel():
        return base.erro(AVISO_VOZ, 503)
    try:
        audio = voz.ler_wav(request.get_data())
    except voz.AudioInvalido as exc:
        return base.erro(exc)
    conn = base.conexao()
    try:
        nomes = [r[0] for r in conn.execute('SELECT nome FROM peca_catalogo WHERE ativo = 1 UNION ALL SELECT nome FROM defeito_tipo WHERE ativo = 1')]
    finally:
        conn.close()
    return jsonify({'ok': True, 'texto': voz.transcrever(audio, request.args.get('idioma') or 'pt', nomes)})


def _transacao(funcao):
    conn = base.conexao()
    try:
        resultado = funcao(conn)
        conn.commit()
        return jsonify({'ok': True, **(resultado or {})}), 200
    except RegraErro as exc:
        conn.rollback()
        return base.erro(exc)
    finally:
        conn.close()


@bp.post('/auditoria/api/auditorias/<int:auditoria_id>/rascunhos')
@login_required
def auditoria_api_rascunhos_criar(auditoria_id: int):
    matricula, _nome = base.usuario()
    itens = (request.get_json(silent=True) or {}).get('itens')
    return _transacao(lambda conn: {'criados': consultas.criar_rascunhos(conn, auditoria_id, itens, matricula)})


@bp.post('/auditoria/api/rascunhos/<int:rascunho_id>/texto')
@login_required
def auditoria_api_rascunho_texto(rascunho_id: int):
    return _transacao(lambda conn: consultas.editar_rascunho(conn, rascunho_id, (request.get_json(silent=True) or {}).get('texto')))


@bp.post('/auditoria/api/rascunhos/<int:rascunho_id>/descartar')
@login_required
def auditoria_api_rascunho_descartar(rascunho_id: int):
    return _transacao(lambda conn: consultas.descartar_rascunho(conn, rascunho_id))
