from io import BytesIO
import os
import re
import mimetypes
import shutil
import sqlite3
import subprocess
import tempfile
import unicodedata
from flask import render_template, jsonify, request, session, send_file
from datetime import datetime, timedelta
from openpyxl import Workbook
from app.routes import bp, login_required
from app.timezone_utils import BRASILIA_TZ, brasilia_now, brasilia_year
try:
    from flask_login import current_user  # para identificar admin
except Exception:
    current_user = None

DB_PATH = os.path.join(os.path.dirname(__file__), '../../../../dbfiles/sqe/app.db')
LEGACY_DB_PATH = os.path.join(os.path.dirname(__file__), '../../../../dbfiles/banco_dados/app.db')
from app.db_sqlite import get_db_path as _get_db_path
DB_PATH_NACIONAIS = _get_db_path('nacionais')
EVIDENCIAS_BASE_DIR = os.environ.get('QAPP_SQE_EVIDENCE_DIR') or r'D:\Evidências\SQE'
SQE_MIGRATION_TABLES = (
    'id_ckd',
    'id_ckd_arquivo',
    'id_ckd_sequence',
    'id_subpartes',
    'id_subpartes_arquivo',
    'bd_sqe_lm_reposicao',
    'bd_sqe_lm_reposicao_arquivo',
    'relatorios_status',
    'pendencias_sqe',
)
_SQE_DB_READY = False
VIDEO_UPLOAD_EXTENSIONS = {'.mp4', '.mov', '.webm', '.avi', '.mkv', '.m4v', '.3gp'}
VIDEO_TRANSCODE_TIMEOUT_SECONDS = 300
_FFMPEG_EXECUTABLE_CACHE: str | None = None
REPORT_DIARIO_ALLOWED_RANGES = {'24h', '7d', '30d', 'between'}
REPORT_DIARIO_DEFAULT_RANGE = '24h'
REPORT_DIARIO_DEFAULT_PER_PAGE = 20
REPORT_DIARIO_ALLOWED_PER_PAGE = {20, 50, 100}
REPORT_DIARIO_EXCEL_DATETIME_FORMAT = 'dd/mm/yyyy hh:mm'
BQR_SEQUENCE_FLOORS: dict[tuple[int, str], int] = {
    (2026, 'CH-BQRI'): 109,
}


def _quote_identifier(identifier: str) -> str:
    return '"' + str(identifier or '').replace('"', '""') + '"'


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
    return cur.fetchone() is not None


def _copy_table_data(src_conn: sqlite3.Connection, dst_conn: sqlite3.Connection, table_name: str) -> None:
    src_cur = src_conn.cursor()
    dst_cur = dst_conn.cursor()

    src_cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    row = src_cur.fetchone()
    create_sql = (row['sql'] if isinstance(row, sqlite3.Row) else (row[0] if row else '')) or ''
    if create_sql and not _table_exists(dst_conn, table_name):
        dst_cur.execute(create_sql)

    if not _table_exists(dst_conn, table_name):
        return

    src_cols = [item['name'] for item in src_cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})').fetchall() or []]
    dst_cols = [item['name'] for item in dst_cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})').fetchall() or []]
    common_cols = [col for col in src_cols if col in dst_cols]
    if not common_cols:
        return

    column_sql = ', '.join(_quote_identifier(col) for col in common_cols)
    placeholders = ', '.join(['?'] * len(common_cols))
    src_cur.execute(f'SELECT {column_sql} FROM {_quote_identifier(table_name)}')
    rows = src_cur.fetchall() or []
    if not rows:
        return

    dst_cur.executemany(
        f'INSERT OR IGNORE INTO {_quote_identifier(table_name)} ({column_sql}) VALUES ({placeholders})',
        [tuple(row[col] for col in common_cols) for row in rows],
    )


def _ensure_sqe_db_ready() -> None:
    global _SQE_DB_READY
    if _SQE_DB_READY:
        return

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.abspath(DB_PATH) == os.path.abspath(LEGACY_DB_PATH) or not os.path.exists(LEGACY_DB_PATH):
        _SQE_DB_READY = True
        return

    dst_conn = sqlite3.connect(DB_PATH)
    dst_conn.row_factory = sqlite3.Row
    try:
        src_conn = sqlite3.connect(LEGACY_DB_PATH)
        src_conn.row_factory = sqlite3.Row
        try:
            for table_name in SQE_MIGRATION_TABLES:
                if not _table_exists(src_conn, table_name):
                    continue
                _copy_table_data(src_conn, dst_conn, table_name)
            dst_conn.commit()
        except sqlite3.OperationalError as exc:
            if 'readonly' not in str(exc).lower() or not os.path.exists(DB_PATH):
                raise
        finally:
            src_conn.close()
    finally:
        dst_conn.close()

    _SQE_DB_READY = True


def _get_conn():
    _ensure_sqe_db_ready()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _get_logged_username() -> str:
    return (session.get('username') or '').strip()


def _get_logged_user_colaborador(username: str | None = None) -> str:
    colaborador = ''
    try:
        uname = (username or _get_logged_username() or '').strip()
        mat = int(uname) if uname.isdigit() else None
        if mat is not None:
            from app.routes.usuarios.bd_usuarios import ensure_schema as _ensure_user_schema, DB_PATH as _USERS_DB
            _ensure_user_schema()
            _c = sqlite3.connect(_USERS_DB)
            try:
                cur = _c.cursor()
                cur.execute("SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1", (mat,))
                row = cur.fetchone()
                colaborador = ((row[0] if row else '') or '').strip()
            finally:
                _c.close()
        if not colaborador:
            colaborador = uname
    except Exception:
        colaborador = (username or _get_logged_username() or '').strip()
    return colaborador


def _convert_iso_to_br(val: str) -> str:
    if not val:
        return ''
    s = str(val).strip()
    if '/' in s:
        return s
    try:
        dt = datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%d/%m/%Y %H:%M')
    except Exception:
        pass
    try:
        dt = datetime.strptime(s, '%Y-%m-%d')
        return dt.strftime('%d/%m/%Y')
    except Exception:
        return s


def _parse_any_datetime(val: object) -> datetime | None:
    raw = str(val or '').strip()
    if not raw:
        return None

    candidates = (
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%d',
        '%d/%m/%Y %H:%M:%S',
        '%d/%m/%Y %H:%M',
        '%d/%m/%Y',
    )

    for fmt in candidates:
        try:
            parsed = datetime.strptime(raw, fmt)
            return parsed.replace(tzinfo=BRASILIA_TZ)
        except Exception:
            continue

    try:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=BRASILIA_TZ)
        return parsed.astimezone(BRASILIA_TZ)
    except Exception:
        return None


def _format_datetime_br(val: datetime | None) -> str:
    if val is None:
        return ''
    return val.astimezone(BRASILIA_TZ).strftime('%d/%m/%Y %H:%M')


def _normalize_report_diario_range(value: object) -> str:
    raw = str(value or '').strip().lower()
    aliases = {
        '24h': '24h',
        '1d': '24h',
        'dia': '24h',
        '7d': '7d',
        '1w': '7d',
        'semana': '7d',
        '30d': '30d',
        '1m': '30d',
        'mes': '30d',
        'mês': '30d',
        'between': 'between',
        'entre': 'between',
    }
    normalized = aliases.get(raw, REPORT_DIARIO_DEFAULT_RANGE)
    return normalized if normalized in REPORT_DIARIO_ALLOWED_RANGES else REPORT_DIARIO_DEFAULT_RANGE


def _parse_report_diario_page(value: object) -> int:
    try:
        return max(int(str(value or '').strip() or '1'), 1)
    except Exception:
        return 1


def _parse_report_diario_per_page(value: object) -> tuple[int | None, str]:
    raw = str(value or '').strip().lower()
    if raw == 'all':
        return None, 'all'
    try:
        parsed = int(raw or str(REPORT_DIARIO_DEFAULT_PER_PAGE))
    except Exception:
        parsed = REPORT_DIARIO_DEFAULT_PER_PAGE
    if parsed not in REPORT_DIARIO_ALLOWED_PER_PAGE:
        parsed = REPORT_DIARIO_DEFAULT_PER_PAGE
    return parsed, str(parsed)


def _normalize_report_diario_status(value: object) -> str:
    token = str(value or '').strip().upper()
    return token or 'ATIVO'


def _resolve_report_diario_window(params: dict, now_dt: datetime) -> tuple[str, datetime, datetime, str, str, str]:
    range_key = _normalize_report_diario_range(params.get('date_range'))

    if range_key == 'between':
        start_raw = str(params.get('start_date') or '').strip()
        end_raw = str(params.get('end_date') or '').strip()
        start_dt = _parse_any_datetime(start_raw)
        end_dt = _parse_any_datetime(end_raw)
        if start_dt is None or end_dt is None:
            raise ValueError('Informe a data inicial e final para filtrar entre datas.')
        start_dt = start_dt.astimezone(BRASILIA_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = end_dt.astimezone(BRASILIA_TZ).replace(hour=23, minute=59, second=59, microsecond=999999)
        if end_dt < start_dt:
            raise ValueError('A data final deve ser maior ou igual à data inicial.')
        return range_key, start_dt, end_dt, 'Entre datas', start_dt.date().isoformat(), end_dt.date().isoformat()

    if range_key == '7d':
        start_dt = now_dt - timedelta(days=7)
        return range_key, start_dt, now_dt, 'Última semana', start_dt.date().isoformat(), now_dt.date().isoformat()

    if range_key == '30d':
        start_dt = now_dt - timedelta(days=30)
        return range_key, start_dt, now_dt, 'Último mês', start_dt.date().isoformat(), now_dt.date().isoformat()

    start_dt = now_dt - timedelta(hours=24)
    return '24h', start_dt, now_dt, 'Últimas 24h', start_dt.date().isoformat(), now_dt.date().isoformat()


def _paginate_report_diario_items(items: list[dict], page: int, per_page: int | None) -> dict:
    total = len(items)
    if per_page is None:
        return {
            'items': items,
            'total': total,
            'page': 1,
            'per_page': total if total else 0,
            'pages': 1,
            'start': 1 if total else 0,
            'end': total,
            'has_prev': False,
            'has_next': False,
        }

    pages = max((total + per_page - 1) // per_page, 1)
    current_page = min(max(page, 1), pages)
    start_idx = (current_page - 1) * per_page
    end_idx = start_idx + per_page
    page_items = items[start_idx:end_idx]

    return {
        'items': page_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': pages,
        'start': (start_idx + 1) if total else 0,
        'end': start_idx + len(page_items),
        'has_prev': current_page > 1,
        'has_next': current_page < pages,
    }


def _report_diario_excel_datetime(value: object) -> datetime | None:
    parsed = _parse_any_datetime(value)
    if parsed is None:
        return None
    return parsed.astimezone(BRASILIA_TZ).replace(tzinfo=None)


def _report_diario_excel_number(value: object):
    try:
        parsed = float(str(value or '').strip().replace(',', '.'))
    except Exception:
        return 0
    return int(parsed) if parsed.is_integer() else parsed


def _query_report_diario_reposicao(args: dict | None = None) -> dict:
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    params = args or {}
    page = _parse_report_diario_page(params.get('page'))
    per_page, per_page_value = _parse_report_diario_per_page(params.get('per_page'))

    now_dt = brasilia_now()
    range_key, window_start, window_end, range_label, start_date, end_date = _resolve_report_diario_window(params, now_dt)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT
                id,
                COALESCE(id_ano, id) AS id_ano,
                COALESCE(bqr, '') AS bqr,
                COALESCE(tipo_id, '') AS tipo_id,
                COALESCE(data, '') AS data,
                COALESCE(colaborador, '') AS colaborador,
                COALESCE(marca, '') AS marca,
                COALESCE(modelo, '') AS modelo,
                COALESCE(part_number, '') AS part_number,
                COALESCE(part_name, '') AS part_name,
                COALESCE(qtde, 0) AS qtde,
                COALESCE(predio, '') AS predio,
                COALESCE(emitted_at, '') AS emitted_at,
                     COALESCE(status_registro, 'ATIVO') AS status_registro,
                     COALESCE(cancelado_em, '') AS cancelado_em,
                     COALESCE(cancelado_por, '') AS cancelado_por,
                'id_ckd' AS source_table
              FROM id_ckd
                 WHERE UPPER(COALESCE(TRIM(tipo_id), '')) LIKE 'REPOS%'

            UNION ALL

            SELECT
                id,
                COALESCE(id_ano, id) AS id_ano,
                COALESCE("BQR", '') AS bqr,
                'SUB-PARTES' AS tipo_id,
                COALESCE("Data", '') AS data,
                COALESCE("Colaborador", '') AS colaborador,
                COALESCE("Marca", '') AS marca,
                COALESCE("Modelo", '') AS modelo,
                COALESCE("Part number", '') AS part_number,
                COALESCE("Part Name", '') AS part_name,
                COALESCE("Qtd_Subparte", 0) AS qtde,
                '' AS predio,
                COALESCE(emitted_at, COALESCE("Data", '')) AS emitted_at,
                                COALESCE(status_registro, 'ATIVO') AS status_registro,
                                COALESCE(cancelado_em, '') AS cancelado_em,
                                COALESCE(cancelado_por, '') AS cancelado_por,
                'id_subpartes' AS source_table
              FROM id_subpartes

             ORDER BY id DESC
            ''',
        )

        filtered = []
        for row in cur.fetchall() or []:
            emitted = _parse_any_datetime(row['emitted_at']) or _parse_any_datetime(row['data'])
            if emitted is None or emitted < window_start or emitted > window_end:
                continue
            item = dict(row)
            item['emitted_at'] = _format_datetime_br(emitted)
            status_registro = _normalize_report_diario_status(item.get('status_registro'))
            cancelado_dt = _parse_any_datetime(item.get('cancelado_em'))
            item['status_registro'] = status_registro
            item['is_cancelado'] = status_registro == 'CANCELADO'
            item['status_label'] = 'Cancelado' if item['is_cancelado'] else 'Ativo'
            item['cancelado_em'] = _format_datetime_br(cancelado_dt)
            filtered.append(item)

        filtered.sort(
            key=lambda item: _parse_any_datetime(item.get('emitted_at')) or window_start,
            reverse=True,
        )

        pagination = _paginate_report_diario_items(filtered, page, per_page)
        active = [item for item in filtered if not item['is_cancelado']]
        return {
            **pagination,
            # Resumo do período inteiro (não só da página): indicadores da tela.
            'summary': {
                'total': len(filtered),
                'ativos': len(active),
                'cancelados': len(filtered) - len(active),
                'reposicao': sum(1 for item in active if item.get('source_table') == 'id_ckd'),
                'subpartes': sum(1 for item in active if item.get('source_table') == 'id_subpartes'),
                'pecas': sum(_report_diario_excel_number(item.get('qtde')) or 0 for item in active),
                'colaboradores': len({str(item.get('colaborador') or '').strip() for item in active if str(item.get('colaborador') or '').strip()}),
            },
            'per_page_value': per_page_value,
            'window_start': _format_datetime_br(window_start),
            'window_end': _format_datetime_br(window_end),
            'generated_at': _format_datetime_br(now_dt),
            'range_label': range_label,
            'date_range': range_key,
            'start_date': start_date,
            'end_date': end_date,
        }
    finally:
        conn.close()


def _migrate_dates(cur: sqlite3.Cursor, table: str) -> None:
    rows = cur.execute(f"SELECT id, data FROM {table}").fetchall()
    for row in rows:
        br = _convert_iso_to_br(row['data'])
        if br != row['data']:
            cur.execute(f"UPDATE {table} SET data=? WHERE id=?", (br, row['id']))
    cur.connection.commit()


def _is_pn_nacional(pn: str) -> bool:
    try:
        pn = (pn or '').strip()
        if not pn:
            return False
        try:
            from app.routes.nacionais.banco_dados import ensure_job_nacionais_table as _ensure_nac, DB_PATH as _NAC_PATH
            _ensure_nac()
            db_path = _NAC_PATH
        except Exception:
            db_path = DB_PATH_NACIONAIS
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_nacionais'")
            if not cur.fetchone():
                return False
            cur.execute("SELECT 1 FROM job_nacionais WHERE UPPER(TRIM(part_number))=UPPER(TRIM(?)) LIMIT 1", (pn,))
            return cur.fetchone() is not None
        finally:
            conn.close()
    except Exception:
        return False


def _sanitize_windows_folder_name(name: str) -> str:
    """Return a safe folder name for Windows paths."""
    raw = str(name or '').strip()
    if not raw:
        return ''
    # Replace invalid filename chars and trim unsupported endings
    safe = re.sub(r'[<>:"/\\|?*]', '-', raw)
    safe = safe.rstrip(' .')
    return safe


def _evidence_tipo_dir(tipo_text: str) -> str:
    tipo = (tipo_text or '').strip().upper()
    if 'SUB' in tipo:
        return 'SUBPARTE'
    return 'MELHORIA' if 'MELHORIA' in tipo else 'REPOSICAO'


def _resolve_evidence_target_dir(bqr: str, tipo_text: str) -> tuple[str, str]:
    safe_folder_name = _sanitize_windows_folder_name(bqr)
    if not safe_folder_name:
        raise ValueError('Nome de pasta inválido a partir do BQR informado.')
    subdir = _evidence_tipo_dir(tipo_text)
    target_dir = os.path.join(EVIDENCIAS_BASE_DIR, subdir, safe_folder_name)
    return target_dir, subdir


def _bqr_slug_for_filename(bqr: str) -> str:
    safe = _sanitize_windows_folder_name(bqr).lower()
    safe = safe.replace(' ', '-')
    safe = re.sub(r'[^a-z0-9-]+', '-', safe)
    safe = re.sub(r'-{2,}', '-', safe).strip('-')
    return safe


def _next_available_file_path(folder: str, stem: str, ext: str) -> str:
    ext_norm = (ext or '').strip().lower()
    base_name = f'{stem}{ext_norm}'
    candidate = os.path.join(folder, base_name)
    if not os.path.exists(candidate):
        return candidate
    idx = 2
    while True:
        candidate = os.path.join(folder, f'{stem}-{idx}{ext_norm}')
        if not os.path.exists(candidate):
            return candidate
        idx += 1


def _infer_upload_extension(filename: str, mime_type: str) -> str:
    ext = (os.path.splitext(filename or '')[1] or '').strip().lower()
    if ext:
        return ext

    mime_clean = (mime_type or '').split(';', 1)[0].strip().lower()
    guessed = mimetypes.guess_extension(mime_clean, strict=False) if mime_clean else ''
    guessed = (guessed or '').strip().lower()
    if guessed == '.jpe':
        guessed = '.jpg'
    if guessed:
        return guessed

    if mime_clean.startswith('video/'):
        return '.mp4'
    if mime_clean.startswith('image/'):
        return '.jpg'
    return ''


def _is_video_upload(filename: str, mime_type: str) -> bool:
    mime_clean = (mime_type or '').split(';', 1)[0].strip().lower()
    if mime_clean.startswith('video/'):
        return True
    ext = (os.path.splitext(filename or '')[1] or '').strip().lower()
    return ext in VIDEO_UPLOAD_EXTENSIONS


def _resolve_ffmpeg_executable() -> str:
    global _FFMPEG_EXECUTABLE_CACHE
    if _FFMPEG_EXECUTABLE_CACHE and os.path.isfile(_FFMPEG_EXECUTABLE_CACHE):
        return _FFMPEG_EXECUTABLE_CACHE

    env_ffmpeg = str(os.environ.get('FFMPEG_BINARY') or '').strip()
    if env_ffmpeg and os.path.isfile(env_ffmpeg):
        _FFMPEG_EXECUTABLE_CACHE = env_ffmpeg
        return env_ffmpeg

    ffmpeg_on_path = shutil.which('ffmpeg')
    if ffmpeg_on_path:
        _FFMPEG_EXECUTABLE_CACHE = ffmpeg_on_path
        return ffmpeg_on_path

    try:
        import imageio_ffmpeg  # type: ignore

        imageio_ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        imageio_ffmpeg_bin = ''

    if imageio_ffmpeg_bin and os.path.isfile(imageio_ffmpeg_bin):
        _FFMPEG_EXECUTABLE_CACHE = imageio_ffmpeg_bin
        return imageio_ffmpeg_bin

    raise RuntimeError(
        'FFmpeg não encontrado para processar vídeos. Instale ffmpeg no sistema '
        'ou a dependência Python imageio-ffmpeg.'
    )


def _transcode_uploaded_video_to_mp4(file_storage, out_path: str) -> str:
    ffmpeg_bin = _resolve_ffmpeg_executable()
    source_name = str(getattr(file_storage, 'filename', '') or '').strip()
    source_ext = (os.path.splitext(source_name)[1] or '').strip().lower()
    if not source_ext:
        source_ext = '.bin'

    target_out_path = os.path.splitext(out_path)[0] + '.mp4'
    os.makedirs(os.path.dirname(target_out_path), exist_ok=True)

    with tempfile.TemporaryDirectory(prefix='sqe-video-') as tmp_dir:
        temp_input = os.path.join(tmp_dir, f'input{source_ext}')
        temp_output = os.path.join(tmp_dir, 'output.mp4')
        file_storage.save(temp_input)

        cmd = [
            ffmpeg_bin,
            '-y',
            '-hide_banner',
            '-loglevel',
            'error',
            '-i',
            temp_input,
            '-map',
            '0:v:0',
            '-map',
            '0:a?',
            '-c:v',
            'libx264',
            '-preset',
            'veryfast',
            '-crf',
            '28',
            '-pix_fmt',
            'yuv420p',
            '-movflags',
            '+faststart',
            '-c:a',
            'aac',
            '-b:a',
            '128k',
            '-ac',
            '2',
            '-ar',
            '48000',
            temp_output,
        ]

        try:
            proc = subprocess.run(
                cmd,
                check=False,
                capture_output=True,
                text=True,
                timeout=VIDEO_TRANSCODE_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Tempo limite excedido ao comprimir vídeo para MP4.') from exc

        if proc.returncode != 0 or not os.path.isfile(temp_output) or os.path.getsize(temp_output) <= 0:
            ffmpeg_error = (proc.stderr or proc.stdout or '').strip()
            raise RuntimeError(f'Falha ao comprimir vídeo para MP4: {ffmpeg_error or "erro desconhecido"}')

        shutil.copy2(temp_output, target_out_path)

    return target_out_path


def _save_uploaded_video_passthrough(file_storage, out_path: str, mime_type: str) -> str:
    fallback_ext = _infer_upload_extension(str(getattr(file_storage, 'filename', '') or ''), mime_type)
    if not fallback_ext:
        fallback_ext = '.mp4'

    folder = os.path.dirname(out_path)
    stem = os.path.splitext(os.path.basename(out_path))[0]
    fallback_path = _next_available_file_path(folder, stem, fallback_ext)

    stream = getattr(file_storage, 'stream', None)
    if stream is not None:
        try:
            stream.seek(0)
        except Exception:
            pass

    file_storage.save(fallback_path)
    return fallback_path


def _save_uploaded_media_file(file_storage, out_path: str, mime_type: str) -> str:
    file_name = str(getattr(file_storage, 'filename', '') or '').strip()
    if _is_video_upload(file_name, mime_type):
        try:
            return _transcode_uploaded_video_to_mp4(file_storage, out_path)
        except RuntimeError:
            return _save_uploaded_video_passthrough(file_storage, out_path, mime_type)
    file_storage.save(out_path)
    return out_path


def _ddl_id_ckd(table_name: str) -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        id_ano INTEGER,
        ano INTEGER,
        data TEXT,
        colaborador TEXT,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT,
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
        diferenca_okng TEXT,
        impacto TEXT,
        teste_aba TEXT,
        resultado_aba TEXT,
        contencao TEXT,
        reparo TEXT,
        titulo_concatenado TEXT,
        emitted_at TEXT
    );
    """


def _ddl_id_subpartes(table_name: str) -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        "BQR" TEXT NOT NULL,
        "Part number" TEXT,
        "Part Name" TEXT,
        "Modelo" TEXT,
        "Sub Number" TEXT,
        "Sub Name" TEXT,
        "Qtd_Subparte" INTEGER,
        "Lote" TEXT,
        "Motivo" TEXT,
        "Data" TEXT,
        "Marca" TEXT,
        "Colaborador" TEXT,
        id_ano INTEGER,
        ano INTEGER,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT,
        emitted_at TEXT
    );
    """


def ensure_id_subpartes_table():
    ddl = _ddl_id_subpartes('id_subpartes')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_subpartes)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN ano INTEGER")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_subpartes SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        cur.execute(
            '''
            UPDATE id_subpartes
               SET id_ano = COALESCE(id_ano, id)
             WHERE IFNULL(id_ano, 0) = 0
            '''
        )
        cur.execute(
            '''
            UPDATE id_subpartes
               SET ano = CASE
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                   THEN CAST(substr("Data", 7, 4) AS INTEGER)
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                   THEN CAST(substr("Data", 1, 4) AS INTEGER)
                   ELSE ?
               END
             WHERE IFNULL(ano, 0) = 0
            ''',
            (brasilia_year(),),
        )
        cur.execute(
            '''
            UPDATE id_subpartes
               SET emitted_at = COALESCE("Data", '')
             WHERE COALESCE(TRIM(emitted_at), '') = ''
               AND COALESCE(TRIM("Data"), '') <> ''
            '''
        )
        conn.commit()
    finally:
        conn.close()


def ensure_id_subpartes_arquivo_table():
    ddl = _ddl_id_subpartes('id_subpartes_arquivo')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_subpartes_arquivo)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN ano INTEGER")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_subpartes_arquivo SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        cur.execute(
            '''
            UPDATE id_subpartes_arquivo
               SET id_ano = COALESCE(id_ano, id)
             WHERE IFNULL(id_ano, 0) = 0
            '''
        )
        cur.execute(
            '''
            UPDATE id_subpartes_arquivo
               SET ano = CASE
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                   THEN CAST(substr("Data", 7, 4) AS INTEGER)
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                   THEN CAST(substr("Data", 1, 4) AS INTEGER)
                   ELSE ?
               END
             WHERE IFNULL(ano, 0) = 0
            ''',
            (brasilia_year(),),
        )
        cur.execute(
            '''
            UPDATE id_subpartes_arquivo
               SET emitted_at = COALESCE("Data", '')
             WHERE COALESCE(TRIM(emitted_at), '') = ''
               AND COALESCE(TRIM("Data"), '') <> ''
            '''
        )
        conn.commit()
    finally:
        conn.close()


def ensure_id_subpartes_tables():
    ensure_id_subpartes_table()
    ensure_id_subpartes_arquivo_table()


def ensure_id_ckd_table():
    """Cria a tabela id_ckd se não existir."""
    ddl = _ddl_id_ckd('id_ckd')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_ckd)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN ano INTEGER")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN predio TEXT")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_ckd SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        cur.execute(
            """
            UPDATE id_ckd
                             SET emitted_at = COALESCE(data, '')
             WHERE COALESCE(TRIM(emitted_at), '') = ''
               AND COALESCE(TRIM(data), '') <> ''
            """
        )
        conn.commit()
        _migrate_dates(cur, 'id_ckd')
    finally:
        conn.close()


def ensure_id_ckd_arquivo_table():
    """Cria a tabela id_ckd_arquivo (mesmo schema de id_ckd)."""
    ddl = _ddl_id_ckd('id_ckd_arquivo')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_ckd_arquivo)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN ano INTEGER")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN predio TEXT")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_ckd_arquivo SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        conn.commit()
        _migrate_dates(cur, 'id_ckd_arquivo')
    finally:
        conn.close()


def ensure_id_ckd_tables():
    """Garante a existência de id_ckd e id_ckd_arquivo."""
    ensure_id_ckd_table()
    ensure_id_ckd_arquivo_table()
    ensure_id_ckd_sequence_table()


def _brand_code_from_text(value: str) -> str:
    try:
        normalized = unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    except Exception:
        normalized = str(value or '').strip().lower()
    mapping = {
        'chery': 'CH',
        'changan': 'CG',
        'hyundai': 'HY',
        'nacional': 'NBR',
    }
    return mapping.get(normalized, '')


def _brand_key_from_text(value: str) -> str:
    try:
        normalized = unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    except Exception:
        normalized = str(value or '').strip().lower()
    mapping = {
        'chery': 'chery',
        'changan': 'changan',
        'hyundai': 'hyundai',
        'nacional': 'nacional',
        'ch': 'chery',
        'cg': 'changan',
    }
    return mapping.get(normalized, '')


def _brand_label_from_key(value: str) -> str:
    mapping = {
        'chery': 'Chery',
        'changan': 'Changan',
        'hyundai': 'Hyundai',
        'nacional': 'Nacional',
    }
    return mapping.get((value or '').strip().lower(), '')


def _used_existing_subparte_prefix_seqs(cur: sqlite3.Cursor, full_bqr_prefix: str, yy: int) -> list[int]:
    like_prefix = f"{full_bqr_prefix}-%-{yy:02d}"
    cur.execute(
        '''
        SELECT "BQR" AS bqr FROM id_subpartes WHERE "BQR" LIKE ?
        UNION
        SELECT "BQR" AS bqr FROM id_subpartes_arquivo WHERE "BQR" LIKE ?
        ''',
        (like_prefix, like_prefix),
    )
    rows = cur.fetchall()
    seqs: list[int] = []
    for row in rows:
        bqr_val = row[0] if not isinstance(row, sqlite3.Row) else row['bqr']
        seq = _extract_seq_from_bqr(bqr_val, full_bqr_prefix)
        if seq > 0:
            seqs.append(seq)
    return seqs


def _next_subparte_bqr(cur: sqlite3.Cursor, full_bqr_prefix: str, ano_val: int) -> str:
    yy = int(ano_val) % 100
    raw_prefix = re.sub(r'[^A-Z0-9-]+', '', str(full_bqr_prefix or '').strip().upper())
    normalized_prefix = re.sub(r'-{2,}', '-', raw_prefix).strip('-')
    if '-' not in normalized_prefix and normalized_prefix.endswith('SP') and len(normalized_prefix) > 2:
        normalized_prefix = f"{normalized_prefix[:-2]}-SP"
    seq = _smallest_missing_positive(_used_existing_subparte_prefix_seqs(cur, normalized_prefix, yy))
    return f'{normalized_prefix}-{seq}-{yy:02d}'


def ensure_id_ckd_sequence_table():
    """Mantém a tabela legada de controle de sequência por compatibilidade."""
    ddl = """
    CREATE TABLE IF NOT EXISTS id_ckd_sequence (
        ano INTEGER NOT NULL,
        prefix TEXT NOT NULL,
        last_seq INTEGER NOT NULL DEFAULT 0,
        last_id_ano INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT,
        PRIMARY KEY (ano, prefix)
    );
    """
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        conn.commit()
    finally:
        conn.close()


def _extract_seq_from_bqr(bqr_text: str, prefix: str) -> int:
    try:
        text = (bqr_text or '').strip().upper()
        pref = (prefix or '').strip().upper()
        match = re.match(rf'^{re.escape(pref)}-(\d+)-\d{{2}}$', text)
        return int(match.group(1)) if match else 0
    except Exception:
        return 0


def _smallest_missing_positive(values: list[int]) -> int:
    used = {int(value) for value in values if int(value or 0) > 0}
    candidate = 1
    while candidate in used:
        candidate += 1
    return candidate


def _smallest_missing_seq_from(values: list[int], minimum: int = 1) -> int:
    used = {int(value) for value in values if int(value or 0) > 0}
    candidate = max(int(minimum or 1), 1)
    while candidate in used:
        candidate += 1
    return candidate


def _bqr_sequence_floor(ano_val: int, full_bqr_prefix: str) -> int:
    normalized_prefix = str(full_bqr_prefix or '').strip().upper()
    return max(int(BQR_SEQUENCE_FLOORS.get((int(ano_val or 0), normalized_prefix), 1) or 1), 1)


def _used_existing_id_anos(cur: sqlite3.Cursor, ano_val: int) -> list[int]:
    cur.execute(
        """
        SELECT id_ano FROM id_ckd WHERE ano=? AND IFNULL(id_ano, 0) > 0
        UNION
        SELECT id_ano FROM id_ckd_arquivo WHERE ano=? AND IFNULL(id_ano, 0) > 0
        """,
        (ano_val, ano_val),
    )
    rows = cur.fetchall()
    return [int(row[0] if not isinstance(row, sqlite3.Row) else row['id_ano']) for row in rows]


def _used_existing_prefix_seqs(cur: sqlite3.Cursor, ano_val: int, full_bqr_prefix: str) -> list[int]:
    like_prefix = f"{full_bqr_prefix}-%"
    cur.execute(
        """
        SELECT bqr FROM id_ckd WHERE ano=? AND bqr LIKE ?
        UNION
        SELECT bqr FROM id_ckd_arquivo WHERE ano=? AND bqr LIKE ?
        """,
        (ano_val, like_prefix, ano_val, like_prefix),
    )
    rows = cur.fetchall()
    seqs: list[int] = []
    for row in rows:
        bqr_val = row[0] if not isinstance(row, sqlite3.Row) else row['bqr']
        seq = _extract_seq_from_bqr(bqr_val, full_bqr_prefix)
        if seq > 0:
            seqs.append(seq)
    return seqs


def _reserve_next_numbers(cur: sqlite3.Cursor, ano_val: int, full_bqr_prefix: str) -> tuple[int, int]:
    """Reserva, de forma atômica, o menor id_ano livre e o menor sequencial livre do prefixo."""
    next_id_ano = _smallest_missing_positive(_used_existing_id_anos(cur, ano_val))
    next_seq = _smallest_missing_seq_from(
        _used_existing_prefix_seqs(cur, ano_val, full_bqr_prefix),
        _bqr_sequence_floor(ano_val, full_bqr_prefix),
    )
    return next_id_ano, next_seq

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


@bp.route('/sqe/reclamacoes/report-diario')
@login_required
def sq_reclamacoes_report_diario():
    try:
        payload = _query_report_diario_reposicao({'page': 1, 'per_page': REPORT_DIARIO_DEFAULT_PER_PAGE, 'date_range': REPORT_DIARIO_DEFAULT_RANGE})
    except Exception:
        payload = {
            'items': [],
            'page': 1,
            'per_page': REPORT_DIARIO_DEFAULT_PER_PAGE,
            'per_page_value': str(REPORT_DIARIO_DEFAULT_PER_PAGE),
            'total': 0,
            'pages': 1,
            'start': 0,
            'end': 0,
            'window_start': '',
            'window_end': '',
            'generated_at': '',
            'range_label': 'Últimas 24h',
            'date_range': REPORT_DIARIO_DEFAULT_RANGE,
            'start_date': '',
            'end_date': '',
        }
    return render_template('sqe/reclamacoes/report_diario.html', system_name='sqe', report=payload)


@bp.get('/sqe/reclamacoes/report-diario/data')
@login_required
def sq_reclamacoes_report_diario_data():
    try:
        return jsonify({'ok': True, **_query_report_diario_reposicao(request.args)})
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/reclamacoes/report-diario/export')
@login_required
def sq_reclamacoes_report_diario_export():
    try:
        params = request.args.to_dict(flat=True)
        params['per_page'] = 'all'
        payload = _query_report_diario_reposicao(params)

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = 'Report Diario'
        worksheet.append([
            'BQR', 'Tipo', 'Emitido em', 'Status', 'Cancelado em', 'Cancelado por',
            'Marca', 'Modelo', 'Part Number', 'Part Name', 'Qtde', 'Colaborador',
        ])

        for item in payload.get('items') or []:
            emitted_dt = _report_diario_excel_datetime(item.get('emitted_at'))
            cancelled_dt = _report_diario_excel_datetime(item.get('cancelado_em'))
            worksheet.append([
                item.get('bqr') or '',
                item.get('tipo_id') or '',
                emitted_dt if emitted_dt is not None else (item.get('emitted_at') or ''),
                item.get('status_label') or '',
                cancelled_dt if cancelled_dt is not None else (item.get('cancelado_em') or ''),
                item.get('cancelado_por') or '',
                item.get('marca') or '',
                item.get('modelo') or '',
                item.get('part_number') or '',
                item.get('part_name') or '',
                _report_diario_excel_number(item.get('qtde')),
                item.get('colaborador') or '',
            ])
            current_row = worksheet.max_row
            if emitted_dt is not None:
                worksheet.cell(row=current_row, column=3).number_format = REPORT_DIARIO_EXCEL_DATETIME_FORMAT
            if cancelled_dt is not None:
                worksheet.cell(row=current_row, column=5).number_format = REPORT_DIARIO_EXCEL_DATETIME_FORMAT
            worksheet.cell(row=current_row, column=11).number_format = '0.##'

        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        return send_file(
            output,
            as_attachment=True,
            download_name=f"report_diario_{brasilia_now().strftime('%Y%m%d_%H%M')}.xlsx",
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/id/migrate')
@login_required
def migrate_id_ckd_table():
    """Endpoint opcional para forçar (re)criação das tabelas id_ckd e id_ckd_arquivo."""
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/reclamacoes/id/subpartes/list')
@login_required
def reclamacoes_id_subpartes_list():
    try:
        ensure_id_subpartes_tables()
        part_number = (request.args.get('part_number') or '').strip()
        brand_key = _brand_key_from_text(request.args.get('marca') or '')
        q = (request.args.get('q') or '').strip()
        try:
            limit = max(min(int(request.args.get('limit') or 50), 200), 1)
        except Exception:
            limit = 50
        try:
            offset = max(int(request.args.get('offset') or 0), 0)
        except Exception:
            offset = 0

        if not part_number:
            return jsonify({'ok': True, 'items': [], 'total': 0, 'limit': limit, 'offset': offset})

        where = ['UPPER(COALESCE(part_number, "")) = UPPER(?)']
        params: list[object] = [part_number]

        if brand_key:
            brand_label = _brand_label_from_key(brand_key)
            if brand_label:
                where.append('UPPER(COALESCE(marca, "")) = UPPER(?)')
                params.append(brand_label)

        if q:
            like = f'%{q}%'
            where.append(
                '('
                'UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(modelo, "")) LIKE UPPER(?)'
                ')'
            )
            params.extend([like, like, like])

        where_sql = 'WHERE ' + ' AND '.join(where)

        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute(f'SELECT COUNT(1) FROM bd_subpartes {where_sql}', params)
            total = int((cur.fetchone() or [0])[0] or 0)
            cur.execute(
                f'''
                SELECT rowid AS rid, part_number, part_name, sub_number, sub_name, modelo, marca
                  FROM bd_subpartes
                  {where_sql}
                 ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(sub_name, ''))
                 LIMIT ? OFFSET ?
                ''',
                [*params, limit, offset],
            )
            rows = cur.fetchall()
        finally:
            conn.close()

        items = []
        for row in rows or []:
            row_marca = (row['marca'] or '').strip()
            foto_marca_key = _brand_key_from_text(row_marca)
            foto_sub = (row['sub_number'] or '').strip()
            foto_url = ''
            if foto_marca_key and foto_sub:
                foto_url = f'/sqe/sub-partes/foto?marca={foto_marca_key}&sub_number={foto_sub}'
            items.append(
                {
                    'id': int(row['rid'] or 0),
                    'part_number': (row['part_number'] or '').strip(),
                    'part_name': (row['part_name'] or '').strip(),
                    'sub_number': (row['sub_number'] or '').strip(),
                    'sub_name': (row['sub_name'] or '').strip(),
                    'modelo': (row['modelo'] or '').strip(),
                    'marca': row_marca,
                    'foto_url': foto_url,
                }
            )

        return jsonify({'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/id/subpartes/submit')
@login_required
def reclamacoes_id_subpartes_submit():
    try:
        ensure_id_subpartes_tables()
        payload = request.get_json(silent=True) or {}

        data_br = _convert_iso_to_br((payload.get('data') or '').strip()) or brasilia_now().strftime('%d/%m/%Y')
        marca = (payload.get('marca') or '').strip()
        modelo = (payload.get('modelo') or '').strip()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        sub_number = (payload.get('sub_number') or '').strip()
        sub_name = (payload.get('sub_name') or '').strip()
        lote = (payload.get('lote') or '').strip()
        motivo = (payload.get('motivo') or '').strip()
        try:
            qtd_subparte = int(payload.get('qtd_subparte') or 0)
        except Exception:
            qtd_subparte = 0

        if not part_number:
            return jsonify({'ok': False, 'error': 'Part Number é obrigatório.'}), 400
        if not part_name:
            return jsonify({'ok': False, 'error': 'Part Name é obrigatório.'}), 400
        if not modelo:
            return jsonify({'ok': False, 'error': 'Modelo é obrigatório.'}), 400
        if not sub_number:
            return jsonify({'ok': False, 'error': 'Sub Number é obrigatório.'}), 400
        if not sub_name:
            return jsonify({'ok': False, 'error': 'Sub Name é obrigatório.'}), 400
        if qtd_subparte <= 0:
            return jsonify({'ok': False, 'error': 'Qtd_Subparte deve ser maior que zero.'}), 400
        if not lote:
            return jsonify({'ok': False, 'error': 'Lote é obrigatório.'}), 400
        if not motivo:
            return jsonify({'ok': False, 'error': 'Motivo é obrigatório.'}), 400

        brand_code = re.sub(r'[^A-Z0-9]+', '', (payload.get('brand_code') or '').strip().upper())
        if not brand_code:
            brand_code = _brand_code_from_text(marca)
        if brand_code not in {'CH', 'CG'}:
            return jsonify({'ok': False, 'error': 'Solicitação de Sub-Parte aceita apenas marcas Chery/Changan.'}), 400

        created_by = _get_logged_username()
        colaborador = _get_logged_user_colaborador(created_by)
        emitted_at = brasilia_now().strftime('%d/%m/%Y %H:%M:%S')
        try:
            ano_val = int((data_br or '').split('/')[-1])
        except Exception:
            ano_val = brasilia_year()
        full_bqr_prefix = f'{brand_code}-SP'

        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            bqr_value = _next_subparte_bqr(cur, full_bqr_prefix, ano_val)
            id_ano_val = _extract_seq_from_bqr(bqr_value, full_bqr_prefix)

            cur.execute(
                '''
                INSERT INTO id_subpartes (
                    "BQR",
                    "Part number",
                    "Part Name",
                    "Modelo",
                    "Sub Number",
                    "Sub Name",
                    "Qtd_Subparte",
                    "Lote",
                    "Motivo",
                    "Data",
                    "Marca",
                    "Colaborador",
                    id_ano,
                    ano,
                    created_by,
                    status_registro,
                    cancelado_em,
                    cancelado_por,
                    emitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    bqr_value,
                    part_number,
                    part_name,
                    modelo,
                    sub_number,
                    sub_name,
                    qtd_subparte,
                    lote,
                    motivo,
                    data_br,
                    marca,
                    colaborador,
                    id_ano_val,
                    ano_val,
                    created_by,
                    'ATIVO',
                    '',
                    '',
                    emitted_at,
                ),
            )
            record_id = int(cur.lastrowid or 0)
            conn.commit()
        finally:
            conn.close()

        return jsonify({'ok': True, 'record_id': record_id, 'bqr': bqr_value})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/id/submit')
@login_required
def reclamacoes_id_submit():
    """Recebe o registro do formulário e insere em id_ckd e id_ckd_arquivo."""
    try:
        ensure_id_ckd_tables()
        payload = request.get_json(silent=True) or {}

        # Campos mínimos vindos do formulário
        data = _convert_iso_to_br((payload.get('data') or '').strip())
        # Colaborador será obtido do cadastro de usuários (ignora input do cliente)
        colaborador = ''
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

        # Validações simples do lado servidor
        if qtde <= 0:
            return jsonify({'ok': False, 'error': 'Quantidade inválida'}), 400
        if not part_number:
            return jsonify({'ok': False, 'error': 'Part Number é obrigatório'}), 400

        # tipo_id pode vir do payload; normaliza (REPOSIÇÃO | MELHORIA | SUB-PARTE)
        tipo_raw = (payload.get('tipo_id') or payload.get('tipo') or 'Reposição').strip().lower()
        if tipo_raw in ('melhoria',):
            tipo_id = 'MELHORIA'
            bqr_prefix = 'BQRI'
        elif tipo_raw in ('sub-parte', 'subparte', 'sub_parte'):
            tipo_id = 'SUB-PARTE'
            bqr_prefix = 'SPR'
        else:
            tipo_id = 'REPOSIÇÃO'
            bqr_prefix = 'BQRC'
        bqr = ''  # calculado após insert

        def _normalize_text(value: str) -> str:
            try:
                return unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
            except Exception:
                return str(value or '').strip().lower()

        def _brand_code_from_text(value: str) -> str:
            normalized = _normalize_text(value)
            mapping = {
                'chery': 'CH',
                'changan': 'CG',
                'hyundai': 'HY',
                'nacional': 'NBR',
            }
            return mapping.get(normalized, '')

        def _compose_bqr_prefix(brand_prefix: str, base_prefix: str) -> str:
            bp = re.sub(r'[^A-Z0-9]+', '', (brand_prefix or '').strip().upper())
            base = re.sub(r'[^A-Z0-9]+', '', (base_prefix or '').strip().upper())
            if not bp:
                return base
            if bp == 'NBR' and base == 'BR':
                return 'NBR'
            if not base:
                return bp
            return f'{bp}-{base}'

        brand_code = (payload.get('brand_code') or '').strip().upper()
        if not brand_code:
            brand_code = _brand_code_from_text(marca)

        # Campos estendidos do formulário
        origem = (payload.get('origem') or '').strip()
        grupo_falha = (payload.get('grupo_falha') or '').strip()
        modo_falha = (payload.get('modo_falha') or '').strip()
        local_problema = (payload.get('local_problema') or '').strip()
        predio = (payload.get('predio') or '').strip()
        descricao_problema = (payload.get('descricao_problema') or '').strip()
        diferenca_okng = (payload.get('diferenca_okng') or '').strip()
        impacto = "Esta não conformidade não atende os parâmetros de Qualidade Assegurada garantidos pela CAOA, e trás riscos de insatisfação de nossos clientes pela sua dimensão, posição e impacto."
        teste_aba = (payload.get('teste_aba') or '').strip().upper()  # 'SIM' | 'NAO' | ''
        resultado_aba = (payload.get('resultado_aba') or '').strip()
        contencao = (payload.get('contencao') or '').strip()
        reparo = (payload.get('reparo') or '').strip()

        # Mapear códigos para as frases exibidas no HTML
        contencao_map = {
            'pontual_sem_acao': 'A falha foi pontual, e nenhuma ação extra foi realizada no processo',
            'acoes_tomadas_inspecao_contem': 'Ações foram tomadas, peças extras inspecionadas e/ou adicionado contenção',
            'tentativa_reparo_sem_sucesso': 'Houve tentativa de reparo, porém sem sucesso.',
            'tentativa_reparo_sucesso': 'Houve tentativa de reparo, e foi bem-sucedida.'
        }
        reparo_map = {
            'nao_sem_possibilidade': 'Não, sem possibilidade de reparo.',
            'sim_porem_sem_sucesso': 'Sim, porém sem sucesso.',
            'sim_porem_com_sucesso': 'Sim, e foi bem-sucedido.'
        }
        contencao = contencao_map.get(contencao, contencao)
        reparo = reparo_map.get(reparo, reparo)

        # Regras específicas: se teste_aba == SIM, resultado_aba passa a ser obrigatório
        if teste_aba == 'SIM' and not resultado_aba:
            return jsonify({'ok': False, 'error': 'Resultado do Teste ABA é obrigatório quando o teste for SIM'}), 400

        # Preenche colaborador a partir do usuário logado no bd_usuarios
        created_by = _get_logged_username()
        colaborador = _get_logged_user_colaborador(created_by)

        # Validações adicionais: todos os campos selecionáveis e preenchíveis obrigatórios
        # Exceções: lote_case (Case) não é obrigatório e resultado_aba já tratado acima
        required_fields = {
            'data': data,
            'colaborador': colaborador,
            'marca': marca,
            'modelo': modelo,
            'part_number': part_number,
            'part_name': part_name,
            'qtde': qtde,
            'lote': lote,
            'origem': origem,
            'grupo_falha': grupo_falha,
            'modo_falha': modo_falha,
            'local_problema': local_problema,
            'descricao_problema': descricao_problema,
            'diferenca_okng': diferenca_okng,
            'teste_aba': teste_aba,
            'contencao': contencao,
            'reparo': reparo,
        }
        for field_name, field_value in required_fields.items():
            # qtde já validada acima (>0), demais devem ser não vazios
            if field_name == 'qtde':
                if not isinstance(field_value, int) or field_value <= 0:
                    return jsonify({'ok': False, 'error': 'Quantidade inválida'}), 400
                continue
            if not (isinstance(field_value, str) and field_value.strip()):
                return jsonify({'ok': False, 'error': f'O campo "{field_name}" é obrigatório'}), 400

        # Regras para PN Nacional: se existir em job_nacionais
        if _is_pn_nacional(part_number):
            # Apenas Reposição é permitido
            if tipo_id != 'REPOSIÇÃO':
                return jsonify({'ok': False, 'error': 'Para PN Nacional, apenas o tipo Reposição é permitido.'}), 400
            # Prefixo e marca são forçados
            bqr_prefix = 'BR'
            marca = 'NACIONAL'
            brand_code = 'NBR'

        full_bqr_prefix = _compose_bqr_prefix(brand_code, bqr_prefix)

        # Determinar ano (a partir de 'data' dd/mm/yyyy ou ano atual)
        try:
            partes = (data or '').split('/')
            ano_val = int(partes[2]) if len(partes) == 3 else brasilia_year()
        except Exception:
            ano_val = brasilia_year()
        emitted_at = brasilia_now().strftime('%Y-%m-%d %H:%M:%S')

        conn = _get_conn()
        try:
            cur = conn.cursor()
            # Trava de escrita para evitar corrida entre requisições simultâneas.
            cur.execute('BEGIN IMMEDIATE')

            # Reserva o menor número livre para o ano e para o prefixo do BQR.
            next_id_ano, seq_tipo = _reserve_next_numbers(cur, ano_val, full_bqr_prefix)
            yy = ano_val % 100
            bqr_value = f"{full_bqr_prefix}-{seq_tipo}-{yy:02d}"
            titulo_value = f"{bqr_value} {part_number} {part_name}".strip()

            cols = (
                'bqr','tipo_id','id_ano','ano','data','colaborador','created_by','status_registro','cancelado_em','cancelado_por','marca','modelo','part_number','part_name',
                'qtde','lote','lote_case',
                'origem','grupo_falha','modo_falha','local_problema','predio','descricao_problema','diferenca_okng','impacto',
                'teste_aba','resultado_aba','contencao','reparo','titulo_concatenado','emitted_at'
            )
            vals = (
                bqr_value, tipo_id, next_id_ano, ano_val, data, colaborador, created_by, 'ATIVO', '', '', marca, modelo, part_number, part_name,
                qtde, lote, lote_case,
                origem, grupo_falha, modo_falha, local_problema, predio, descricao_problema, diferenca_okng, impacto,
                teste_aba, resultado_aba, contencao, reparo, titulo_value, emitted_at
            )
            # Insere no principal (apenas em id_ckd). Arquivo será alimentado por comando administrativo.
            cur.execute(
                f"INSERT INTO id_ckd ({','.join(cols)}) VALUES ({','.join(['?']*len(cols))})",
                vals
            )
            record_id = int(cur.lastrowid or 0)
            try:
                from app.routes.sqe.administrativo.lista_mestra import sync_master_list_for_sqe_record

                sync_master_list_for_sqe_record(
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

            conn.commit()
        finally:
            conn.close()

        # Retorna o id por ano (não o rowid)
        return jsonify({'ok': True, 'id': next_id_ano, 'record_id': record_id, 'bqr': bqr_value})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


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
            return jsonify({'ok': False, 'error': 'BQR é obrigatório para criar a pasta de evidências.'}), 400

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
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/id/evidencias/upload')
@login_required
def reclamacoes_id_upload_evidence_files():
    """Upload evidence files into category-prefixed names under the generated BQR folder."""
    try:
        bqr = (request.form.get('bqr') or '').strip()
        tipo = (request.form.get('tipo_id') or request.form.get('tipo') or '').strip()
        if not bqr:
            return jsonify({'ok': False, 'error': 'BQR é obrigatório para upload de evidências.'}), 400

        target_dir, subdir = _resolve_evidence_target_dir(bqr, tipo)
        os.makedirs(target_dir, exist_ok=True)

        bqr_slug = _bqr_slug_for_filename(bqr)
        if not bqr_slug:
            return jsonify({'ok': False, 'error': 'BQR inválido para nome de arquivo.'}), 400

        field_map = {
            'lote_files': 'lote',
            'etiquetas_files': 'label',
            'pecaok_files': 'pecaok',
            'pecang_files': 'pecang',
            'evidencias_files': 'evidence',
        }
        is_subparte = 'SUB' in (tipo or '').upper()
        if is_subparte:
            invalid_etiquetas = [f for f in request.files.getlist('etiquetas_files') if f and (f.filename or '').strip()]
            if invalid_etiquetas:
                return jsonify({'ok': False, 'error': 'Para ID Sub-Parte, a categoria Etiquetas não é permitida.'}), 400
            field_map.pop('etiquetas_files', None)
            field_map['evidencias_files'] = 'sp'

        saved = {}
        total_saved = 0

        for field_name, prefix in field_map.items():
            files = [f for f in request.files.getlist(field_name) if f and (f.filename or '').strip()]
            if not files:
                continue
            saved[field_name] = []
            for f in files:
                mime = (f.mimetype or '').lower()
                if mime and not (mime.startswith('image/') or mime.startswith('video/')):
                    return jsonify({'ok': False, 'error': f'Arquivo inválido em {field_name}: apenas imagem ou vídeo.'}), 400

                is_video = _is_video_upload(f.filename or '', mime)
                ext = '.mp4' if is_video else _infer_upload_extension(f.filename or '', mime)
                stem = f'{prefix}-{bqr_slug}'
                out_path = _next_available_file_path(target_dir, stem, ext)
                saved_path = _save_uploaded_media_file(f, out_path, mime)
                saved[field_name].append(os.path.basename(saved_path))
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
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500
