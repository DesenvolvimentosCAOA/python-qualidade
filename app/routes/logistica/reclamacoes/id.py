import os
import sqlite3

from flask import jsonify, render_template, request, session

from app.routes import bp, login_required
from app.routes.sqe.reclamacoes.id import _get_logged_user_colaborador
from app.common.text import normalize_ascii as _normalize_ascii
from app.services.logistica.reclamacoes.id import (
    _brand_code_for_marca,
    _convert_iso_to_br,
    _ddl_id_logistica,
    _ensure_table_columns,
    _extract_year_from_date,
    _reset_rowid_sequence_if_empty,
    _smallest_missing_positive,
    _used_existing_id_anos,
    _used_existing_prefix_seqs,
)
from app import paths
from app.services.logistica.reclamacoes import id as _servico, id_registro as registro_id
from app.common.bancos import uma_vez_por_banco
from app.services import midia
from app.services.evidencias import (
    bqr_slug_for_filename as _bqr_slug_for_filename,
    resolver_pasta_de_evidencias,
    salvar_midia_enviada,
)
from app.web import json_error
from app.web import logged_username as _get_logged_username


DB_PATH = paths.LOGISTICA_DB
EVIDENCIAS_BASE_DIR = os.environ.get('QAPP_LOG_EVIDENCE_DIR') or paths.LOG_EVIDENCE_DIR
VALID_GRUPO_FALHA_OPTIONS = (
    'SOLICITANTE 1T',
    'SOLICITANTE 2T',
    'SOLICITANTE 3T',
)


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _evidence_tipo_dir(tipo_text: str) -> str:
    tipo = _normalize_ascii(tipo_text).strip().upper()
    if 'MELHORIA' in tipo or tipo == 'LOG I':
        return 'Melhoria'
    return 'Reposição'


def _resolve_evidence_target_dir(bqr: str, tipo_text: str) -> tuple[str, str]:
    return resolver_pasta_de_evidencias(EVIDENCIAS_BASE_DIR, bqr, _evidence_tipo_dir(tipo_text), 'ID')


def _resolver_marca_nacional(part_number, marca):
    # import tardio: o pacote de Nacionais importa as rotas de Logistica
    from app.routes.nacionais.banco_dados import resolve_marca_nacional

    return resolve_marca_nacional(part_number, marca)


def _sincronizar_lista_mestra(cur, registro: dict) -> None:
    from app.routes.logistica.administrativo.lista_mestra import sync_master_list_for_logistica_record

    sync_master_list_for_logistica_record(cur, registro)


def ensure_id_logistica_table() -> None:
    _servico.ensure_id_logistica_table(_get_conn=_get_conn)


def ensure_id_logistica_arquivo_table() -> None:
    _servico.ensure_id_logistica_arquivo_table(_get_conn=_get_conn)


def _criar_tabelas_do_id() -> None:
    ensure_id_logistica_table()
    ensure_id_logistica_arquivo_table()


def ensure_id_logistica_tables() -> None:
    uma_vez_por_banco('id_logistica', 'logistica', _criar_tabelas_do_id)


@bp.route('/logistica/reclamacoes/id')
@login_required
def reclamacoes_id_logistica():
    ensure_id_logistica_tables()
    colaborador = _get_logged_user_colaborador()
    return render_template(
        'logistica/reclamacoes_id_logistica.html',
        system_name='logistica',
        colaborador_prefill=colaborador,
    )


@bp.post('/logistica/reclamacoes/id/submit')
@login_required
def reclamacoes_id_logistica_submit():
    try:
        ensure_id_logistica_tables()
        usuario = _get_logged_username()
        registro = registro_id.normalizar(request.get_json(silent=True) or {}, usuario=usuario,
                                          colaborador=_get_logged_user_colaborador(usuario))
        registro_id.validar(registro)
        return jsonify({'ok': True, **registro_id.gravar(
            registro, connect=_get_conn, resolver_marca_nacional=_resolver_marca_nacional,
            sincronizar_lista_mestra=_sincronizar_lista_mestra)})
    except registro_id.RegistroInvalido as error:
        return json_error(error)
    except Exception as error:
        return json_error(error, 500)


@bp.post('/logistica/reclamacoes/id/evidencias/create-folder')
@login_required
def reclamacoes_id_logistica_create_evidence_folder():
    try:
        payload = request.get_json(silent=True) or {}
        bqr = (payload.get('bqr') or '').strip()
        tipo = (payload.get('tipo_id') or payload.get('tipo') or '').strip()
        if not bqr:
            return jsonify({'ok': False, 'error': 'ID é obrigatório para criar a pasta de evidências.'}), 400

        target_dir, subdir = _resolve_evidence_target_dir(bqr, tipo)
        already_exists = os.path.isdir(target_dir)
        os.makedirs(target_dir, exist_ok=True)

        return jsonify({
            'ok': True,
            'folder': target_dir,
            'exists': already_exists,
            'tipo_dir': subdir,
        })
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


# campo do formulario -> prefixo do nome do arquivo
UPLOAD_PREFIXES = {
    'pack_list_files': 'pack',
    'embalagem_files': 'package',
    'evidencias_files': 'evidence',
}


@bp.post('/logistica/reclamacoes/id/evidencias/upload')
@login_required
def reclamacoes_id_logistica_upload_evidence_files():
    try:
        bqr = (request.form.get('bqr') or '').strip()
        tipo = (request.form.get('tipo_id') or request.form.get('tipo') or '').strip()
        if not bqr:
            return json_error('ID é obrigatório para upload de evidências.')

        target_dir, subdir = _resolve_evidence_target_dir(bqr, tipo)
        os.makedirs(target_dir, exist_ok=True)
        bqr_slug = _bqr_slug_for_filename(bqr)
        if not bqr_slug:
            return json_error('ID inválido para nome de arquivo.')

        saved = {}
        for field_name, prefix in UPLOAD_PREFIXES.items():
            files = midia.arquivos_enviados(request.files.getlist(field_name))
            if not files:
                continue
            saved[field_name] = []
            for item in files:
                if not midia.tipo_aceito(item):
                    return json_error(f'Arquivo inválido em {field_name}: apenas imagem ou vídeo.')
                saved[field_name].append(salvar_midia_enviada(item, target_dir, f'{prefix}-{bqr_slug}'))
        count = sum(len(names) for names in saved.values())
        if count == 0:
            return json_error('Nenhum arquivo enviado.')
        return jsonify({'ok': True, 'folder': target_dir, 'tipo_dir': subdir, 'saved': saved, 'count': count})
    except Exception as error:
        return json_error(error, 500)
