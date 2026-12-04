from __future__ import annotations

from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except Exception:
    ZoneInfo = None

    class ZoneInfoNotFoundError(Exception):
        pass


def _load_brasilia_tz():
    # Fallback para UTC-3 quando a base IANA/tzdata não estiver disponível.
    # O Brasil não usa DST atualmente, então o offset fixo atende Brasília.
    if ZoneInfo is not None:
        try:
            return ZoneInfo('America/Sao_Paulo')
        except ZoneInfoNotFoundError:
            pass
        except Exception:
            pass
    return timezone(timedelta(hours=-3), name='America/Sao_Paulo')


BRASILIA_TZ = _load_brasilia_tz()


def brasilia_now() -> datetime:
    return datetime.now(BRASILIA_TZ)


def brasilia_isoformat() -> str:
    return brasilia_now().isoformat()


def brasilia_timestamp() -> str:
    return brasilia_now().strftime('%Y-%m-%d %H:%M:%S')


def brasilia_display_timestamp() -> str:
    return brasilia_now().strftime('%d/%m/%Y %H:%M')


def brasilia_date() -> str:
    return brasilia_now().strftime('%Y-%m-%d')


def brasilia_date_br() -> str:
    return brasilia_now().strftime('%d/%m/%Y')


def brasilia_year() -> int:
    return brasilia_now().year