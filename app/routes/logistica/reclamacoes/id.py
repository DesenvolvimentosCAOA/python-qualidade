import os
import re
import sqlite3
import unicodedata
from datetime import datetime

from flask import jsonify, render_template, request, session

from app.routes import bp, login_required
from app.routes.sqe.reclamacoes.id import _get_logged_user_colaborador
from app.timezone_utils import brasilia_year


DB_PATH = os.path.join(os.path.dirname(__file__), '../../../../dbfiles/logistica/app.db')
EVIDENCIAS_BASE_DIR = os.environ.get('QAPP_LOG_EVIDENCE_DIR') or r'D:\Evidências\LOG'
BRAND_CODES = {
    'chery': 'CH',
    'changan': 'CG',
    'hyundai': 'HY',
    'nacional': 'NBR',
}
VALID_GRUPO_FALHA_OPTIONS = (
    'SOLICITANTE 1T',
    'SOLICITANTE 2T',
    'SOLICITANTE 3T',
)


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _get_logged_username() -> str:
    return (session.get('username') or '').strip()


def _convert_iso_to_br(value: str) -> str:
    if not value:
        return ''
    text = str(value).strip()
    if '/' in text:
        return text
    try:
        return datetime.strptime(text, '%Y-%m-%d %H:%M:%S').strftime('%d/%m/%Y %H:%M')
    except Exception:
        pass
    try:
        return datetime.strptime(text, '%Y-%m-%d').strftime('%d/%m/%Y')
    except Exception:
        return text


def _extract_year_from_date(value: str) -> int:
    text = _convert_iso_to_br(value)
    try:
        parts = text.split('/')
        if len(parts) >= 3:
            year_token = parts[2].split()[0]
            return int(year_token)
    except Exception:
        pass
    return brasilia_year()


def _normalize_ascii(value: str) -> str:
    try:
        return unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii')
    except Exception:
        return str(value or '')


def _sanitize_windows_folder_name(name: str) -> str:
    raw = str(name or '').strip()
    if not raw:
        return ''
    safe = re.sub(r'[<>:"/\\|?*]', '-', raw)
    return safe.rstrip(' .')


def _evidence_tipo_dir(tipo_text: str) -> str:
    tipo = _normalize_ascii(tipo_text).strip().upper()
    if 'MELHORIA' in tipo or tipo == 'LOG I':
        return 'Melhoria'
    return 'Reposição'


def _resolve_evidence_target_dir(bqr: str, tipo_text: str) -> tuple[str, str]:
    safe_folder_name = _sanitize_windows_folder_name(bqr)
    if not safe_folder_name:
        raise ValueError('Nome de pasta inválido a partir do ID informado.')
    subdir = _evidence_tipo_dir(tipo_text)
    target_dir = os.path.join(EVIDENCIAS_BASE_DIR, subdir, safe_folder_name)
    return target_dir, subdir


def _bqr_slug_for_filename(bqr: str) -> str:
    safe = _sanitize_windows_folder_name(bqr).lower().replace(' ', '-')
    safe = re.sub(r'[^a-z0-9-]+', '-', safe)
    safe = re.sub(r'-{2,}', '-', safe).strip('-')
    return safe


def _next_available_file_path(folder: str, stem: str, ext: str) -> str:
    ext_norm = (ext or '').strip().lower()
    candidate = os.path.join(folder, f'{stem}{ext_norm}')
    if not os.path.exists(candidate):
        return candidate
    index = 2
    while True:
        candidate = os.path.join(folder, f'{stem}-{index}{ext_norm}')
        if not os.path.exists(candidate):
            return candidate
        index += 1


def _brand_code_for_marca(marca: str) -> str:
    raw = _normalize_ascii(marca).strip().lower()
    if raw in BRAND_CODES:
        return BRAND_CODES[raw]
    if raw.startswith('cher'):
        return 'CH'
    if raw.startswith('chan'):
        return 'CG'
    if raw.startswith('hyun'):
        return 'HY'
    if raw.startswith('nac'):
        return 'NBR'
    if raw.startswith('caoa'):
        return 'CAOA'
    return raw[:4].upper() if raw else ''


def _smallest_missing_positive(values: list[int]) -> int:
    used = {int(item) for item in values if int(item or 0) > 0}
    candidate = 1
    while candidate in used:
        candidate += 1
    return candidate


def _ddl_id_logistica(table_name: str) -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        id_ano INTEGER,
        ano INTEGER,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        predio TEXT,
        descricao_problema TEXT,
        Titulo_concatenado TEXT,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT
    );
    """


def _ensure_table_columns(cur: sqlite3.Cursor, table_name: str) -> None:
    expected_columns = {
        'id_ano': 'INTEGER',
        'ano': 'INTEGER',
        'data': 'TEXT',
        'colaborador': 'TEXT',
        'marca': 'TEXT',
        'modelo': 'TEXT',
        'part_number': 'TEXT',
        'part_name': 'TEXT',
        'qtde': 'INTEGER',
        'lote': 'TEXT',
        'lote_case': 'TEXT',
        'origem': 'TEXT',
        'grupo_falha': 'TEXT',
        'modo_falha': 'TEXT',
        'local_problema': 'TEXT',
        'predio': 'TEXT',
        'descricao_problema': 'TEXT',
        'Titulo_concatenado': 'TEXT',
        'created_by': 'TEXT',
        'status_registro': 'TEXT',
        'cancelado_em': 'TEXT',
        'cancelado_por': 'TEXT',
    }
    cur.execute(f'PRAGMA table_info({table_name})')
    existing = {row[1] for row in cur.fetchall()}
    for column_name, column_type in expected_columns.items():
        if column_name not in existing:
            cur.execute(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}')
    cur.execute(f"UPDATE {table_name} SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro), '') = ''")


def ensure_id_logistica_table() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ddl_id_logistica('id_logistica'))
        _ensure_table_columns(cur, 'id_logistica')
        conn.commit()
    finally:
        conn.close()


def ensure_id_logistica_arquivo_table() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ddl_id_logistica('id_logistica_arquivo'))
        _ensure_table_columns(cur, 'id_logistica_arquivo')
        conn.commit()
    finally:
        conn.close()


def ensure_id_logistica_tables() -> None:
    ensure_id_logistica_table()
    ensure_id_logistica_arquivo_table()


def _used_existing_id_anos(cur: sqlite3.Cursor, year_value: int) -> list[int]:
    cur.execute(
        """
        SELECT id_ano FROM id_logistica WHERE ano=? AND IFNULL(id_ano, 0) > 0
        UNION
        SELECT id_ano FROM id_logistica_arquivo WHERE ano=? AND IFNULL(id_ano, 0) > 0
        """,
        (year_value, year_value),
    )
    return [int(row[0] if not isinstance(row, sqlite3.Row) else row['id_ano']) for row in cur.fetchall()]


def _used_existing_prefix_seqs(cur: sqlite3.Cursor, year_value: int, prefix: str) -> list[int]:
    like_prefix = f'{prefix}-%'
    cur.execute(
        """
        SELECT bqr FROM id_logistica WHERE ano=? AND bqr LIKE ?
        UNION
        SELECT bqr FROM id_logistica_arquivo WHERE ano=? AND bqr LIKE ?
        """,
        (year_value, like_prefix, year_value, like_prefix),
    )
    sequences: list[int] = []
    pattern = re.compile(rf'^{re.escape(prefix)}-(\d+)-(\d{{2}})$', re.IGNORECASE)
    for row in cur.fetchall():
        bqr_value = row[0] if not isinstance(row, sqlite3.Row) else row['bqr']
        match = pattern.match(str(bqr_value or '').strip())
        if match:
            sequences.append(int(match.group(1)))
    return sequences


def _reset_rowid_sequence_if_empty(cur: sqlite3.Cursor, table_name: str) -> None:
    cur.execute(f'SELECT COUNT(*) FROM {table_name}')
    row = cur.fetchone()
    total = int((row[0] if not isinstance(row, sqlite3.Row) else list(row)[0]) or 0)
    if total == 0:
        cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (table_name,))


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
        payload = request.get_json(silent=True) or {}

        data = _convert_iso_to_br((payload.get('data') or '').strip())
        created_by = _get_logged_username()
        colaborador = _get_logged_user_colaborador(created_by)
        marca = (payload.get('marca') or '').strip()
        modelo = (payload.get('modelo') or '').strip()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        try:
            qtde = int(payload.get('qtde') or 0)
        except Exception:
            qtde = 0
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        origem = (payload.get('origem') or '').strip()
        grupo_falha = (payload.get('grupo_falha') or '').strip()
        modo_falha = (payload.get('modo_falha') or '').strip()
        predio = (payload.get('predio') or '').strip()
        descricao_problema = (payload.get('descricao_problema') or '').strip()
        local_problema = (payload.get('local_problema') or '').strip()

        required_fields = {
            'data': data,
            'colaborador': colaborador,
            'marca': marca,
            'modelo': modelo,
            'part_number': part_number,
            'part_name': part_name,
            'lote': lote,
            'origem': origem,
            'grupo_falha': grupo_falha,
            'modo_falha': modo_falha,
            'predio': predio,
            'descricao_problema': descricao_problema,
        }
        for field_name, field_value in required_fields.items():
            if not str(field_value or '').strip():
                return jsonify({'ok': False, 'error': f'O campo "{field_name}" é obrigatório.'}), 400
        if qtde <= 0:
            return jsonify({'ok': False, 'error': 'Quantidade inválida.'}), 400
        if grupo_falha not in VALID_GRUPO_FALHA_OPTIONS:
            return jsonify({'ok': False, 'error': 'Grupo de Falha inválido.'}), 400

        tipo_raw = _normalize_ascii(payload.get('tipo_id') or payload.get('tipo') or 'Reposição').strip().lower()
        if tipo_raw == 'melhoria':
            tipo_id = 'LOG I'
            base_prefix = 'LQRI'
        else:
            tipo_id = 'LOG C'
            base_prefix = 'LQRC'

        # PN do Job Allotment Nacional (do JOB oficial ou das peças não cadastradas) vira marca NACIONAL (prefixo NBR).
        from app.routes.nacionais.banco_dados import resolve_marca_nacional
        if resolve_marca_nacional(part_number, marca) == 'NACIONAL':
            marca = 'NACIONAL'

        brand_prefix = _brand_code_for_marca(marca)
        bqr_prefix = f'{brand_prefix}-{base_prefix}' if brand_prefix else base_prefix

        year_value = _extract_year_from_date(data)
        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            _reset_rowid_sequence_if_empty(cur, 'id_logistica')
            next_id_ano = _smallest_missing_positive(_used_existing_id_anos(cur, year_value))
            next_seq = _smallest_missing_positive(_used_existing_prefix_seqs(cur, year_value, bqr_prefix))
            suffix = year_value % 100
            bqr_value = f'{bqr_prefix}-{next_seq}-{suffix:02d}'
            title_value = f'{bqr_value} {part_number} {part_name}'.strip()

            cols = (
                'bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador',
                'marca', 'modelo', 'part_number', 'part_name', 'qtde',
                'lote', 'lote_case', 'origem', 'grupo_falha', 'modo_falha', 'local_problema',
                'predio', 'descricao_problema', 'Titulo_concatenado', 'created_by',
                'status_registro', 'cancelado_em', 'cancelado_por'
            )
            vals = (
                bqr_value, tipo_id, next_id_ano, year_value, data, colaborador,
                marca, modelo, part_number, part_name, qtde,
                lote, lote_case, origem, grupo_falha, modo_falha, local_problema,
                predio, descricao_problema, title_value, created_by,
                'ATIVO', '', ''
            )
            cur.execute(
                f"INSERT INTO id_logistica ({','.join(cols)}) VALUES ({','.join(['?'] * len(cols))})",
                vals,
            )
            record_id = int(cur.lastrowid or 0)
            try:
                from app.routes.logistica.administrativo.lista_mestra import sync_master_list_for_logistica_record

                sync_master_list_for_logistica_record(
                    cur,
                    {
                        'bqr': bqr_value,
                        'tipo_id': tipo_id,
                        'marca': marca,
                        'part_number': part_number,
                        'part_name': part_name,
                        'qtde': qtde,
                    },
                )
            except Exception:
                pass
            try:
                from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

                cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid=?', (record_id,))
            except Exception:
                pass
            conn.commit()
        finally:
            conn.close()

        return jsonify({'ok': True, 'id': next_id_ano, 'record_id': record_id, 'bqr': bqr_value})
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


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


@bp.post('/logistica/reclamacoes/id/evidencias/upload')
@login_required
def reclamacoes_id_logistica_upload_evidence_files():
    try:
        bqr = (request.form.get('bqr') or '').strip()
        tipo = (request.form.get('tipo_id') or request.form.get('tipo') or '').strip()
        if not bqr:
            return jsonify({'ok': False, 'error': 'ID é obrigatório para upload de evidências.'}), 400

        target_dir, subdir = _resolve_evidence_target_dir(bqr, tipo)
        os.makedirs(target_dir, exist_ok=True)

        bqr_slug = _bqr_slug_for_filename(bqr)
        if not bqr_slug:
            return jsonify({'ok': False, 'error': 'ID inválido para nome de arquivo.'}), 400

        field_map = {
            'pack_list_files': 'pack',
            'embalagem_files': 'package',
            'evidencias_files': 'evidence',
        }

        saved = {}
        total_saved = 0

        for field_name, prefix in field_map.items():
            files = [item for item in request.files.getlist(field_name) if item and (item.filename or '').strip()]
            if not files:
                continue
            saved[field_name] = []
            for item in files:
                mime = (item.mimetype or '').lower()
                if mime and not (mime.startswith('image/') or mime.startswith('video/')):
                    return jsonify({'ok': False, 'error': f'Arquivo inválido em {field_name}: apenas imagem ou vídeo.'}), 400

                ext = os.path.splitext(item.filename or '')[1] or ''
                out_path = _next_available_file_path(target_dir, f'{prefix}-{bqr_slug}', ext)
                item.save(out_path)
                saved[field_name].append(os.path.basename(out_path))
                total_saved += 1

        if total_saved == 0:
            return jsonify({'ok': False, 'error': 'Nenhum arquivo enviado.'}), 400

        return jsonify({
            'ok': True,
            'folder': target_dir,
            'tipo_dir': subdir,
            'saved': saved,
            'count': total_saved,
        })
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500
