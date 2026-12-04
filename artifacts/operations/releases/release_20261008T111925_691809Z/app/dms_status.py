from __future__ import annotations

import unicodedata


DMS_AGREED_SOURCE_STATUSES = (
    'Preparing',
    'Preparation finished',
    'Partial supplementation',
    'Total supplementation',
)
DMS_CHANGAN_AGREED_SOURCE_STATUSES = ('Completed',)
DMS_SENT_SOURCE_STATUSES = ('In Progress',)


def _status_key(value: object) -> str:
    text = unicodedata.normalize('NFKD', str(value or '').strip())
    text = ''.join(char for char in text if not unicodedata.combining(char))
    return ' '.join(text.casefold().split())


_DMS_AGREED_KEYS = {_status_key(value) for value in DMS_AGREED_SOURCE_STATUSES}
_DMS_AGREED_KEYS.update(_status_key(value) for value in DMS_CHANGAN_AGREED_SOURCE_STATUSES)
_DMS_AGREED_KEYS.add('agreed')
_DMS_SENT_KEYS = {_status_key(value) for value in DMS_SENT_SOURCE_STATUSES}
_DMS_SENT_KEYS.add('enviado')


def is_dms_agreed_status(value: object) -> bool:
    return _status_key(value) in _DMS_AGREED_KEYS


def is_dms_sent_status(value: object) -> bool:
    return _status_key(value) in _DMS_SENT_KEYS


def normalize_dms_status(value: object) -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    if is_dms_agreed_status(text):
        return 'Agreed'
    if is_dms_sent_status(text):
        return 'Enviado'
    return text
