"""Non-destructive credential migration and authentication configuration."""

import re
import threading
import time
from collections import deque

from werkzeug.security import check_password_hash


class LoginThrottle:
    """Limita tentativas de login erradas em memória (processo único do Waitress).

    Não grava nada nem bloqueia a conta: só faz a origem esperar. Chave principal IP+matrícula
    (um ataque de outra máquina não trava o usuário legítimo) e um teto por IP contra varredura de matrículas.
    """

    def __init__(self, per_user=5, per_ip=30, window_seconds=15 * 60, clock=time.monotonic):
        self.per_user = per_user
        self.per_ip = per_ip
        self.window = window_seconds
        self.clock = clock
        self._lock = threading.Lock()
        self._failures: dict[tuple, deque] = {}

    def _recent(self, key, now):
        items = self._failures.get(key)
        if not items:
            return None
        while items and now - items[0] >= self.window:
            items.popleft()
        if not items:
            self._failures.pop(key, None)
            return None
        return items

    def retry_after(self, ip: str, username: str) -> int:
        """Segundos até poder tentar de novo (0 = liberado)."""
        now = self.clock()
        wait = 0.0
        with self._lock:
            for key, limit in ((('u', ip, username), self.per_user), (('ip', ip), self.per_ip)):
                items = self._recent(key, now)
                if items and len(items) >= limit:
                    wait = max(wait, self.window - (now - items[-limit]))
        return int(wait) + (1 if wait % 1 else 0)

    def fail(self, ip: str, username: str) -> None:
        now = self.clock()
        with self._lock:
            for key in (('u', ip, username), ('ip', ip)):
                self._failures.setdefault(key, deque()).append(now)
            if len(self._failures) > 20000:  # proteção de memória
                for key in list(self._failures):
                    self._recent(key, now)

    def success(self, ip: str, username: str) -> None:
        with self._lock:
            self._failures.pop(('u', ip, username), None)


LOGIN_THROTTLE = LoginThrottle()


LEGACY_PASSWORDS = ('admin', 'password', 'caoa2025@')
PASSWORD_MIN_LENGTH = 8  # decisão do usuário em 17/11/2026 (antes 12)
# Padrão do reset administrativo (CaoaYYYY@, 9 caracteres): nunca aceito como senha pessoal.
_DEFAULT_RESET_PATTERN = re.compile(r'^caoa\d{4}@$', re.IGNORECASE)


def default_reset_password(year=None):
    """Senha entregue no reset de Usuarios > Acessos: CaoaYYYY@ com o ano atual (Brasilia).

    password_error recusa esse padrão (qualquer ano) como senha pessoal.
    """
    if year is None:
        from app.timezone_utils import brasilia_now
        year = brasilia_now().year
    return f'Caoa{int(year):04d}@'


def password_error(password):
    password = password or ''
    if (len(password) < PASSWORD_MIN_LENGTH or password.lower() in LEGACY_PASSWORDS
            or _DEFAULT_RESET_PATTERN.match(password)):
        return (f'Use uma senha pessoal com pelo menos {PASSWORD_MIN_LENGTH} caracteres, '
                'diferente das senhas padrão.')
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
