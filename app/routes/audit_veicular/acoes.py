"""Auditoria › Plano de Ação: ações abertas a partir dos defeitos de 30 pontos ou mais ao fechar a auditoria."""
from __future__ import annotations

import json

from flask import jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.services.audit_veicular import consultas, regras, responsaveis
from app.services.audit_veicular.regras import RegraErro

from . import base

CAMPOS_DESIGNAR = {'responsavel_matricula', 'qualidade_matricula'}
CAMPOS_AUDITOR = {'qualidade_matricula', 's', 'o', 'd'}     # o setor escolhe o responsável da ação
PAGINA = ('auditoria', 'Auditoria', 'Plano de Ação')
CARGO_AUDITOR = 'AUDITOR'


def _eh_auditor(profile: dict) -> bool:
    """Exclusivo do auditor: cargo AUDITOR no cadastro de usuários, ou administrador."""
    return bool(profile.get('is_admin')) or profile.get('cargo') == CARGO_AUDITOR


@bp.route('/auditoria/plano-de-acao')
@login_required
def auditoria_acoes():
    profile, perms = get_profile_and_permissions()
    return render_template('audit_veicular/acoes.html', system_name='auditoria',
                           pode_designar=_eh_auditor(profile),
                           pode_interagir=user_can_access(profile, perms, *PAGINA, True))


@bp.get('/auditoria/api/acoes')
@login_required
def auditoria_api_acoes():
    conn = base.conexao()
    try:
        profile, _perms = get_profile_and_permissions()
        dados = consultas.listar_acoes(
            conn, status=request.args.get('status') or '', setor=request.args.get('setor') or '',
            q=request.args.get('q') or '', apenas_atrasadas=request.args.get('atrasadas') == '1',
            para_mim=(profile.get('setor'), profile.get('estacoes'), profile.get('matricula')) if request.args.get('para_mim') == '1' else None)
        return jsonify({'ok': True, **dados})
    finally:
        conn.close()


@bp.get('/auditoria/api/acoes/<int:acao_id>')
@login_required
def auditoria_api_acao(acao_id: int):
    conn = base.conexao()
    try:
        item = consultas.detalhe_acao(conn, acao_id)
        if item is not None:
            _enriquecer(conn, item)
    finally:
        conn.close()
    if item is None:
        return base.erro('Ação não encontrada.', 404)
    return jsonify({'ok': True, 'item': item})


def _pares(conn, departamento: str) -> list[tuple[str, str]]:
    return responsaveis.mapa_departamentos(conn).get(departamento, [])


def _enriquecer(conn, item: dict) -> None:
    """Acrescenta quem pode ser responsável (usuários do setor/estação do departamento) e se o usuário atual pode atuar."""
    usuarios, turno, dep = base.usuarios_qapp(), item.get('turno') or '', item['departamento_codigo']
    item['responsaveis'] = responsaveis.membros(usuarios, _pares(conn, dep), turno)
    item['qualidade'] = responsaveis.membros_qualidade(usuarios, _estacoes_do_departamento(conn, dep), turno)
    item['pode_atuar'] = _pode_atuar(conn, dep)


def _estacoes_do_departamento(conn, departamento: str) -> list[str]:
    """Estação do departamento; a Qualidade responsável é a dessa estação (vazio = toda a Qualidade)."""
    return [e for _s, e in _pares(conn, departamento) if e]


def _pode_atuar(conn, departamento: str) -> bool:
    """Auditor/administrador, Interagir na página OU ser do setor/estação do departamento da ação."""
    profile, perms = get_profile_and_permissions()
    if _eh_auditor(profile) or user_can_access(profile, perms, *PAGINA, True):
        return True
    return responsaveis.pertence(profile.get('setor'), profile.get('estacoes'), _pares(conn, departamento))


def _atuar(acao_id: int, funcao):
    """Escritas do plano: confere que o usuário pode atuar nesta ação antes de gravar."""
    def gravar(conn):
        row = conn.execute('SELECT d.departamento_codigo FROM acao ac JOIN defeito d ON d.id = ac.defeito_id WHERE ac.id = ?', (acao_id,)).fetchone()
        if row is None:
            raise RegraErro('Ação não encontrada.')
        if not _pode_atuar(conn, row['departamento_codigo']):
            raise _SemPermissao('Você precisa ser do setor ou da estação desta ação (ou ter Interagir no Plano de Ação).')
        return funcao(conn)
    return _transacao(gravar)


class _SemPermissao(RegraErro):
    pass


def _definir_responsavel(conn, campos: dict, departamento: str, turno: str = '') -> None:
    """Responsável vem da lista do setor/estação do departamento (grava a matrícula e o nome)."""
    if campos.get('responsavel_matricula') in (None, ''):
        campos.pop('responsavel_matricula', None)
        return
    membros = responsaveis.membros(base.usuarios_qapp(), _pares(conn, departamento), turno)
    escolhido = next((m for m in membros if str(m['matricula']) == str(campos['responsavel_matricula'])), None)
    if escolhido is None:
        raise RegraErro('O responsável precisa ser do setor ou da estação da ação.')
    campos['responsavel_matricula'], campos['responsavel'] = escolhido['matricula'], escolhido['nome']


def _definir_qualidade(conn, campos: dict, departamento: str, turno: str) -> None:
    """Responsável da Qualidade é opcional: vazio limpa; preenchido precisa ser da Qualidade, da estação do departamento."""
    if 'qualidade_matricula' not in campos:
        return
    if campos['qualidade_matricula'] in (None, ''):
        campos['qualidade_matricula'], campos['qualidade_nome'] = None, None
        return
    lista = responsaveis.membros_qualidade(base.usuarios_qapp(), _estacoes_do_departamento(conn, departamento), turno)
    escolhido = next((m for m in lista if str(m['matricula']) == str(campos['qualidade_matricula'])), None)
    if escolhido is None:
        raise RegraErro('O responsável da Qualidade precisa ser da Qualidade, da estação do departamento.')
    campos['qualidade_matricula'], campos['qualidade_nome'] = escolhido['matricula'], escolhido['nome']


def _transacao(funcao):
    conn = base.conexao()
    try:
        resultado = funcao(conn)
        conn.commit()
        return resultado
    except RegraErro as exc:
        conn.rollback()
        return base.erro(exc, 403 if isinstance(exc, _SemPermissao) else 400)
    finally:
        conn.close()


@bp.post('/auditoria/api/acoes/<int:acao_id>/atualizar')
@login_required
def auditoria_api_acao_atualizar(acao_id: int):
    campos = {k: v for k, v in (request.get_json(silent=True) or {}).items() if k != 'responsavel'}   # nome vem da matrícula
    profile, _perms = get_profile_and_permissions()
    if CAMPOS_AUDITOR & set(campos) and not _eh_auditor(profile):
        return base.erro('Somente o auditor ou o administrador define a Qualidade e S, O, D.', 403)
    matricula, nome = base.usuario()

    def gravar(conn):
        atual = consultas.detalhe_acao(conn, acao_id)
        if CAMPOS_DESIGNAR & set(campos) and atual is not None:
            _definir_responsavel(conn, campos, atual['departamento_codigo'], atual['turno'])
            _definir_qualidade(conn, campos, atual['departamento_codigo'], atual['turno'])
        regras.atualizar_acao(conn, acao_id, campos, usuario=matricula, usuario_nome=nome)
        item = consultas.detalhe_acao(conn, acao_id)
        _enriquecer(conn, item)
        return item

    resultado = _atuar(acao_id, gravar)
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True, 'item': resultado})


@bp.post('/auditoria/api/acoes/<int:acao_id>/comentarios')
@login_required
def auditoria_api_acao_comentar(acao_id: int):
    matricula, nome = base.usuario()
    texto = (request.get_json(silent=True) or {}).get('comentario')
    resultado = _atuar(acao_id, lambda conn: consultas.comentar_acao(conn, acao_id, texto, matricula, nome))
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True})


@bp.post('/auditoria/api/acoes/<int:acao_id>/arquivos')
@login_required
def auditoria_api_acao_anexar(acao_id: int):
    arquivo = request.files.get('arquivo')
    if arquivo is None:
        return base.erro('Escolha um arquivo.')
    matricula, nome = base.usuario()
    caminho = ''

    def gravar(conn):
        nonlocal caminho
        row = conn.execute('SELECT status, evidencia_arquivos FROM acao WHERE id = ?', (acao_id,)).fetchone()
        if row is None:
            raise RegraErro('Ação não encontrada.')
        if row['status'] == 'CONCLUÍDA':
            raise RegraErro('A ação está concluída: não recebe arquivos.')
        dados, ext = base.ler_arquivo(arquivo, base.TIPOS_EVIDENCIA)
        caminho = base.gravar_arquivo(f'acao/{acao_id}', dados, ext)
        lista = json.loads(row['evidencia_arquivos'] or '[]') + [caminho]
        conn.execute('UPDATE acao SET evidencia_arquivos = ? WHERE id = ?', (json.dumps(lista, ensure_ascii=False), acao_id))
        regras.registrar_historico(conn, 'acao', acao_id, 'alteração', campo='evidencia_arquivos', depois=caminho,
                                   usuario=matricula, usuario_nome=nome)
        return consultas.detalhe_acao(conn, acao_id)

    resultado = _atuar(acao_id, gravar)
    if isinstance(resultado, tuple) and caminho:
        base.remover_arquivo(caminho)
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True, 'item': resultado})


@bp.post('/auditoria/api/acoes/<int:acao_id>/arquivos/remover')
@login_required
def auditoria_api_acao_remover_anexo(acao_id: int):
    caminho = str((request.get_json(silent=True) or {}).get('caminho') or '')
    matricula, nome = base.usuario()

    def gravar(conn):
        row = conn.execute('SELECT status, evidencia_arquivos FROM acao WHERE id = ?', (acao_id,)).fetchone()
        if row is None:
            raise RegraErro('Ação não encontrada.')
        if row['status'] == 'CONCLUÍDA':
            raise RegraErro('A ação está concluída: não é possível remover arquivos.')
        lista = json.loads(row['evidencia_arquivos'] or '[]')
        if caminho not in lista:
            raise RegraErro('Arquivo não encontrado nesta ação.')
        lista.remove(caminho)
        conn.execute('UPDATE acao SET evidencia_arquivos = ? WHERE id = ?', (json.dumps(lista, ensure_ascii=False), acao_id))
        regras.registrar_historico(conn, 'acao', acao_id, 'alteração', campo='evidencia_arquivos', antes=caminho,
                                   usuario=matricula, usuario_nome=nome)
        return consultas.detalhe_acao(conn, acao_id)

    resultado = _atuar(acao_id, gravar)
    if not isinstance(resultado, tuple):
        base.remover_arquivo(caminho)
    return resultado if isinstance(resultado, tuple) else jsonify({'ok': True, 'item': resultado})
