from __future__ import annotations

import argparse
import ctypes
import os
import re
import shutil
import socket
import subprocess
import time
from datetime import datetime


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


def _human_bytes(value: int) -> str:
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    size = float(max(value, 0))
    index = 0
    while size >= 1024.0 and index < len(units) - 1:
        size /= 1024.0
        index += 1
    return f'{size:.2f} {units[index]}'


def _memory_stats() -> tuple[int, int, float] | None:
    try:
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        if not ok:
            return None
        total = int(stat.ullTotalPhys)
        available = int(stat.ullAvailPhys)
        used = max(total - available, 0)
        used_pct = (used / total * 100.0) if total > 0 else 0.0
        return used, total, used_pct
    except Exception:
        return None


def _disk_stats(path: str) -> tuple[int, int, float] | None:
    target = str(path or '').strip() or 'D:\\'
    if not os.path.exists(target):
        return None
    try:
        usage = shutil.disk_usage(target)
        used = int(usage.used)
        total = int(usage.total)
        used_pct = (used / total * 100.0) if total > 0 else 0.0
        return used, total, used_pct
    except Exception:
        return None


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
    result = subprocess.run(command, capture_output=True, text=True, timeout=3)
    if result.returncode != 0:
        return []

    temps: list[float] = []
    for raw in _extract_ints(result.stdout):
        converted = _convert_raw_temp_to_c(raw)
        if converted is not None:
            temps.append(converted)
    return temps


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
    result = subprocess.run(command, capture_output=True, text=True, timeout=3)
    if result.returncode != 0:
        return []

    temps: list[float] = []
    for raw in _extract_ints(result.stdout):
        converted = _convert_raw_temp_to_c(raw)
        if converted is not None:
            temps.append(converted)
    return temps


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


def _cpu_temperature_c() -> float | None:
    for provider in (_cpu_temps_from_powershell, _cpu_temps_from_wmic):
        try:
            values = provider()
        except Exception:
            values = []
        if values:
            return max(values)
    return None


def _is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=1.5):
            return True
    except OSError:
        return False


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


def _render_status(host: str, port: int, disk: str) -> None:
    server_up = _is_port_open(host, port)
    memory = _memory_stats()
    disk_state = _disk_stats(disk)
    cpu_temp = _cpu_temperature_c()

    os.system('cls')
    print('QAPP SERVER MONITOR')
    print('=' * 64)
    print(f'Atualizado em : {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print(f'Servidor     : {host}:{port}')
    print(f'Status       : {"ONLINE" if server_up else "OFFLINE"}')

    if memory is None:
        print('RAM          : nao foi possivel ler')
    else:
        used, total, used_pct = memory
        print(f'RAM          : {_human_bytes(used)} / {_human_bytes(total)} ({used_pct:.1f}%)')

    if cpu_temp is None:
        print('CPU Temp     : N/A (sensor indisponivel via WMI)')
    else:
        print(f'CPU Temp     : {cpu_temp:.1f} C')

    if disk_state is None:
        print(f'Disco {disk}   : nao encontrado ou inacessivel')
    else:
        used_d, total_d, used_pct_d = disk_state
        print(f'Disco {disk}   : {_human_bytes(used_d)} / {_human_bytes(total_d)} ({used_pct_d:.1f}%)')

    print('=' * 64)
    print('Ctrl+C para fechar esta janela.')


def main() -> int:
    parser = argparse.ArgumentParser(description='QAPP live server monitor in CMD window.')
    parser.add_argument('--host', default=_resolve_machine_ipv4())
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--disk', default='D:\\')
    parser.add_argument('--interval', type=float, default=2.0)
    parser.add_argument('--parent-pid', type=int, default=0)
    args = parser.parse_args()

    try:
        os.system('title QAPP Server Monitor')
    except Exception:
        pass

    interval = max(float(args.interval or 2.0), 1.0)
    while True:
        if args.parent_pid and not _is_process_alive(args.parent_pid):
            os.system('cls')
            print('QAPP SERVER MONITOR')
            print('=' * 64)
            print('Processo principal finalizado. Encerrando monitor...')
            print('=' * 64)
            time.sleep(1.2)
            break

        _render_status(str(args.host), int(args.port), str(args.disk))
        time.sleep(interval)

    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
