"""Keyless translation via the documented MyMemory GET API."""
import json
import ssl
import time
from collections import OrderedDict
from html import unescape
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_cache = OrderedDict()
_lock = Lock()
_blocked_until = 0.0


def _segments(text):
    # API limit is 500 UTF-8 bytes, not 500 characters.
    while text:
        size = 0
        end = 0
        for char in text:
            size += len(char.encode('utf-8'))
            if size > 500:
                break
            end += 1
        if end < len(text):
            boundary = text.rfind(' ', 0, end + 1)
            if boundary > 0:
                end = boundary
        yield text[:end]
        text = text[end:].lstrip()


def _request(url):
    request = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'QAPP/1.0'})
    try:
        response = urlopen(request, timeout=20)
    except URLError as exc:
        reason = exc.reason
        if not (isinstance(reason, ssl.SSLCertVerificationError)
                and reason.verify_code == 89
                and reason.verify_message == 'Basic Constraints of CA cert not marked critical'):
            raise
        context = ssl.create_default_context()
        context.verify_flags &= ~ssl.VERIFY_X509_STRICT
        response = urlopen(request, timeout=20, context=context)
    with response:
        return json.loads(response.read().decode('utf-8'))


def translate(text, source='pt', target='en'):
    global _blocked_until
    text = str(text or '').strip()
    if not text:
        return ''
    source = 'pt' if source == 'auto' else source.lower()
    target = target.lower()
    if source == target:
        return text
    # Serializing prevents simultaneous duplicate calls and quota bursts.
    with _lock:
        result = []
        for segment in _segments(text):
            key = (source, target, segment)
            if key in _cache:
                _cache.move_to_end(key)
                result.append(_cache[key])
                continue
            if time.monotonic() < _blocked_until:
                raise RuntimeError('Limite do serviço de tradução atingido. Tente mais tarde ou preencha a tradução manualmente.')
            try:
                data = _request('https://api.mymemory.translated.net/get?' + urlencode({
                    'q': segment, 'langpair': f'{source}|{target}',
                }))
            except HTTPError as exc:
                if exc.code in (429, 403):
                    _blocked_until = time.monotonic() + 3600
                    raise RuntimeError('Serviço de tradução temporariamente limitado. Tente mais tarde ou preencha manualmente.') from exc
                raise RuntimeError('O serviço de tradução está indisponível.') from exc
            except (URLError, TimeoutError, ValueError) as exc:
                raise RuntimeError('Não foi possível conectar ao serviço de tradução. Verifique a conexão do servidor.') from exc
            status = str(data.get('responseStatus', ''))
            if data.get('quotaFinished') or status in ('429', '403'):
                _blocked_until = time.monotonic() + 3600
                raise RuntimeError('Cota do serviço de tradução esgotada. Tente mais tarde ou preencha manualmente.')
            translated = (data.get('responseData') or {}).get('translatedText')
            if status != '200' or not isinstance(translated, str) or not translated.strip():
                raise RuntimeError('O serviço não retornou uma tradução válida.')
            translated = unescape(translated).strip()
            _cache[key] = translated
            if len(_cache) > 2000:
                _cache.popitem(last=False)
            result.append(translated)
        return ' '.join(result)
