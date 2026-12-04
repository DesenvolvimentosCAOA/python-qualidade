"""Restore into a new isolated directory and verify every restored file."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backup_qapp import digest


def restore(backup, destination):
    backup, destination = backup.resolve(), destination.resolve()
    manifest = json.loads((backup / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['status'] != 'verified':
        raise ValueError('Only verified backups can be restored')
    if destination.exists() or destination.is_relative_to(backup) or backup.is_relative_to(destination):
        raise ValueError('Restoration requires a new isolated destination')
    destination.mkdir(parents=True)
    tables = {}
    for index, item in enumerate(manifest['files'], 1):
        source = (backup / item['path']).resolve()
        target = (destination / item['path']).resolve()
        if not source.is_relative_to(backup) or not target.is_relative_to(destination):
            raise ValueError('Unsafe manifest path')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        if target.stat().st_size != item['size'] or digest(target) != item['sha256']:
            raise ValueError(f'Restored file mismatch: {item["path"]}')
        if item['sqlite']:
            with closing(sqlite3.connect(target.as_uri() + '?mode=ro', uri=True)) as conn:
                if conn.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise ValueError('Restored database is invalid')
                counts = {}
                for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                    counts[name] = conn.execute('SELECT COUNT(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
                tables[item['path']] = counts
        if index % 1000 == 0:
            print(f'Restored and verified {index}/{len(manifest["files"])}', flush=True)
    report = {'status': 'files_restored_verified', 'completed_at': datetime.now(timezone.utc).isoformat(),
              'backup': str(backup), 'files': len(manifest['files']), 'database_counts': tables,
              'application_smoke_test': 'pending'}
    (destination / 'restore-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'RESTORE VERIFIED: {destination}', flush=True)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup', required=True, type=Path)
    parser.add_argument('--destination', required=True, type=Path)
    args = parser.parse_args()
    restore(args.backup, args.destination)
