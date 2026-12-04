"""Copy a verified backup to an explicit off-server destination; never overwrite."""
import argparse
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backup_qapp import verify


def copy_secondary(backup, destination):
    backup, destination = backup.resolve(), destination.resolve()
    manifest = json.loads((backup / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['status'] != 'verified' or backup.is_relative_to(destination) or destination.is_relative_to(backup):
        raise ValueError('Verified backup and separate destination required')
    target = destination / backup.name
    partial = destination / (backup.name + '.partial')
    if target.exists() or partial.exists():
        raise FileExistsError('Secondary backup already exists; not overwriting')
    destination.mkdir(parents=True, exist_ok=True)
    partial.mkdir()
    for item in manifest['files']:
        source = (backup / item['path']).resolve()
        output = (partial / item['path']).resolve()
        if not source.is_relative_to(backup) or not output.is_relative_to(partial):
            raise ValueError('Unsafe manifest path')
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, output)
    shutil.copy2(backup / 'manifest.json', partial / 'manifest.json')
    verify(partial)
    partial.rename(target)
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup', required=True, type=Path)
    parser.add_argument('--destination', required=True, type=Path)
    args = parser.parse_args()
    print(copy_secondary(args.backup, args.destination))
