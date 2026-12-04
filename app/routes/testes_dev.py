from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from flask import jsonify, render_template, request

from . import bp, login_required


VESSEL_API_KEY_ENV = 'VESSELFINDER_AIS_API_KEY'
CONTAINER_API_KEY_ENV = 'VESSELFINDER_CONTAINER_API_KEY'
CONTAINER_PATTERN = re.compile(r'^[A-Z]{4}\d{7}$')


def _fetch_json(url: str) -> tuple[int, object]:
    api_request = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'QAPP/1.0'})
    try:
        with urlopen(api_request, timeout=15) as response:
            return int(response.status or 200), json.loads(response.read().decode('utf-8'))
    except HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {'error': body or str(exc)}
        return int(exc.code or 500), payload
    except (URLError, TimeoutError) as exc:
        raise RuntimeError('O provedor maritimo nao respondeu dentro do tempo esperado.') from exc


def _number(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _timestamp_from_epoch(value) -> str:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return ''


@bp.get('/testes-dev/houshou-marine')
@login_required
def testes_dev_houshou_marine():
    return render_template('testes_dev/houshou_marine.html', system_name='testes-dev')


@bp.get('/testes-dev/dungeons-and-dragons')
@login_required
def testes_dev_dungeons_and_dragons():
    return render_template('testes_dev/dungeons_and_dragons.html', system_name='testes-dev')


@bp.get('/testes-dev/apis')
@login_required
def testes_dev_apis():
    base_url = request.url_root.rstrip('/')
    return render_template(
        'testes_dev/apis.html',
        system_name='testes-dev',
        bi_base_url=f'{base_url}/api/bi/sqe/galpao',
        bi_token_required=bool((os.environ.get('QAPP_BI_TOKEN') or '').strip()),
    )


def _demo_tracking(kind: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    if kind == 'container':
        return {
            'ok': True,
            'demo': True,
            'kind': 'container',
            'identifier': 'DEMO-CONTAINER',
            'title': 'Lote CBU - Demonstracao',
            'subtitle': 'Container em transito para o Porto de Santos',
            'status': 'Em transito maritimo',
            'progress': 72,
            'position': {'latitude': -19.724, 'longitude': -31.641},
            'vessel': {'name': 'QAPP OCEAN', 'imo': '9876543', 'mmsi': '710000001'},
            'speed': 15.4,
            'course': 231,
            'updated_at': now,
            'origin': {'name': 'Shanghai', 'country': 'CN', 'latitude': 31.2304, 'longitude': 121.4737},
            'destination': {'name': 'Santos', 'country': 'BR', 'latitude': -23.9608, 'longitude': -46.3336},
            'route': [
                {'name': 'Shanghai', 'latitude': 31.2304, 'longitude': 121.4737, 'actual': True},
                {'name': 'Singapore', 'latitude': 1.264, 'longitude': 103.84, 'actual': True},
                {'name': 'Cape Town', 'latitude': -33.91, 'longitude': 18.42, 'actual': True},
                {'name': 'Posicao atual', 'latitude': -19.724, 'longitude': -31.641, 'actual': True},
                {'name': 'Santos', 'latitude': -23.9608, 'longitude': -46.3336, 'actual': False},
            ],
            'events': [
                {'label': 'Carregado no navio', 'location': 'Shanghai', 'actual': True},
                {'label': 'Transbordo concluido', 'location': 'Singapore', 'actual': True},
                {'label': 'Passagem registrada', 'location': 'Cape Town', 'actual': True},
                {'label': 'Chegada estimada', 'location': 'Santos', 'actual': False},
            ],
            'source': 'Demonstracao QAPP',
        }
    return {
        'ok': True,
        'demo': True,
        'kind': 'vessel',
        'identifier': 'IMO 9876543',
        'title': 'QAPP OCEAN',
        'subtitle': 'Navio de carga / AIS demonstrativo',
        'status': 'Em navegacao',
        'position': {'latitude': -16.238, 'longitude': -27.714},
        'vessel': {'name': 'QAPP OCEAN', 'imo': '9876543', 'mmsi': '710000001'},
        'speed': 16.1,
        'course': 228,
        'heading': 229,
        'updated_at': now,
        'destination': {'name': 'Santos', 'country': 'BR', 'latitude': -23.9608, 'longitude': -46.3336},
        'route': [
            {'name': 'Ultimo porto', 'latitude': -33.91, 'longitude': 18.42, 'actual': True},
            {'name': 'Posicao atual', 'latitude': -16.238, 'longitude': -27.714, 'actual': True},
            {'name': 'Santos', 'latitude': -23.9608, 'longitude': -46.3336, 'actual': False},
        ],
        'source': 'Demonstracao QAPP',
    }


def _normalize_vessel(payload: object, identifier: str) -> dict:
    if isinstance(payload, dict) and payload.get('error'):
        raise ValueError(str(payload.get('error')))
    rows = payload if isinstance(payload, list) else []
    if not rows or not isinstance(rows[0], dict):
        raise LookupError('Nenhuma posicao AIS foi encontrada para este navio.')
    row = rows[0]
    ais = row.get('AIS') if isinstance(row.get('AIS'), dict) else row
    voyage = row.get('VOYAGE') if isinstance(row.get('VOYAGE'), dict) else {}
    latitude = _number(ais.get('LATITUDE'), None)
    longitude = _number(ais.get('LONGITUDE'), None)
    if latitude is None or longitude is None:
        raise LookupError('O navio foi localizado, mas nao possui coordenadas AIS disponiveis.')
    destination_name = str(ais.get('DESTINATION') or '').strip()
    route = []
    if voyage.get('LASTPORT'):
        route.append({'name': str(voyage['LASTPORT']), 'actual': True})
    route.append({'name': 'Posicao atual', 'latitude': latitude, 'longitude': longitude, 'actual': True})
    return {
        'ok': True,
        'demo': False,
        'kind': 'vessel',
        'identifier': identifier,
        'title': str(ais.get('NAME') or identifier),
        'subtitle': f"IMO {ais.get('IMO') or '-'} / MMSI {ais.get('MMSI') or '-'}",
        'status': 'Posicao AIS recebida',
        'position': {'latitude': latitude, 'longitude': longitude},
        'vessel': {'name': ais.get('NAME'), 'imo': ais.get('IMO'), 'mmsi': ais.get('MMSI')},
        'speed': _number(ais.get('SPEED')),
        'course': _number(ais.get('COURSE')),
        'heading': _number(ais.get('HEADING')),
        'updated_at': str(ais.get('TIMESTAMP') or ''),
        'destination': {'name': destination_name, 'locode': ais.get('LOCODE')} if destination_name else {},
        'eta': str(ais.get('ETA') or ais.get('ETA_AIS') or ''),
        'zone': str(ais.get('ZONE') or ''),
        'route': route,
        'source': 'VesselFinder AIS',
    }


def _normalize_container(payload: object, identifier: str, http_status: int) -> dict:
    data = payload if isinstance(payload, dict) else {}
    status = str(data.get('status') or '').lower()
    if http_status == 202 or status in {'queued', 'processing'}:
        return {
            'ok': True,
            'pending': True,
            'kind': 'container',
            'identifier': identifier,
            'status': 'Consulta em processamento',
            'message': 'O provedor esta consultando a companhia maritima. Atualize apos 60 segundos.',
            'source': 'VesselFinder Container Tracking',
        }
    if http_status >= 400 or status == 'error':
        raise ValueError(str(data.get('errorDescription') or data.get('error') or 'Falha ao rastrear o container.'))
    general = data.get('general') if isinstance(data.get('general'), dict) else {}
    current = general.get('currentLocation') if isinstance(general.get('currentLocation'), dict) else {}
    vessel = current.get('vessel') if isinstance(current.get('vessel'), dict) else {}
    latitude = _number(vessel.get('latitude'), None)
    longitude = _number(vessel.get('longitude'), None)
    origin = general.get('origin') if isinstance(general.get('origin'), dict) else {}
    destination = general.get('destination') if isinstance(general.get('destination'), dict) else {}
    schedule = data.get('schedule') if isinstance(data.get('schedule'), list) else []
    route = []
    events = []
    for stop in schedule:
        if not isinstance(stop, dict):
            continue
        stop_events = [event for event in stop.get('events', []) if isinstance(event, dict)]
        route.append({
            'name': stop.get('name') or stop.get('locode') or 'Parada',
            'latitude': _number(stop.get('latitude'), None),
            'longitude': _number(stop.get('longitude'), None),
            'actual': any(bool(event.get('actual')) for event in stop_events),
        })
        for event in stop_events:
            events.append({
                'label': event.get('description') or event.get('code') or 'Evento',
                'location': stop.get('name') or stop.get('locode') or '',
                'actual': bool(event.get('actual')),
                'date': _timestamp_from_epoch(event.get('date')),
            })
    if latitude is not None and longitude is not None:
        route.append({'name': 'Posicao atual', 'latitude': latitude, 'longitude': longitude, 'actual': True})
    position = {'latitude': latitude, 'longitude': longitude} if latitude is not None and longitude is not None else None
    return {
        'ok': True,
        'demo': False,
        'kind': 'container',
        'identifier': general.get('containerNumber') or identifier,
        'title': general.get('containerNumber') or identifier,
        'subtitle': str(general.get('carrier') or 'Container maritimo'),
        'status': 'Em acompanhamento',
        'progress': _number(general.get('progress')),
        'position': position,
        'vessel': {'name': vessel.get('name'), 'imo': vessel.get('imo'), 'mmsi': vessel.get('mmsi')},
        'speed': _number(vessel.get('speed')),
        'course': _number(vessel.get('course')),
        'updated_at': _timestamp_from_epoch(vessel.get('aisTimestamp') or general.get('updatedAt')),
        'origin': origin,
        'destination': destination,
        'route': route,
        'events': events[-8:],
        'source': 'VesselFinder Container Tracking',
    }


@bp.get('/testes-dev/acompanhamento-maritimo')
@login_required
def testes_dev_acompanhamento_maritimo():
    return render_template(
        'testes_dev/acompanhamento_maritimo.html',
        system_name='testes-dev',
        vessel_provider_ready=bool(os.getenv(VESSEL_API_KEY_ENV)),
        container_provider_ready=bool(os.getenv(CONTAINER_API_KEY_ENV)),
    )


@bp.get('/testes-dev/acompanhamento-maritimo/api/rastrear')
@login_required
def testes_dev_acompanhamento_maritimo_track():
    demo_kind = str(request.args.get('demo') or '').strip().lower()
    if demo_kind in {'vessel', 'container'}:
        return jsonify(_demo_tracking(demo_kind))

    raw_query = str(request.args.get('q') or '').strip().upper()
    identifier = re.sub(r'\s+', '', raw_query)
    if not identifier or len(identifier) > 30 or not re.fullmatch(r'[A-Z0-9-]+', identifier):
        return jsonify({'ok': False, 'error': 'Informe um IMO, MMSI ou numero de container valido.'}), 400

    if CONTAINER_PATTERN.fullmatch(identifier):
        api_key = os.getenv(CONTAINER_API_KEY_ENV, '').strip()
        if not api_key:
            return jsonify({
                'ok': False,
                'code': 'provider_not_configured',
                'error': 'O rastreamento real de containers ainda nao possui credencial configurada.',
            }), 503
        url = (
            'https://container.vesselfinder.com/api/1.0/container/'
            f'{quote(api_key, safe="")}/{quote(identifier, safe="")}/AUTO'
        )
        try:
            status, payload = _fetch_json(url)
            return jsonify(_normalize_container(payload, identifier, status))
        except (ValueError, LookupError, RuntimeError) as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 502

    vessel_number = identifier[3:] if identifier.startswith('IMO') else identifier
    if not vessel_number.isdigit() or len(vessel_number) not in {7, 9}:
        return jsonify({'ok': False, 'error': 'Use um numero IMO de 7 digitos, MMSI de 9 digitos ou container de 11 caracteres.'}), 400
    api_key = os.getenv(VESSEL_API_KEY_ENV, '').strip()
    if not api_key:
        return jsonify({
            'ok': False,
            'code': 'provider_not_configured',
            'error': 'O rastreamento AIS real ainda nao possui credencial configurada.',
        }), 503
    query_param = 'imo' if len(vessel_number) == 7 else 'mmsi'
    url = 'https://api.vesselfinder.com/vessels?' + urlencode({
        'userkey': api_key,
        query_param: vessel_number,
        'format': 'json',
        'extradata': 'voyage',
        'errormode': 409,
    })
    try:
        _, payload = _fetch_json(url)
        return jsonify(_normalize_vessel(payload, identifier))
    except (ValueError, LookupError, RuntimeError) as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 502
