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
        for key in ('request_id', 'endpoint', 'method', 'status', 'duration_ms', 'environment', 'code'):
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


def configure(app, root):
    root = Path(root)
    environment = os.environ.get('QAPP_ENV') or os.environ.get('FLASK_ENV') or 'development'
    if environment not in ('production', 'development', 'homologation'):
        environment = 'production'
    app.config.update(QAPP_ENV=environment, QAPP_WAITRESS_THREADS=4,
                      QAPP_PORT=8000 if environment == 'production' else 5000,
                      QAPP_LOG_DIR=str(root / 'logs'), QAPP_REQUEST_LOGS=True)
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
            app.config.update({key: values[key] for key in
                               ('QAPP_PORT', 'QAPP_WAITRESS_THREADS', 'QAPP_LOG_DIR', 'QAPP_REQUEST_LOGS')
                               if key in values})
        except (OSError, ValueError, TypeError):
            warnings.append('invalid_operations_config_defaults_used')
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

    app.register_blueprint(health)

    @app.before_request
    def begin():
        g.qapp_request_id = uuid.uuid4().hex
        g.qapp_request_start = time.monotonic()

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
