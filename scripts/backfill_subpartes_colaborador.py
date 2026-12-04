"""Movimentações de sub-partes: troca o Colaborador gravado só com a matrícula por "matrícula - nome".

Desde 30/10/2026 as novas movimentações já gravam "matrícula - nome". Este script atualiza as antigas.

Uso (na raiz do projeto):
  .\\.venv\\Scripts\\python.exe scripts\\backfill_subpartes_colaborador.py                 # simulação, somente leitura
  .\\.venv\\Scripts\\python.exe scripts\\backfill_subpartes_colaborador.py --apply         # backup verificado + atualização
  .\\.venv\\Scripts\\python.exe scripts\\backfill_subpartes_colaborador.py --revert LOG.csv # desfaz usando o log gerado

O --apply:
  1. copia o banco SQE com a API de backup do SQLite (snapshot consistente mesmo com o serviço no ar);
  2. confere integrity_check e a contagem de linhas da tabela na cópia;
  3. grava um CSV com rowid, valor antigo e valor novo de cada linha alterada (base do --revert);
  4. atualiza numa única transação, só linhas que ainda têm exatamente a matrícula antiga.
Matrículas sem cadastro em usuarios ficam como estão e aparecem no relatório.
"""
from __future__ import annotations

import argparse
import csv
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db_sqlite import _BINDS  # noqa: E402  (só caminhos; não inicializa o app)

TABLE = 'bd_subpartes_movimentacao'
USERS_DB = ROOT / 'dbfiles' / 'core' / 'app.db'  # mesmo caminho de app/routes/usuarios/bd_usuarios.py
DEFAULT_BACKUP_ROOT = Path(os.environ.get('QAPP_BACKUP_DIR') or r'D:\Backup_QAPP')


def _ro(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f'file:{path.as_posix()}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _labels() -> dict[str, str]:
    conn = _ro(USERS_DB)
    try:
        rows = conn.execute('SELECT Matricula, Colaborador FROM usuarios').fetchall()
    finally:
        conn.close()
    return {str(row['Matricula']).strip(): str(row['Colaborador'] or '').strip()
            for row in rows if str(row['Colaborador'] or '').strip()}


def _plan(sqe_db: Path) -> tuple[list[tuple[int, str, str]], dict[str, int]]:
    labels = _labels()
    conn = _ro(sqe_db)
    try:
        rows = conn.execute(f'SELECT rowid AS id, "Colaborador" AS colaborador FROM "{TABLE}"').fetchall()
    finally:
        conn.close()
    changes: list[tuple[int, str, str]] = []
    stats = {'linhas': len(rows), 'so_matricula': 0, 'sem_cadastro': 0, 'ja_com_nome': 0}
    missing: dict[str, int] = {}
    for row in rows:
        value = str(row['colaborador'] or '').strip()
        if not value.isdigit():
            stats['ja_com_nome'] += 1
            continue
        stats['so_matricula'] += 1
        label = labels.get(str(int(value)))
        if label and label != value:
            changes.append((int(row['id']), str(row['colaborador']), label))
        else:
            stats['sem_cadastro'] += 1
            missing[value] = missing.get(value, 0) + 1
    stats['a_atualizar'] = len(changes)
    stats['matriculas_sem_cadastro'] = len(missing)
    return changes, stats


def _backup(sqe_db: Path, backup_root: Path) -> Path:
    stamp = datetime.now().strftime('%Y%m%dT%H%M%S')
    target_dir = backup_root / f'subpartes_colaborador_{stamp}'
    target_dir.mkdir(parents=True, exist_ok=False)
    target = target_dir / 'sqe_app.db'
    src = sqlite3.connect(sqe_db)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    check = _ro(target)
    try:
        integrity = check.execute('PRAGMA integrity_check').fetchone()[0]
        copied = check.execute(f'SELECT COUNT(1) FROM "{TABLE}"').fetchone()[0]
    finally:
        check.close()
    original = _ro(sqe_db)
    try:
        current = original.execute(f'SELECT COUNT(1) FROM "{TABLE}"').fetchone()[0]
    finally:
        original.close()
    if integrity != 'ok' or copied != current:
        raise SystemExit(f'Backup reprovado (integrity={integrity}, linhas cópia={copied}, original={current}). Nada foi alterado.')
    print(f'Backup verificado: {target} (integrity_check ok, {copied} linhas)')
    return target_dir


def _apply(sqe_db: Path, changes: list[tuple[int, str, str]], log_path: Path) -> int:
    with log_path.open('w', newline='', encoding='utf-8') as fh:
        writer = csv.writer(fh, delimiter=';')
        writer.writerow(['rowid', 'colaborador_antigo', 'colaborador_novo'])
        writer.writerows(changes)
    conn = sqlite3.connect(sqe_db, timeout=30)
    try:
        conn.execute('BEGIN IMMEDIATE')
        updated = 0
        for rowid, old, new in changes:
            cur = conn.execute(f'UPDATE "{TABLE}" SET "Colaborador" = ? WHERE rowid = ? AND "Colaborador" = ?', (new, rowid, old))
            updated += cur.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return updated


def _revert(sqe_db: Path, log_path: Path) -> int:
    with log_path.open(encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter=';'))
    conn = sqlite3.connect(sqe_db, timeout=30)
    try:
        conn.execute('BEGIN IMMEDIATE')
        restored = 0
        for row in rows:
            cur = conn.execute(f'UPDATE "{TABLE}" SET "Colaborador" = ? WHERE rowid = ? AND "Colaborador" = ?',
                               (row['colaborador_antigo'], int(row['rowid']), row['colaborador_novo']))
            restored += cur.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return restored


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true', help='faz backup verificado e atualiza')
    parser.add_argument('--revert', metavar='LOG_CSV', help='desfaz a atualização usando o CSV gerado no --apply')
    parser.add_argument('--backup-dir', default=str(DEFAULT_BACKUP_ROOT), help='pasta raiz do backup (padrão D:\\Backup_QAPP)')
    parser.add_argument('--sqe-db', default=_BINDS['sqe'], help='banco SQE (padrão: bind sqe do projeto)')
    args = parser.parse_args()
    sqe_db = Path(args.sqe_db)

    if args.revert:
        backup_dir = _backup(sqe_db, Path(args.backup_dir))
        print(f'Revertidas {_revert(sqe_db, Path(args.revert))} linha(s). Backup anterior à reversão em {backup_dir}.')
        return

    changes, stats = _plan(sqe_db)
    print(f'Banco SQE: {sqe_db}')
    for key, value in stats.items():
        print(f'  {key}: {value}')
    for rowid, old, new in changes[:10]:
        print(f'  exemplo rowid {rowid}: {old!r} -> {new!r}')
    if not args.apply:
        print('Simulação concluída. Nada foi alterado (use --apply para executar).')
        return
    if not changes:
        print('Nada a atualizar.')
        return
    backup_dir = _backup(sqe_db, Path(args.backup_dir))
    log_path = backup_dir / 'colaborador_alteracoes.csv'
    updated = _apply(sqe_db, changes, log_path)
    print(f'Atualizadas {updated} de {len(changes)} linha(s). Log para reverter: {log_path}')


if __name__ == '__main__':
    main()
