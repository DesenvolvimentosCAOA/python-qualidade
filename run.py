import logging
import os
import socket
import subprocess
import sys
from pathlib import Path
from app import create_app


PROJECT_ROOT = Path(__file__).resolve().parent


def _resolve_machine_ipv4(default: str = '127.0.0.1') -> str:
    env_host = str(os.getenv('QAPP_PRODUCTION_HOST', '') or '').strip()
    if env_host:
        return env_host

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(('8.8.8.8', 80))
            candidate = str(probe.getsockname()[0] or '').strip()
            if candidate and not candidate.startswith(('127.', '169.254.')):
                return candidate
    except OSError:
        pass

    try:
        for _, _, _, _, sockaddr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            candidate = str(sockaddr[0] or '').strip()
            if candidate and not candidate.startswith(('127.', '169.254.')):
                return candidate
    except OSError:
        pass

    return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.getenv(name, default)))
    except Exception:
        return int(default)


PRODUCTION_HOST = _resolve_machine_ipv4()
MONITOR_TARGET_HOST = str(os.getenv('QAPP_MONITOR_HOST', PRODUCTION_HOST) or PRODUCTION_HOST).strip()
MONITOR_TARGET_PORT = _env_int('QAPP_MONITOR_PORT', 8000)


def _ensure_project_workdir() -> None:
    cwd = Path.cwd()
    if cwd != PROJECT_ROOT:
        os.chdir(PROJECT_ROOT)
        logging.info("Working directory changed to %s", PROJECT_ROOT)


def _log_production_address(host: str, port: int) -> None:
    hints = []
    if host == '0.0.0.0':
        hints.append(f"http://127.0.0.1:{port}")
        local_ip = _resolve_machine_ipv4(default='127.0.0.1')
        if local_ip != '127.0.0.1':
            hints.append(f"http://{local_ip}:{port}")
    hints.append(f"http://{host}:{port}")

    logging.info("Application running (production) at: %s", ", ".join(hints))


def _monitor_enabled(debug: bool) -> bool:
    if os.name != 'nt':
        return False

    env_flag = str(os.getenv('QAPP_SERVER_MONITOR', '1') or '1').strip().lower()
    if env_flag in {'0', 'false', 'off', 'no'}:
        return False


    if debug:
        return os.environ.get('WERKZEUG_RUN_MAIN') != 'true'
    return True


def _start_monitor_window(host: str, port: int, debug: bool) -> None:
    if not _monitor_enabled(debug):
        return

    script_path = PROJECT_ROOT / 'scripts' / 'server_runtime_monitor.py'
    if not script_path.exists():
        logging.warning('Server monitor script not found: %s', script_path)
        return

    monitor_host = '127.0.0.1' if host in {'0.0.0.0', '::'} else host
    try:
        subprocess.Popen(
            [sys.executable, str(script_path), '--host', monitor_host,
             '--port', str(int(port)), '--disk', 'D:\\', '--parent-pid', str(os.getpid())],
            cwd=str(PROJECT_ROOT),
            creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0),
        )
        logging.info('Server monitor started in a new console window.')
    except Exception:
        logging.exception('Failed to start server monitor CMD window.')

app = create_app()

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s in %(module)s: %(message)s')
    _ensure_project_workdir()
    env = app.config['QAPP_ENV']
    debug = env == 'development'

    if env == 'production':
        host = PRODUCTION_HOST
        port = app.config['QAPP_PORT']
        _start_monitor_window(MONITOR_TARGET_HOST, MONITOR_TARGET_PORT, debug=False)
        try:
            from waitress import serve
        except ImportError as exc:
            raise SystemExit("waitress is required in production; install it with 'pip install waitress'") from exc
        _log_production_address(host, port)
        # ident: não anunciar "waitress" no cabeçalho Server.
        serve(app, host=host, port=port, threads=app.config['QAPP_WAITRESS_THREADS'], ident='QAPP')
    else:
        host = os.getenv('HOST', '127.0.0.1')
        port = int(os.getenv('PORT', app.config['QAPP_PORT']))
        _start_monitor_window(MONITOR_TARGET_HOST, MONITOR_TARGET_PORT, debug=debug)
        app.run(host=host, port=port, debug=debug)
