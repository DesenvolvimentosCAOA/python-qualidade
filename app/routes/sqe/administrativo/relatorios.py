import os
import math
import mimetypes
import posixpath
import sqlite3
import unicodedata
import re
import subprocess
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from io import BytesIO
from datetime import datetime
from flask import render_template, request, jsonify, send_file, session, url_for
from app.routes import bp, login_required
from app.routes.sqe.reclamacoes.id import DB_PATH as SQE_DB_PATH
from openpyxl import Workbook
from openpyxl import load_workbook
from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
from app.db_sqlite import get_conn as _get_bind_conn
from app.timezone_utils import brasilia_date, brasilia_date_br, brasilia_timestamp
from app.report_translation import translate as translate_report_text


@bp.route('/sqe/administrativo/relatorios')
@login_required
def sq_relatorios():
    _ensure_relatorio_status_table()
    return render_template('sqe/administrativo/relatorios.html', system_name='sqe')


@bp.get('/sqe/administrativo/relatorios/status')
@login_required
def sq_relatorios_status():
    try:
        _ensure_relatorio_status_table()
        raw_ids = (request.args.get('ids') or '').strip()
        if not raw_ids:
            return jsonify({'ok': True, 'statuses': {}})

        id_values = []
        for part in raw_ids.split(','):
            token = (part or '').strip()
            if not token or not token.isdigit():
                continue
            rid = int(token)
            if rid > 0:
                id_values.append(rid)
        # Keep unique ids preserving order
        seen = set()
        ids = []
        for rid in id_values:
            if rid in seen:
                continue
            seen.add(rid)
            ids.append(rid)
        if not ids:
            return jsonify({'ok': True, 'statuses': {}})

        placeholders = ','.join(['?'] * len(ids))
        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT rid, generated_at, generated_count, downloaded_at, downloaded_count
                  FROM relatorios_status
                 WHERE rid IN ({placeholders})
                """,
                ids,
            )
            rows = cur.fetchall()
        finally:
            conn.close()

        statuses = {str(rid): {'generated': False, 'downloaded': False, 'generated_at': '', 'downloaded_at': ''} for rid in ids}
        for row in rows:
            rid = str(row['rid'])
            statuses[rid] = {
                'generated': int(row['generated_count'] or 0) > 0,
                'downloaded': int(row['downloaded_count'] or 0) > 0,
                'generated_at': row['generated_at'] or '',
                'downloaded_at': row['downloaded_at'] or '',
            }
        return jsonify({'ok': True, 'statuses': statuses})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/administrativo/relatorios/<int:rid>/mark-downloaded')
@login_required
def sq_relatorios_mark_downloaded(rid: int):
    try:
        _mark_relatorio_downloaded(rid)
        return jsonify({'ok': True, 'rid': rid})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/administrativo/relatorios/translate')
@login_required
def sq_relatorios_translate():
    payload = request.get_json(silent=True) or {}
    text = (payload.get('text') or '').strip()
    source = (payload.get('source') or 'pt').strip() or 'pt'
    target = (payload.get('target') or 'en').strip() or 'en'
    if not text:
        return jsonify({'ok': False, 'error': 'Texto vazio'}), 400
    try:
        translated_list = _translate_batch([text], source=source, target=target)
        out = translated_list[0] if translated_list else ''
        return jsonify({'ok': True, 'text_translated': out})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500



# Reaproveita a mesma base do módulo de registros (app.db)
DB_PATH = SQE_DB_PATH
TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), '../../../../assets/xlsx')
TEMPLATE_FILENAME = 'Template_Relatório.xlsx'
TEMPLATE_PATH = os.path.abspath(os.path.join(TEMPLATE_DIR, TEMPLATE_FILENAME))

def _find_template_path() -> str:
    """Find template file in assets/xlsx.
    Prefers Template_Relatório.xlsx; falls back to first file starting with Template_Relatório.*
    Accent-insensitive and accepts Template_Relatorio.* as well.
    """
    try:
        # exact preferred path
        if os.path.isfile(TEMPLATE_PATH):
            return TEMPLATE_PATH
        # search any matching file in dir
        if not os.path.isdir(TEMPLATE_DIR):
            return ''
        def _norm(s: str) -> str:
            return unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii').lower().strip()
        for name in os.listdir(TEMPLATE_DIR):
            base = _norm(name)
            if base.startswith('template_relatorio'):
                p = os.path.abspath(os.path.join(TEMPLATE_DIR, name))
                if os.path.isfile(p):
                    return p
        return ''
    except Exception:
        return ''


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_relatorio_status_table() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS relatorios_status (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _mark_relatorio_generated(rid: int) -> None:
    if not rid:
        return
    _ensure_relatorio_status_table()
    now_iso = brasilia_timestamp()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE relatorios_status
               SET generated_at=?, generated_count=COALESCE(generated_count,0)+1
             WHERE rid=?
            """,
            (now_iso, int(rid)),
        )
        if cur.rowcount == 0:
            cur.execute(
                """
                INSERT INTO relatorios_status (rid, generated_at, generated_count, downloaded_at, downloaded_count)
                VALUES (?, ?, 1, '', 0)
                """,
                (int(rid), now_iso),
            )
        conn.commit()
    finally:
        conn.close()


def _mark_relatorio_downloaded(rid: int) -> None:
    if not rid:
        return
    _ensure_relatorio_status_table()
    now_iso = brasilia_timestamp()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE relatorios_status
               SET downloaded_at=?, downloaded_count=COALESCE(downloaded_count,0)+1
             WHERE rid=?
            """,
            (now_iso, int(rid)),
        )
        if cur.rowcount == 0:
            cur.execute(
                """
                INSERT INTO relatorios_status (rid, generated_at, generated_count, downloaded_at, downloaded_count)
                VALUES (?, '', 0, ?, 1)
                """,
                (int(rid), now_iso),
            )
        conn.commit()
    finally:
        conn.close()


def _translate_batch_or_original(values: list[str], source: str = 'auto', target: str = 'en') -> list[str]:
    """Translate values but keep originals when translator is unavailable."""
    clean_values = [str(v or '') for v in (values or [])]
    if not clean_values:
        return []
    try:
        translated = _translate_batch(clean_values, source=source, target=target)
        if not translated or len(translated) != len(clean_values):
            raise RuntimeError('quantidade de traducoes diferente da quantidade de entradas')
        return [str(v or '') for v in translated]
    except Exception:
        fallback_values = []
        for value in clean_values:
            if not str(value).strip():
                fallback_values.append(value)
                continue
            try:
                translated_single = _translate_batch([value], source=source, target=target)
                fallback_values.append(str((translated_single or [value])[0] or value))
            except Exception:
                fallback_values.append(value)
        return fallback_values


def _translate_text_or_original(value: str, source: str = 'auto', target: str = 'en') -> str:
    text = str(value or '')
    if not text.strip():
        return ''
    return (_translate_batch_or_original([text], source=source, target=target) or [text])[0]


LABEL_EN = {
    'id': 'ID',
    'bqr': 'BQR',
    'data': 'Date',
    'colaborador': 'Collaborator',
    'marca': 'Brand',
    'modelo': 'Model',
    'part_number': 'Part Number',
    'part_name': 'Part Name',
    'qtde': 'Quantity',
    'lote': 'Lot',
    'lote_case': 'Lot Case',
    'grupo_falha': 'Failure Group',
    'modo_falha': 'Failure Mode',
    'descricao_problema': 'Description',
    'diferenca_okng': 'OK/NG Difference',
    'impacto': 'Impact',
    'contencao': 'Containment',
    'reparo': 'Repair',
    'teste_aba': 'ABA Test',
    'resultado_aba': 'ABA Result',
    'tipo_id': 'ID Type',
}


def _translate_batch(values: list[str], source: str = 'auto', target: str = 'en') -> list[str]:
    """Translate through the documented JSON API with shared caching."""
    if not values:
        return []
    src = source or 'auto'
    tgt = target or 'en'
    out = []
    for v in values:
        try:
            out.append(translate_report_text(v, source=src, target=tgt))
        except Exception as e:
            raise RuntimeError(f'Falha ao traduzir: {e}') from e
    return out




def _fmt_date_en(s: str) -> str:
    if not s:
        return ''
    # accepts dd/mm/yyyy or ISO
    try:
        if len(s) == 10 and s[2] == '/' and s[5] == '/':
            d, m, y = int(s[0:2]), int(s[3:5]), int(s[6:10])
            return f"{y:04d}-{m:02d}-{d:02d}"
        dt = datetime.fromisoformat(s)
        return dt.strftime('%Y-%m-%d')
    except Exception:
        return s


def _fmt_date_ddmmyyyy(s: str) -> str:
    """Format an input date into dd/mm/yyyy.
    Accepts inputs like dd/mm/yyyy or ISO yyyy-mm-dd or ISO timestamps.
    Returns the original string if parsing fails.
    """
    if not s:
        return ''
    try:
        # already dd/mm/yyyy
        if len(s) == 10 and s[2] == '/' and s[5] == '/':
            return s
        # ISO yyyy-mm-dd
        if len(s) == 10 and s[4] == '-' and s[7] == '-':
            y, m, d = int(s[0:4]), int(s[5:7]), int(s[8:10])
            return f"{d:02d}/{m:02d}/{y:04d}"
        # attempt generic ISO parsing
        dt = datetime.fromisoformat(s)
        return dt.strftime('%d/%m/%Y')
    except Exception:
        return s


def _normalize_report_type(value: object) -> str:
    return unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').upper().strip()


def _is_reposicao_report(value: object) -> bool:
    normalized = _normalize_report_type(value)
    return 'REPO' in normalized or 'REPLACEMENT' in normalized or 'CLAIM' in normalized


def _is_melhoria_report(value: object) -> bool:
    normalized = _normalize_report_type(value)
    return 'MELH' in normalized or 'IMPROV' in normalized


def _report_concat_header(bqr: object, part_number: object, part_name: object) -> str:
    return '-'.join(str(value or '').strip() for value in (bqr, part_number, part_name) if str(value or '').strip())


def _get_part_name_eng_by_pn(part_number: str) -> str:
    """Lookup English part name from Master table by part_number.
    Falls back to empty string if not found.
    """
    try:
        if not part_number:
            return ''
        conn = _get_bind_conn('banco_dados')
        try:
            cur = conn.cursor()
            cur.execute('SELECT part_name_eng FROM Master WHERE UPPER(TRIM(part_number))=UPPER(TRIM(?)) LIMIT 1', (part_number,))
            r = cur.fetchone()
            return (r[0] if r else '') or ''
        finally:
            conn.close()
    except Exception:
        return ''


def _get_user_cargo_en() -> str:
    """Fetch the Cargo of the current user from usuarios DB and translate to EN."""
    profile = _get_logged_user_profile()
    cargo_pt = (profile.get('cargo') or '').strip()
    if not cargo_pt:
        return ''
    try:
        return (_translate_batch([cargo_pt], source='auto', target='en') or [''])[0]
    except Exception:
        return cargo_pt


def _get_logged_user_profile() -> dict:
    """Fetch logged user profile from usuarios DB.

    Returns {'nome': str, 'cargo': str}.
    """
    try:
        uname = session.get('username') or ''
        mat = int(uname) if uname.isdigit() else None
        if mat is None:
            return {'nome': uname or '', 'cargo': ''}
        try:
            from app.routes.usuarios.bd_usuarios import ensure_schema as _ensure_user_schema, DB_PATH as _USERS_DB
            _ensure_user_schema()
            conn = sqlite3.connect(_USERS_DB)
            try:
                cur = conn.cursor()
                cur.execute('SELECT Colaborador, Cargo FROM usuarios WHERE Matricula = ? LIMIT 1', (mat,))
                r = cur.fetchone()
                nome = ((r[0] if r else '') or '').strip()
                cargo = ((r[1] if r else '') or '').strip()
            finally:
                conn.close()
        except Exception:
            nome = ''
            cargo = ''
        if not nome:
            nome = uname
        return {'nome': nome, 'cargo': cargo}
    except Exception:
        return {'nome': '', 'cargo': ''}


def _report_evidence_dir(bqr: str, tipo_id: str) -> str:
    try:
        from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir

        folder, _subdir = _resolve_evidence_target_dir(bqr or '', tipo_id or '')
        return folder if os.path.isdir(folder) else ''
    except Exception:
        return ''


def _report_image_paths_by_prefix(folder: str, prefixes: tuple[str, ...]) -> list[str]:
    if not folder or not os.path.isdir(folder):
        return []
    prefix_set = {str(prefix or '').strip().lower() for prefix in prefixes if str(prefix or '').strip()}
    items = []
    for name in sorted(os.listdir(folder), key=str.lower):
        file_path = os.path.join(folder, name)
        if not os.path.isfile(file_path):
            continue
        stem = os.path.splitext(name)[0]
        prefix = stem.split('-', 1)[0].strip().lower()
        if prefix not in prefix_set:
            continue
        ext = os.path.splitext(name)[1].lower()
        mime_type = _REPORT_EXCEL_IMAGE_MIME_TYPES.get(ext, '')
        if not mime_type:
            continue
        items.append(file_path)
    return items


_NS_CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
_NS_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
_NS_DOC_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_NS_XDR = 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'
_NS_A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
_NS_MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_EMU_PER_PIXEL = 9525
_REPORT_EXCEL_IMAGE_MIME_TYPES = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
}
_REPORT_VIDEO_MIME_TYPES = {
    '.mp4': 'video/mp4',
    '.mov': 'video/quicktime',
    '.webm': 'video/webm',
    '.mkv': 'video/x-matroska',
    '.avi': 'video/x-msvideo',
    '.m4v': 'video/x-m4v',
    '.3gp': 'video/3gpp',
}
_REPORT_EMBEDDED_VIDEOS_ZIP_NAME = 'evidencias_video.zip'


def _report_detect_video_extension(path: str) -> str:
    if not path or not os.path.isfile(path):
        return ''
    try:
        with open(path, 'rb') as fh:
            header = fh.read(16)
        if len(header) >= 4 and header[0:4] == b'\x1aE\xdf\xa3':
            return '.webm'
        if len(header) >= 12 and header[4:8] == b'ftyp':
            brand = header[8:12].lower()
            if brand in {b'qt  ', b'mov '}:
                return '.mov'
            return '.mp4'
        if len(header) >= 12 and header[0:4] == b'RIFF' and header[8:12] == b'AVI ':
            return '.avi'
    except Exception:
        return ''
    return ''


def _report_read_image_size(path: str) -> tuple[int, int] | None:
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, 'rb') as fh:
            header = fh.read(32)
            if header.startswith(b'\x89PNG\r\n\x1a\n') and len(header) >= 24:
                width = int.from_bytes(header[16:20], 'big')
                height = int.from_bytes(header[20:24], 'big')
                return width, height
            fh.seek(0)
            if fh.read(2) != b'\xff\xd8':
                return None
            while True:
                marker_prefix = fh.read(1)
                if marker_prefix != b'\xff':
                    continue
                marker = fh.read(1)
                while marker == b'\xff':
                    marker = fh.read(1)
                if marker in {b'\xc0', b'\xc1', b'\xc2', b'\xc3', b'\xc5', b'\xc6', b'\xc7', b'\xc9', b'\xca', b'\xcb', b'\xcd', b'\xce', b'\xcf'}:
                    segment_length = int.from_bytes(fh.read(2), 'big')
                    _precision = fh.read(1)
                    height = int.from_bytes(fh.read(2), 'big')
                    width = int.from_bytes(fh.read(2), 'big')
                    return width, height
                if marker in {b'\xd8', b'\xd9'}:
                    continue
                segment_length = int.from_bytes(fh.read(2), 'big')
                if segment_length < 2:
                    return None
                fh.seek(segment_length - 2, os.SEEK_CUR)
    except Exception:
        return None
    return None


def _report_fit_dimensions(path: str, max_width: int, max_height: int) -> tuple[int, int]:
    size = _report_read_image_size(path)
    if not size:
        return max_width, max_height
    width, height = size
    if width <= 0 or height <= 0:
        return max_width, max_height
    scale = min(max_width / width, max_height / height)
    scale = min(scale, 1)
    return max(1, int(width * scale)), max(1, int(height * scale))


def _report_next_index(names: list[str], prefix: str, suffix: str = '') -> int:
    expr = re.compile(rf'{re.escape(prefix)}(\d+){re.escape(suffix)}$')
    values = []
    for name in names:
        match = expr.search(name)
        if match:
            values.append(int(match.group(1)))
    return (max(values) + 1) if values else 1


def _report_next_rel_id(root: ET.Element) -> str:
    used = []
    for rel in root.findall(f'{{{_NS_REL}}}Relationship'):
        rid = rel.get('Id') or ''
        match = re.match(r'rId(\d+)$', rid)
        if match:
            used.append(int(match.group(1)))
    return f'rId{(max(used) + 1) if used else 1}'


def _report_resolve_target(source_path: str, target: str) -> str:
    if target.startswith('/'):
        return target.lstrip('/')
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target))


def _report_anchor_from_cell(cell_ref: str, width_px: int, height_px: int, x_offset_px: int = 0, y_offset_px: int = 0) -> dict:
    column_letters, row_number = coordinate_from_string(cell_ref)
    return {
        'col': column_index_from_string(column_letters) - 1,
        'row': int(row_number) - 1,
        'col_off': int(x_offset_px * _EMU_PER_PIXEL),
        'row_off': int(y_offset_px * _EMU_PER_PIXEL),
        'cx': int(width_px * _EMU_PER_PIXEL),
        'cy': int(height_px * _EMU_PER_PIXEL),
    }


def _report_build_one_cell_anchor(anchor: dict, rel_id: str, pic_id: int, name: str) -> ET.Element:
    one = ET.Element(f'{{{_NS_XDR}}}oneCellAnchor')
    from_el = ET.SubElement(one, f'{{{_NS_XDR}}}from')
    ET.SubElement(from_el, f'{{{_NS_XDR}}}col').text = str(anchor['col'])
    ET.SubElement(from_el, f'{{{_NS_XDR}}}colOff').text = str(anchor['col_off'])
    ET.SubElement(from_el, f'{{{_NS_XDR}}}row').text = str(anchor['row'])
    ET.SubElement(from_el, f'{{{_NS_XDR}}}rowOff').text = str(anchor['row_off'])
    ext_el = ET.SubElement(one, f'{{{_NS_XDR}}}ext')
    ext_el.set('cx', str(anchor['cx']))
    ext_el.set('cy', str(anchor['cy']))

    pic = ET.SubElement(one, f'{{{_NS_XDR}}}pic')
    nv = ET.SubElement(pic, f'{{{_NS_XDR}}}nvPicPr')
    c_nv_pr = ET.SubElement(nv, f'{{{_NS_XDR}}}cNvPr')
    c_nv_pr.set('id', str(pic_id))
    c_nv_pr.set('name', name)
    ET.SubElement(nv, f'{{{_NS_XDR}}}cNvPicPr')

    blip_fill = ET.SubElement(pic, f'{{{_NS_XDR}}}blipFill')
    blip = ET.SubElement(blip_fill, f'{{{_NS_A}}}blip')
    blip.set(f'{{{_NS_DOC_REL}}}embed', rel_id)
    stretch = ET.SubElement(blip_fill, f'{{{_NS_A}}}stretch')
    ET.SubElement(stretch, f'{{{_NS_A}}}fillRect')

    sp_pr = ET.SubElement(pic, f'{{{_NS_XDR}}}spPr')
    prst = ET.SubElement(sp_pr, f'{{{_NS_A}}}prstGeom')
    prst.set('prst', 'rect')
    ET.SubElement(prst, f'{{{_NS_A}}}avLst')
    ET.SubElement(one, f'{{{_NS_XDR}}}clientData')
    return one


def _report_collect_grid_placements(paths: list[str], cell_ref: str, box_width: int, box_height: int, label: str, max_cols: int) -> list[dict]:
    valid_paths = [p for p in (paths or []) if p and os.path.isfile(p)]
    if not valid_paths:
        return []

    total = len(valid_paths)
    cols = max(1, min(max_cols, math.ceil(math.sqrt(total))))
    rows = max(1, math.ceil(total / cols))
    gap = 8
    available_width = max(1, box_width - (gap * (cols - 1)))
    available_height = max(1, box_height - (gap * (rows - 1)))
    tile_width = max(1, int(available_width / cols))
    tile_height = max(1, int(available_height / rows))

    placements = []
    for index, file_path in enumerate(valid_paths):
        row = int(index / cols)
        col = index % cols
        fitted_width, fitted_height = _report_fit_dimensions(file_path, tile_width, tile_height)

        tile_x = col * (tile_width + gap)
        tile_y = row * (tile_height + gap)
        x_offset = tile_x + max(0, int((tile_width - fitted_width) / 2))
        y_offset = tile_y + max(0, int((tile_height - fitted_height) / 2))

        placements.append({
            'path': file_path,
            'anchor': _report_anchor_from_cell(cell_ref, fitted_width, fitted_height, x_offset, y_offset),
            'name': f'{label} {index + 1}',
        })
    return placements


# ---- Evidências ajustadas às células reais do template (SQE) ----
# A área de cada grupo é a célula/mesclagem do template; as imagens são ancoradas por célula
# (twoCellAnchor), então acompanham as linhas/colunas se a planilha for redimensionada.
_REPORT_MAX_DIGIT_PX = 7          # Calibri 11, fonte padrão do template
_REPORT_DEFAULT_COL_WIDTH = 8.43  # largura padrão do Excel quando a planilha não define
_REPORT_CELL_PADDING_PX = 4
_REPORT_TILE_GAP_PX = 6
_REPORT_IMAGE_MAX_SIDE_PX = 1600  # fotos de celular são reduzidas: a célula exibe ~100-400 px


def _report_column_px(ws, col: int) -> int:
    width, hidden = None, False
    for dim in ws.column_dimensions.values():
        low = dim.min or column_index_from_string(dim.index)
        high = dim.max or low
        if low <= col <= high:
            width = dim.width if dim.width else None
            hidden = bool(dim.hidden)
            break
    if hidden:
        return 0
    if not width:
        width = ws.sheet_format.defaultColWidth or _REPORT_DEFAULT_COL_WIDTH
    mdw = _REPORT_MAX_DIGIT_PX
    return int(((256 * float(width) + int(128 / mdw)) / 256) * mdw)


def _report_row_px(ws, row: int) -> int:
    dim = ws.row_dimensions.get(row)
    if dim is not None and dim.hidden:
        return 0
    height = dim.height if dim is not None and dim.height else (ws.sheet_format.defaultRowHeight or 15)
    return int(round(float(height) * 96 / 72))


def _report_cell_box(ws, cell_ref: str) -> dict:
    """Limites (base 1) e tamanhos em px da célula, ou da mesclagem que a contém."""
    column_letters, row_number = coordinate_from_string(cell_ref)
    col, row = column_index_from_string(column_letters), int(row_number)
    min_col, min_row, max_col, max_row = col, row, col, row
    for merged in ws.merged_cells.ranges:
        if merged.min_col <= col <= merged.max_col and merged.min_row <= row <= merged.max_row:
            min_col, min_row, max_col, max_row = merged.min_col, merged.min_row, merged.max_col, merged.max_row
            break
    return {
        'min_col': min_col, 'min_row': min_row,
        'col_px': [_report_column_px(ws, c) for c in range(min_col, max_col + 1)],
        'row_px': [_report_row_px(ws, r) for r in range(min_row, max_row + 1)],
        # Posição absoluta da caixa (para o a:xfrm, usado por alguns leitores além do Excel).
        'x0_px': sum(_report_column_px(ws, c) for c in range(1, min_col)),
        'y0_px': sum(_report_row_px(ws, r) for r in range(1, min_row)),
    }


def _report_prepare_image(path: str) -> dict | None:
    """Bytes da imagem já na orientação correta (EXIF) e reduzidos; tamanho em px coerente com os bytes."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in _REPORT_EXCEL_IMAGE_MIME_TYPES:
        return None
    try:
        from PIL import Image, ImageOps

        with Image.open(path) as source:
            # Fotos de celular costumam vir "deitadas" com a rotação só na tag EXIF Orientation.
            changed = source.getexif().get(0x0112, 1) not in (0, 1)
            image = ImageOps.exif_transpose(source) if changed else source
            if max(image.size) > _REPORT_IMAGE_MAX_SIDE_PX:
                image = image.copy()
                image.thumbnail((_REPORT_IMAGE_MAX_SIDE_PX, _REPORT_IMAGE_MAX_SIDE_PX))
                changed = True
            if not changed:
                with open(path, 'rb') as fh:
                    return {'data': fh.read(), 'ext': ext, 'size': image.size}
            out = BytesIO()
            if ext == '.png':
                image.save(out, format='PNG', optimize=True)
            else:
                image.convert('RGB').save(out, format='JPEG', quality=85, optimize=True)
            return {'data': out.getvalue(), 'ext': ext, 'size': image.size}
    except Exception:
        size = _report_read_image_size(path)
        if not size:
            return None
        with open(path, 'rb') as fh:
            return {'data': fh.read(), 'ext': ext, 'size': size}


def _report_grid_layout(sizes: list[tuple[int, int]], width: int, height: int, gap: int) -> tuple[int, int]:
    """Colunas x linhas que deixam as imagens (proporção preservada) com a maior área visível."""
    best, best_area = (1, len(sizes)), -1.0
    for cols in range(1, len(sizes) + 1):
        rows = math.ceil(len(sizes) / cols)
        tile_w = (width - gap * (cols - 1)) / cols
        tile_h = (height - gap * (rows - 1)) / rows
        if tile_w <= 0 or tile_h <= 0:
            continue
        area = sum((min(tile_w / w, tile_h / h) ** 2) * w * h for w, h in sizes)
        if area > best_area:
            best, best_area = (cols, rows), area
    return best


def _report_locate(px_list: list[int], start_index: int, value: float) -> tuple[int, int]:
    """Converte deslocamento em px dentro da caixa para (índice 0-based da linha/coluna, offset em px)."""
    remaining = max(0.0, value)
    for i, size in enumerate(px_list):
        if remaining < size or i == len(px_list) - 1:
            return start_index + i, int(round(min(remaining, size)))
        remaining -= size
    return start_index, 0


def _report_collect_cell_placements(ws, paths: list[str], cell_ref: str, label: str) -> list[dict]:
    images = []
    for path in paths or []:
        if path and os.path.isfile(path):
            prepared = _report_prepare_image(path)
            if prepared and prepared['size'][0] > 0 and prepared['size'][1] > 0:
                images.append((path, prepared))
    if not images:
        return []

    box = _report_cell_box(ws, cell_ref)
    pad, gap = _REPORT_CELL_PADDING_PX, _REPORT_TILE_GAP_PX
    inner_w = max(1, sum(box['col_px']) - 2 * pad)
    inner_h = max(1, sum(box['row_px']) - 2 * pad)
    cols, rows = _report_grid_layout([prepared['size'] for _path, prepared in images], inner_w, inner_h, gap)
    tile_w = (inner_w - gap * (cols - 1)) / cols
    tile_h = (inner_h - gap * (rows - 1)) / rows

    placements = []
    for index, (path, prepared) in enumerate(images):
        row, col = divmod(index, cols)
        in_row = min(cols, len(images) - row * cols)  # a última linha incompleta fica centralizada
        row_offset = (inner_w - (in_row * tile_w + gap * (in_row - 1))) / 2
        img_w, img_h = prepared['size']
        scale = min(tile_w / img_w, tile_h / img_h)
        width, height = max(1, int(img_w * scale)), max(1, int(img_h * scale))
        x = pad + row_offset + col * (tile_w + gap) + (tile_w - width) / 2
        y = pad + row * (tile_h + gap) + (tile_h - height) / 2
        from_col, from_col_off = _report_locate(box['col_px'], box['min_col'] - 1, x)
        from_row, from_row_off = _report_locate(box['row_px'], box['min_row'] - 1, y)
        to_col, to_col_off = _report_locate(box['col_px'], box['min_col'] - 1, x + width)
        to_row, to_row_off = _report_locate(box['row_px'], box['min_row'] - 1, y + height)
        placements.append({
            'path': path,
            'data': prepared['data'],
            'ext': prepared['ext'],
            'name': f'{label} {index + 1}',
            'two_cell': {
                'from': (from_col, from_col_off, from_row, from_row_off),
                'to': (to_col, to_col_off, to_row, to_row_off),
                'abs': (int(box['x0_px'] + x), int(box['y0_px'] + y), width, height),
            },
        })
    return placements


def _report_build_two_cell_anchor(anchor: dict, rel_id: str, pic_id: int, name: str) -> ET.Element:
    two = ET.Element(f'{{{_NS_XDR}}}twoCellAnchor')
    two.set('editAs', 'twoCell')  # move e redimensiona junto com as células
    for tag, (col, col_off, row, row_off) in (('from', anchor['from']), ('to', anchor['to'])):
        point = ET.SubElement(two, f'{{{_NS_XDR}}}{tag}')
        ET.SubElement(point, f'{{{_NS_XDR}}}col').text = str(col)
        ET.SubElement(point, f'{{{_NS_XDR}}}colOff').text = str(int(col_off * _EMU_PER_PIXEL))
        ET.SubElement(point, f'{{{_NS_XDR}}}row').text = str(row)
        ET.SubElement(point, f'{{{_NS_XDR}}}rowOff').text = str(int(row_off * _EMU_PER_PIXEL))

    pic = ET.SubElement(two, f'{{{_NS_XDR}}}pic')
    nv = ET.SubElement(pic, f'{{{_NS_XDR}}}nvPicPr')
    c_nv_pr = ET.SubElement(nv, f'{{{_NS_XDR}}}cNvPr')
    c_nv_pr.set('id', str(pic_id))
    c_nv_pr.set('name', name)
    pic_locks_parent = ET.SubElement(nv, f'{{{_NS_XDR}}}cNvPicPr')
    ET.SubElement(pic_locks_parent, f'{{{_NS_A}}}picLocks').set('noChangeAspect', '1')

    blip_fill = ET.SubElement(pic, f'{{{_NS_XDR}}}blipFill')
    blip = ET.SubElement(blip_fill, f'{{{_NS_A}}}blip')
    blip.set(f'{{{_NS_DOC_REL}}}embed', rel_id)
    stretch = ET.SubElement(blip_fill, f'{{{_NS_A}}}stretch')
    ET.SubElement(stretch, f'{{{_NS_A}}}fillRect')

    sp_pr = ET.SubElement(pic, f'{{{_NS_XDR}}}spPr')
    x, y, width, height = anchor['abs']
    xfrm = ET.SubElement(sp_pr, f'{{{_NS_A}}}xfrm')
    ET.SubElement(xfrm, f'{{{_NS_A}}}off', {'x': str(x * _EMU_PER_PIXEL), 'y': str(y * _EMU_PER_PIXEL)})
    ET.SubElement(xfrm, f'{{{_NS_A}}}ext', {'cx': str(width * _EMU_PER_PIXEL), 'cy': str(height * _EMU_PER_PIXEL)})
    prst = ET.SubElement(sp_pr, f'{{{_NS_A}}}prstGeom')
    prst.set('prst', 'rect')
    ET.SubElement(prst, f'{{{_NS_A}}}avLst')
    ET.SubElement(two, f'{{{_NS_XDR}}}clientData')
    return two


def _report_collect_image_placements(item: dict, ws=None) -> list[dict]:
    evidence_dir = _report_evidence_dir(item.get('bqr') or '', item.get('tipo_id') or '')
    if not evidence_dir:
        return []

    lote_paths = _report_image_paths_by_prefix(evidence_dir, ('lote', 'lt'))
    label_paths = _report_image_paths_by_prefix(evidence_dir, ('label', 'labels', 'lbl'))
    pecaok_paths = _report_image_paths_by_prefix(evidence_dir, ('pecaok', 'pcok'))
    pecang_paths = _report_image_paths_by_prefix(evidence_dir, ('pecang', 'pcng'))
    evidence_paths = _report_image_paths_by_prefix(evidence_dir, ('evidence', 'evidencia', 'evidencias', 'evd'))

    groups = (
        (lote_paths, 'C18', 'Lote'),
        (label_paths, 'C19', 'Etiqueta'),
        ([*pecaok_paths, *pecang_paths], 'E18', 'Peca'),
        (evidence_paths, 'E19', 'Evidencia'),
    )
    placements = []
    if ws is not None:
        for paths, cell_ref, label in groups:
            placements.extend(_report_collect_cell_placements(ws, paths, cell_ref, label))
        return placements
    # Sem a planilha (chamadas antigas): caixas fixas de antes.
    fixed_boxes = {'C18': (240, 170, 3), 'C19': (240, 170, 3), 'E18': (300, 170, 4), 'E19': (300, 170, 4)}
    for paths, cell_ref, label in groups:
        box_w, box_h, max_cols = fixed_boxes[cell_ref]
        placements.extend(_report_collect_grid_placements(paths, cell_ref, box_w, box_h, label, max_cols=max_cols))
    return placements


def _report_video_paths_by_prefix(folder: str, prefixes: tuple[str, ...]) -> list[str]:
    if not folder or not os.path.isdir(folder):
        return []
    prefix_set = {str(prefix or '').strip().lower() for prefix in prefixes if str(prefix or '').strip()}
    items = []
    for name in sorted(os.listdir(folder), key=str.lower):
        file_path = os.path.join(folder, name)
        if not os.path.isfile(file_path):
            continue
        stem = os.path.splitext(name)[0]
        prefix = stem.split('-', 1)[0].strip().lower()
        if prefix not in prefix_set:
            continue
        ext = os.path.splitext(name)[1].lower()
        mime_type = _REPORT_VIDEO_MIME_TYPES.get(ext, '')
        if not mime_type and not _report_detect_video_extension(file_path):
            continue
        items.append(file_path)
    return items


def _report_collect_video_paths(item: dict) -> list[str]:
    evidence_dir = _report_evidence_dir(item.get('bqr') or '', item.get('tipo_id') or '')
    if not evidence_dir:
        return []
    return _report_video_paths_by_prefix(
        evidence_dir,
        ('lote', 'lt', 'label', 'labels', 'lbl', 'pecaok', 'pcok', 'pecang', 'pcng', 'evidence', 'evidencia', 'evidencias', 'evd'),
    )


def _report_video_display_name(file_path: str) -> str:
    base_name = os.path.basename(file_path or '')
    if not base_name:
        return ''
    stem, ext = os.path.splitext(base_name)
    if ext:
        return base_name
    detected_ext = _report_detect_video_extension(file_path) or '.mp4'
    return f'{stem}{detected_ext}'


def _report_base_name(item: dict) -> str:
    bqr = (item.get('bqr') or '').replace('/', '-').replace('\\', '-')
    pn = (item.get('part_number') or '').replace('/', '-').replace('\\', '-')
    pn_eng = _get_part_name_eng_by_pn(item.get('part_number') or '') or ''
    safe_pn_eng = pn_eng.replace('/', '-').replace('\\', '-')
    raw_name = ' '.join([x for x in [bqr, pn, safe_pn_eng] if x])
    return (raw_name or f"ID{item.get('id')}").replace(' ', '_')


def _report_ensure_content_type(root: ET.Element, extension: str, mime_type: str) -> None:
    ext = extension.lstrip('.').lower()
    if not ext or not mime_type:
        return
    for node in root.findall(f'{{{_NS_CT}}}Default'):
        if (node.get('Extension') or '').lower() == ext:
            return
    node = ET.SubElement(root, f'{{{_NS_CT}}}Default')
    node.set('Extension', ext)
    node.set('ContentType', mime_type)


def _report_ensure_override(root: ET.Element, part_name: str, content_type: str) -> None:
    normalized_name = '/' + part_name.lstrip('/')
    for node in root.findall(f'{{{_NS_CT}}}Override'):
        if (node.get('PartName') or '') == normalized_name:
            return
    node = ET.SubElement(root, f'{{{_NS_CT}}}Override')
    node.set('PartName', normalized_name)
    node.set('ContentType', content_type)


def _report_insert_worksheet_child(sheet_root: ET.Element, element: ET.Element) -> None:
    blocked_after = {
        f'{{{_NS_MAIN}}}legacyDrawing',
        f'{{{_NS_MAIN}}}legacyDrawingHF',
        f'{{{_NS_MAIN}}}picture',
        f'{{{_NS_MAIN}}}oleObjects',
        f'{{{_NS_MAIN}}}controls',
        f'{{{_NS_MAIN}}}webPublishItems',
        f'{{{_NS_MAIN}}}tableParts',
        f'{{{_NS_MAIN}}}extLst',
    }
    for index, child in enumerate(list(sheet_root)):
        if child.tag in blocked_after:
            sheet_root.insert(index, element)
            return
    sheet_root.append(element)


def _report_inject_images_into_xlsx(xlsx_bytes: bytes, sheet_path: str, placements: list[dict]) -> bytes:
    if not placements or not sheet_path:
        return xlsx_bytes

    original = zipfile.ZipFile(BytesIO(xlsx_bytes), 'r')
    names = original.namelist()
    sheet_rels_path = posixpath.join(posixpath.dirname(sheet_path), '_rels', posixpath.basename(sheet_path) + '.rels')
    content_types_root = ET.fromstring(original.read('[Content_Types].xml'))
    sheet_root = ET.fromstring(original.read(sheet_path))

    if sheet_rels_path in names:
        sheet_rels_root = ET.fromstring(original.read(sheet_rels_path))
    else:
        sheet_rels_root = ET.Element(f'{{{_NS_REL}}}Relationships')

    drawing_rel = None
    for rel in sheet_rels_root.findall(f'{{{_NS_REL}}}Relationship'):
        if (rel.get('Type') or '') == 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing':
            drawing_rel = rel
            break

    if drawing_rel is not None:
        drawing_path = _report_resolve_target(sheet_path, drawing_rel.get('Target') or '')
    else:
        next_drawing = _report_next_index(names, 'xl/drawings/drawing', '.xml')
        drawing_path = f'xl/drawings/drawing{next_drawing}.xml'
        drawing_rel = ET.SubElement(sheet_rels_root, f'{{{_NS_REL}}}Relationship')
        drawing_rel.set('Id', _report_next_rel_id(sheet_rels_root))
        drawing_rel.set('Type', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing')
        drawing_rel.set('Target', posixpath.relpath(drawing_path, posixpath.dirname(sheet_path)))
        drawing_el = ET.SubElement(sheet_root, f'{{{_NS_MAIN}}}drawing')
        drawing_el.set(f'{{{_NS_DOC_REL}}}id', drawing_rel.get('Id'))
        sheet_root.remove(drawing_el)
        _report_insert_worksheet_child(sheet_root, drawing_el)

    drawing_rels_path = posixpath.join(posixpath.dirname(drawing_path), '_rels', posixpath.basename(drawing_path) + '.rels')
    if drawing_path in names:
        drawing_root = ET.fromstring(original.read(drawing_path))
    else:
        drawing_root = ET.Element(f'{{{_NS_XDR}}}wsDr')
    if drawing_rels_path in names:
        drawing_rels_root = ET.fromstring(original.read(drawing_rels_path))
    else:
        drawing_rels_root = ET.Element(f'{{{_NS_REL}}}Relationships')

    media_index = _report_next_index(names, 'xl/media/image')
    pic_ids = []
    for node in drawing_root.findall(f'.//{{{_NS_XDR}}}cNvPr'):
        try:
            pic_ids.append(int(node.get('id') or '0'))
        except Exception:
            continue
    next_pic_id = (max(pic_ids) + 1) if pic_ids else 1

    new_binary_files: dict[str, bytes] = {}
    for placement in placements:
        file_path = placement.get('path') or ''
        data = placement.get('data')
        if data is None and (not file_path or not os.path.isfile(file_path)):
            continue
        ext = placement.get('ext') or os.path.splitext(file_path)[1].lower() or '.png'
        mime_type = _REPORT_EXCEL_IMAGE_MIME_TYPES.get(ext, '')
        if not mime_type:
            continue
        media_name = f'xl/media/image{media_index}{ext}'
        media_index += 1
        if data is None:
            with open(file_path, 'rb') as fh:
                data = fh.read()
        new_binary_files[media_name] = data

        rel_id = _report_next_rel_id(drawing_rels_root)
        rel = ET.SubElement(drawing_rels_root, f'{{{_NS_REL}}}Relationship')
        rel.set('Id', rel_id)
        rel.set('Type', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image')
        rel.set('Target', posixpath.relpath(media_name, posixpath.dirname(drawing_path)))

        name = placement.get('name') or f'Image {next_pic_id}'
        if placement.get('two_cell'):
            anchor = _report_build_two_cell_anchor(placement['two_cell'], rel_id, next_pic_id, name)
        else:
            anchor = _report_build_one_cell_anchor(placement['anchor'], rel_id, next_pic_id, name)
        drawing_root.append(anchor)
        next_pic_id += 1

        _report_ensure_content_type(content_types_root, ext, mime_type)

    if not new_binary_files:
        return xlsx_bytes

    _report_ensure_override(content_types_root, drawing_path, 'application/vnd.openxmlformats-officedocument.drawing+xml')

    updated_xml = {
        '[Content_Types].xml': ET.tostring(content_types_root, encoding='utf-8', xml_declaration=True),
        sheet_path: ET.tostring(sheet_root, encoding='utf-8', xml_declaration=True),
        sheet_rels_path: ET.tostring(sheet_rels_root, encoding='utf-8', xml_declaration=True),
        drawing_path: ET.tostring(drawing_root, encoding='utf-8', xml_declaration=True),
        drawing_rels_path: ET.tostring(drawing_rels_root, encoding='utf-8', xml_declaration=True),
    }

    out_buf = BytesIO()
    with zipfile.ZipFile(out_buf, 'w', compression=zipfile.ZIP_DEFLATED) as out_zip:
        for info in original.infolist():
            if info.filename in updated_xml:
                out_zip.writestr(info.filename, updated_xml[info.filename])
            else:
                out_zip.writestr(info, original.read(info.filename))
        for file_name, data in updated_xml.items():
            if file_name not in names:
                out_zip.writestr(file_name, data)
        for file_name, data in new_binary_files.items():
            out_zip.writestr(file_name, data)
    return out_buf.getvalue()


def _report_build_videos_zip(video_paths: list[str]) -> bytes:
    if not video_paths:
        return b''

    valid_videos: list[tuple[str, str, str]] = []
    for file_path in video_paths:
        if not file_path or not os.path.isfile(file_path):
            continue
        ext = os.path.splitext(file_path)[1].lower()
        mime_type = _REPORT_VIDEO_MIME_TYPES.get(ext, '')
        if not mime_type:
            detected_ext = _report_detect_video_extension(file_path)
            if detected_ext:
                ext = detected_ext
                mime_type = _REPORT_VIDEO_MIME_TYPES.get(ext, '')
        if not mime_type:
            continue
        valid_videos.append((file_path, ext, _report_video_display_name(file_path)))

    if not valid_videos:
        return b''

    videos_zip = BytesIO()
    # Video files are already compressed; store without deflate to speed up response.
    with zipfile.ZipFile(videos_zip, 'w', compression=zipfile.ZIP_STORED) as zipped_videos:
        used_names: dict[str, int] = {}
        for file_path, _ext, display_name in valid_videos:
            arc_name = display_name or os.path.basename(file_path)
            count = used_names.get(arc_name, 0) + 1
            used_names[arc_name] = count
            if count > 1:
                stem, ext = os.path.splitext(arc_name)
                arc_name = f'{stem}_{count}{ext}'
            zipped_videos.write(file_path, arcname=arc_name)
    return videos_zip.getvalue()


def _report_embed_zip_in_xlsx_package(xlsx_bytes: bytes, zip_payload: bytes, zip_name: str) -> bytes:
    if not xlsx_bytes or not zip_payload:
        return xlsx_bytes

    with zipfile.ZipFile(BytesIO(xlsx_bytes), 'r') as original:
        names = original.namelist()
        content_types_root = ET.fromstring(original.read('[Content_Types].xml'))

        _report_ensure_content_type(content_types_root, '.zip', 'application/zip')
        embedding_path = f'xl/embeddings/{zip_name}'

        updated_xml = {
            '[Content_Types].xml': ET.tostring(content_types_root, encoding='utf-8', xml_declaration=True),
        }

        out_buf = BytesIO()
        with zipfile.ZipFile(out_buf, 'w', compression=zipfile.ZIP_DEFLATED) as out_zip:
            for info in original.infolist():
                if info.filename in updated_xml:
                    out_zip.writestr(info.filename, updated_xml[info.filename])
                elif info.filename == embedding_path:
                    continue
                else:
                    out_zip.writestr(info, original.read(info.filename))
            for file_name, data in updated_xml.items():
                if file_name not in names:
                    out_zip.writestr(file_name, data)
            out_zip.writestr(embedding_path, zip_payload)
    return out_buf.getvalue()


def _report_embed_zip_object_in_cell_via_excel(
    xlsx_bytes: bytes,
    zip_payload: bytes,
    zip_name: str,
    cell_ref: str = 'C21',
    sheet_name: str = '',
) -> bytes | None:
    if not xlsx_bytes or not zip_payload:
        return None

    try:
        with tempfile.TemporaryDirectory(prefix='qapp_rel_obj_') as tmpdir:
            workbook_path = os.path.join(tmpdir, 'report.xlsx')
            zip_path = os.path.join(tmpdir, zip_name)
            script_path = os.path.join(tmpdir, 'embed_object.ps1')

            with open(workbook_path, 'wb') as fh:
                fh.write(xlsx_bytes)
            with open(zip_path, 'wb') as fh:
                fh.write(zip_payload)

            script = r'''
param(
    [string]$WorkbookPath,
    [string]$ZipPath,
    [string]$CellRef,
    [string]$IconLabel,
    [string]$SheetName
)
$ErrorActionPreference = 'Stop'
$excel = $null
$wb = $null
$ws = $null

function Invoke-Retry {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Action,
        [int]$Attempts = 12,
        [int]$DelayMs = 200
    )
    for ($i = 1; $i -le $Attempts; $i++) {
        try {
            return & $Action
        } catch {
            $msg = [string]$_.Exception.Message
            if ($msg -notmatch 'RPC_E_CALL_REJECTED|A chamada foi rejeitada') {
                throw
            }
            Start-Sleep -Milliseconds ($DelayMs * $i)
        }
    }
    throw 'Excel COM call failed after retries.'
}

try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.ScreenUpdating = $false
    $excel.EnableEvents = $false

    $wb = Invoke-Retry { $excel.Workbooks.Open($WorkbookPath) }
    if ([string]::IsNullOrWhiteSpace($SheetName)) {
        $ws = $wb.Worksheets.Item(1)
    } else {
        $ws = $wb.Worksheets.Item($SheetName)
    }
    $range = $ws.Range($CellRef)

    foreach ($obj in @($ws.OLEObjects())) {
        try {
            if ([Math]::Abs([double]$obj.Left - [double]$range.Left) -lt 1 -and [Math]::Abs([double]$obj.Top - [double]$range.Top) -lt 1) {
                $obj.Delete()
            }
        } catch {
        }
    }

    Invoke-Retry { $ws.Shapes.AddOLEObject('', $ZipPath, $false, $true, $null, 0, $IconLabel, $range.Left, $range.Top, 130, 20) | Out-Null }
    Invoke-Retry { $wb.Save() | Out-Null }
}
finally {
    if ($wb -ne $null) {
        try {
            Invoke-Retry { $wb.Close($true) | Out-Null }
        } catch {
        }
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wb)
    }
    if ($ws -ne $null) {
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($ws)
    }
    if ($excel -ne $null) {
        $excel.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
'''
            with open(script_path, 'w', encoding='utf-8') as fh:
                fh.write(script)

            result = subprocess.run(
                [
                    'powershell',
                    '-NoProfile',
                    '-ExecutionPolicy', 'Bypass',
                    '-File', script_path,
                    '-WorkbookPath', workbook_path,
                    '-ZipPath', zip_path,
                    '-CellRef', cell_ref,
                    '-IconLabel', zip_name,
                    '-SheetName', sheet_name,
                ],
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
            if not os.path.isfile(workbook_path):
                return None
            with open(workbook_path, 'rb') as fh:
                workbook_bytes = fh.read()
            if not workbook_bytes:
                return None
            return workbook_bytes
    except Exception:
        return None


def _report_embed_videos_in_xlsx(xlsx_bytes: bytes, video_paths: list[str]) -> bytes:
    zip_payload = _report_build_videos_zip(video_paths)
    if not zip_payload:
        return xlsx_bytes

    base_with_zip = _report_embed_zip_in_xlsx_package(xlsx_bytes, zip_payload, _REPORT_EMBEDDED_VIDEOS_ZIP_NAME)
    with_object = _report_embed_zip_object_in_cell_via_excel(
        base_with_zip,
        zip_payload,
        _REPORT_EMBEDDED_VIDEOS_ZIP_NAME,
        cell_ref='C21',
        sheet_name='QA Report',
    )
    if with_object:
        return with_object
    return base_with_zip


@bp.get('/sqe/administrativo/relatorios/<int:rid>/videos-zip')
@login_required
def sq_relatorio_download_videos_zip(rid: int):
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM id_ckd WHERE id=?", (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID not found'}), 404
        item = dict(row)
    finally:
        conn.close()

    if str(item.get('status_registro') or '').strip().upper() == 'CANCELADO':
        return jsonify({'ok': False, 'error': 'Nao e permitido baixar videos para ID cancelado.'}), 409

    video_paths = _report_collect_video_paths(item)
    videos_zip_payload = _report_build_videos_zip(video_paths)
    if not videos_zip_payload:
        return jsonify({'ok': False, 'error': 'Nenhuma evidencia de video encontrada para este ID.'}), 404

    base_name = _report_base_name(item)
    out_buf = BytesIO(videos_zip_payload)
    out_buf.seek(0)
    return send_file(
        out_buf,
        as_attachment=True,
        download_name=f'{base_name}_videos.zip',
        mimetype='application/zip',
    )


@bp.post('/sqe/administrativo/relatorios/<int:rid>/xlsx')
@login_required
def sq_relatorio_generate_xlsx(rid: int):
    """Gera um XLSX com os dados do ID e retorna para download.
    Imagens e vídeos de evidência são incorporados ao arquivo XLSX.
    """
    payload = request.get_json(silent=True) or {}
    report_type = payload.get('tipoRelatorio') or 'TECHNICAL REPORT'
    recipient = payload.get('destinatario') or ''
    notes = payload.get('observacoes') or ''

    # Carrega registro de id_ckd
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM id_ckd WHERE id=?", (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID not found'}), 404
        item = dict(row)
    finally:
        conn.close()

    if str(item.get('status_registro') or '').strip().upper() == 'CANCELADO':
        return jsonify({'ok': False, 'error': 'Nao e permitido gerar relatorio para ID cancelado.'}), 409

    item_out = dict(item)
    if 'data' in item_out:
        item_out['data'] = _fmt_date_en(item_out.get('data'))

    # Ordem e grupos principais para saída
    order = [
        'id','bqr','data','colaborador',
        'marca','modelo','part_number','part_name','qtde',
        'lote','lote_case',
        'tipo_id',
        'grupo_falha','modo_falha','descricao_problema','diferenca_okng','impacto','contencao','reparo',
        'teste_aba','resultado_aba'
    ]

    # Cria workbook a partir do template
    wb = None
    tpl = _find_template_path()
    if tpl:
        try:
            keep_vba = tpl.lower().endswith('.xlsm')
            wb = load_workbook(tpl, keep_vba=keep_vba, data_only=False)
        except Exception:
            wb = None
    if wb is None:
        wb = Workbook()
    def _norm(s: str) -> str:
        return unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii').lower().strip()
    ws = None
    try:
        for sname in getattr(wb, 'sheetnames', []):
            n = _norm(sname)
            if ('relatorio' in n) or ('report' in n):
                ws = wb[sname]
                break
    except Exception:
        ws = None
    ws = ws or wb.active
    if not ws.title:
        ws.title = 'Report'

    # Cabeçalho (apenas set de data atual em célula de apoio se existir necessidade)
    now = brasilia_timestamp()[:-3]

    # Dados do ID
    card_desc = (payload.get('descricao_problema') or '').strip()
    card_dif = (payload.get('diferenca_okng') or '').strip()
    card_aba = (payload.get('resultado_aba') or '').strip()
    if card_desc:
        item_out['descricao_problema'] = card_desc
    if card_dif:
        item_out['diferenca_okng'] = card_dif
    if card_aba:
        item_out['resultado_aba'] = card_aba

    TRANSLATE_FIELDS = [
        'tipo_id', 'marca', 'modelo', 'part_name', 'grupo_falha', 'modo_falha',
        'descricao_problema', 'diferenca_okng', 'impacto', 'contencao', 'reparo',
        'origem', 'local_problema', 'predio', 'resultado_aba'
    ]
    texts = []
    fields_idx = []
    for k in TRANSLATE_FIELDS:
        v = item_out.get(k)
        if v is None or str(v).strip() == '':
            continue
        texts.append(str(v))
        fields_idx.append(k)
    if texts:
        translated = _translate_batch_or_original(texts, source='auto', target='en')
        for k, tv in zip(fields_idx, translated):
            item_out[k] = tv

    # Preenchimento em células específicas
    # Base values
    marca = item_out.get('marca') or ''
    tipo_original = item.get('tipo_id') or report_type or item_out.get('tipo_id') or ''
    tipo = (item_out.get('tipo_id') or '').strip().upper()
    bqr = item_out.get('bqr') or ''
    pn = item_out.get('part_number') or ''
    modelo = item_out.get('modelo') or ''
    data_reg = item_out.get('data') or ''
    lote = item_out.get('lote') or ''
    lote_case = item_out.get('lote_case') or ''
    qtde = item_out.get('qtde') or ''
    local_prob = item_out.get('local_problema') or ''
    predio_pt = item_out.get('predio') or ''
    impacto = item_out.get('impacto') or ''
    contencao = item_out.get('contencao') or ''
    reparo = item_out.get('reparo') or ''
    modo_falha_pt = item_out.get('modo_falha') or ''
    # User-edited
    desc_user = item_out.get('descricao_problema') or ''
    dif_user = item_out.get('diferenca_okng') or ''
    aba_user = item_out.get('resultado_aba') or ''

    # traduções e ajustes para inglês
    pn_eng = _get_part_name_eng_by_pn(pn) or ''
    part_name_header = pn_eng or item.get('part_name') or item_out.get('part_name') or ''
    user_profile = _get_logged_user_profile()
    user_nome = (user_profile.get('nome') or '').strip()
    user_cargo = (user_profile.get('cargo') or '').strip()
    cargo_en = _get_user_cargo_en() or user_cargo
    local_en = str(item_out.get('local_problema') or local_prob or '')
    predio_en = str(item_out.get('predio') or predio_pt or '')
    modo_en = str(item_out.get('modo_falha') or modo_falha_pt or '')
    impacto_en = str(item_out.get('impacto') or impacto or '')
    contencao_en = str(item_out.get('contencao') or contencao or '')
    reparo_en = str(item_out.get('reparo') or reparo or '')
    def _set(ref: str, val):
        try:
            ws[ref] = val
        except Exception:
            return

    # Celulas específicas
    _set('B2', _report_concat_header(bqr, pn, part_name_header))
    _set('B3', marca)
    _set('C3', 'QUALITY REPORT - CLAIM' if _is_reposicao_report(tipo_original) else ('QUALITY REPORT - IMPROVEMENT' if _is_melhoria_report(tipo_original) else ''))
    _set('G4', bqr)
    _set('C5', pn)
    _set('C6', pn_eng)
    _set('C7', modelo)
    _set('G5', _fmt_date_ddmmyyyy(data_reg) or data_reg)
    _set('G6', brasilia_date_br())
    _set('E5', lote)
    _set('E6', lote_case)
    try:
        _set('E7', int(qtde) if str(qtde).isdigit() else qtde)
    except Exception:
        _set('E7', qtde)
    _set('E8', 'INSPECTOR')
    _set('E9', predio_en)
    _set('E10', local_en)
    _set('E11', desc_user)
    _set('E12', (pn_eng or '').strip() + (' ' if pn_eng and modo_en else '') + (modo_en or ''))
    _set('E13', dif_user)
    _set('E14', impacto_en)
    _set('E15', aba_user)
    _set('E16', contencao_en)
    _set('E17', reparo_en)

    if _is_reposicao_report(tipo_original):
        _set('C23', 'FULL PART REQUEST')
    elif _is_melhoria_report(tipo_original):
        _set('C23', '8D CONTAINING ROOT CAUSE, CONTAINING ACTIONS, DEFINITIVE ACTIONS AND BREAKPOINT BATCH')
    else:
        _set('C23', '')
    _set('G26', cargo_en)
    _set('G27', user_nome)


    video_paths = _report_collect_video_paths(item)
    placements = _report_collect_image_placements(item, ws)

    buf = BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()
    sheet_path = str(getattr(ws, 'path', '') or '').lstrip('/')
    xlsx_bytes = _report_inject_images_into_xlsx(xlsx_bytes, sheet_path, placements)
    _mark_relatorio_generated(rid)

    base_name = _report_base_name(item)
    xlsx_name = f'{base_name}.xlsx'

    out_buf = BytesIO(xlsx_bytes)
    out_buf.seek(0)
    response = send_file(
        out_buf,
        as_attachment=True,
        download_name=xlsx_name,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    has_videos = bool(video_paths)
    response.headers['X-Has-Videos'] = '1' if has_videos else '0'
    if has_videos:
        response.headers['X-Videos-Download-Url'] = url_for('main.sq_relatorio_download_videos_zip', rid=rid)
    return response
