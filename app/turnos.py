import re
from datetime import datetime


SHIFT_LABELS = ('1o Turno', '2o Turno', '3o Turno')


def turno_from_datetime_text(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''

    parsed_time = _parse_time(raw)
    if parsed_time is None:
        return ''

    minutes = (parsed_time[0] * 60) + parsed_time[1]
    if (6 * 60) <= minutes <= ((15 * 60) + 48):
        return SHIFT_LABELS[0]
    if minutes >= ((15 * 60) + 49) or minutes <= 55:
        return SHIFT_LABELS[1]
    return SHIFT_LABELS[2]


def _parse_time(raw: str) -> tuple[int, int] | None:
    text = str(raw or '').strip()
    if not text:
        return None

    for fmt in (
        '%d/%m/%Y %H:%M:%S',
        '%d/%m/%Y %H:%M',
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%dT%H:%M:%S',
        '%Y-%m-%dT%H:%M',
        '%H:%M:%S',
        '%H:%M',
    ):
        try:
            parsed = datetime.strptime(text[:19] if 'T' in text else text, fmt)
            return parsed.hour, parsed.minute
        except Exception:
            continue

    match = re.search(r'(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?', text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))
