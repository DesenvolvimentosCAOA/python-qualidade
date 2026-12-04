"""Smoke-test a restored application with writes confined to its isolated copy."""
import argparse
from contextlib import closing
import ipaddress
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
from urllib.parse import unquote, urlsplit


def guard(isolated, original):
    def check(value, write=False):
        if isinstance(value, int) or value is None:
            return
        text = os.fsdecode(value)
        if text == ':memory:':
            return
        if text.startswith('file:'):
            text = unquote(urlsplit(text).path).lstrip('/')
        path = Path(text).resolve()
        inside = path.is_relative_to(isolated)
        if write and not inside:
            raise PermissionError('Homologation write outside isolated root blocked')
        if not write and not inside:
            if path.is_relative_to(original) and not path.is_relative_to(original / '.venv'):
                raise PermissionError('Production project read blocked in homologation')
            if path.drive.lower() == 'd:':
                raise PermissionError('Production media read blocked in homologation')

    def audit(event, args):
        if event == 'open':
            mode, flags = args[1], args[2]
            write = bool(mode and any(char in mode for char in 'wax+')) or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            check(args[0], write)
        elif event == 'sqlite3.connect':
            check(args[0], True)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.utime'):
            check(args[0], True)
        elif event in ('os.rename', 'os.link'):
            check(args[0], True)
            check(args[1], True)
        elif event in ('os.symlink', 'subprocess.Popen'):
            raise PermissionError('External processes and links blocked in homologation')
        elif event in ('socket.connect', 'socket.bind'):
            host = args[1][0]
            if host != 'localhost' and not ipaddress.ip_address(host).is_loopback:
                raise PermissionError('External network blocked in homologation')
    sys.addaudithook(audit)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--restore', required=True, type=Path)
    parser.add_argument('--serve', action='store_true')
    parser.add_argument('--port', type=int, default=5032)
    args = parser.parse_args()
    isolated = args.restore.resolve()
    report_path = isolated / 'restore-report.json'
    report = json.loads(report_path.read_text(encoding='utf-8'))
    if report['status'] != 'files_restored_verified':
        raise ValueError('Restore verification required before homologation')
    root = isolated / 'application'
    os.chdir(root)
    sys.path.insert(0, str(root))
    os.environ.update(QAPP_ENV='homologation', QAPP_SERVER_MONITOR='0',
                      QAPP_SQE_EVIDENCE_DIR=str(isolated / 'evidencias/SQE'),
                      QAPP_LOG_EVIDENCE_DIR=str(isolated / 'evidencias/LOG'),
                      QAPP_SALVAGE_PHOTO_DIR=str(isolated / 'salvage/Registros de Peças'),
                      QAPP_SUBPART_PHOTO_DIR=str(isolated / 'cadastros/Componente'),
                      SQE_OPERATIONAL_ASSET_ROOT=str(isolated / 'arquivo/Registro de Atividades'))
    os.environ.pop('QAPP_OPERATIONS_CONFIG', None)
    os.environ.pop('QAPP_USE_ENV_SECRET', None)
    guard(isolated, Path(__file__).resolve().parents[1])
    from app import create_app
    from app import db_sqlite
    from werkzeug.security import generate_password_hash
    app = create_app()
    if not Path(sys.modules['app'].__file__).resolve().is_relative_to(root):
        raise ValueError('Wrong application imported')
    client = app.test_client()
    checks = {}

    def get(path, expected):
        response = client.get(path)
        checks[path] = response.status_code
        if response.status_code != expected:
            raise ValueError(f'Smoke test failed: {path} status {response.status_code}')

    get('/health/live', 200)
    get('/health/ready', 200)
    get('/login', 200)
    get('/select_system', 302)
    username, password = 'homologation-' + secrets.token_hex(8), secrets.token_urlsafe(32)
    with closing(db_sqlite.get_conn('core')) as conn:
        conn.execute('INSERT INTO users (username,password_hash) VALUES (?,?)',
                     (username, generate_password_hash(password)))
        conn.commit()
    response = client.post('/login', data={'username': username, 'password': password})
    if response.status_code != 302 or not response.location.endswith('/select_system'):
        raise ValueError('Isolated login smoke test failed')
    checks['isolated_login'] = 302
    get('/select_system', 200)
    with closing(db_sqlite.get_conn('core')) as conn:
        admin = conn.execute('SELECT id FROM users WHERE username=?', ('0000000',)).fetchone()
    if admin is None:
        raise ValueError('Restored administrator record missing')
    with client.session_transaction() as session:
        session.clear()
        session.update(user_id=admin[0], username='0000000', perfil='Administrador')
    for path in ('/banco-dados', '/sqe/galpao/estoque', '/sqe/galpao/estoque/data',
                 '/sqe/dashboards/estoque', '/usuarios/acessos', '/usuarios/solicitacoes-senha',
                 '/salvage/registros/ids?modo=acompanhar'):
        get(path, 200)
    with client.session_transaction() as session:
        session.clear()
    get('/select_system', 302)
    report['application_smoke_test'] = {'status': 'passed', 'checks': checks,
                                       'production_access': 'blocked', 'network': 'loopback_only'}
    report_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('HOMOLOGATION SMOKE TEST PASSED', flush=True)
    if args.serve:
        from waitress import serve
        print(f'HOMOLOGATION: http://127.0.0.1:{args.port}/login', flush=True)
        serve(app, host='127.0.0.1', port=args.port, threads=4)


if __name__ == '__main__':
    main()
