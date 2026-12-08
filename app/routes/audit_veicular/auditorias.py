"""Auditoria › Auditorias: veículos, auditoria única de cada veículo e seus defeitos."""
from __future__ import annotations

import os

from flask import abort, jsonify, render_template, request

from app.evidence_media import send_evidence
from app.routes import bp, login_required
from app.services.audit_veicular import consultas, regras, responsaveis
from app.services.audit_veicular.regras import RegraErro
from app.services.whatsapp import gatilhos as whatsapp_gatilhos

from . import base


@bp.route('/auditoria/auditorias')
@login_required
def auditoria_auditorias():
    return render_template('audit_veicular/auditorias.html', system_name='auditoria')


@bp.route('/auditoria/veiculo/<int:veiculo_id>')
@login_required
def auditoria_veiculo(veiculo_id: int):
    return render_template('audit_veicular/veiculo.html', system_name='auditoria', veiculo_id=veiculo_id)


@bp.get('/auditoria/api/cadastros')
@login_required
def auditoria_api_cadastros():
    conn = base.conexao()
    try:
        return jsonify({'ok': True, **consultas.cadastros(conn)})
    finally:
        conn.close()


@bp.get('/auditoria/api/responsaveis')
@login_required
def auditoria_api_responsaveis():
    """Opções de responsável do setor e da Qualidade para um departamento e turno (formulário do defeito)."""
    conn = base.conexao()
    try:
        return jsonify({'ok': True, **responsaveis.listas(conn, base.usuarios_qapp(), request.args.get('departamento') or '',
                                                           request.args.get('turno') or '')})
    finally:
        conn.close()


@bp.get('/auditoria/api/auditorias')
@login_required
def auditoria_api_auditorias():
    conn = base.conexao()
    try:
        return jsonify({'ok': True, **consultas.listar_auditorias(
            conn, pagina=request.args.get('pagina') or 1, q=request.args.get('q'), status=request.args.get('status') or '')})
    finally:
        conn.close()


@bp.get('/auditoria/api/veiculo/<int:veiculo_id>')
@login_required
def auditoria_api_veiculo(veiculo_id: int):
    conn = base.conexao()
    try:
        corpo = consultas.detalhe_veiculo(conn, veiculo_id)
    finally:
        conn.close()
    if corpo is None:
        return base.erro('Veículo não encontrado.', 404)
    return jsonify({'ok': True, **corpo})


def _gravar(funcao):
    """Executa `funcao(conn)` numa transação; erro de regra volta como 400 e desfaz tudo."""
    conn = base.conexao()
    try:
        resultado = funcao(conn)
        conn.commit()
        return resultado
    except RegraErro as exc:
        conn.rollback()
        return base.erro(exc)
    finally:
        conn.close()


@bp.post('/auditoria/api/veiculos')
@login_required
def auditoria_api_abrir_veiculo():
    matricula, _nome = base.usuario()
    resultado = _gravar(lambda conn: consultas.abrir_veiculo(conn, request.get_json(silent=True) or {}, matricula))
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True, **resultado})


@bp.post('/auditoria/api/auditorias/<int:auditoria_id>/defeitos')
@login_required
def auditoria_api_adicionar_defeito(auditoria_id: int):
    matricula, _nome = base.usuario()
    arquivo = request.files.get('foto')
    if arquivo is None:
        return base.erro('Todo defeito exige foto (envie a foto antes de salvar).')
    caminho = ''

    def gravar(conn):
        nonlocal caminho
        # confere a auditoria antes de gravar o arquivo em disco
        row = conn.execute('SELECT status FROM auditoria WHERE id = ? AND ativo = 1', (auditoria_id,)).fetchone()
        if row is None:
            raise RegraErro('Auditoria não encontrada.')
        if row['status'] != 'ABERTA':
            raise RegraErro(consultas.FECHADA)
        dados, ext = base.ler_arquivo(arquivo, base.TIPOS_FOTO)
        caminho = base.gravar_arquivo(str(auditoria_id), dados, ext)
        try:
            return consultas.adicionar_defeito(conn, auditoria_id, request.form.to_dict(), caminho, matricula, base.usuarios_qapp())
        except RegraErro:
            base.remover_arquivo(caminho)
            raise

    resultado = _gravar(gravar)
    return resultado if isinstance(resultado, tuple) else (jsonify({'ok': True, 'id': resultado}), 201)


@bp.post('/auditoria/api/defeitos/<int:defeito_id>/editar')
@login_required
def auditoria_api_editar_defeito(defeito_id: int):
    matricula, _nome = base.usuario()
    arquivo = request.files.get('foto')
    caminho = ''

    def gravar(conn):
        nonlocal caminho
        row = conn.execute('SELECT auditoria_id FROM defeito WHERE id = ? AND ativo = 1', (defeito_id,)).fetchone()
        if row is None:
            raise RegraErro('Defeito não encontrado.')
        if arquivo is not None and arquivo.filename:
            dados, ext = base.ler_arquivo(arquivo, base.TIPOS_FOTO)
            caminho = base.gravar_arquivo(str(row['auditoria_id']), dados, ext)
        try:
            consultas.editar_defeito(conn, defeito_id, request.form.to_dict(), caminho, matricula, base.usuarios_qapp())
        except RegraErro:
            if caminho:
                base.remover_arquivo(caminho)
            raise

    resultado = _gravar(gravar)
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True})


@bp.post('/auditoria/api/defeitos/<int:defeito_id>/desativar')
@login_required
def auditoria_api_desativar_defeito(defeito_id: int):
    matricula, _nome = base.usuario()
    resultado = _gravar(lambda conn: consultas.desativar_defeito(conn, defeito_id, matricula))
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True})


@bp.post('/auditoria/api/auditorias/<int:auditoria_id>/fechar')
@login_required
def auditoria_api_fechar(auditoria_id: int):
    resultado = _gravar(lambda conn: regras.fechar_auditoria(conn, auditoria_id, sugerir=base.sugestor(conn)))
    if isinstance(resultado, tuple):
        return resultado
    whatsapp_gatilhos.auditoria_fechada(auditoria_id)      # WhatsApp: fluxos do evento (segundo plano, nunca falha)
    return jsonify({'ok': True, 'acoes_criadas': resultado})


@bp.post('/auditoria/api/auditorias/<int:auditoria_id>/reabrir')
@login_required
def auditoria_api_reabrir(auditoria_id: int):
    resultado = _gravar(lambda conn: regras.reabrir_auditoria(conn, auditoria_id))
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True})


@bp.get('/auditoria/arquivo/<path:caminho>')
@login_required
def auditoria_arquivo(caminho: str):
    """Foto do defeito (<auditoria>/<nome>.webp) ou anexo de ação (acao/<id>/<nome>.<ext>)."""
    if not (base.CAMINHO_FOTO.match(caminho) or base.CAMINHO_ACAO.match(caminho)):
        abort(404)
    pasta, nome = os.path.split(caminho)
    return send_evidence(os.path.join(base.FOTOS_DIR, *pasta.split('/')), nome)
