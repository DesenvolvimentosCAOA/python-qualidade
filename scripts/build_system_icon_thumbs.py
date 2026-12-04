"""Gera miniaturas leves dos ícones de sistema do QAPP.

Lê static/img/system-icon/sistema_<sigla>.png (e favicon_qapp.png) e grava em
static/img/system-icon/thumb/ versões de 96 px e 192 px em WebP e PNG
(<nome>-<tamanho>.webp / .png). Os originais nunca são alterados ou apagados.

Uso:
    .\\.venv\\Scripts\\python.exe scripts\\build_system_icon_thumbs.py [--force]

Sem --force, só regenera miniaturas ausentes ou mais antigas que o original.
"""
from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / 'static' / 'img' / 'system-icon'
THUMB_DIR = ICON_DIR / 'thumb'
SIZES = (96, 192)
FAVICON_SIZES = (32, 180)
WEBP_QUALITY = 88


def _sources() -> list[tuple[Path, tuple[int, ...]]]:
    items = [(path, SIZES) for path in sorted(ICON_DIR.glob('sistema_*.png'))]
    favicon = ICON_DIR / 'favicon_qapp.png'
    if favicon.is_file():
        items.append((favicon, FAVICON_SIZES))
    return items


def _encode(image: Image.Image, fmt: str) -> bytes:
    buffer = io.BytesIO()
    if fmt == 'WEBP':
        image.save(buffer, 'WEBP', quality=WEBP_QUALITY, method=6)
    else:
        image.save(buffer, 'PNG', optimize=True)
    return buffer.getvalue()


def _write_if_changed(target: Path, data: bytes) -> bool:
    if target.is_file() and target.read_bytes() == data:
        return False
    tmp = target.with_suffix(target.suffix + '.tmp')
    tmp.write_bytes(data)
    tmp.replace(target)
    return True


def build(force: bool = False) -> list[tuple[Path, int]]:
    THUMB_DIR.mkdir(exist_ok=True)
    written = []
    for source, sizes in _sources():
        targets = [THUMB_DIR / f'{source.stem}-{size}.{ext}' for size in sizes for ext in ('webp', 'png')]
        mtime = source.stat().st_mtime
        if not force and all(t.is_file() and t.stat().st_mtime >= mtime for t in targets):
            continue
        with Image.open(source) as original:
            original.load()
            base = original.convert('RGBA')
        for size in sizes:
            thumb = base.copy()
            # Mantém a proporção (alguns ícones são 3:2); o CSS usa object-fit: contain.
            thumb.thumbnail((size, size), Image.LANCZOS)
            for ext, fmt in (('webp', 'WEBP'), ('png', 'PNG')):
                target = THUMB_DIR / f'{source.stem}-{size}.{ext}'
                if _write_if_changed(target, _encode(thumb, fmt)):
                    written.append((target, target.stat().st_size))
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--force', action='store_true', help='regenera todas as miniaturas')
    args = parser.parse_args()
    written = build(force=args.force)
    for path, size in written:
        print(f'{path.relative_to(ROOT)}  {size / 1024:.1f} KB')
    print(f'{len(written)} arquivo(s) gravado(s) em {THUMB_DIR.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
