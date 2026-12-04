"""Operational configuration, bounded logs and non-mutating health checks."""
from contextlib import closing
from datetime import datetime, timezone
import ipaddress
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sqlite3
import socket
import time
import uuid

from flask import Blueprint, g, jsonify, request


class OperationalFormatter(logging.Formatter):
    def format(self, record):
        # Never emit arbitrary messages, arguments, request bodies or exception text.
        value = {'timestamp': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                 'level': record.levelname, 'logger': record.name,
                 'event': getattr(record, 'event', 'runtime_message')}
        for key in ('request_id', 'endpoint', 'method', 'status', 'duration_ms', 'environment', 'code',
                    'csp_directive', 'csp_blocked_host', 'csp_document_path'):
            if hasattr(record, key):
                value[key] = getattr(record, key)
        if record.exc_info and record.exc_info[0]:
            value['exception_type'] = record.exc_info[0].__name__
            value['frames'] = []
            trace = record.exc_info[2]
            while trace:
                value['frames'].append({'module': Path(trace.tb_frame.f_code.co_filename).name,
                                        'function': trace.tb_frame.f_code.co_name, 'line': trace.tb_lineno})
                trace = trace.tb_next
        return json.dumps(value, ensure_ascii=True)


ENFORCED_CSP = "frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'"
# Política alvo, só observada (Report-Only). Endurecer depois de zerar violações legítimas no log
# (evento csp_violation_report_only) e de trocar o Tailwind da CDN por CSS compilado.
REPORT_ONLY_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.jsdelivr.net https://unpkg.com; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://fonts.googleapis.com; "
    "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net; "
    "img-src 'self' data: blob: https:; media-src 'self' blob:; connect-src 'self'; "
    "frame-src 'self'; worker-src 'self' blob:; frame-ancestors 'self'; object-src 'none'; "
    "base-uri 'self'; form-action 'self'; report-uri /csp-report"
)


def configure(app, root):
    root = Path(root)
    environment = os.environ.get('QAPP_ENV') or os.environ.get('FLASK_ENV') or 'development'
    if environment not in ('production', 'development', 'homologation'):
        environment = 'production'
    app.config.update(QAPP_ENV=environment, QAPP_WAITRESS_THREADS=4,
                      QAPP_PORT=8000 if environment == 'production' else 5000,
                      QAPP_LOG_DIR=str(root / 'logs'), QAPP_REQUEST_LOGS=True,
                      # Teto por requisição (upload). 1024 MB = padrão do Waitress; reduzir via config/env
                      # depois de conferir o maior vídeo de evidência real.
                      QAPP_MAX_UPLOAD_MB=1024)
    warnings = []
    path = Path(os.environ.get('QAPP_OPERATIONS_CONFIG') or root / 'config' / f'operations.{environment}.json')
    if path.exists():
        try:
            values = json.loads(path.read_text(encoding='utf-8'))
            for key in ('QAPP_WAITRESS_THREADS', 'QAPP_PORT'):
                if key in values:
                    number = values[key]
                    maximum = 128 if key == 'QAPP_WAITRESS_THREADS' else 65535
                    if type(number) is not int or not 1 <= number <= maximum:
                        raise ValueError('Invalid operational number')
            if 'QAPP_REQUEST_LOGS' in values and type(values['QAPP_REQUEST_LOGS']) is not bool:
                raise ValueError('Invalid request logging flag')
            if 'QAPP_LOG_DIR' in values and not isinstance(values['QAPP_LOG_DIR'], str):
                raise ValueError('Invalid log directory')
            if 'QAPP_MAX_UPLOAD_MB' in values and (type(values['QAPP_MAX_UPLOAD_MB']) is not int
                                                   or not 1 <= values['QAPP_MAX_UPLOAD_MB'] <= 4096):
                raise ValueError('Invalid upload limit')
            app.config.update({key: values[key] for key in
                               ('QAPP_PORT', 'QAPP_WAITRESS_THREADS', 'QAPP_LOG_DIR', 'QAPP_REQUEST_LOGS',
                                'QAPP_MAX_UPLOAD_MB')
                               if key in values})
        except (OSError, ValueError, TypeError):
            warnings.append('invalid_operations_config_defaults_used')
    env_upload = os.environ.get('QAPP_MAX_UPLOAD_MB', '').strip()
    if env_upload:
        if env_upload.isdigit() and 1 <= int(env_upload) <= 4096:
            app.config['QAPP_MAX_UPLOAD_MB'] = int(env_upload)
        else:
            warnings.append('invalid_upload_limit_default_used')
    app.config['MAX_CONTENT_LENGTH'] = int(app.config['QAPP_MAX_UPLOAD_MB']) * 1024 * 1024
    # Atrás do proxy HTTPS (IIS/ARR): confiar em UM salto de X-Forwarded-For/Proto/Host. Só ativar com o
    # Waitress ouvindo em 127.0.0.1; exposto direto, o cliente poderia forjar IP (limite de login) e https.
    if os.environ.get('QAPP_BEHIND_PROXY') == '1':
        from werkzeug.middleware.proxy_fix import ProxyFix
        if not isinstance(app.wsgi_app, ProxyFix):
            app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
        app.config['SESSION_COOKIE_SECURE'] = True
        app.config['QAPP_BEHIND_PROXY'] = True
    else:
        app.config['QAPP_BEHIND_PROXY'] = False
    # Secret migration remains opt-in after the previous service outage.
    key = os.environ.get('QAPP_SECRET_KEY', '') if os.environ.get('QAPP_USE_ENV_SECRET') == '1' else ''
    if len(key) >= 32:
        app.config['SECRET_KEY'] = key
    elif key:
        warnings.append('invalid_optional_secret_legacy_preserved')
    else:
        warnings.append('legacy_secret_preserved')
    logger = logging.getLogger('qapp.operations')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    log_path = Path(app.config['QAPP_LOG_DIR'])
    if not log_path.is_absolute():
        log_path = root / log_path
    desired = str(log_path / 'operations.jsonl')
    if not any(getattr(handler, 'baseFilename', None) == desired for handler in logger.handlers):
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            handler.close()
        try:
            log_path.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(desired, maxBytes=10 * 1024 * 1024, backupCount=7, encoding='utf-8')
        except OSError:
            handler = logging.StreamHandler()
            warnings.append('log_file_unavailable_stderr_used')
        handler.setFormatter(OperationalFormatter())
        logger.addHandler(handler)
    for warning in warnings:
        logger.warning('', extra={'event': 'configuration_warning', 'code': warning})
    logger.info('', extra={'event': 'application_configured', 'environment': environment})
    app.extensions['qapp_operations_logger'] = logger
    root_logger = logging.getLogger()
    for old in list(root_logger.handlers):
        root_logger.removeHandler(old)
    root_logger.setLevel(logging.INFO)
    for handler in logger.handlers:
        root_logger.addHandler(handler)
    for old in list(app.logger.handlers):
        app.logger.removeHandler(old)
    app.logger.propagate = True


def database_ready(paths):
    for path in paths:
        try:
            with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=1)) as conn:
                conn.execute('SELECT name FROM sqlite_master LIMIT 1').fetchall()
        except (OSError, sqlite3.Error):
            return False
    return True


def register(app, database_paths):
    logger = app.extensions['qapp_operations_logger']
    health = Blueprint('operations', __name__)
    local_addresses = {'127.0.0.1', '::1'}
    try:
        local_addresses.update(item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None))
    except OSError:
        pass

    @health.get('/health/live')
    def live():
        response = jsonify(status='ok')
        response.headers['Cache-Control'] = 'no-store'
        return response

    @health.get('/health/ready')
    def ready():
        try:
            local = ipaddress.ip_address(request.remote_addr or '').is_loopback or request.remote_addr in local_addresses
        except ValueError:
            local = False
        if not local:
            return jsonify(status='forbidden'), 403
        ok = database_ready(database_paths)
        response = jsonify(status='ok' if ok else 'unavailable')
        response.headers['Cache-Control'] = 'no-store'
        return response, 200 if ok else 503

    csp_seen: set = set()

    @health.post('/csp-report')
    def csp_report():
        """Recebe violações do CSP Report-Only; registra cada combinação uma vez por processo, sem corpo bruto."""
        if (request.content_length or 0) > 16 * 1024:
            return '', 204
        payload = request.get_json(force=True, silent=True) or {}
        report = payload.get('csp-report') if isinstance(payload, dict) else None
        if not isinstance(report, dict):
            return '', 204
        from urllib.parse import urlsplit

        def _host(value):
            text = str(value or '')
            return (urlsplit(text).netloc or text.split(':', 1)[0])[:120]

        directive = str(report.get('effective-directive') or report.get('violated-directive') or '')[:60]
        blocked = _host(report.get('blocked-uri'))
        path = urlsplit(str(report.get('document-uri') or '')).path[:160]
        key = (directive, blocked, path)
        if key not in csp_seen and len(csp_seen) < 2000:
            csp_seen.add(key)
            logger.warning('', extra={'event': 'csp_violation_report_only', 'csp_directive': directive,
                                       'csp_blocked_host': blocked, 'csp_document_path': path})
        return '', 204

    app.register_blueprint(health)

    @app.after_request
    def security_headers(response):
        headers = response.headers
        headers.setdefault('X-Content-Type-Options', 'nosniff')
        headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        headers.setdefault('Referrer-Policy', 'same-origin')
        headers.setdefault('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=()')
        headers.setdefault('Cross-Origin-Opener-Policy', 'same-origin')
        # Efetivo só o que não depende dos CDNs/scripts inline atuais; rotas com CSP própria (mídia) mantêm a sua.
        headers.setdefault('Content-Security-Policy', ENFORCED_CSP)
        headers.setdefault('Content-Security-Policy-Report-Only', REPORT_ONLY_CSP)
        if request.is_secure:
            headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
        if (request.endpoint != 'static' and 'Cache-Control' not in headers
                and response.mimetype in ('text/html', 'application/json')):
            headers['Cache-Control'] = 'no-store'  # telas/dados internos não ficam no cache de PCs compartilhados
        return response

    @app.before_request
    def begin():
        g.qapp_request_id = uuid.uuid4().hex
        g.qapp_request_start = time.monotonic()

    @app.after_request
    def static_cache(response):
        # Estáticos versionados (?v=...) ficam 1 dia em cache; os demais, 5 min. Sem isso o
        # navegador revalidava ~30 arquivos a cada página e ocupava as 4 threads do Waitress.
        if request.endpoint == 'static' and response.status_code in (200, 304):
            max_age = 86400 if request.args.get('v') else 300
            response.headers['Cache-Control'] = f'public, max-age={max_age}'
        return response

    @app.after_request
    def complete(response):
        request_id = getattr(g, 'qapp_request_id', uuid.uuid4().hex)
        response.headers['X-QAPP-Request-ID'] = request_id
        if app.config['QAPP_REQUEST_LOGS'] and request.endpoint != 'static':
            logger.info('', extra={'event': 'request_completed', 'request_id': request_id,
                                  'endpoint': request.endpoint or 'unmatched', 'method': request.method,
                                  'status': response.status_code,
                                  'duration_ms': round((time.monotonic() - getattr(g, 'qapp_request_start', time.monotonic())) * 1000, 2)})
        return response

    from flask import got_request_exception

    def exception(sender, exception, **kwargs):
        logger.error('', exc_info=(type(exception), exception, exception.__traceback__),
                     extra={'event': 'request_exception', 'request_id': getattr(g, 'qapp_request_id', ''),
                            'endpoint': request.endpoint or 'unmatched'})

    got_request_exception.connect(exception, app, weak=False)
