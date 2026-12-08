"""Configurações › WhatsApp: conexão, fluxos, respostas automáticas, notificações e contatos.

Todas as rotas são só de administrador (nav.py: admin_only). Regras em app/services/whatsapp."""
from __future__ import annotations

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.schema import schema_usuarios, schema_whatsapp
from app.services.whatsapp import cliente as _cliente
from app.services.whatsapp import dados as _dados
from app.services.whatsapp import runtime as _runtime
from app.services.whatsapp import execucoes as _execucoes
from app.services.whatsapp.eventos import EVENTOS, eventos_de_fluxo
from app.services.whatsapp.notificar import enviar_e_registrar

SISTEMA = 'configuracoes'


def _conexao():
    schema_usuarios.ensure_all()
    schema_whatsapp.ensure_whatsapp()
    return get_conn('core')


def _usuario() -> str:
    return (session.get('username') or '').strip()


def _gravar(acao):
    """Executa `acao(conn)` com commit; erro de validação vira 400 em JSON."""
    conn = _conexao()
    try:
        resultado = acao(conn)
        conn.commit()
        return jsonify({'ok': True, **(resultado or {})})
    except (_dados.WhatsappErro, _cliente.PonteIndisponivel) as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    finally:
        conn.close()


def _ler(acao):
    conn = _conexao()
    try:
        return jsonify({'ok': True, **acao(conn)})
    finally:
        conn.close()


# ----- páginas -----

@bp.route('/configuracoes/whatsapp/conexao')
@login_required
def configuracoes_whatsapp_conexao():
    return render_template('configuracoes/whatsapp_conexao.html', system_name=SISTEMA, wa=_runtime.info())


@bp.route('/configuracoes/whatsapp/fluxos')
@login_required
def configuracoes_whatsapp_fluxos():
    return render_template('configuracoes/whatsapp_fluxos.html', system_name=SISTEMA)


@bp.route('/configuracoes/whatsapp/respostas')
@login_required
def configuracoes_whatsapp_respostas():
    return render_template('configuracoes/whatsapp_respostas.html', system_name=SISTEMA, wa=_runtime.info())


@bp.route('/configuracoes/whatsapp/notificacoes')
@login_required
def configuracoes_whatsapp_notificacoes():
    return render_template('configuracoes/whatsapp_notificacoes.html', system_name=SISTEMA, wa=_runtime.info())


# ----- conexão -----

@bp.get('/configuracoes/api/whatsapp/status')
@login_required
def configuracoes_api_wa_status():
    info = _runtime.info()
    try:
        ponte = _cliente.status()
    except _cliente.PonteIndisponivel as exc:
        ponte = {'status': 'indisponivel', 'ultimoErro': info['erro'] or str(exc)}
    resposta = jsonify({'ok': True, 'servidor': info, 'ponte': ponte})
    resposta.headers['Cache-Control'] = 'no-store'
    return resposta


@bp.post('/configuracoes/api/whatsapp/acao')
@login_required
def configuracoes_api_wa_acao():
    acao = str((request.get_json(silent=True) or {}).get('acao') or '')
    try:
        if acao == 'desconectar':
            _cliente.desconectar()
        elif acao == 'reconectar':
            _cliente.reconectar()
        else:
            return jsonify({'ok': False, 'error': 'Ação inválida.'}), 400
    except _cliente.PonteIndisponivel as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    return jsonify({'ok': True})


@bp.post('/configuracoes/api/whatsapp/teste')
@login_required
def configuracoes_api_wa_teste():
    dados = request.get_json(silent=True) or {}

    def acao(conn):
        numero = _dados.normalizar_telefone(dados.get('para'))
        texto = str(dados.get('texto') or '').strip() or 'Mensagem de teste do QAPP.'
        if not numero:
            raise _dados.WhatsappErro('Informe o número.')
        if not enviar_e_registrar(conn, numero, texto, f'teste:{_usuario()}'):
            raise _cliente.PonteIndisponivel('Serviço WhatsApp indisponível; mensagem não enviada.')
    return _gravar(acao)


# ----- fluxos -----

def _dados_fluxos(conn) -> dict:
    return {'fluxos': _dados.listar_fluxos(conn),
            'eventos': [{'chave': e['chave'], 'nome': e['nome'], 'descricao': e['descricao'],
                         'variaveis': e.get('variaveis', {})} for e in eventos_de_fluxo()],
            'contatos': [c for c in _dados.contatos(conn) if c['telefone']]}


@bp.get('/configuracoes/api/whatsapp/fluxos')
@login_required
def configuracoes_api_wa_fluxos():
    return _ler(_dados_fluxos)


@bp.get('/configuracoes/api/whatsapp/execucoes')
@login_required
def configuracoes_api_wa_execucoes():
    fluxo_id = request.args.get('fluxo_id', '')
    return _ler(lambda conn: {'execucoes': _execucoes.listar(conn, int(fluxo_id) if fluxo_id.isdigit() else None)})


@bp.post('/configuracoes/api/whatsapp/fluxos')
@login_required
def configuracoes_api_wa_fluxos_salvar():
    dados = request.get_json(silent=True) or {}
    return _gravar(lambda conn: {'id': _dados.salvar_fluxo(conn, dados, _usuario()), **_dados_fluxos(conn)})


@bp.post('/configuracoes/api/whatsapp/fluxos/excluir')
@login_required
def configuracoes_api_wa_fluxos_excluir():
    fid = (request.get_json(silent=True) or {}).get('id')

    def acao(conn):
        _dados.excluir_fluxo(conn, fid)
        return _dados_fluxos(conn)
    return _gravar(acao)


# ----- respostas automáticas -----

def _dados_config(conn) -> dict:
    return {'config': _dados.ler_config(conn), 'contatos': _dados.contatos(conn),
            'fluxos': [{'id': f['id'], 'nome': f['nome'], 'ativo': f['ativo']} for f in _dados.listar_fluxos(conn)]}


@bp.get('/configuracoes/api/whatsapp/config')
@login_required
def configuracoes_api_wa_config():
    return _ler(_dados_config)


@bp.post('/configuracoes/api/whatsapp/config')
@login_required
def configuracoes_api_wa_config_salvar():
    dados = request.get_json(silent=True) or {}

    def acao(conn):
        _dados.salvar_config(conn, dados, _usuario())
        return _dados_config(conn)
    return _gravar(acao)


# ----- notificações e contatos -----

def _dados_notificacoes(conn) -> dict:
    return {'notificacoes': _dados.listar_notificacoes(conn), 'contatos': _dados.contatos(conn),
            'total_eventos': len([e for e in EVENTOS if e.get('notificacao', True)])}


@bp.get('/configuracoes/api/whatsapp/notificacoes')
@login_required
def configuracoes_api_wa_notificacoes():
    def acao(conn):
        resultado = _dados_notificacoes(conn)
        conn.commit()                       # listar_notificacoes cria as linhas dos eventos novos
        return resultado
    return _ler(acao)


@bp.post('/configuracoes/api/whatsapp/notificacoes')
@login_required
def configuracoes_api_wa_notificacoes_salvar():
    dados = request.get_json(silent=True) or {}

    def acao(conn):
        _dados.salvar_notificacao(conn, dados, _usuario())
        return _dados_notificacoes(conn)
    return _gravar(acao)


@bp.post('/configuracoes/api/whatsapp/telefone')
@login_required
def configuracoes_api_wa_telefone():
    dados = request.get_json(silent=True) or {}
    return _gravar(lambda conn: {'telefone': _dados.salvar_telefone(conn, dados.get('matricula'), dados.get('telefone'))})


@bp.get('/configuracoes/api/whatsapp/mensagens')
@login_required
def configuracoes_api_wa_mensagens():
    return _ler(lambda conn: {'mensagens': _dados.ultimas_mensagens(conn)})
