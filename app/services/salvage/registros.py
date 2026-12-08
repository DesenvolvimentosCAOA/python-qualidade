"""Regras de negocio de salvage > registros (sem HTTP).

Usado pelas rotas em app/routes/salvage/registros.py; pode ser testado sem Flask."""
from __future__ import annotations

import os
import re
from PIL import Image, ImageOps, UnidentifiedImageError
from io import BytesIO


MAX_IMAGE_BYTES = 10 * 1024 * 1024

IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'BMP', 'GIF', 'TIFF', 'HEIF'}

MAX_IMAGE_DIMENSION = 2200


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


def _stage(record: dict) -> str:
    if record.get('arquivado'):
        return 'cancelado'
    if str(record.get('validacao2_em') or '').strip() or str(record.get('validacao_final') or '').strip():
        return 'concluido'
    if (record.get('status_peca') == 'Reparo' and not str(record.get('validacao1_em') or '').strip()
            and not str(record.get('reparo') or '').strip()):
        return 'validacao1'
    return 'validacao2'


def _safe_photo_name(record_id: str, filename: str | None) -> str | None:
    name = str(filename or '')
    if not name or os.path.basename(name) != name or not name.startswith(record_id):
        return None
    return name


def _display_date(value: str | None) -> str:
    raw = str(value or '').strip()
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})', raw)
    return f'{match[3]}/{match[2]}/{match[1]}' if match else raw or '—'


def _display_datetime(value: str | None) -> str:
    raw = str(value or '').strip()
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})', raw)
    return f'{match[3]}/{match[2]}/{match[1]} {match[4]}:{match[5]}' if match else _display_date(raw)


def _stored_photo_path(record: dict, filename: str, *, LEGACY_BQR_PATTERN, _photo_dir) -> str | None:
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


def _available_versions(*, get_job_process_availability) -> list[dict]:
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


def _job_part(table_name: str, part_number: str, *, get_conn) -> dict | None:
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
