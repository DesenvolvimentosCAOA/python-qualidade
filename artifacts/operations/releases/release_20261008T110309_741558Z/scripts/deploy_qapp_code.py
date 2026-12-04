"""Install/rollback code releases only; databases and evidence are never targets."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backup_qapp import digest
from release_qapp import DIRECTORIES, ROOT_FILES, verify_release


def code_path(root, relative):
    path = (root / relative).resolve()
    parts = Path(relative).parts
    if (not parts or '..' in parts or Path(relative).is_absolute() or not path.is_relative_to(root.resolve())
            or not (parts[0] in DIRECTORIES or relative in ROOT_FILES)
            or path.suffix.lower() in ('.db', '.sqlite', '.sqlite3')):
        raise ValueError('Deployment can target application code only')
    return path


def atomic_copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + '.qapp-deploy-' + uuid.uuid4().hex)
    try:
        shutil.copy2(source, temp)
        if digest(temp) != digest(source):
            raise ValueError('Deployment copy mismatch')
        os.replace(temp, target)
    finally:
        if temp.exists():
            temp.unlink()


def rollback(journal):
    state = json.loads((journal / 'deployment.json').read_text(encoding='utf-8'))
    root = Path(state['target']).resolve()
    for item in reversed(state['files']):
        if not item['installed']:
            continue
        target = code_path(root, item['path'])
        if not target.exists() or digest(target) != item['new_hash']:
            raise ValueError('Target changed since deployment; refusing to overwrite it')
        if item['existed']:
            old = (journal / 'previous' / item['path']).resolve()
            if not old.is_relative_to(journal.resolve()) or digest(old) != item['old_hash']:
                raise ValueError('Rollback snapshot invalid')
            atomic_copy(old, target)
        else:
            target.unlink()
        item['installed'] = False
        (journal / 'deployment.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    state['status'] = 'rolled_back'
    (journal / 'deployment.json').write_text(json.dumps(state, indent=2), encoding='utf-8')


def install(release, root, journal):
    release, root, journal = release.resolve(), root.resolve(), journal.resolve()
    manifest = verify_release(release)
    if journal.exists() or root == release:
        raise ValueError('New deployment journal and distinct target required')
    for item in manifest['files']:
        code_path(root, item['path'])
    journal.mkdir(parents=True)
    state = {'target': str(root), 'release': str(release), 'status': 'installing', 'files': []}
    for item in manifest['files']:
        target = code_path(root, item['path'])
        existed = target.exists()
        if existed and digest(target) == item['sha256']:
            continue
        old_hash = digest(target) if existed else None
        if existed:
            old = journal / 'previous' / item['path']
            old.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, old)
            if digest(old) != old_hash:
                raise ValueError('Rollback snapshot changed')
        state['files'].append({'path': item['path'], 'existed': existed, 'old_hash': old_hash,
                               'new_hash': item['sha256'], 'installed': False})
    (journal / 'deployment.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    try:
        for item in state['files']:
            target = code_path(root, item['path'])
            if item['existed'] and digest(target) != item['old_hash']:
                raise ValueError('Code changed after deployment planning')
            if not item['existed'] and target.exists():
                raise ValueError('New file appeared after deployment planning')
            atomic_copy(release / item['path'], target)
            item['installed'] = True
            (journal / 'deployment.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
        state['status'] = 'installed'
        (journal / 'deployment.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
    except Exception:
        rollback(journal)
        raise
    return journal


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--release', type=Path)
    parser.add_argument('--target', type=Path)
    parser.add_argument('--journal', type=Path, required=True)
    parser.add_argument('--rollback', action='store_true')
    args = parser.parse_args()
    if args.rollback:
        rollback(args.journal)
    elif args.release and args.target:
        install(args.release, args.target, args.journal)
    else:
        parser.error('--release and --target are required for install')
