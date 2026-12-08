from __future__ import annotations

from typing import Any

from flask import jsonify, render_template, request, send_file

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import FQE_JOB_TABLES, get_conn, init_fqe
from app.routes import bp, login_required
from app.timezone_utils import brasilia_date
from app.common.text import cell_text as _text
from app.services.fqe.importados import (
    JOB_COLUMNS,
    REQUEST_COLUMNS,  # noqa: F401 (usado pelos testes)
    REQUEST_VERSIONS,
    _require_request_version,
)
from app.services.fqe import importados as _servico
from app.services.fqe import importados_acoes as _acoes
from app.services.fqe.importados import (
    MASTER_TABLE,
)
from app.services.fqe.importados_acoes import SOURCE_TABLES, TABLE_LABELS
from app.web import responder


JOB_PAGE_ACCESS = ('fqe', 'Importados', "Job - CBU's")
def _require_table(table_name: str, *, source_only: bool = False) -> str:
    return _servico._require_table(table_name, source_only=source_only, SOURCE_TABLES=SOURCE_TABLES)


def _job_access_guard(*, interact: bool):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, *JOB_PAGE_ACCESS, interact):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _rebuild_master_on_cursor(cur) -> int:
    return _servico._rebuild_master_on_cursor(cur, SOURCE_TABLES=SOURCE_TABLES)


def rebuild_fqe_master() -> int:
    return _servico.rebuild_fqe_master(
        _rebuild_master_on_cursor=_rebuild_master_on_cursor,
        get_conn=get_conn,
        init_fqe=init_fqe)


def _table_counts() -> dict[str, int]:
    return _servico._table_counts(get_conn=get_conn, init_fqe=init_fqe)


def _query_rows(table_name: str, args, *, include_filters: bool = False) -> dict:
    return _servico._query_rows(
        table_name,
        args,
        include_filters=include_filters,
        _require_table=_require_table,
        get_conn=get_conn,
        init_fqe=init_fqe)


def _query_request_parts(version_key: str, args) -> dict:
    version = _require_request_version(version_key)
    payload = _query_rows(version['table'], args)
    payload['version'] = {'key': version_key, 'label': version['label']}
    return payload


def _get_job_part(version_key: str, part_number: str) -> dict[str, Any] | None:
    return _servico._get_job_part(version_key, part_number, get_conn=get_conn)


def _insert_request(row: dict[str, Any]) -> int:
    return _servico._insert_request(row, get_conn=get_conn, init_fqe=init_fqe)


def _query_requests(args) -> dict:
    return _servico._query_requests(args, get_conn=get_conn, init_fqe=init_fqe)


def _query_requests_by_vin(args) -> dict:
    return _servico._query_requests_by_vin(args, get_conn=get_conn, init_fqe=init_fqe)


@bp.get('/fqe/importados/consulta-pecas')
@login_required
def fqe_importados_consulta_pecas():
    init_fqe()
    return render_template(
        'fqe/importados/consulta_pecas.html',
        system_name='fqe',
    )


@bp.get('/fqe/importados/consulta-pecas/data')
@login_required
def fqe_importados_consulta_pecas_data():
    try:
        return jsonify({
            'ok': True,
            **_query_rows(MASTER_TABLE, request.args, include_filters=True),
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/job-cbus')
@login_required
def fqe_importados_job_cbus():
    init_fqe()
    return render_template(
        'fqe/importados/job_cbus.html',
        system_name='fqe',
        tables=[
            {'name': table_name, 'label': TABLE_LABELS[table_name], 'is_master': table_name == MASTER_TABLE}
            for table_name in FQE_JOB_TABLES
        ],
    )


@bp.get('/fqe/importados/job-cbus/data/<table_name>')
@login_required
def fqe_importados_job_cbus_data(table_name: str):
    try:
        return jsonify({
            'ok': True,
            'table': _require_table(table_name),
            'columns': list(JOB_COLUMNS),
            'counts': _table_counts(),
            **_query_rows(table_name, request.args, include_filters=True),
        })
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/fqe/importados/job-cbus/importar/<table_name>')
@login_required
def fqe_importados_job_cbus_import(table_name: str):
    return responder(*_acoes.importar_job(
        table_name, request.files.get('file'), request.form.get('mode'),
        get_conn=get_conn, garantir_schema=init_fqe, require_table=_require_table,
        rebuild_master=_rebuild_master_on_cursor, table_counts=_table_counts))


@bp.get('/fqe/importados/job-cbus/exportar/<table_name>')
@login_required
def fqe_importados_job_cbus_export(table_name: str):
    corpo, status = _acoes.exportar_job(
        table_name, get_conn=get_conn, garantir_schema=init_fqe, require_table=_require_table)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.post('/fqe/importados/job-cbus/peca/<table_name>')
@login_required
def fqe_importados_job_cbus_add_part(table_name: str):
    guard = _job_access_guard(interact=True)
    if guard:
        return guard
    return responder(*_acoes.adicionar_peca(
        table_name, request.get_json(silent=True) or {},
        get_conn=get_conn, garantir_schema=init_fqe, require_table=_require_table,
        rebuild_master=_rebuild_master_on_cursor, table_counts=_table_counts))


@bp.delete('/fqe/importados/job-cbus/linha/<table_name>/<int:row_id>')
@login_required
def fqe_importados_job_cbus_delete_row(table_name: str, row_id: int):
    return responder(*_acoes.excluir_linha_job(
        table_name, row_id,
        get_conn=get_conn, garantir_schema=init_fqe, require_table=_require_table,
        rebuild_master=_rebuild_master_on_cursor, table_counts=_table_counts))


@bp.delete('/fqe/importados/job-cbus/limpar/<table_name>')
@login_required
def fqe_importados_job_cbus_clear(table_name: str):
    return responder(*_acoes.limpar_job(
        table_name,
        get_conn=get_conn, garantir_schema=init_fqe, require_table=_require_table,
        rebuild_master=_rebuild_master_on_cursor, table_counts=_table_counts))


@bp.post('/fqe/importados/job-cbus/reconstruir-master')
@login_required
def fqe_importados_job_cbus_rebuild():
    try:
        total = rebuild_fqe_master()
        return jsonify({'ok': True, 'master_total': total, 'counts': _table_counts()})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/solicitacao-pecas')
@login_required
def fqe_importados_solicitacao_pecas():
    init_fqe()
    return render_template(
        'fqe/importados/solicitacao_pecas.html',
        system_name='fqe',
        versions=[
            {'key': key, **version}
            for key, version in REQUEST_VERSIONS.items()
        ],
    )


@bp.get('/fqe/importados/solicitacoes-realizadas')
@login_required
def fqe_importados_solicitacoes_realizadas():
    init_fqe()
    return render_template(
        'fqe/importados/solicitacoes_realizadas.html',
        system_name='fqe',
    )


@bp.get('/fqe/importados/solicitacoes-realizadas/data')
@login_required
def fqe_importados_solicitacoes_realizadas_data():
    try:
        if _text(request.args.get('view')).lower() == 'vin':
            return jsonify({'ok': True, **_query_requests_by_vin(request.args)})
        return jsonify({'ok': True, **_query_requests(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/controle-pedidos')
@login_required
def fqe_importados_controle_pedidos():
    init_fqe()
    return render_template(
        'fqe/importados/controle_pedidos.html',
        system_name='fqe',
    )


@bp.get('/fqe/importados/controle-pedidos/data')
@login_required
def fqe_importados_controle_pedidos_data():
    try:
        return jsonify({'ok': True, **_query_requests(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/controle-pedidos/exportar')
@login_required
def fqe_importados_controle_pedidos_export():
    corpo, status = _acoes.exportar_pedidos(
        request.args, get_conn=get_conn, garantir_schema=init_fqe, hoje=brasilia_date)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.patch('/fqe/importados/controle-pedidos/<int:row_id>')
@login_required
def fqe_importados_controle_pedidos_update(row_id: int):
    return responder(*_acoes.atualizar_pedido(row_id, request.get_json(silent=True) or {}, get_conn=get_conn))


@bp.get('/fqe/importados/solicitacao-pecas/pecas/<version_key>')
@login_required
def fqe_importados_solicitacao_pecas_data(version_key: str):
    try:
        return jsonify({'ok': True, **_query_request_parts(version_key, request.args)})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/fqe/importados/solicitacao-pecas/salvar')
@login_required
def fqe_importados_solicitacao_pecas_salvar():
    return responder(*_acoes.salvar_solicitacao(
        request.get_json(silent=True) or request.form,
        get_job_part=_get_job_part, insert_request=_insert_request, hoje=brasilia_date))
