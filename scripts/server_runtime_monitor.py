from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import psutil  # Opcional: presente na .venv, mas o monitor funciona sem ele.
except Exception:  # pragma: no cover
    psutil = None

try:
    import msvcrt
except ImportError:  # pragma: no cover
    msvcrt = None


PROJECT_ROOT = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == 'nt'
ANSI_RE = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
SPARK_CHARS = '▁▂▃▄▅▆▇█'
BACKUP_DIR_RE = re.compile(r'^QAPP_(\d{8}T\d{6})_\d+Z$')
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


# --------------------------------------------------------------------------- estilo

class Style:
    CODES = {
        'reset': '0', 'bold': '1', 'dim': '2',
        'red': '91', 'green': '92', 'yellow': '93', 'blue': '94', 'magenta': '95', 'cyan': '96',
        'white': '97', 'gray': '90',
        'ok': '42;30', 'bad': '41;97', 'warn': '43;30', 'info': '44;97', 'title': '46;30',
    }

    def __init__(self, enabled: bool):
        self.enabled = enabled
        for name, code in self.CODES.items():
            setattr(self, name, f'\x1b[{code}m' if enabled else '')

    def paint(self, text: str, *styles: str) -> str:
        if not self.enabled or not styles:
            return text
        return ''.join(styles) + text + self.reset

    def level(self, pct: float | None, warn: float = 70.0, crit: float = 90.0) -> str:
        if pct is None:
            return self.gray
        if pct >= crit:
            return self.red
        if pct >= warn:
            return self.yellow
        return self.green


def _enable_ansi() -> bool:
    if not sys.stdout.isatty():
        return False
    if not IS_WINDOWS:
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if mode.value & 0x0004:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def _owns_console() -> bool:
    """True quando a janela foi criada só para o monitor (duplo clique / nova janela)."""
    if not IS_WINDOWS:
        return False
    try:
        buffer = (ctypes.c_ulong * 4)()
        return ctypes.windll.kernel32.GetConsoleProcessList(buffer, 4) == 1
    except Exception:
        return False


def _visible_len(text: str) -> int:
    return len(ANSI_RE.sub('', text))


def _pad(text: str, width: int) -> str:
    return text + ' ' * max(width - _visible_len(text), 0)


def _truncate(text: str, width: int) -> str:
    return text if len(text) <= width else text[:max(width - 1, 0)] + '…'


# --------------------------------------------------------------------------- formatação

def _human_bytes(value: float) -> str:
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    size = float(max(value, 0))
    index = 0
    while size >= 1024.0 and index < len(units) - 1:
        size /= 1024.0
        index += 1
    return f'{size:.1f} {units[index]}' if index else f'{int(size)} B'


def _fmt_span(seconds: float | None) -> str:
    if seconds is None:
        return '—'
    seconds = int(max(seconds, 0))
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f'{days}d {hours:02d}h'
    if hours:
        return f'{hours}h {minutes:02d}m'
    if minutes:
        return f'{minutes}m {secs:02d}s'
    return f'{secs}s'


def _fmt_ms(value: float | None) -> str:
    if value is None:
        return '—'
    return f'{value / 1000:.2f} s' if value >= 1000 else f'{value:.0f} ms'


def _now_local() -> datetime:
    return datetime.now().astimezone()


def _parse_ts(value) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _sparkline(values, low: float = 0.0, high: float | None = None) -> str:
    items = list(values)
    if not items:
        return ''
    top = high if high is not None else max((v for v in items if v is not None), default=0) or 1.0
    out = []
    for value in items:
        if value is None:
            out.append(' ')
            continue
        ratio = (value - low) / (top - low) if top > low else 0.0
        out.append(SPARK_CHARS[min(max(int(ratio * (len(SPARK_CHARS) - 1) + 0.5), 0), len(SPARK_CHARS) - 1)])
    return ''.join(out)


# --------------------------------------------------------------------------- sistema (Windows/ctypes)

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ('dwLength', ctypes.c_ulong),
        ('dwMemoryLoad', ctypes.c_ulong),
        ('ullTotalPhys', ctypes.c_ulonglong),
        ('ullAvailPhys', ctypes.c_ulonglong),
        ('ullTotalPageFile', ctypes.c_ulonglong),
        ('ullAvailPageFile', ctypes.c_ulonglong),
        ('ullTotalVirtual', ctypes.c_ulonglong),
        ('ullAvailVirtual', ctypes.c_ulonglong),
        ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [('low', ctypes.c_ulong), ('high', ctypes.c_ulong)]


def _memory_stats() -> tuple[int, int, float] | None:
    if psutil is not None:
        try:
            mem = psutil.virtual_memory()
            return int(mem.used), int(mem.total), float(mem.percent)
        except Exception:
            pass
    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return None
        total = int(stat.ullTotalPhys)
        used = max(total - int(stat.ullAvailPhys), 0)
        return used, total, (used / total * 100.0) if total > 0 else 0.0
    except Exception:
        return None


def _swap_stats() -> tuple[int, int, float] | None:
    if psutil is None:
        return None
    try:
        swap = psutil.swap_memory()
        return int(swap.used), int(swap.total), float(swap.percent)
    except Exception:
        return None


def _disk_stats(path: str) -> tuple[int, int, float] | None:
    target = str(path or '').strip()
    if not target or not os.path.exists(target):
        return None
    try:
        usage = shutil.disk_usage(target)
        total = int(usage.total)
        return int(usage.used), total, (usage.used / total * 100.0) if total > 0 else 0.0
    except Exception:
        return None


def _system_uptime() -> float | None:
    if psutil is not None:
        try:
            return time.time() - psutil.boot_time()
        except Exception:
            pass
    try:
        tick = ctypes.windll.kernel32.GetTickCount64
        tick.restype = ctypes.c_ulonglong
        return tick() / 1000.0
    except Exception:
        return None


class CpuSampler:
    def __init__(self):
        self._last: tuple[int, int, int] | None = None
        if psutil is not None:
            psutil.cpu_percent(None)
        else:
            self._sample()

    def _sample(self) -> float | None:
        try:
            idle, kernel, user = FILETIME(), FILETIME(), FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return None
        except Exception:
            return None
        current = tuple((ft.high << 32) | ft.low for ft in (idle, kernel, user))
        previous, self._last = self._last, current
        if previous is None:
            return None
        d_idle, d_kernel, d_user = (c - p for c, p in zip(current, previous))
        total = d_kernel + d_user  # kernel já inclui idle
        return max(min((total - d_idle) / total * 100.0, 100.0), 0.0) if total > 0 else None

    def percent(self) -> float | None:
        if psutil is not None:
            try:
                return float(psutil.cpu_percent(None))
            except Exception:
                return None
        return self._sample()


def _cpu_details() -> str:
    if psutil is None:
        return f'{os.cpu_count() or "?"} núcleos'
    parts = []
    try:
        parts.append(f'{psutil.cpu_count(logical=False) or "?"}C/{psutil.cpu_count()}T')
    except Exception:
        pass
    try:
        freq = psutil.cpu_freq()
        if freq and freq.current:
            parts.append(f'{freq.current / 1000:.2f} GHz')
    except Exception:
        pass
    return ' · '.join(parts)


# --------------------------------------------------------------------------- temperatura (thread própria)

def _extract_ints(text: str) -> list[int]:
    return [int(token) for token in re.findall(r'\d+', text or '')]


def _convert_raw_temp_to_c(raw_value: int) -> float | None:
    # WMI thermal value commonly reported in tenths of Kelvin.
    celsius = (float(raw_value) / 10.0) - 273.15
    if -40.0 <= celsius <= 180.0:
        return celsius
    return None


def _cpu_temps_from_powershell() -> list[float]:
    command = [
        'powershell',
        '-NoProfile',
        '-Command',
        "(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue | Select-Object -ExpandProperty CurrentTemperature) -join ' '",
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW)
    if result.returncode != 0:
        return []
    return [c for c in (_convert_raw_temp_to_c(raw) for raw in _extract_ints(result.stdout)) if c is not None]


def _cpu_temps_from_wmic() -> list[float]:
    command = [
        'wmic',
        '/namespace:\\\\root\\wmi',
        'PATH',
        'MSAcpi_ThermalZoneTemperature',
        'get',
        'CurrentTemperature',
        '/value',
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW)
    if result.returncode != 0:
        return []
    return [c for c in (_convert_raw_temp_to_c(raw) for raw in _extract_ints(result.stdout)) if c is not None]


def _cpu_temperature_c() -> float | None:
    for provider in (_cpu_temps_from_powershell, _cpu_temps_from_wmic):
        try:
            values = provider()
        except Exception:
            values = []
        if values:
            return max(values)
    return None


class TemperatureProbe:
    """Lê a temperatura em segundo plano: o PowerShell leva ~1 s e travaria a tela."""

    def __init__(self, interval: float = 60.0):
        self.value: float | None = None
        self.ready = False
        self._interval = interval
        threading.Thread(target=self._run, name='temp-probe', daemon=True).start()

    def _run(self) -> None:
        while True:
            self.value = _cpu_temperature_c()
            self.ready = True
            time.sleep(self._interval)


# --------------------------------------------------------------------------- servidor

def _resolve_machine_ipv4(default: str = '127.0.0.1') -> str:
    env_host = str(os.getenv('QAPP_MONITOR_HOST') or os.getenv('QAPP_PRODUCTION_HOST') or '').strip()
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


def _tcp_latency_ms(host: str, port: int) -> float | None:
    start = time.perf_counter()
    try:
        with socket.create_connection((host, int(port)), timeout=1.5):
            return (time.perf_counter() - start) * 1000.0
    except OSError:
        return None


# Sem proxy: o alvo é a própria máquina/rede interna.
_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_probe(url: str, timeout: float = 3.0) -> dict:
    start = time.perf_counter()
    try:
        with _HTTP.open(url, timeout=timeout) as response:
            status, body = response.status, response.read(512)
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read(512)
    except Exception as exc:
        return {'http': None, 'ms': None, 'status': '', 'error': type(exc).__name__}
    try:
        payload = json.loads(body.decode('utf-8', 'replace')).get('status', '')
    except Exception:
        payload = ''
    return {'http': status, 'ms': (time.perf_counter() - start) * 1000.0, 'status': str(payload), 'error': ''}


def _is_process_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    try:
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if handle == 0:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    except Exception:
        return True


class ServerProcess:
    """Localiza o processo que escuta na porta (ou o PID pai) e coleta métricas dele."""

    def __init__(self, port: int, parent_pid: int):
        self.port = port
        self.parent_pid = parent_pid
        self.proc = None
        self._next_lookup = 0.0

    def _listening_pid(self) -> int | None:
        try:
            for conn in psutil.net_connections('tcp'):
                if conn.status == psutil.CONN_LISTEN and conn.laddr and conn.laddr.port == self.port and conn.pid:
                    return int(conn.pid)
        except Exception:
            return None
        return None

    def _resolve(self):
        try:
            if self.proc is not None and self.proc.is_running():
                return self.proc
        except Exception:
            pass
        self.proc = None
        now = time.monotonic()
        if now < self._next_lookup:
            return None
        self._next_lookup = now + 10.0
        for pid in (self._listening_pid(), self.parent_pid or None):
            if not pid:
                continue
            try:
                proc = psutil.Process(pid)
                proc.cpu_percent(None)
                self.proc = proc
                return proc
            except Exception:
                continue
        return None

    def snapshot(self) -> dict | None:
        if psutil is None:
            return None
        proc = self._resolve()
        if proc is None:
            return None
        info: dict = {'pid': proc.pid}
        readers = {
            'name': proc.name,
            'started': proc.create_time,
            'cpu': lambda: proc.cpu_percent(None) / max(psutil.cpu_count() or 1, 1),
            'rss': lambda: proc.memory_info().rss,
            'threads': proc.num_threads,
            'handles': getattr(proc, 'num_handles', lambda: None),
        }
        with proc.oneshot():
            for key, reader in readers.items():
                try:
                    info[key] = reader()
                except Exception:
                    info[key] = None  # AccessDenied quando o serviço roda com outra conta
        return info


def _connection_stats(port: int) -> dict | None:
    if psutil is None:
        return None
    try:
        conns = psutil.net_connections('tcp')
    except Exception:
        return None
    established = [c for c in conns if c.laddr and c.laddr.port == port and c.status == psutil.CONN_ESTABLISHED]
    waiting = sum(1 for c in conns if c.laddr and c.laddr.port == port and c.status == psutil.CONN_TIME_WAIT)
    clients = {c.raddr.ip for c in established if c.raddr}
    return {'established': len(established), 'clients': len(clients), 'time_wait': waiting}


class NetworkRate:
    def __init__(self):
        self._last = None

    def sample(self) -> tuple[float, float] | None:
        if psutil is None:
            return None
        try:
            counters = psutil.net_io_counters()
        except Exception:
            return None
        now = time.monotonic()
        previous, self._last = self._last, (now, counters.bytes_recv, counters.bytes_sent)
        if previous is None or now <= previous[0]:
            return None
        elapsed = now - previous[0]
        return (counters.bytes_recv - previous[1]) / elapsed, (counters.bytes_sent - previous[2]) / elapsed


# --------------------------------------------------------------------------- logs e operação

def _read_tail(path: Path, max_bytes: int) -> list[bytes]:
    with open(path, 'rb') as handle:
        size = handle.seek(0, os.SEEK_END)
        offset = max(size - max_bytes, 0)
        handle.seek(offset)
        lines = handle.read().splitlines()
    return lines[1:] if offset and lines else lines


class RequestLog:
    """Lê só o final de logs/operations.jsonl (eventos request_completed)."""

    def __init__(self, path: Path, tail_bytes: int = 2 * 1024 * 1024):
        self.path = path
        self.tail_bytes = tail_bytes
        self._key = None
        self.records: list[tuple[datetime, str, int, float, str]] = []
        self.truncated = False

    def refresh(self) -> bool:
        try:
            stat = self.path.stat()
        except OSError:
            self.records, self._key = [], None
            return False
        key = (stat.st_size, stat.st_mtime_ns)
        if key == self._key:
            return True
        try:
            lines = _read_tail(self.path, self.tail_bytes)
        except OSError:
            return False
        records = []
        for raw in lines:
            if b'request_completed' not in raw:
                continue
            try:
                item = json.loads(raw)
                endpoint = str(item.get('endpoint') or '?')
                if endpoint.startswith('operations.'):
                    continue  # /health/* — inclui as sondas do próprio monitor
                stamp = _parse_ts(item.get('timestamp'))
                if stamp is None:
                    continue
                records.append((stamp, str(item.get('method') or ''), int(item.get('status') or 0),
                                float(item.get('duration_ms') or 0.0), endpoint))
            except (ValueError, TypeError):
                continue
        self.records = records
        self.truncated = stat.st_size > self.tail_bytes
        self._key = key
        return True

    def window_stats(self, minutes: int) -> dict:
        now = datetime.now(timezone.utc)
        start = now - timedelta(minutes=minutes)
        rows = [r for r in self.records if r[0] >= start]
        covered_from = self.records[0][0] if self.records else None
        stats = {
            'rows': rows,
            'partial': bool(self.truncated and covered_from and covered_from > start),
            'buckets': Counter(),
            'durations': sorted(r[3] for r in rows),
        }
        for _, _, status, _, _ in rows:
            stats['buckets'][f'{status // 100}xx'] += 1
        per_endpoint: dict[str, list[float]] = defaultdict(list)
        for _, _, _, duration, endpoint in rows:
            per_endpoint[endpoint].append(duration)
        stats['slowest'] = sorted(((sum(v) / len(v), len(v), k) for k, v in per_endpoint.items()), reverse=True)[:3]
        stats['busiest'] = sorted(((len(v), k) for k, v in per_endpoint.items()), reverse=True)[:3]
        stats['errors'] = [r for r in rows if r[2] >= 500][-3:]

        # Requisições por minuto nos últimos 30 min (espaço = sem cobertura no trecho lido do log).
        per_minute = Counter(int((now - r[0]).total_seconds() // 60) for r in self.records
                             if (now - r[0]).total_seconds() < 1800)
        history = []
        for age in range(29, -1, -1):
            minute_start = now - timedelta(minutes=age + 1)
            history.append(None if covered_from and self.truncated and covered_from > minute_start
                           else per_minute.get(age, 0))
        stats['history'] = history
        return stats


def _last_health_check(path: Path) -> dict | None:
    try:
        lines = _read_tail(path, 4096)
    except OSError:
        return None
    for raw in reversed(lines):
        try:
            item = json.loads(raw.decode('utf-8-sig', 'replace'))
        except ValueError:
            continue
        if item.get('event') == 'health_check':
            return {'ready': bool(item.get('ready')), 'when': _parse_ts(item.get('timestamp')),
                    'error': str(item.get('error_type') or '')}
    return None


class BackupInfo:
    def __init__(self, root: Path, ttl: float = 60.0):
        self.root = root
        self.ttl = ttl
        self._cache = None
        self._expires = 0.0

    def latest(self) -> dict | None:
        now = time.monotonic()
        if now < self._expires:
            return self._cache
        self._expires = now + self.ttl
        result = None
        try:
            names = [entry.name for entry in os.scandir(self.root) if entry.is_dir()]
        except OSError:
            names = []
        snapshots = sorted((m.group(1), name) for name in names if (m := BACKUP_DIR_RE.match(name)))
        if snapshots:
            stamp, name = snapshots[-1]
            when = datetime.strptime(stamp, '%Y%m%dT%H%M%S').replace(tzinfo=timezone.utc)
            result = {'name': name, 'when': when, 'count': len(snapshots)}
        self._cache = result
        return result


# --------------------------------------------------------------------------- tela

class Monitor:
    def __init__(self, args, style: Style):
        self.args = args
        self.s = style
        self.host = str(args.host)
        self.port = int(args.port)
        system_drive = (os.getenv('SystemDrive') or 'C:') + '\\'
        disks = [system_drive] + list(args.disk or ['D:\\'])
        self.disks = list(dict.fromkeys(d.upper() if len(d) <= 3 else d for d in disks))
        self.cpu = CpuSampler()
        self.temp = TemperatureProbe()
        self.server = ServerProcess(self.port, int(args.parent_pid or 0))
        self.net = NetworkRate()
        self.net.sample()
        self.requests = RequestLog(Path(args.log_dir) / 'operations.jsonl')
        self.health_log = Path(args.log_dir) / 'health.jsonl'
        self.backups = BackupInfo(Path(args.backup_dir))
        self.cpu_hist: deque = deque(maxlen=30)
        self.ram_hist: deque = deque(maxlen=30)
        self.lat_hist: deque = deque(maxlen=30)
        self.started = time.monotonic()
        self.ready_cache: dict | None = None
        self.ready_expires = 0.0
        self.was_online: bool | None = None
        self.state_since = time.monotonic()

    # ---- blocos auxiliares

    def bar(self, pct: float | None, width: int, warn: float = 70.0, crit: float = 90.0) -> str:
        s = self.s
        if pct is None:
            return s.paint('·' * width, s.gray)
        filled = int(round(min(max(pct, 0.0), 100.0) / 100.0 * width))
        return s.paint('█' * filled, s.level(pct, warn, crit)) + s.paint('░' * (width - filled), s.gray)

    def section(self, title: str, width: int, extra: str = '') -> str:
        s = self.s
        head = s.paint(f' {title} ', s.title, s.bold)
        tail = f' {extra} ' if extra else ' '
        return head + s.paint(tail, s.gray) + s.paint('─' * max(width - _visible_len(head) - len(tail), 0), s.gray)

    def label(self, text: str) -> str:
        return '  ' + self.s.paint(f'{text:<15}', self.s.cyan)

    # ---- montagem

    def render(self, width: int, height: int) -> list[str]:
        s = self.s
        now = _now_local()
        lines: list[str] = []
        alerts: list[tuple[str, str]] = []
        bar_w = max(min(width - 70, 30), 10)

        # coleta
        latency = _tcp_latency_ms(self.host, self.port)
        online = latency is not None
        if online != self.was_online:
            self.was_online, self.state_since = online, time.monotonic()
        live = _http_probe(f'http://{self.host}:{self.port}/health/live') if online else None
        if online and time.monotonic() >= self.ready_expires:
            self.ready_cache = _http_probe(f'http://{self.host}:{self.port}/health/ready')
            self.ready_expires = time.monotonic() + 15.0
        ready = self.ready_cache if online else None
        self.lat_hist.append(latency)
        cpu_pct = self.cpu.percent()
        memory = _memory_stats()
        self.cpu_hist.append(cpu_pct)
        self.ram_hist.append(memory[2] if memory else None)

        # cabeçalho
        title = s.paint(' ◆ QAPP ', s.info, s.bold) + s.paint(' SERVER MONITOR', s.bold, s.white)
        clock = s.paint(now.strftime('%d/%m/%Y %H:%M:%S'), s.bold, s.yellow)
        host_name = s.paint(socket.gethostname(), s.magenta)
        right = f'{host_name}  {clock} '
        lines.append(s.paint('╭' + '─' * (width - 2) + '╮', s.blue))
        inner = _pad(' ' + title, width - 2 - _visible_len(right)) + right
        lines.append(s.paint('│', s.blue) + inner + s.paint('│', s.blue))
        lines.append(s.paint('╰' + '─' * (width - 2) + '╯', s.blue))
        alert_index = len(lines)

        # servidor
        lines.append(self.section('SERVIDOR', width, f'http://{self.host}:{self.port}'))
        state_for = _fmt_span(time.monotonic() - self.state_since)
        if online:
            pill = s.paint(' ● ONLINE ', s.ok, s.bold)
            lat = s.paint(f'TCP {latency:.0f} ms', s.level(latency, 50, 300))
            spark = s.paint(_sparkline([v or 0 for v in self.lat_hist]), s.green)
            lines.append(f'{self.label("Status")}{pill}  {lat}  {spark}  {s.paint(f"há {state_for}", s.gray)}')
        else:
            pill = s.paint(' ✖ OFFLINE ', s.bad, s.bold)
            lines.append(f'{self.label("Status")}{pill}  {s.paint(f"porta {self.port} sem resposta há {state_for}", s.red)}')
            alerts.append(('crit', f'Servidor OFFLINE em {self.host}:{self.port}'))

        def probe_text(result: dict | None, name: str) -> str:
            if result is None:
                return s.paint(f'{name} —', s.gray)
            if result['http'] is None:
                return s.paint(f'{name} ✖ {result["error"]}', s.red)
            good = result['http'] == 200 and result['status'] == 'ok'
            color = s.green if good else (s.yellow if result['http'] == 403 else s.red)
            icon = '✔' if good else '!'
            detail = result['status'] or str(result['http'])
            return s.paint(f'{name} {icon} {result["http"]} {detail}', color) + s.paint(f' {_fmt_ms(result["ms"])}', s.gray)

        lines.append(f'{self.label("Health")}{probe_text(live, "/live")}   {probe_text(ready, "/ready")}')
        if online and ready and ready['http'] == 503:
            alerts.append(('crit', 'Health /ready indisponível: algum banco não abriu'))
        if online and live and live['http'] not in (200, None):
            alerts.append(('warn', f'Health /live respondeu HTTP {live["http"]}'))

        proc = self.server.snapshot()
        if proc is None:
            note = 'psutil indisponível' if psutil is None else 'processo não localizado'
            lines.append(f'{self.label("Processo")}{s.paint(note, s.gray)}')
        else:
            uptime = time.time() - proc['started'] if proc.get('started') else None
            parts = [s.paint(f'PID {proc["pid"]}', s.bold, s.white)]
            if proc.get('name'):
                parts.append(s.paint(proc['name'], s.magenta))
            parts.append('up ' + s.paint(_fmt_span(uptime), s.green))
            if proc.get('cpu') is not None:
                parts.append('CPU ' + s.paint(f'{proc["cpu"]:.1f}%', s.level(proc['cpu'], 50, 85)))
            if proc.get('rss') is not None:
                parts.append('RAM ' + s.paint(_human_bytes(proc['rss']), s.white))
            if proc.get('threads') is not None:
                parts.append(s.paint(f'{proc["threads"]} threads', s.white))
            if proc.get('handles') is not None:
                parts.append(s.paint(f'{proc["handles"]} handles', s.gray))
            if all(proc.get(k) is None for k in ('cpu', 'rss', 'threads')):
                parts.append(s.paint('(sem permissão p/ detalhes)', s.gray))
            lines.append(self.label('Processo') + s.paint(' · ', s.gray).join(parts))

        conns = _connection_stats(self.port)
        if conns is not None:
            color = s.level(conns['established'], 60, 120)
            lines.append(f'{self.label("Conexões")}{s.paint(str(conns["established"]), color, s.bold)} ativas'
                         f'{s.paint(" · ", s.gray)}{s.paint(str(conns["clients"]), s.cyan, s.bold)} clientes (IPs)'
                         f'{s.paint(" · ", s.gray)}{s.paint(str(conns["time_wait"]), s.gray)} em TIME_WAIT')

        # sistema
        sys_uptime = _system_uptime()
        lines.append(self.section('SISTEMA', width, f'Windows up {_fmt_span(sys_uptime)}' if IS_WINDOWS else ''))
        cpu_txt = f'{cpu_pct:5.1f}%' if cpu_pct is not None else '  —  '
        if self.temp.value is not None:
            temp = s.paint(f'{self.temp.value:.0f} °C', s.level(self.temp.value, 70, 85))
        else:
            temp = s.paint('lendo…' if not self.temp.ready else 'sensor N/D', s.gray)
        lines.append(f'{self.label("CPU")}{self.bar(cpu_pct, bar_w)} {s.paint(cpu_txt, s.level(cpu_pct), s.bold)}  '
                     f'{s.paint(_sparkline(self.cpu_hist, 0, 100), s.level(cpu_pct))}  '
                     f'{s.paint(_cpu_details(), s.gray)} · {temp}')
        if cpu_pct is not None and cpu_pct >= 90:
            alerts.append(('warn', f'CPU em {cpu_pct:.0f}%'))
        if self.temp.value is not None and self.temp.value >= 85:
            alerts.append(('crit', f'Temperatura da CPU em {self.temp.value:.0f} °C'))

        if memory is None:
            lines.append(f'{self.label("RAM")}{s.paint("não foi possível ler", s.gray)}')
        else:
            used, total, pct = memory
            lines.append(f'{self.label("RAM")}{self.bar(pct, bar_w)} {s.paint(f"{pct:5.1f}%", s.level(pct), s.bold)}  '
                         f'{s.paint(_sparkline(self.ram_hist, 0, 100), s.level(pct))}  '
                         f'{s.paint(_human_bytes(used), s.white)} / {_human_bytes(total)}  '
                         f'{s.paint("livre " + _human_bytes(total - used), s.gray)}')
            if pct >= 90:
                alerts.append(('warn', f'RAM em {pct:.0f}%'))

        swap = _swap_stats()
        if swap is not None and swap[1] > 0:
            used, total, pct = swap
            lines.append(f'{self.label("Paginação")}{self.bar(pct, bar_w, 50, 80)} {s.paint(f"{pct:5.1f}%", s.level(pct, 50, 80))}  '
                         f'{_human_bytes(used)} / {_human_bytes(total)}')

        rate = self.net.sample()
        if rate is not None:
            down, up = rate
            lines.append(f'{self.label("Rede")}{s.paint("↓ " + _human_bytes(down) + "/s", s.green, s.bold)}   '
                         f'{s.paint("↑ " + _human_bytes(up) + "/s", s.magenta, s.bold)}')

        # discos
        lines.append(self.section('DISCOS', width))
        for disk in self.disks:
            state = _disk_stats(disk)
            name = f'Disco {disk}'
            if state is None:
                lines.append(f'{self.label(name)}{s.paint("não encontrado ou inacessível", s.red)}')
                alerts.append(('warn', f'{disk} inacessível'))
                continue
            used, total, pct = state
            lines.append(f'{self.label(name)}{self.bar(pct, bar_w, 80, 90)} {s.paint(f"{pct:5.1f}%", s.level(pct, 80, 90), s.bold)}  '
                         f'{s.paint(_human_bytes(used), s.white)} / {_human_bytes(total)}  '
                         f'{s.paint("livre " + _human_bytes(total - used), s.level(pct, 80, 90))}')
            if pct >= 90:
                alerts.append(('crit' if pct >= 95 else 'warn', f'{disk} com {pct:.0f}% ocupado'))

        # operação
        lines.append(self.section('OPERAÇÃO', width))
        backup = self.backups.latest()
        if backup is None:
            lines.append(f'{self.label("Último backup")}{s.paint(f"nenhum snapshot em {self.args.backup_dir}", s.yellow)}')
        else:
            age = (datetime.now(timezone.utc) - backup['when']).total_seconds()
            color = s.green if age < 26 * 3600 else (s.yellow if age < 50 * 3600 else s.red)
            when = backup['when'].astimezone().strftime('%d/%m/%Y %H:%M')
            lines.append(f'{self.label("Último backup")}{s.paint(when, color, s.bold)} '
                         f'{s.paint(f"(há {_fmt_span(age)})", color)}  {s.paint(backup["name"], s.gray)}'
                         f'  {s.paint(str(backup["count"]) + " snapshots", s.gray)}')
            if age >= 50 * 3600:
                alerts.append(('warn', f'Último backup há {_fmt_span(age)}'))

        check = _last_health_check(self.health_log)
        if check is None:
            lines.append(f'{self.label("Health task")}{s.paint("sem registros em health.jsonl", s.gray)}')
        else:
            when = check['when'].astimezone().strftime('%d/%m/%Y %H:%M') if check['when'] else '?'
            age = (datetime.now(timezone.utc) - check['when']).total_seconds() if check['when'] else None
            if check['ready']:
                status = s.paint('✔ ready', s.green, s.bold)
            else:
                status = s.paint('✖ falhou' + (f' ({check["error"]})' if check['error'] else ''), s.red, s.bold)
            lines.append(f'{self.label("Health task")}{status}  {s.paint(when, s.white)} {s.paint(f"(há {_fmt_span(age)})", s.gray)}')

        # requisições
        window = int(self.args.window)
        if not self.requests.refresh():
            lines.append(self.section('REQUISIÇÕES', width))
            lines.append(f'{self.label("Log")}{s.paint("operations.jsonl não encontrado", s.gray)}')
        else:
            stats = self.requests.window_stats(window)
            rows = stats['rows']
            extra = f'últimos {window} min' + (' · amostra parcial' if stats['partial'] else '')
            lines.append(self.section('REQUISIÇÕES', width, extra))
            buckets = stats['buckets']
            durations = stats['durations']
            avg = sum(durations) / len(durations) if durations else None
            p95 = durations[min(int(len(durations) * 0.95), len(durations) - 1)] if durations else None
            per_min = len(rows) / window if window else 0
            sep = s.paint(' · ', s.gray)
            lines.append(self.label('Volume') + sep.join([
                s.paint(f'{len(rows)}', s.bold, s.white) + ' req',
                s.paint(f'{per_min:.1f}/min', s.cyan),
                s.paint(f'2xx {buckets.get("2xx", 0)}', s.green),
                s.paint(f'3xx {buckets.get("3xx", 0)}', s.blue),
                s.paint(f'4xx {buckets.get("4xx", 0)}', s.yellow),
                s.paint(f'5xx {buckets.get("5xx", 0)}', s.red if buckets.get('5xx') else s.gray, s.bold if buckets.get('5xx') else ''),
            ]))
            lines.append(self.label('Tempo resp.') + sep.join([
                'média ' + s.paint(_fmt_ms(avg), s.level(avg, 300, 1000) if avg else s.gray, s.bold),
                'p95 ' + s.paint(_fmt_ms(p95), s.level(p95, 800, 2000) if p95 else s.gray, s.bold),
                'máx ' + s.paint(_fmt_ms(durations[-1] if durations else None), s.level(durations[-1], 2000, 5000) if durations else s.gray),
            ]))
            history = stats['history']
            peak = max((v for v in history if v), default=0)
            lines.append(f'{self.label("Req/min 30m")}{s.paint(_sparkline(history, 0, peak or 1), s.cyan)}'
                         f'  {s.paint(f"pico {peak}/min", s.gray)}')
            if buckets.get('5xx'):
                alerts.append(('crit', f'{buckets["5xx"]} respostas 5xx nos últimos {window} min'))
            if p95 is not None and p95 >= 2000:
                alerts.append(('warn', f'p95 de resposta em {_fmt_ms(p95)}'))

            text_w = width - 19
            if stats['slowest']:
                items = [f'{ep} {_fmt_ms(a)}' + (f' ×{n}' if n > 1 else '') for a, n, ep in stats['slowest']]
                lines.append(self.label('Mais lentas') + s.paint(_truncate('  │  '.join(items), text_w), s.yellow))
            if stats['busiest']:
                items = [f'{ep} ×{n}' for n, ep in stats['busiest']]
                lines.append(self.label('Mais acessadas') + s.paint(_truncate('  │  '.join(items), text_w), s.white))
            for stamp, method, status, duration, endpoint in stats['errors']:
                when = stamp.astimezone().strftime('%H:%M:%S')
                lines.append(self.label('Erro 5xx') + s.paint(_truncate(f'{when} {method} {status} {endpoint} ({_fmt_ms(duration)})', text_w), s.red))

            # últimas requisições: ocupa o espaço que sobrar na janela
            room = height - len(lines) - 3 - (1 if alerts else 0) - len(alerts[:3])
            recent = self.requests.records[-max(min(room, 12), 0):] if room > 0 else []
            if recent:
                lines.append(self.label('Últimas') + s.paint('hora      mét.   st   tempo     endpoint', s.gray))
                for stamp, method, status, duration, endpoint in reversed(recent):
                    color = s.green if status < 300 else s.blue if status < 400 else s.yellow if status < 500 else s.red
                    lines.append(' ' * 17 + f'{s.paint(stamp.astimezone().strftime("%H:%M:%S"), s.gray)}  '
                                 f'{s.paint(f"{method:<6}", s.magenta)} {s.paint(str(status), color, s.bold)}  '
                                 f'{s.paint(f"{_fmt_ms(duration):>8}", s.level(duration, 500, 2000))}  '
                                 f'{_truncate(endpoint, width - 50)}')

        # alertas logo abaixo do cabeçalho
        if alerts:
            alert_lines = []
            for level, text in alerts[:3]:
                tag = s.paint(' ALERTA ', s.bad, s.bold) if level == 'crit' else s.paint(' AVISO ', s.warn, s.bold)
                alert_lines.append(f' {tag} {s.paint(text, s.red if level == "crit" else s.yellow, s.bold)}')
            if len(alerts) > 3:
                alert_lines[-1] += s.paint(f'  (+{len(alerts) - 3})', s.gray)
            lines[alert_index:alert_index] = alert_lines
        else:
            lines.insert(alert_index, ' ' + s.paint(' OK ', s.ok, s.bold) + s.paint(' Nenhum alerta no momento', s.green))

        # rodapé
        interval = float(self.args.interval)
        lines.append(s.paint('─' * width, s.gray))
        lines.append(' ' + s.paint(f'↻ {interval:g}s', s.cyan) + s.paint(' · ', s.gray)
                     + s.paint('[R]', s.bold, s.yellow) + ' atualizar' + s.paint(' · ', s.gray)
                     + s.paint('[Q]', s.bold, s.yellow) + ' sair' + s.paint(' · ', s.gray)
                     + s.paint(f'monitor PID {os.getpid()} ativo há {_fmt_span(time.monotonic() - self.started)}', s.gray))
        return lines


def _draw(lines: list[str], style: Style) -> None:
    if style.enabled:
        sys.stdout.write('\x1b[H' + '\n'.join(line + '\x1b[K' for line in lines) + '\x1b[J')
        sys.stdout.flush()
    else:
        os.system('cls' if IS_WINDOWS else 'clear')
        print('\n'.join(lines))


def _wait(interval: float) -> bool:
    """Espera o intervalo; retorna False se o usuário pediu para sair."""
    deadline = time.monotonic() + interval
    while time.monotonic() < deadline:
        if msvcrt is not None and sys.stdin.isatty():
            while msvcrt.kbhit():
                key = msvcrt.getwch().lower()
                if key == 'q':
                    return False
                if key == 'r':
                    return True
        time.sleep(0.1)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description='QAPP live server monitor in CMD window.')
    parser.add_argument('--host', default=_resolve_machine_ipv4())
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--disk', action='append', help='Disco/caminho a monitorar (pode repetir). O disco do sistema sempre aparece.')
    parser.add_argument('--interval', type=float, default=2.0)
    parser.add_argument('--parent-pid', type=int, default=0)
    parser.add_argument('--log-dir', default=str(PROJECT_ROOT / 'logs'))
    parser.add_argument('--backup-dir', default=os.getenv('QAPP_BACKUP_DIR') or 'D:\\Backup_QAPP')
    parser.add_argument('--window', type=int, default=5, help='Janela, em minutos, das estatísticas de requisições.')
    parser.add_argument('--no-color', action='store_true')
    parser.add_argument('--once', action='store_true', help='Desenha uma vez e sai (diagnóstico).')
    args = parser.parse_args()
    args.interval = max(float(args.interval or 2.0), 1.0)
    args.window = max(int(args.window or 5), 1)

    if IS_WINDOWS:
        try:
            os.system('title QAPP Server Monitor')
            if _owns_console() and not args.once:
                os.system('mode con: cols=118 lines=48 >nul 2>&1')
        except Exception:
            pass

    style = Style(_enable_ansi() and not args.no_color)
    monitor = Monitor(args, style)
    if style.enabled and not args.once:
        sys.stdout.write('\x1b[?25l\x1b[2J')

    try:
        while True:
            if args.parent_pid and not _is_process_alive(args.parent_pid):
                _draw([style.paint(' QAPP SERVER MONITOR ', style.info, style.bold), '',
                       style.paint(' Processo principal finalizado. Encerrando monitor...', style.yellow, style.bold)], style)
                time.sleep(1.2)
                break

            size = shutil.get_terminal_size((110, 48))
            width = max(min(size.columns, 140), 80) - 1
            _draw(monitor.render(width, size.lines if not args.once else 60), style)
            if args.once or not _wait(args.interval):
                break
    finally:
        if style.enabled:
            sys.stdout.write('\x1b[0m\x1b[?25h\n')
            sys.stdout.flush()
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        sys.stdout.write('\x1b[0m\x1b[?25h\n')
        raise SystemExit(0)
