"""Non-destructive credential migration and authentication configuration."""

from werkzeug.security import check_password_hash


LEGACY_PASSWORDS = ('admin', 'password', 'caoa2025@')


def password_error(password):
    if len(password) < 12 or password in LEGACY_PASSWORDS:
        return 'Use uma senha pessoal com pelo menos 12 caracteres, diferente das senhas padrao.'
    return None


def is_legacy_hash(password_hash):
    try:
        return any(check_password_hash(password_hash, value) for value in LEGACY_PASSWORDS)
    except (ValueError, TypeError):
        return False


def migrate_credentials(conn):
    columns = {row[1] for row in conn.execute('PRAGMA table_info(users)')}
    if 'password_reset_required' not in columns:
        conn.execute('ALTER TABLE users ADD COLUMN password_reset_required INTEGER NOT NULL DEFAULT 0')
    if 'password_reviewed_hash' not in columns:
        conn.execute('ALTER TABLE users ADD COLUMN password_reviewed_hash TEXT')
    rows = conn.execute('SELECT id, password_hash FROM users WHERE password_reviewed_hash IS NULL OR password_reviewed_hash != password_hash').fetchall()
    for user_id, password_hash in rows:
        conn.execute(
            'UPDATE users SET password_reset_required=?, password_reviewed_hash=? WHERE id=?',
            (int(is_legacy_hash(password_hash)), password_hash, user_id),
        )
