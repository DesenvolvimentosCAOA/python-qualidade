"""SQE > Reclamações > ID: rotas_ckd.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
from app.routes import bp, login_required
from app.services.sqe.reclamacoes.id import registro_ckd
from flask import jsonify, render_template, request
from .base import _get_conn, _get_logged_user_colaborador, _get_logged_username, _is_pn_nacional
from .schema import _reserve_next_numbers, ensure_id_ckd_tables, ensure_id_subpartes_tables
from app.web import json_error


@bp.route('/sqe/reclamacoes/id')
@login_required
def reclamacoes_id_sqe():
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
    except Exception:
        pass
    colaborador = _get_logged_user_colaborador()
    return render_template('sqe/reclamacoes/id.html', system_name='sqe', colaborador_prefill=colaborador)


def _sync_lista_mestra(cur, registro: dict) -> None:
    # import tardio: lista_mestra importa este pacote
    from app.routes.sqe.administrativo.lista_mestra import sync_master_list_for_sqe_record

    sync_master_list_for_sqe_record(cur, registro)


@bp.post('/sqe/reclamacoes/id/submit')
@login_required
def reclamacoes_id_submit():
    """Recebe o formulário e registra a reclamação CKD (regra em app/services/sqe/reclamacoes/id/registro_ckd.py)."""
    try:
        ensure_id_ckd_tables()
        registro = registro_ckd.normalizar(request.get_json(silent=True) or {})
        # colaborador vem do cadastro do usuário logado (o valor enviado pelo navegador é ignorado)
        registro['created_by'] = _get_logged_username()
        registro['colaborador'] = _get_logged_user_colaborador(registro['created_by'])
        registro_ckd.validar(registro)
        if _is_pn_nacional(registro['part_number']):
            registro_ckd.aplicar_regra_nacional(registro)
        criado = registro_ckd.gravar(registro, connect=_get_conn, reservar_numeros=_reserve_next_numbers,
                                     sincronizar_lista_mestra=_sync_lista_mestra)
        return jsonify({'ok': True, **criado})  # 'id' é o número por ano, não o rowid
    except registro_ckd.RegistroInvalido as e:
        return json_error(e)
    except Exception as e:
        return json_error(e, 500)
