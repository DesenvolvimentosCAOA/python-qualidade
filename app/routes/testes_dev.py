from __future__ import annotations

import os

from flask import render_template, request

from . import bp, login_required
from app.services import testes_dev as _servico
from app.services.testes_dev import CONTAINER_API_KEY_ENV, VESSEL_API_KEY_ENV
from app.web import responder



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
    return responder(*_servico.rastrear(request.args, getenv=os.getenv))
