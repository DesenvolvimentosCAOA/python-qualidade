"""Trilha de auditoria do QAPP (pedido do usuário em 25/11/2026).

Registra QUEM fez O QUÊ e QUANDO: login/logout e falhas, gravações (criação, edição, exclusão, upload,
permissões), downloads/exportações, visualização de arquivos (evidências, fotos) e acessos negados.

Regras:
- Banco próprio (`dbfiles/auditoria/audit.db`, nome diferente de app.db para não aparecer no Registro_Geral).
- Somente inserção: não existe rota de edição/exclusão de eventos.
- Nunca grava corpo de requisição, senha, cookie ou token; query string é truncada e sem chaves sensíveis.
- Falha ao gravar nunca derruba a requisição (só registra aviso no log operacional).
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
AUDIT_DB_PATH = os.environ.get('QAPP_AUDIT_DB') or os.path.join(_ROOT, 'dbfiles', 'auditoria', 'audit.db')

CATEGORIAS = {
    'login': 'Login',
    'login_falha': 'Falha de login',
    'login_bloqueado': 'Login bloqueado (tentativas)',
    'login_pendente': 'Login de conta pendente',
    'logout': 'Logout',
    'criacao': 'Criação / ação',
    'edicao': 'Edição',
    'exclusao': 'Exclusão / cancelamento',
    'upload': 'Upload de arquivo',
    'permissao': 'Usuários e permissões',
    'download': 'Download / exportação',
    'visualizacao': 'Visualização de arquivo',
    'acesso_negado': 'Acesso negado',
}

_SKIP_ENDPOINTS = frozenset({
    'static', 'main.usuarios_api_presence', 'main.navbar_notifications_data', 'main.usuarios_api_online',
})
_SENSITIVE_QUERY = re.compile(r'(pass|senha|token|secret|key|hash)', re.I)
_DELETE_HINT = re.compile(r'(delete|excluir|remov|clear|drop|cancel|limpar)', re.I)
_PERMISSION_ENDPOINTS = re.compile(r'^main\.(usuarios_api_|usuarios_cadastro|usuarios_registro|user_perfil_change_password|'
                                   r'usuarios_api_password_reset|reset_password)')
_FILE_MIMES = re.compile(r'^(image/|video/|audio/|application/(pdf|zip|x-zip|octet-stream|vnd\.))')
VIEW_DEDUP_SECONDS = 600

_schema_lock = threading.Lock()
_schema_ready_for: str | None = None
_view_lock = threading.Lock()
_view_seen: dict = {}


def _connect(path: str | None = None) -> sqlite3.Connection:
    path = path or AUDIT_DB_PATH
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, timeout=3)
    conn.execute('PRAGMA busy_timeout = 3000')
    return conn


def ensure_schema(path: str | None = None) -> None:
    global _schema_ready_for
    path = path or AUDIT_DB_PATH
    if _schema_ready_for == path:
        return
    with _schema_lock:
        if _schema_ready_for == path:
            return
        conn = _connect(path)
        try:
            conn.execute('PRAGMA journal_mode = WAL')
            conn.execute('''CREATE TABLE IF NOT EXISTS audit_eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts_utc TEXT NOT NULL,
                ts_local TEXT NOT NULL,
                matricula TEXT,
                ip TEXT,
                metodo TEXT,
                endpoint TEXT,
                caminho TEXT,
                consulta TEXT,
                status INTEGER,
                categoria TEXT NOT NULL,
                resultado TEXT NOT NULL,
                detalhe TEXT,
                navegador TEXT)''')
            for col in ('ts_local', 'matricula', 'categoria', 'resultado'):
                conn.execute(f'CREATE INDEX IF NOT EXISTS idx_audit_{col} ON audit_eventos ({col})')
            conn.commit()
        finally:
            conn.close()
        _schema_ready_for = path


def _local_now():
    from app.timezone_utils import brasilia_now
    return brasilia_now()


def _clean_query(raw: str) -> str:
    if not raw:
        return ''
    pairs = [(k, v[:80]) for k, v in parse_qsl(raw, keep_blank_values=False) if not _SENSITIVE_QUERY.search(k)]
    return urlencode(pairs)[:300]


def _filename_from(response) -> str:
    cd = response.headers.get('Content-Disposition') or ''
    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd)
    return m.group(1)[:160] if m else ''


def normalize_username(value: str) -> str:
    value = (value or '').strip()
    if value.isdigit() and 0 <= int(value) <= 9999999:
        return f'{int(value):07d}'
    return value[:40]


def classify(request, response, user_before: str, user_after: str):
    """Devolve (categoria, resultado, matricula, detalhe) ou None quando não deve ser auditado."""
    endpoint = request.endpoint or ''
    if not endpoint or endpoint in _SKIP_ENDPOINTS or request.blueprint == 'operations' or request.method in ('HEAD', 'OPTIONS'):
        return None
    status = response.status_code
    user = user_after or user_before

    if endpoint == 'main.login' and request.method == 'POST':
        attempted = normalize_username(request.form.get('username', ''))
        if status in (301, 302, 303) and user_after:
            return 'login', 'sucesso', user_after, ''
        if status == 429:
            return 'login_bloqueado', 'negado', attempted, 'excesso de tentativas'
        if status == 403:
            return 'login_pendente', 'negado', attempted, 'conta aguardando aprovação'
        return 'login_falha', 'falha', attempted, 'matrícula ou senha inválida'
    if endpoint == 'main.logout':
        return ('logout', 'sucesso', user_before, '') if user_before else None
    if status in (401, 403):
        return 'acesso_negado', 'negado', user, ''

    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        resultado = 'sucesso' if status < 400 else ('erro' if status >= 500 else 'falha')
        has_files = bool(request.files) if request.content_type and 'multipart' in request.content_type else False
        if _PERMISSION_ENDPOINTS.match(endpoint):
            cat = 'permissao'
        elif request.method == 'DELETE' or _DELETE_HINT.search(endpoint):
            cat = 'exclusao'
        elif has_files:
            cat = 'upload'
        elif request.method in ('PUT', 'PATCH'):
            cat = 'edicao'
        else:
            cat = 'criacao'
        detalhe = ''
        if has_files:
            names = [f.filename for files in request.files.listvalues() for f in files if f and f.filename]
            detalhe = f'{len(names)} arquivo(s): ' + ', '.join(names[:5])[:200]
        return cat, resultado, user, detalhe

    if request.method == 'GET' and status in (200, 206) and user:
        disposition = (response.headers.get('Content-Disposition') or '').lower()
        mimetype = response.mimetype or ''
        if 'attachment' in disposition:
            return 'download', 'sucesso', user, _filename_from(response)
        if _FILE_MIMES.match(mimetype):
            # Vídeo em partes (Range): só a primeira parte conta como visualização.
            rng = request.headers.get('Range', '')
            if rng and not rng.replace(' ', '').startswith('bytes=0-'):
                return None
            if mimetype.startswith(('image/', 'video/', 'audio/')) or 'pdf' in mimetype:
                key = (user, request.path)
                now = time.monotonic()
                with _view_lock:
                    last = _view_seen.get(key)
                    if last and now - last < VIEW_DEDUP_SECONDS:
                        return None
                    _view_seen[key] = now
                    if len(_view_seen) > 20000:
                        _view_seen.clear()
                return 'visualizacao', 'sucesso', user, _filename_from(response) or os.path.basename(request.path)[:160]
            return 'download', 'sucesso', user, _filename_from(response)
    return None


def enabled() -> bool:
    """Retorno rápido sem mexer em código: QAPP_AUDIT=0 no ambiente do serviço desliga a gravação."""
    return os.environ.get('QAPP_AUDIT', '1').strip() != '0'


def record_request(request, response, user_before: str, user_after: str, logger=None) -> None:
    if not enabled():
        return
    try:
        result = classify(request, response, user_before, user_after)
        if not result:
            return
        categoria, resultado, matricula, detalhe = result
        ensure_schema()
        local = _local_now()
        conn = _connect()
        try:
            conn.execute(
                'INSERT INTO audit_eventos (ts_utc, ts_local, matricula, ip, metodo, endpoint, caminho, consulta, status, '
                'categoria, resultado, detalhe, navegador) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (datetime.now(timezone.utc).isoformat(timespec='seconds'), local.strftime('%Y-%m-%d %H:%M:%S'),
                 matricula or '', (request.remote_addr or '')[:45], request.method, request.endpoint or '',
                 request.path[:300], _clean_query(request.query_string.decode('utf-8', 'replace')),
                 response.status_code, categoria, resultado, (detalhe or '')[:300],
                 (request.headers.get('User-Agent') or '')[:160]))
            conn.commit()
        finally:
            conn.close()
    except Exception:  # auditoria nunca derruba a requisição
        if logger is not None:
            try:
                logger.warning('', extra={'event': 'audit_write_failed', 'endpoint': request.endpoint or ''})
            except Exception:
                pass


# ---------------------------------------------------------------- consulta (tela Auditoria)

def _where(filters: dict):
    parts, params = [], []
    if filters.get('de'):
        parts.append('ts_local >= ?')
        params.append(filters['de'] + ' 00:00:00')
    if filters.get('ate'):
        parts.append('ts_local <= ?')
        params.append(filters['ate'] + ' 23:59:59')
    if filters.get('categoria') in CATEGORIAS:
        parts.append('categoria = ?')
        params.append(filters['categoria'])
    if filters.get('resultado') in ('sucesso', 'falha', 'negado', 'erro'):
        parts.append('resultado = ?')
        params.append(filters['resultado'])
    if filters.get('matriculas') is not None:
        mats = list(filters['matriculas'])[:500]
        if not mats:
            parts.append('1 = 0')
        else:
            parts.append(f'matricula IN ({",".join("?" * len(mats))})')
            params.extend(mats)
    if filters.get('q'):
        like = f"%{filters['q']}%"
        parts.append('(caminho LIKE ? OR endpoint LIKE ? OR detalhe LIKE ? OR ip LIKE ? OR matricula LIKE ?)')
        params.extend([like] * 5)
    return ('WHERE ' + ' AND '.join(parts)) if parts else '', params


def query_events(filters: dict, page: int = 1, per_page: int = 50, limit_all: int | None = None):
    ensure_schema()
    where, params = _where(filters)
    conn = _connect()
    conn.row_factory = sqlite3.Row
    try:
        total = conn.execute(f'SELECT COUNT(*) FROM audit_eventos {where}', params).fetchone()[0]
        resumo = {row['categoria']: row['n'] for row in conn.execute(
            f'SELECT categoria, COUNT(*) AS n FROM audit_eventos {where} GROUP BY categoria', params)}
        if limit_all:
            rows = conn.execute(f'SELECT * FROM audit_eventos {where} ORDER BY id DESC LIMIT ?', params + [limit_all])
        else:
            offset = (max(1, page) - 1) * per_page
            rows = conn.execute(f'SELECT * FROM audit_eventos {where} ORDER BY id DESC LIMIT ? OFFSET ?',
                                params + [per_page, offset])
        items = [dict(r) for r in rows]
    finally:
        conn.close()
    return {'total': total, 'resumo': resumo, 'items': items}
