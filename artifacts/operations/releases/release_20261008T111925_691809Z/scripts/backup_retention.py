"""Retention preview by default; remove only tool-owned verified snapshots."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import shutil


def candidates(root, keep=14):
    root = root.resolve()
    if keep < 2:
        raise ValueError('Keep at least two verified snapshots')
    entries = []
    for path in root.iterdir():
        if path.is_symlink() or path.is_junction() or not path.is_dir():
            continue
        if not re.fullmatch(r'QAPP_\d{8}T\d{6}_\d{6}Z', path.name):
            continue
        try:
            data = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
            if data.get('creator') == 'qapp-backup/v1' and data.get('status') == 'verified':
                entries.append((datetime.fromisoformat(data['completed_at']), path))
        except (OSError, ValueError, KeyError):
            continue
    entries.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in entries[keep:]]


def retain(root, keep=14, apply=False):
    root = root.resolve()
    paths = candidates(root, keep)
    for path in paths:
        if path.resolve().parent != root or path.is_symlink() or path.is_junction():
            raise ValueError('Unsafe retention path')
        print(f'{"REMOVE" if apply else "PREVIEW"}: {path}', flush=True)
        if apply:
            # Recheck ownership immediately before removing the selected snapshot.
            data = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
            if data.get('creator') != 'qapp-backup/v1' or data.get('status') != 'verified':
                raise ValueError('Backup status changed; retention refused')
            shutil.rmtree(path)
    return paths


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path(r'D:\Backup_QAPP'))
    parser.add_argument('--keep', type=int, default=14)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    retain(args.root, args.keep, args.apply)
