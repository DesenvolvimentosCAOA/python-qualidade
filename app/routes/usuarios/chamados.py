"""Usuários › Chamados: solicitações de melhoria, correção de bug e desenvolvimento.

Duas telas:
  - /usuarios/chamados          (Conta › Chamados): qualquer usuário com a página liberada abre chamados
    e acompanha somente os SEUS (status, prioridade, previsão e parecer do administrador). Quando o
    administrador devolve o chamado pedindo informações/evidências, o usuário responde por aqui.
  - /usuarios/chamados/gestao   (Gestão › Gestão de Chamados): somente administrador; vê todos, filtra,
    ordena, atualiza status, prioridade, previsão e parecer, e pode DEVOLVER o chamado ao solicitante.

Fluxo de devolução: administrador coloca o status em AGUARDANDO_INFO com uma mensagem; o usuário responde
(texto + anexos opcionais) e o chamado volta ao status que tinha antes (ou ABERTO), marcado como "respondido".

Dados no bind `core` (bd_chamados, bd_chamados_historico, bd_chamados_anexos), criados sob demanda.
Arquivos anexados ficam fora do banco, em QAPP_CHAMADOS_ANEXOS_DIR (padrão: instance/chamados_anexos/<id>/).
"""
from __future__ import annotations

import os
import sqlite3

from flask import abort, jsonify, render_template, request, session, url_for

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.evidence_media import send_evidence
from app.common.paging import chunked
from app.routes import bp, login_required

from app.schema.schema_chamados import ATTACH_TABLE, BIND, HISTORY_TABLE, READ_TABLE, TABLE  # noqa: F401 (usados pelos testes)
from app.services.usuarios.chamados import (
    _clean,
    _safe_display_name,  # noqa: F401
    count_unread,  # noqa: F401 (usado por notificacoes)
    ensure_schema,
)
from app import paths
from app.services.usuarios import chamados as _servico
from app.services.usuarios import chamados_acoes as _acoes
from app.services.usuarios.chamados import (
    MAX_ANEXOS,  # noqa: F401 (usado pelos testes)
)
from app.services.usuarios.chamados_acoes import (
    MAX_ABERTOS_POR_USUARIO,  # noqa: F401 (usado pelos testes)
    MAX_AREA,
    MAX_DESCRICAO,
    MAX_RESPOSTA,
    MAX_TITULO,
    MIN_DESCRICAO,
    STATUS,
)
from app.web import responder

MAX_ANEXO_BYTES = 15 * 1024 * 1024
ANEXOS_DIR = os.environ.get('QAPP_CHAMADOS_ANEXOS_DIR') or paths.CHAMADOS_ANEXOS_DIR

def _is_admin() -> bool:
    profile, _perms = get_profile_and_permissions()
    return bool(profile.get('is_admin'))


def _require_admin():
    if not _is_admin():
        return jsonify({'ok': False, 'error': 'Acesso restrito a administradores.'}), 403
    return None


def _current_user() -> dict:
    profile, _perms = get_profile_and_permissions()
    return {
        'id': _clean(session.get('username')),
        'nome': _clean(profile.get('nome')),
        'setor': _clean(profile.get('setor')),
    }


def _serialize(row: sqlite3.Row, history: list[dict] | None = None, unread: set[int] | None = None) -> dict:
    return _servico._serialize(row, history, unread, STATUS=STATUS)


def _history_by_ticket(conn: sqlite3.Connection, ids: list[int]) -> dict[int, list[dict]]:
    """Histórico (mais recente primeiro) com os anexos de cada entrada.

    Consulta em blocos para não estourar o limite de variáveis do SQLite com listas grandes."""
    attachments: dict[int, list[dict]] = {}
    grouped: dict[int, list[dict]] = {}
    for block in chunked([int(i) for i in ids], 500):
        marks = ','.join('?' for _ in block)
        for row in conn.execute(
            f'SELECT id, historico_id, nome_original, mime, tamanho FROM {ATTACH_TABLE} WHERE chamado_id IN ({marks}) ORDER BY id',
            block,
        ).fetchall():
            attachments.setdefault(int(row['historico_id']), []).append({
                'id': int(row['id']),
                'nome': row['nome_original'],
                'mime': row['mime'],
                'tamanho': int(row['tamanho']),
                'url': url_for('main.usuarios_chamados_anexo', anexo_id=int(row['id'])),
            })
        for row in conn.execute(
            f'SELECT id, chamado_id, evento, detalhe, por, em FROM {HISTORY_TABLE} '
            f'WHERE chamado_id IN ({marks}) ORDER BY id DESC',
            block,
        ).fetchall():
            grouped.setdefault(int(row['chamado_id']), []).append({
                'evento': row['evento'], 'detalhe': row['detalhe'], 'por': row['por'], 'em': row['em'],
                'anexos': attachments.get(int(row['id']), []),
            })
    return grouped


def _find_user(matricula: str) -> dict | None:
    """Usuário cadastrado (para abrir chamado em nome de outra pessoa)."""
    if not str(matricula or '').strip().isdigit():
        return None
    from app.routes.usuarios import bd_usuarios

    bd_usuarios.ensure_schema()
    conn = sqlite3.connect(bd_usuarios.DB_PATH)
    try:
        row = conn.execute(
            'SELECT Matricula, Nome, Setor FROM usuarios WHERE Matricula = ? LIMIT 1', (int(matricula),)
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return {'id': str(row[0]), 'nome': _clean(row[1]), 'setor': _clean(row[2])}


def _options() -> dict:
    return _servico._options(STATUS=STATUS)


def _anexo_dir(chamado_id: int) -> str:
    return os.path.join(ANEXOS_DIR, str(int(chamado_id)))


def _read_valid_attachments(files) -> tuple[list[dict], str]:
    return _servico._read_valid_attachments(files, MAX_ANEXO_BYTES=MAX_ANEXO_BYTES)


# --------------------------------------------------------------------------- usuário: abrir e acompanhar
@bp.get('/usuarios/chamados')
@login_required
def usuarios_chamados():
    ensure_schema()
    return render_template(
        'usuarios/chamados.html',
        system_name='usuarios',
        is_admin=_is_admin(),
        options=_options(),
        limits={
            'titulo': MAX_TITULO, 'area': MAX_AREA, 'descricao': MAX_DESCRICAO, 'min_descricao': MIN_DESCRICAO,
            'resposta': MAX_RESPOSTA, 'anexos': MAX_ANEXOS, 'anexo_mb': MAX_ANEXO_BYTES // (1024 * 1024),
        },
    )


@bp.get('/usuarios/chamados/data')
@login_required
def usuarios_chamados_data():
    ensure_schema()
    return responder(*_acoes.listar_do_usuario(
        request.args, _current_user(), get_conn=get_conn,
        history_by_ticket=_history_by_ticket, serialize=_serialize))


@bp.post('/usuarios/chamados/criar')
@login_required
def usuarios_chamados_criar():
    ensure_schema()
    return responder(*_acoes.criar(
        request.get_json(silent=True) or {}, _current_user(), get_conn=get_conn, find_user=_find_user))


@bp.post('/usuarios/chamados/<int:chamado_id>/responder')
@login_required
def usuarios_chamados_responder(chamado_id: int):
    ensure_schema()
    return responder(*_acoes.responder(
        chamado_id, request.form, request.files, _current_user(), _is_admin(),
        get_conn=get_conn, read_attachments=_read_valid_attachments, anexo_dir=_anexo_dir,
        history_by_ticket=_history_by_ticket, serialize=_serialize))


@bp.post('/usuarios/chamados/<int:chamado_id>/visto')
@login_required
def usuarios_chamados_visto(chamado_id: int):
    ensure_schema()
    return responder(*_acoes.marcar_visto(chamado_id, _current_user(), _is_admin(), get_conn=get_conn))


@bp.get('/usuarios/chamados/usuarios')
@login_required
def usuarios_chamados_usuarios():
    from app.routes.usuarios import bd_usuarios

    return responder(*_acoes.buscar_usuarios(
        request.args.get('q'), _current_user()['id'],
        ensure_usuarios=bd_usuarios.ensure_schema, db_path=bd_usuarios.DB_PATH))


@bp.get('/usuarios/chamados/anexo/<int:anexo_id>')
@login_required
def usuarios_chamados_anexo(anexo_id: int):
    ensure_schema()
    row = _acoes.localizar_anexo(anexo_id, _current_user()['id'], _is_admin(), get_conn=get_conn)
    if not row:
        abort(404)
    return send_evidence(_anexo_dir(int(row['chamado_id'])), row['arquivo'])


# --------------------------------------------------------------------------- administrador: gestão
@bp.get('/usuarios/chamados/gestao')
@login_required
def usuarios_chamados_gestao():
    if not _is_admin():
        abort(403)
    ensure_schema()
    return render_template(
        'usuarios/chamados_gestao.html', system_name='usuarios', options=_options(),
        limits={'resposta': MAX_RESPOSTA},
    )


@bp.get('/usuarios/chamados/gestao/data')
@login_required
def usuarios_chamados_gestao_data():
    denied = _require_admin()
    if denied:
        return denied
    ensure_schema()
    return responder(*_acoes.gestao_listar(
        request.args, _current_user()['id'], get_conn=get_conn,
        history_by_ticket=_history_by_ticket, serialize=_serialize))


@bp.post('/usuarios/chamados/gestao/<int:chamado_id>/atualizar')
@login_required
def usuarios_chamados_gestao_atualizar(chamado_id: int):
    denied = _require_admin()
    if denied:
        return denied
    ensure_schema()
    return responder(*_acoes.gestao_atualizar(
        chamado_id, request.get_json(silent=True) or {}, _current_user(), get_conn=get_conn,
        history_by_ticket=_history_by_ticket, serialize=_serialize))


@bp.post('/usuarios/chamados/gestao/<int:chamado_id>/excluir')
@login_required
def usuarios_chamados_gestao_excluir(chamado_id: int):
    denied = _require_admin()
    if denied:
        return denied
    ensure_schema()
    return responder(*_acoes.excluir_chamado(chamado_id, get_conn=get_conn, anexo_dir=_anexo_dir))
