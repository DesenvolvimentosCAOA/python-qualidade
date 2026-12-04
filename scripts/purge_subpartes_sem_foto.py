"""Exclui do cadastro de sub-partes (bd_subpartes) os registros sem foto, com motivo "Cadastro Antigo".

Usa as mesmas regras da exclusão pela tela:
  * pula sub-partes com saldo em estoque ou com pedido que reserva saldo (pendente, aguardando, aprovado não entregue);
  * movimentações e pedidos finalizados ficam como histórico;
  * cada exclusão é registrada em bd_subpartes_exclusoes.

Uso (na raiz do projeto; não inicializa o app nem cria tabelas além da auditoria):
  .\\.venv\\Scripts\\python.exe scripts\\purge_subpartes_sem_foto.py                  # simulação, somente leitura
  .\\.venv\\Scripts\\python.exe scripts\\purge_subpartes_sem_foto.py --apply          # backup verificado + exclusão
  .\\.venv\\Scripts\\python.exe scripts\\purge_subpartes_sem_foto.py --revert LOG.csv # restaura a partir do log
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db_sqlite import _BINDS  # noqa: E402  (só caminhos)
from app.timezone_utils import brasilia_timestamp  # noqa: E402

PHOTO_BASE_DIR = Path(os.environ.get('QAPP_SUBPART_PHOTO_DIR') or r'D:\Cadastros\Componente')
DEFAULT_BACKUP_ROOT = Path(os.environ.get('QAPP_BACKUP_DIR') or r'D:\Backup_QAPP')
BRAND_LABELS = {'chery': 'Chery', 'changan': 'Changan', 'hyundai': 'Hyundai'}
MOTIVO = 'Cadastro Antigo'
EXCLUIDO_POR = 'Limpeza em lote: cadastros sem foto'
COLUMNS = ('part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca')
RESERVA = ('PENDENTE', 'AGUARDANDO_ESTOQUE', 'APROVADO')


def _safe_file_stem(value: str) -> str:  # igual a app/routes/sqe/subpartes.py
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', str(value or '').strip()).strip('-._')
    return text or 'arquivo'


def has_photo(marca: str, sub_number: str, base: Path = PHOTO_BASE_DIR) -> bool:
    """Mesma busca da tela: <base>/<Marca>/<sub_number>.<ext>."""
    brand_key = str(marca or '').strip().lower()
    if brand_key not in BRAND_LABELS or not str(sub_number or '').strip():
        return False
    folder = base / BRAND_LABELS[brand_key]
    return folder.is_dir() and any(path.is_file() for path in folder.glob(f'{_safe_file_stem(sub_number)}.*'))


def _ro(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f'file:{path.as_posix()}?mode=ro', uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _table_columns(conn, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f'PRAGMA table_info({table})').fetchall()}


def plan(sqe_db: Path, base: Path = PHOTO_BASE_DIR) -> dict:
    conn = _ro(sqe_db)
    try:
        rows = conn.execute(f'SELECT rowid AS row_id, {", ".join(COLUMNS)} FROM bd_subpartes ORDER BY rowid').fetchall()
        stock = {
            (str(r['pk']), str(r['sk'])): int(r['saldo'] or 0)
            for r in conn.execute(
                "SELECT UPPER(TRIM(COALESCE(part_number,''))) pk, UPPER(TRIM(COALESCE(sub_number,''))) sk, SUM(COALESCE(qtd,0)) saldo "
                "FROM bd_subpartes_estoque WHERE COALESCE(qtd,0) > 0 GROUP BY 1, 2")
        }
        reserved = {}
        pedido_cols = _table_columns(conn, 'bd_subpartes_pedidos')
        if pedido_cols:
            entregue = 'COALESCE(qtd_entregue, 0)' if 'qtd_entregue' in pedido_cols else '0'
            reserved = {
                (str(r['pk']), str(r['sk'])): int(r['reservado'] or 0)
                for r in conn.execute(
                    f"SELECT UPPER(TRIM(COALESCE(part_number,''))) pk, UPPER(TRIM(COALESCE(sub_number,''))) sk, "
                    f"SUM(MAX(COALESCE(quantidade,0) - {entregue}, 0)) reservado FROM bd_subpartes_pedidos "
                    f"WHERE UPPER(COALESCE(NULLIF(TRIM(status), ''), 'PENDENTE')) IN ({', '.join('?' * len(RESERVA))}) GROUP BY 1, 2",
                    RESERVA)
            }
    finally:
        conn.close()

    result = {'total': len(rows), 'com_foto': [], 'excluir': [], 'bloqueado_saldo': [], 'bloqueado_pedido': []}
    for row in rows:
        if has_photo(row['marca'], row['sub_number'], base):
            result['com_foto'].append(row)
            continue
        key = (str(row['part_number'] or '').strip().upper(), str(row['sub_number'] or '').strip().upper())
        if stock.get(key, 0) > 0:
            result['bloqueado_saldo'].append((row, stock[key]))
        elif reserved.get(key, 0) > 0:
            result['bloqueado_pedido'].append((row, reserved[key]))
        else:
            result['excluir'].append(row)
    return result


def backup(sqe_db: Path, backup_root: Path, label: str) -> Path:
    stamp = datetime.now().strftime('%Y%m%dT%H%M%S')
    target_dir = backup_root / f'{label}_{stamp}'
    target_dir.mkdir(parents=True, exist_ok=False)
    target = target_dir / 'sqe_app.db'
    src, dst = sqlite3.connect(sqe_db), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    check, original = _ro(target), _ro(sqe_db)
    try:
        integrity = check.execute('PRAGMA integrity_check').fetchone()[0]
        copied = check.execute('SELECT COUNT(1) FROM bd_subpartes').fetchone()[0]
        current = original.execute('SELECT COUNT(1) FROM bd_subpartes').fetchone()[0]
    finally:
        check.close()
        original.close()
    if integrity != 'ok' or copied != current:
        raise SystemExit(f'Backup reprovado (integrity={integrity}, cópia={copied}, original={current}). Nada foi alterado.')
    print(f'Backup verificado: {target} (integrity_check ok, {copied} sub-partes)')
    return target_dir


AUDIT_DDL = '''CREATE TABLE IF NOT EXISTS bd_subpartes_exclusoes (
    part_number TEXT, part_name TEXT, sub_number TEXT, sub_name TEXT, modelo TEXT, marca TEXT,
    motivo TEXT, foto_arquivada TEXT, excluido_por TEXT, excluido_em TEXT)'''


def apply(sqe_db: Path, rows, log_path: Path) -> int:
    with log_path.open('w', newline='', encoding='utf-8') as fh:
        writer = csv.writer(fh, delimiter=';')
        writer.writerow(['row_id', *COLUMNS])
        writer.writerows([[row['row_id'], *[row[col] for col in COLUMNS]] for row in rows])
    now = brasilia_timestamp()
    conn = sqlite3.connect(sqe_db, timeout=30)
    try:
        conn.execute(AUDIT_DDL)
        conn.execute('BEGIN IMMEDIATE')
        deleted = 0
        for row in rows:
            # Só apaga se a linha ainda é exatamente a analisada (sub number + marca).
            cur = conn.execute(
                'DELETE FROM bd_subpartes WHERE rowid = ? AND COALESCE(sub_number, "") = ? AND COALESCE(marca, "") = ?',
                (row['row_id'], row['sub_number'] or '', row['marca'] or ''),
            )
            if cur.rowcount:
                deleted += 1
                conn.execute(
                    'INSERT INTO bd_subpartes_exclusoes (part_number, part_name, sub_number, sub_name, modelo, marca, motivo, '
                    'foto_arquivada, excluido_por, excluido_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    (*[row[col] for col in COLUMNS], MOTIVO, '', EXCLUIDO_POR, now),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return deleted


def revert(sqe_db: Path, log_path: Path) -> int:
    with log_path.open(encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter=';'))
    conn = sqlite3.connect(sqe_db, timeout=30)
    try:
        conn.execute('BEGIN IMMEDIATE')
        restored = 0
        for row in rows:
            exists = conn.execute('SELECT 1 FROM bd_subpartes WHERE UPPER(TRIM(sub_number)) = UPPER(TRIM(?)) AND UPPER(TRIM(marca)) = UPPER(TRIM(?))',
                                  (row['sub_number'], row['marca'])).fetchone()
            if exists:
                continue  # Sub Number recriado depois da limpeza: não duplica
            conn.execute(f'INSERT INTO bd_subpartes ({", ".join(COLUMNS)}) VALUES ({", ".join("?" * len(COLUMNS))})',
                         [row[col] for col in COLUMNS])
            restored += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return restored


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--revert', metavar='LOG_CSV')
    parser.add_argument('--backup-dir', default=str(DEFAULT_BACKUP_ROOT))
    parser.add_argument('--sqe-db', default=_BINDS['sqe'])
    args = parser.parse_args()
    sqe_db = Path(args.sqe_db)

    if args.revert:
        backup(sqe_db, Path(args.backup_dir), 'subpartes_revert')
        print(f'Restauradas {revert(sqe_db, Path(args.revert))} sub-parte(s).')
        return

    if not PHOTO_BASE_DIR.is_dir():
        raise SystemExit(f'Pasta de fotos não encontrada: {PHOTO_BASE_DIR}. Nada foi feito (todas pareceriam sem foto).')
    result = plan(sqe_db)
    por_marca: dict[str, int] = {}
    for row in result['excluir']:
        por_marca[row['marca'] or '(sem marca)'] = por_marca.get(row['marca'] or '(sem marca)', 0) + 1
    print(f'Banco SQE: {sqe_db}\nPasta de fotos: {PHOTO_BASE_DIR}')
    print(f"  cadastros: {result['total']}")
    print(f"  com foto (mantidos): {len(result['com_foto'])}")
    print(f"  sem foto a excluir: {len(result['excluir'])} {por_marca}")
    print(f"  sem foto mantidos por saldo em estoque: {len(result['bloqueado_saldo'])}")
    for row, saldo in result['bloqueado_saldo']:
        print(f"    {row['sub_number']} ({row['marca']}): {saldo} un.")
    print(f"  sem foto mantidos por pedido em aberto: {len(result['bloqueado_pedido'])}")
    for row, qtd in result['bloqueado_pedido']:
        print(f"    {row['sub_number']} ({row['marca']}): {qtd} un. reservadas")
    if not args.apply:
        print('Simulação concluída. Nada foi alterado (use --apply para executar).')
        return
    if not result['excluir']:
        print('Nada a excluir.')
        return
    backup_dir = backup(sqe_db, Path(args.backup_dir), 'subpartes_sem_foto')
    log_path = backup_dir / 'subpartes_excluidas.csv'
    deleted = apply(sqe_db, result['excluir'], log_path)
    print(f'Excluídas {deleted} de {len(result["excluir"])} sub-parte(s) com motivo "{MOTIVO}". Log para restaurar: {log_path}')


if __name__ == '__main__':
    main()
