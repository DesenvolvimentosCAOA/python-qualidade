"""Relatórios: quais IDs já tiveram relatório gerado e baixado (sem HTTP). Compartilhado por SQE e Logística."""
from __future__ import annotations


def consultar(args, *, ensure_tabela, get_conn, tabela: str = 'relatorios_status'):
    """Devolve (corpo, status)."""
    try:
        ensure_tabela()
        tokens = (parte.strip() for parte in (args.get('ids') or '').split(','))
        # ids positivos, sem repetir, na ordem pedida
        ids = list(dict.fromkeys(int(t) for t in tokens if t.isdigit() and int(t) > 0))
        if not ids:
            return {'ok': True, 'statuses': {}}, 200

        conn = get_conn()
        try:
            rows = conn.execute(
                f'''
                SELECT rid, generated_at, generated_count, downloaded_at, downloaded_count
                  FROM {tabela}
                 WHERE rid IN ({','.join('?' * len(ids))})
                ''',
                ids,
            ).fetchall()
        finally:
            conn.close()

        statuses = {str(rid): {'generated': False, 'downloaded': False, 'generated_at': '', 'downloaded_at': ''} for rid in ids}
        for row in rows:
            statuses[str(row['rid'])] = {
                'generated': int(row['generated_count'] or 0) > 0,
                'downloaded': int(row['downloaded_count'] or 0) > 0,
                'generated_at': row['generated_at'] or '',
                'downloaded_at': row['downloaded_at'] or '',
            }
        return {'ok': True, 'statuses': statuses}, 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500
