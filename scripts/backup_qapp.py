"""Non-destructive QAPP backup. Does not import or initialize the application."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
from datetime import datetime, timezone


EXCLUDED = {'.git', '.venv', 'node_modules', '__pycache__', '.tmp',
            'artifacts', 'build', 'dist', 'wheelhouse', '.superpowers'}
SIDECARS = ('-wal', '-shm', '-journal')


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def files(root, application=False):
    def fail(error):
        raise error

    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        dirs[:] = sorted(name for name in dirs
                         if not (Path(directory) / name).is_symlink()
                         and not (Path(directory) / name).is_junction()
                         and (not application or (name not in EXCLUDED and not name.startswith('tmp'))))
        for name in sorted(names):
            path = Path(directory) / name
            if path.is_symlink() or path.is_junction():
                raise ValueError(f'Linked file cannot be backed up safely: {path}')
            if application and (name.endswith(SIDECARS) or name.endswith('.rar') or name.startswith('.tmp')):
                continue
            yield path


def sqlite_copy(source, target):
    deadline = time.monotonic() + 300

    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError(f'SQLite backup exceeded 300 seconds: {source}')

    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst, pages=256, progress=progress, sleep=0.1)
            # Make the snapshot self-contained even when the source uses WAL.
            dst.execute('PRAGMA journal_mode=DELETE')
            result = dst.execute('PRAGMA integrity_check').fetchall()
            if result != [('ok',)]:
                raise ValueError(f'Integrity check failed: {source}')


def verify(folder):
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    for item in manifest['files']:
        path = (folder / item['path']).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise ValueError('Manifest path outside backup')
        if path.stat().st_size != item['size'] or digest(path) != item['sha256']:
            raise ValueError(f'Backup verification failed: {path}')
        if item['sqlite']:
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as conn:
                if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise ValueError(f'SQLite verification failed: {path}')
    return len(manifest['files'])


def backup(config):
    destination = Path(config['destination']).resolve()
    # Caminhos relativos no config sao relativos a pasta scripts/ ("..": raiz do app, onde quer que esteja).
    sources = [(entry['name'], (Path(__file__).resolve().parent / entry['path']).resolve(), entry.get('application', False))
               for entry in config['sources']]
    for name, source, _ in sources:
        if not name or Path(name).name != name or name in ('.', '..'):
            raise ValueError('Invalid source name')
        if not source.is_dir():
            raise FileNotFoundError(f'Required source missing: {source}')
        if destination.is_relative_to(source) or source.is_relative_to(destination):
            raise ValueError('Backup destination and source must not overlap')
    if len({name for name, _, _ in sources}) != len(sources):
        raise ValueError('Duplicate source name')
    inventory = [(name, source, path, application) for name, source, application in sources
                 for path in files(source, application)]
    needed = sum(path.stat().st_size for _, _, path, _ in inventory)
    destination.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(destination).free < needed * 1.1 + 100 * 1024 * 1024:
        raise OSError('Insufficient free disk space')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    folder = destination / ('QAPP_' + stamp + '.partial')
    folder.mkdir()
    manifest = {'creator': 'qapp-backup/v1', 'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'running',
                'sources': config['sources'], 'files': [],
                'consistency': 'Per-database SQLite snapshot; files copied live. Not a global atomic snapshot.'}
    try:
        for index, (name, source, path, application) in enumerate(inventory, 1):
            target = folder / name / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            with path.open('rb') as stream:
                is_db = stream.read(16) == b'SQLite format 3\x00'
            if is_db:
                sqlite_copy(path, target)
            else:
                before = path.stat()
                shutil.copy2(path, target)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise RuntimeError(f'File changed during copy; rerun in a quiet window: {path}')
            manifest['files'].append({'path': target.relative_to(folder).as_posix(),
                                      'size': target.stat().st_size, 'sha256': digest(target), 'sqlite': is_db})
            if index % 100 == 0 or is_db:
                print(f'Copied {index}/{len(inventory)}: {path}', flush=True)
        manifest['status'] = 'copied'
        (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        print('Verifying all backup files...', flush=True)
        verify(folder)
        manifest.update(status='verified', completed_at=datetime.now(timezone.utc).isoformat())
        (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        final = folder.with_suffix('')
        folder.rename(final)
        print(f'BACKUP VERIFIED: {final}', flush=True)
        return final
    except BaseException as error:
        manifest.update(status='failed', error=str(error))
        (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        raise


# BLOQUEIO (27/11/2026, a pedido do usuario): backup QAPP desativado.
# --verify continua funcionando. Para reativar, mude para False aqui e
# $BackupBlocked = $false em run_qapp_backup.ps1.
BACKUP_BLOCKED = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, default=Path(__file__).with_name('backup_qapp_config.json'))
    parser.add_argument('--verify', type=Path)
    args = parser.parse_args()
    if args.verify:
        print(f'Verified {verify(args.verify)} files')
    elif BACKUP_BLOCKED:
        print('Backup QAPP bloqueado: nenhuma copia foi feita.')
    else:
        backup(json.loads(args.config.read_text(encoding='utf-8')))


if __name__ == '__main__':
    main()
