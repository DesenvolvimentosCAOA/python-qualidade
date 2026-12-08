"""SQE > Reclamações > ID: rotas_evidencias.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
import os
from app.routes import bp, login_required
from flask import jsonify, request
from .evidencias import _bqr_slug_for_filename, _infer_upload_extension, _is_video_upload, _next_available_file_path, _resolve_evidence_target_dir, _save_uploaded_media_file
from app.web import json_error
from app.services import midia

# campo do formulario -> prefixo do nome do arquivo
ID_EVIDENCE_PREFIXES = {
    'lote_files': 'lote',
    'etiquetas_files': 'label',
    'pecaok_files': 'pecaok',
    'pecang_files': 'pecang',
    'evidencias_files': 'evidence',
}


@bp.post('/sqe/reclamacoes/id/evidencias/create-folder')
@login_required
def reclamacoes_id_create_evidence_folder():
    r"""Create evidence folder for a generated BQR ID.

    Base: D:\Evidências\SQE
        - REPOSICAO when tipo_id is REPOSIÇÃO
        - MELHORIA when tipo_id is MELHORIA
    Folder name: BQR text
    """
    try:
        payload = request.get_json(silent=True) or {}
        bqr = (payload.get('bqr') or '').strip()
        tipo = (payload.get('tipo_id') or payload.get('tipo') or '').strip().upper()

        if not bqr:
            return json_error('BQR é obrigatório para criar a pasta de evidências.')

        target_dir, subdir = _resolve_evidence_target_dir(bqr, tipo)
        already_exists = os.path.isdir(target_dir)
        os.makedirs(target_dir, exist_ok=True)

        return jsonify({
            'ok': True,
            'folder': target_dir,
            'exists': already_exists,
            'tipo_dir': subdir,
        })
    except Exception as e:
        return json_error(e, 500)


@bp.post('/sqe/reclamacoes/id/evidencias/upload')
@login_required
def reclamacoes_id_upload_evidence_files():
    """Upload evidence files into category-prefixed names under the generated BQR folder."""
    try:
        bqr = (request.form.get('bqr') or '').strip()
        tipo = (request.form.get('tipo_id') or request.form.get('tipo') or '').strip()
        if not bqr:
            return json_error('BQR é obrigatório para upload de evidências.')
        target_dir, subdir = _resolve_evidence_target_dir(bqr, tipo)
        os.makedirs(target_dir, exist_ok=True)
        bqr_slug = _bqr_slug_for_filename(bqr)
        if not bqr_slug:
            return json_error('BQR inválido para nome de arquivo.')

        field_map = dict(ID_EVIDENCE_PREFIXES)
        if 'SUB' in tipo.upper():
            if midia.arquivos_enviados(request.files.getlist('etiquetas_files')):
                return json_error('Para ID Sub-Parte, a categoria Etiquetas não é permitida.')
            field_map.pop('etiquetas_files')
            field_map['evidencias_files'] = 'sp'

        saved = {}
        for field_name, prefix in field_map.items():
            files = midia.arquivos_enviados(request.files.getlist(field_name))
            if not files:
                continue
            saved[field_name] = []
            for item in files:
                if not midia.tipo_aceito(item):
                    return json_error(f'Arquivo inválido em {field_name}: apenas imagem ou vídeo.')
                saved[field_name].append(midia.salvar_midia(
                    item, target_dir, f'{prefix}-{bqr_slug}', eh_video=_is_video_upload,
                    extensao=_infer_upload_extension, proximo_caminho=_next_available_file_path,
                    gravar=_save_uploaded_media_file))
        total_saved = sum(len(names) for names in saved.values())
        if total_saved == 0:
            return json_error('Nenhum arquivo enviado.')
        return jsonify({'ok': True, 'folder': target_dir, 'tipo_dir': subdir, 'saved': saved, 'count': total_saved})
    except Exception as e:
        return json_error(e, 500)
