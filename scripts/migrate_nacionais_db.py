"""Migra o banco de Nacionais de <unidade>\\dbfiles\\nacionais\\app.db para dbfiles\\nacionais\\app.db do projeto.

Não importa nem inicializa a aplicação e nunca altera o banco de origem.

  Simulação (padrão, sem gravar no destino):
    .\\.venv\\Scripts\\python.exe scripts\\migrate_nacionais_db.py
  Migração (com o serviço QAPP parado):
    .\\.venv\\Scripts\\python.exe scripts\\migrate_nacionais_db.py --apply

Retorno: definir QAPP_NACIONAIS_DB_PATH com o caminho antigo e reiniciar o serviço
(o banco antigo continua intacto). Detalhes em docs/migracao_nacionais.md.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

try:  # executado como script (sys.path[0] = scripts/) ou importado pelos testes
    from backup_qapp import digest, sqlite_copy
except ImportError:  # pragma: no cover
    from scripts.backup_qapp import digest, sqlite_copy

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT.parent / 'dbfiles' / 'nacionais' / 'app.db'
DEFAULT_TARGET = ROOT / 'dbfiles' / 'nacionais' / 'app.db'
DEFAULT_BACKUP_ROOT = Path(r'D:\Backup_QAPP') / 'migracoes'


def inspect(path: Path) -> dict:
    """Integridade, tabelas, esquema e contagem de linhas (somente leitura)."""
    if not path.exists():
        return {'exists': False, 'size': 0, 'tables': {}, 'schema': [], 'integrity': None}
    info = {'exists': True, 'size': path.stat().st_size, 'tables': {}, 'schema': [], 'integrity': None}
    if info['size'] == 0:
        info['integrity'] = 'ok'
        return info
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=30)) as conn:
        info['integrity'] = conn.execute('PRAGMA integrity_check').fetchone()[0]
        rows = conn.execute("SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()
        info['schema'] = [list(row) for row in rows]
        for kind, name, _ in rows:
            if kind == 'table':
                quoted = '"' + name.replace('"', '""') + '"'
                info['tables'][name] = conn.execute(f'SELECT COUNT(*) FROM {quoted}').fetchone()[0]
    return info


def compare(source: dict, copy: dict) -> list[str]:
    problems = []
    if copy.get('integrity') != 'ok':
        problems.append(f"integridade da cópia: {copy.get('integrity')}")
    if source['tables'] != copy['tables']:
        problems.append(f"contagens diferentes: origem={source['tables']} cópia={copy['tables']}")
    if source['schema'] != copy['schema']:
        problems.append('esquema diferente entre origem e cópia')
    return problems


def local_addresses() -> set[str]:
    addresses = {'127.0.0.1'}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(info[4][0])
    except OSError:
        pass
    return addresses


def service_running(port: int) -> bool:
    # O serviço pode escutar só no IP da rede (ex.: 172.16.x.x), não em 127.0.0.1.
    for address in sorted(local_addresses()):
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
            sock.settimeout(1)
            if sock.connect_ex((address, port)) == 0:
                return True
    return False


def production_port() -> int:
    try:
        config = json.loads((ROOT / 'config' / 'operations.production.json').read_text(encoding='utf-8'))
        return int(config.get('QAPP_PORT') or 8000)
    except (OSError, ValueError):
        return 8000


def target_is_empty(info: dict) -> bool:
    return not info['exists'] or info['size'] == 0 or not info['tables']


def run(source: Path, target: Path, backup_root: Path, apply: bool, allow_running: bool, port: int) -> dict:
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'mode': 'apply' if apply else 'check',
              'source': str(source), 'target': str(target), 'status': 'running'}
    if source.resolve() == target.resolve():
        raise ValueError('Origem e destino são o mesmo arquivo.')
    src = inspect(source)
    report['source_info'] = {k: src[k] for k in ('exists', 'size', 'integrity', 'tables')}
    if not src['exists'] or src['size'] == 0 or not src['tables']:
        raise FileNotFoundError(f'Banco de origem inexistente ou vazio: {source}')
    if src['integrity'] != 'ok':
        raise ValueError(f"Origem com falha de integridade: {src['integrity']}")
    dst = inspect(target)
    report['target_before'] = {k: dst[k] for k in ('exists', 'size', 'tables')}

    # Ensaio completo em arquivo temporário: prova que a cópia sai idêntica.
    with tempfile.TemporaryDirectory(prefix='qapp_nacionais_') as tmp:
        rehearsal = Path(tmp) / 'app.db'
        sqlite_copy(source, rehearsal)
        problems = compare(src, inspect(rehearsal))
    report['rehearsal'] = 'ok' if not problems else problems
    if problems:
        raise RuntimeError('Ensaio de cópia falhou: ' + '; '.join(problems))

    if not apply:
        report['status'] = 'check-ok'
        report['next_step'] = 'Parar o serviço QAPP e executar novamente com --apply.'
        return report

    if not target_is_empty(dst):
        raise RuntimeError(f'Destino já tem tabelas {list(dst["tables"])}; nada foi alterado. Revise antes de migrar.')
    if service_running(port) and not allow_running:
        raise RuntimeError(f'O serviço está respondendo na porta {port}. Pare-o para não perder gravações durante a cópia.')

    folder = backup_root / f'nacionais_{stamp}'
    folder.mkdir(parents=True, exist_ok=False)
    source_backup = folder / 'origem_app.db'
    sqlite_copy(source, source_backup)
    if compare(src, inspect(source_backup)):
        raise RuntimeError('Backup da origem não confere; nada foi alterado no destino.')
    report['backup'] = {'path': str(source_backup), 'sha256': digest(source_backup), 'size': source_backup.stat().st_size}

    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(target.name + '.migrating')
    if staging.exists():
        staging.unlink()
    sqlite_copy(source, staging)
    problems = compare(src, inspect(staging))
    if problems:
        staging.unlink(missing_ok=True)
        raise RuntimeError('Cópia para o destino não confere: ' + '; '.join(problems))
    if dst['exists']:
        shutil.move(str(target), str(folder / 'destino_vazio_anterior.db'))  # guarda o arquivo vazio substituído (pode ser outra unidade)
    os.replace(staging, target)
    final = inspect(target)
    problems = compare(src, final)
    if problems:
        raise RuntimeError('Verificação final falhou: ' + '; '.join(problems) + f'. Backup em {folder}')
    report['target_after'] = {k: final[k] for k in ('exists', 'size', 'integrity', 'tables')}
    report['status'] = 'migrated'
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    (folder / 'relatorio.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--target', type=Path, default=DEFAULT_TARGET)
    parser.add_argument('--backup-root', type=Path, default=DEFAULT_BACKUP_ROOT)
    parser.add_argument('--apply', action='store_true', help='executa a migração (padrão: só simula)')
    parser.add_argument('--allow-running', action='store_true', help='não exigir o serviço parado (não recomendado)')
    args = parser.parse_args(argv)
    try:
        report = run(args.source.resolve(), args.target.resolve(), args.backup_root, args.apply, args.allow_running,
                     production_port())
    except Exception as exc:  # mensagem clara e código de saída para o operador
        print(json.dumps({'status': 'error', 'error': str(exc)}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
