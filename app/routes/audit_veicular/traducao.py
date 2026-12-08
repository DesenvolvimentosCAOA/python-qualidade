"""Auditoria › tradução automática do texto digitado (opcional) e botão "Atualizar traduções"."""
from __future__ import annotations

import time

from flask import jsonify, request

from app.routes import bp, login_required
from app.services.audit_veicular import traducao

from . import base

AVISO = 'A tradução automática não está instalada neste computador. Rode: python scripts/instalar_traducao_audit.py'


@bp.get('/auditoria/api/traducao/status')
@login_required
def auditoria_api_traducao_status():
    conn = base.conexao()
    try:
        return jsonify({'ok': True, 'disponivel': traducao.disponivel(), 'pendentes': len(traducao.textos_pendentes(conn))})
    finally:
        conn.close()


@bp.post('/auditoria/api/traduzir')
@login_required
def auditoria_api_traduzir():
    corpo = request.get_json(silent=True) or {}
    destino, textos = corpo.get('idioma'), corpo.get('textos')
    if (destino not in traducao.IDIOMAS or not isinstance(textos, list) or not 0 < len(textos) <= 40
            or not all(isinstance(t, str) for t in textos) or sum(map(len, textos)) > traducao.LIMITE_TEXTO):
        return base.erro('Pedido inválido.')
    if not traducao.disponivel():
        return base.erro(AVISO, 503)
    conn = base.conexao()
    try:
        itens = [traducao.traduzir_guardando(conn, t.strip(), destino) for t in textos]
        conn.commit()
        return jsonify({'ok': True, 'itens': itens})
    finally:
        conn.close()


@bp.post('/auditoria/api/traducao/atualizar')
@login_required
def auditoria_api_traducao_atualizar():
    """Traduz de uma vez o que ainda falta (em blocos de até 20 s; o cliente repete enquanto restar)."""
    if not traducao.disponivel():
        return base.erro(AVISO, 503)
    conn = base.conexao()
    try:
        inicio = time.time()
        for texto, destino in traducao.textos_pendentes(conn):
            traducao.traduzir_guardando(conn, texto, destino)
            conn.commit()
            if time.time() - inicio > 20:
                break
        return jsonify({'ok': True, 'restam': len(traducao.textos_pendentes(conn))})
    finally:
        conn.close()
