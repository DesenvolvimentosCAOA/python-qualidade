import logging
import os
import socket
import subprocess
import sys
from pathlib import Path
from app import create_app
from app.services import https_local
from app.services.rede import ip_do_servidor


PROJECT_ROOT = Path(__file__).resolve().parent


def _resolve_machine_ipv4(default: str = '127.0.0.1') -> str:
    return ip_do_servidor(default)


def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.getenv(name, default)))
    except Exception:
        return int(default)


PRODUCTION_HOST = _resolve_machine_ipv4()
MONITOR_TARGET_HOST = str(os.getenv('QAPP_MONITOR_HOST', PRODUCTION_HOST) or PRODUCTION_HOST).strip()


def _ensure_project_workdir() -> None:
    cwd = Path.cwd()
    if cwd != PROJECT_ROOT:
        os.chdir(PROJECT_ROOT)
        logging.info("Working directory changed to %s", PROJECT_ROOT)


def _monitor_enabled(debug: bool) -> bool:
    if os.name != 'nt':
        return False

    env_flag = str(os.getenv('QAPP_SERVER_MONITOR', '1') or '1').strip().lower()
    if env_flag in {'0', 'false', 'off', 'no'}:
        return False


    if debug:
        return os.environ.get('WERKZEUG_RUN_MAIN') != 'true'
    return True


def _start_monitor_window(host: str, port: int, debug: bool, scheme: str) -> None:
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
             '--port', str(int(port)), '--scheme', scheme, '--disk', 'D:\\', '--parent-pid', str(os.getpid())],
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
        port = app.config['QAPP_PORT']
    else:
        port = int(os.getenv('PORT', app.config['QAPP_PORT']))

    # Atrás do proxy (IIS) é ele que faz o HTTPS e o QAPP atende só o proxy. Sem proxy, produção atende em HTTPS no IP
    # da máquina (descoberto sozinho em app/services/rede.py; QAPP_PRODUCTION_HOST ou HOST forçam outro). Fora de
    # produção, todas as conexões (localhost incluso).
    proxy = app.config['QAPP_BEHIND_PROXY']
    if proxy:
        host = PRODUCTION_HOST
    else:
        host = os.getenv('HOST') or (PRODUCTION_HOST if env == 'production' else '0.0.0.0')
    _start_monitor_window(MONITOR_TARGET_HOST, _env_int('QAPP_MONITOR_PORT', port), debug=debug,
                          scheme='http' if proxy else 'https')
    threads = app.config['QAPP_WAITRESS_THREADS']
    # WhatsApp (Configurações): ponte Node sobe e desce junto com este processo. Com o reloader do modo
    # desenvolvimento, só no processo que atende (WERKZEUG_RUN_MAIN). QAPP_WHATSAPP=0 desliga.
    if not debug or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        from app.services.whatsapp import runtime as whatsapp_runtime
        whatsapp_runtime.iniciar()

    if proxy:
        from waitress import serve
        # ident: não anunciar "waitress" no cabeçalho Server.
        serve(app, host=host, port=port, threads=threads, ident='QAPP')
    else:
        endereco = PRODUCTION_HOST if host in ('0.0.0.0', '::') else host
        logging.info('QAPP (%s) em: https://%s:%s', env, endereco, port)
        if debug:
            # O depurador do Werkzeug executa código pelo navegador: nunca exposto na rede.
            app.run(host=host, port=port, debug=True, use_debugger=host.startswith('127.'),
                    ssl_context=https_local.certificado())
        else:
            https_local.servir(app, host, port, threads)
