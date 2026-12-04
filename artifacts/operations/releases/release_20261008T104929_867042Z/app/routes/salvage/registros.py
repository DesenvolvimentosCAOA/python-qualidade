from __future__ import annotations

from io import BytesIO
import logging
import os
import re
from uuid import uuid4

from flask import abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
try:
    from pillow_heif import register_heif_opener
except (ImportError, OSError):
    register_heif_opener = None
else:
    register_heif_opener()
from werkzeug.exceptions import HTTPException

from app.db_sqlite import SALVAGE_COLUMNS, get_conn, init_salvage
from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.routes.banco_dados.job_carros_model import get_job_process_availability
from app.timezone_utils import brasilia_now


PHOTO_DIR = r'D:\Salvage\Registros de Peças'
logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ID_PATTERN = re.compile(r'^SVG-\d{4}_[0-9]{2}$')
LEGACY_BQR_PATTERN = re.compile(r'^[A-Z0-9][A-Z0-9_-]{0,79}$')
ORIGIN_BUILDINGS = (
    'BODY SHOP', 'PAINT SHOP', 'TRIM SHOP', 'SMALL PARTS', 'FAI',
    'PDI', 'WH01', 'WH180', 'PRÉDIO 11', 'DOWON', 'RG LOG',
)
PART_STATUSES = ('Reparo', 'Refugo', 'Improcedente')
IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'BMP', 'GIF', 'TIFF', 'HEIF'}
MAX_IMAGE_DIMENSION = 2200


def _photo_dir() -> str:
    return os.environ.get('QAPP_SALVAGE_PHOTO_DIR') or PHOTO_DIR


def _stored_photo_path(record: dict, filename: str) -> str | None:
    base = _photo_dir()
    bqr = str(record.get('bqr') or '').strip().upper()
    locations = [record['id_svg']]
    if bqr and LEGACY_BQR_PATTERN.fullmatch(bqr):
        locations.append(bqr)
    locations.append('')
    for folder in locations:
        path = os.path.join(base, folder, filename) if folder else os.path.join(base, filename)
        if os.path.isfile(path):
            return path
    return None


def _available_versions() -> list[dict]:
    versions = []
    for brand in get_job_process_availability().get('brands', []):
        if not brand.get('enabled'):
            continue
        for car in brand.get('cars', []):
            if not car.get('enabled'):
                continue
            for version in car.get('versions', []):
                if version.get('enabled'):
                    versions.append({
                        'marca': brand['key'],
                        'marca_label': brand['label'],
                        'carro': car['label'],
                        'versao': version['versao'],
                        'table_name': version['table_name'],
                        'status_label': version.get('status_label', ''),
                    })
    return versions


def _job_part(table_name: str, part_number: str) -> dict | None:
    if not re.fullmatch(r'[A-Za-z0-9_-]+', table_name):
        return None
    conn = get_conn('banco_dados')
    try:
        row = conn.execute(
            f'SELECT part_number, part_name FROM "{table_name}" '
            'WHERE UPPER(TRIM(part_number)) = UPPER(TRIM(?)) LIMIT 1',
            (part_number,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _validated_image(upload) -> tuple[bytes, str]:
    if not upload or not upload.filename:
        raise ValueError('Envie as fotos da etiqueta e da peça.')
    content = upload.stream.read(MAX_IMAGE_BYTES + 1)
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise ValueError('Cada foto deve ter até 10 MB.')
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in IMAGE_FORMATS:
                raise ValueError('Formato de imagem não suportado. Use JPG, PNG, WEBP ou HEIC.')
            image.seek(0)
            image.load()
            oriented = ImageOps.exif_transpose(image)
            oriented.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)
            if oriented.mode != 'RGB':
                rgba = oriented.convert('RGBA')
                rgb = Image.new('RGB', rgba.size, 'white')
                rgb.paste(rgba, mask=rgba.getchannel('A'))
            else:
                rgb = oriented
            output = BytesIO()
            rgb.save(output, format='JPEG', quality=78, optimize=True)
            return output.getvalue(), '.jpg'
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError('Não foi possível ler a foto. Use uma imagem JPG, PNG, WEBP ou HEIC válida.') from exc


def _next_id(cur, year: int) -> str:
    yy = year % 100
    for row in cur.execute(
        'SELECT numero FROM bd_svg_reusable_ids WHERE ano = ? ORDER BY liberado_em, numero',
        (year,),
    ).fetchall():
        candidate = f'SVG-{int(row[0]):04d}_{yy:02d}'
        occupied = any(cur.execute(
            f'SELECT 1 FROM "{table_name}" WHERE id_svg = ? LIMIT 1', (candidate,)
        ).fetchone() for table_name in ('bd_svg_registros', 'bd_svg_arquivo'))
        cur.execute(
            'DELETE FROM bd_svg_reusable_ids WHERE ano = ? AND numero = ?',
            (year, row[0]),
        )
        if not occupied:
            return candidate
    greatest = 0
    for table_name in ('bd_svg_registros', 'bd_svg_arquivo'):
        rows = cur.execute(
            f'SELECT id_svg FROM "{table_name}" WHERE id_svg LIKE ?',
            (f'SVG-%_{yy:02d}',),
        ).fetchall()
        for row in rows:
            match = re.fullmatch(rf'SVG-(\d{{4}})_{yy:02d}', row[0] or '')
            if match:
                greatest = max(greatest, int(match.group(1)))
    sequence = cur.execute(
        'SELECT ultimo_numero FROM bd_svg_sequence WHERE ano = ?', (year,)
    ).fetchone()
    next_number = max(greatest, int(sequence[0]) if sequence else 0) + 1
    if next_number > 9999:
        raise ValueError('A sequência anual de IDs Salvage está esgotada.')
    cur.execute(
        'INSERT INTO bd_svg_sequence (ano, ultimo_numero) VALUES (?, ?) '
        'ON CONFLICT(ano) DO UPDATE SET ultimo_numero = excluded.ultimo_numero',
        (year, next_number),
    )
    return f'SVG-{next_number:04d}_{yy:02d}'


def _find_record(conn, record_id: str) -> dict | None:
    for table_name in ('bd_svg_registros', 'bd_svg_arquivo'):
        row = conn.execute(
            f'SELECT * FROM "{table_name}" WHERE id_svg = ? LIMIT 1', (record_id,)
        ).fetchone()
        if row:
            return {**dict(row), 'arquivado': table_name == 'bd_svg_arquivo'}
    return None


def _display_date(value: str | None) -> str:
    raw = str(value or '').strip()
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})', raw)
    return f'{match[3]}/{match[2]}/{match[1]}' if match else raw or '—'


def _creation_error(message: str):
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'ok': False, 'error': message}), 400
    flash(message, 'error')
    return redirect(url_for('main.salvage_registros_ids', modo='registrar'))


@bp.get('/salvage/registros/ids')
@login_required
def salvage_registros_ids():
    init_salvage()
    mode = request.args.get('modo', 'inicio')
    if mode not in {'inicio', 'registrar', 'acompanhar', 'cancelar'}:
        mode = 'inicio'
    query = request.args.get('q', '').strip()[:100]
    page = max(1, min(request.args.get('page', 1, type=int), 10000))
    records = []
    total = 0
    selected = None
    if mode in {'acompanhar', 'cancelar'}:
        conn = get_conn('salvage')
        try:
            tables = ('bd_svg_registros', 'bd_svg_arquivo') if mode == 'acompanhar' else ('bd_svg_registros',)
            union = ' UNION ALL '.join(
                f'SELECT id_svg, part_numer, Part_name, carro, modelo, data, quantidade, '
                f'"status_peça" AS status_peca, defeito, {1 if table == "bd_svg_arquivo" else 0} AS arquivado '
                f'FROM "{table}"'
                for table in tables
            )
            filter_sql = ' WHERE id_svg LIKE ? OR part_numer LIKE ? OR Part_name LIKE ?' if query else ''
            params = (f'%{query}%',) * 3 if query else ()
            total = conn.execute(f'SELECT COUNT(*) FROM ({union}){filter_sql}', params).fetchone()[0]
            records = [dict(row) for row in conn.execute(
                f'SELECT * FROM ({union}){filter_sql} ORDER BY data DESC, id_svg DESC LIMIT 25 OFFSET ?',
                (*params, (page - 1) * 25),
            ).fetchall()]
            record_id = request.args.get('view', '')
            if mode == 'acompanhar' and ID_PATTERN.fullmatch(record_id):
                selected = _find_record(conn, record_id)
        finally:
            conn.close()
    return render_template(
        'salvage/registros_ids.html', system_name='salvage', mode=mode,
        records=records, total=total, page=page, query=query, selected=selected,
        origin_buildings=ORIGIN_BUILDINGS, part_statuses=PART_STATUSES,
        can_delete=bool(get_profile_and_permissions()[0].get('is_admin')),
        display_date=_display_date,
    )


@bp.get('/salvage/registros/ids/catalogo')
@login_required
def salvage_registros_catalogo():
    return jsonify({'ok': True, 'versions': _available_versions()})


@bp.get('/salvage/registros/ids/pecas')
@login_required
def salvage_registros_pecas():
    table_name = request.args.get('table', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', table_name) or table_name not in {
        item['table_name'] for item in _available_versions()
    }:
        return jsonify({'ok': False, 'error': 'Versão indisponível.'}), 400
    query = request.args.get('q', '').strip()[:80]
    conn = get_conn('banco_dados')
    try:
        rows = conn.execute(
            f"SELECT part_number, MAX(COALESCE(part_name, '')) AS part_name "
            f"FROM \"{table_name}\" WHERE TRIM(COALESCE(part_number, '')) != '' "
            'AND (part_number LIKE ? OR part_name LIKE ?) '
            'GROUP BY UPPER(TRIM(part_number)) ORDER BY part_number LIMIT 60',
            (f'%{query}%', f'%{query}%'),
        ).fetchall()
        return jsonify({'ok': True, 'items': [dict(row) for row in rows]})
    finally:
        conn.close()


@bp.post('/salvage/registros/ids/criar')
@login_required
def salvage_registros_criar():
    table_name = request.form.get('table_name', '')
    version = next((item for item in _available_versions() if item['table_name'] == table_name), None)
    part_number = request.form.get('part_number', '').strip()
    part = _job_part(table_name, part_number) if version and part_number else None
    predio = request.form.get('predio_origem', '').strip()
    status = request.form.get('status_peca', '').strip()
    defeito = request.form.get('defeito', '').strip()[:2000]
    try:
        quantity = int(request.form.get('quantidade', '0'))
    except ValueError:
        quantity = 0
    if (not version or not part or predio not in ORIGIN_BUILDINGS
            or status not in PART_STATUSES
            or not defeito or quantity < 1):
        return _creation_error('Confira a peça, o prédio, o status, a quantidade e o defeito.')
    try:
        label_image, label_ext = _validated_image(request.files.get('foto_etiqueta'))
        part_image, part_ext = _validated_image(request.files.get('foto_peca'))
    except ValueError as exc:
        return _creation_error(str(exc))

    init_salvage()
    conn = get_conn('salvage')
    saved_paths = []
    try:
        conn.execute('BEGIN IMMEDIATE')
        now = brasilia_now()
        record_id = _next_id(conn.cursor(), now.year)
        filename_label = f'{record_id}etiqueta{label_ext}'
        filename_part = f'{record_id}peça{part_ext}'
        directory = os.path.join(_photo_dir(), record_id)
        os.makedirs(directory, exist_ok=True)
        for filename, content in ((filename_label, label_image), (filename_part, part_image)):
            path = os.path.join(directory, filename)
            with open(path, 'xb') as output:
                saved_paths.append(path)
                output.write(content)
        conn.execute(
            'INSERT INTO bd_svg_registros '
            '(id_svg, part_numer, Part_name, predio_origem, modelo, data, quantidade, '
            'defeito, "status_peça", marca, carro, versao, foto_etiqueta, foto_peca, created_by) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (record_id, part['part_number'], part['part_name'], predio,
             version['versao'], now.isoformat(timespec='seconds'), quantity,
             defeito, status, version['marca_label'], version['carro'],
             version['versao'], filename_label, filename_part,
             session.get('username', '')),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        for path in saved_paths:
            try:
                os.remove(path)
            except OSError:
                pass
        logger.exception('Falha ao registrar ID de Salvage')
        return _creation_error('Não foi possível registrar o ID. Tente novamente ou contate o suporte.')
    finally:
        conn.close()
    destination = url_for('main.salvage_registros_ids', modo='acompanhar', view=record_id)
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'ok': True, 'id': record_id, 'redirect': destination})
    flash(f'{record_id} registrado com sucesso.', 'success')
    return redirect(destination)




@bp.post('/salvage/registros/ids/<record_id>/cancelar')
@login_required
def salvage_registros_cancelar(record_id: str):
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    init_salvage()
    conn = get_conn('salvage')
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT 1 FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            abort(404)
        columns = ', '.join(f'"{name}"' for name in SALVAGE_COLUMNS)
        conn.execute(
            f'INSERT INTO bd_svg_arquivo ({columns}) '
            f'SELECT {columns} FROM bd_svg_registros WHERE id_svg = ?',
            (record_id,),
        )
        conn.execute(
            'UPDATE bd_svg_arquivo SET "status_peça" = ?, cancelado_em = ?, cancelado_por = ? '
            'WHERE id_svg = ?',
            ('Cancelado', brasilia_now().isoformat(timespec='seconds'),
             session.get('username', ''), record_id),
        )
        conn.execute('DELETE FROM bd_svg_registros WHERE id_svg = ?', (record_id,))
        conn.commit()
    finally:
        conn.close()
    flash(f'{record_id} cancelado e preservado no arquivo.', 'success')
    return redirect(url_for('main.salvage_registros_ids', modo='acompanhar', view=record_id))


@bp.post('/salvage/registros/ids/<record_id>/excluir')
@login_required
def salvage_registros_excluir(record_id: str):
    if not get_profile_and_permissions()[0].get('is_admin'):
        abort(403)
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)

    init_salvage()
    conn = get_conn('salvage')
    staged = []
    committed = False
    try:
        conn.execute('BEGIN IMMEDIATE')
        record = _find_record(conn, record_id)
        if not record:
            abort(404)
        for filename in (record.get('foto_etiqueta'), record.get('foto_peca')):
            if not filename:
                continue
            if os.path.basename(filename) != filename or not filename.startswith(record_id):
                raise ValueError('Nome de foto inválido para este ID.')
            source = _stored_photo_path(record, filename)
            if source:
                target = os.path.join(_photo_dir(), f'.excluido-{uuid4().hex}-{filename}')
                os.rename(source, target)
                staged.append((source, target))
        table_name = 'bd_svg_arquivo' if record['arquivado'] else 'bd_svg_registros'
        conn.execute(f'DELETE FROM "{table_name}" WHERE id_svg = ?', (record_id,))
        year = 2000 + int(record_id[-2:])
        number = int(record_id[4:8])
        conn.execute(
            'INSERT OR IGNORE INTO bd_svg_reusable_ids (ano, numero, liberado_em) VALUES (?, ?, ?)',
            (year, number, brasilia_now().isoformat(timespec='microseconds')),
        )
        conn.commit()
        committed = True
    except HTTPException:
        raise
    except (OSError, ValueError):
        logger.exception('Falha ao excluir ID de Salvage %s', record_id)
        flash('Não foi possível excluir o ID e suas fotos. Tente novamente.', 'error')
        return redirect(url_for('main.salvage_registros_ids', modo='acompanhar', view=record_id))
    finally:
        if conn.in_transaction:
            conn.rollback()
        if not committed:
            for source, target in reversed(staged):
                try:
                    os.rename(target, source)
                except OSError:
                    logger.exception('Falha ao restaurar foto de Salvage %s', source)
        conn.close()
    for _source, target in staged:
        try:
            os.remove(target)
        except OSError:
            logger.exception('Falha ao remover foto excluída de Salvage %s', target)
    flash(f'{record_id} excluído. O número ficará disponível para o próximo ID deste ano.', 'success')
    return redirect(url_for('main.salvage_registros_ids', modo='acompanhar'))


@bp.get('/salvage/registros/ids/<record_id>/foto/<tipo>')
@login_required
def salvage_registros_foto(record_id: str, tipo: str):
    if not ID_PATTERN.fullmatch(record_id) or tipo not in {'etiqueta', 'peca'}:
        abort(404)
    conn = get_conn('salvage')
    try:
        record = _find_record(conn, record_id)
    finally:
        conn.close()
    if not record:
        abort(404)
    filename = record['foto_etiqueta' if tipo == 'etiqueta' else 'foto_peca'] or ''
    if not filename.startswith(record_id) or os.path.basename(filename) != filename:
        abort(404)
    path = _stored_photo_path(record, filename)
    if not path:
        abort(404)
    response = send_file(path, conditional=True, max_age=3600)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
