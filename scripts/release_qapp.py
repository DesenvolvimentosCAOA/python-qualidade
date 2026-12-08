"""Versão de aplicativo sem dependência de BD's/Evidências"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backup_qapp import digest, files


DIRECTORIES = ('app', 'templates', 'static', 'scripts', 'config')
ROOT_FILES = ('run.py', 'requirements.txt', 'package.json', 'package-lock.json', 'tailwind.config.js')


def package(source, destination):
    source, destination = source.resolve(), destination.resolve()
    if source == destination or source.is_relative_to(destination):
        raise ValueError('Invalid release destination')
    folder = destination / datetime.now(timezone.utc).strftime('release_%Y%m%dT%H%M%S_%fZ')
    folder.mkdir(parents=True)
    items = []
    paths = [source / name for name in ROOT_FILES if (source / name).is_file()]
    for name in DIRECTORIES:
        if (source / name).is_dir():
            paths.extend(files(source / name, application=True))
    for path in paths:
        relative = path.relative_to(source)
        if any(part.lower() in ('secrets', '.env') for part in relative.parts):
            raise ValueError('Secret files must not be included in code releases')
        if path.name.lower().endswith(('.private.json', '.key', '.pem', '.pfx', '.p12')) or path.name.lower().startswith('.env'):
            continue  # segredos app não entram em release
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        before = digest(path)
        shutil.copy2(path, target)
        if digest(target) != before or digest(path) != before:
            raise ValueError(f'File changed while packaging: {relative}')
        items.append({'path': relative.as_posix(), 'sha256': before})
    (folder / 'release.json').write_text(json.dumps({'created_at': datetime.now(timezone.utc).isoformat(),
                                                   'files': items}, indent=2), encoding='utf-8')
    print(folder, flush=True)
    return folder


def verify_release(folder):
    manifest = json.loads((folder / 'release.json').read_text(encoding='utf-8'))
    for item in manifest['files']:
        path = (folder / item['path']).resolve()
        if not path.is_relative_to(folder.resolve()) or digest(path) != item['sha256']:
            raise ValueError('Invalid release file')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--destination', type=Path, default=Path(__file__).resolve().parents[1] / 'artifacts/operations/releases')
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.verify:
        print(f"Verified {len(verify_release(args.verify)['files'])} release files")
    else:
        package(args.source, args.destination)
