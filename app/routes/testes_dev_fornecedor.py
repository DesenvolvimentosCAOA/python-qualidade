"""Testes DEV › Fornecedores: PPM - Internacional e Índice de Fornecedor - Internacional.

Regra em app/supplier_quality.py (somente leitura dos bancos sqe, banco_dados e financeiro).
Única gravação: ajuste de produção mensal e de peças por veículo (banco_dados), exige Interagir.
"""
from __future__ import annotations

from flask import jsonify, render_template, request, session

from app import nav, supplier_quality as sq
from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

PERIODS = (3, 6, 12)
MAX_VEHICLES = 1_000_000
MAX_PIECES = 100_000


def _months() -> int:
    try:
        value = int(request.args.get('meses') or 6)
    except ValueError:
        value = 6
    return value if value in PERIODS else 6


def _brand(value) -> str:
    brand = str(value or '').strip().upper()
    return brand if brand in sq.BRANDS else ''


def _user() -> str:
    return str(session.get('username') or '')


def _can_edit() -> bool:
    """Mesma regra do backend (POST exige Interagir na página); só controla a exibição dos campos."""
    rule = nav.ENDPOINT_ACCESS.get('main.testes_dev_ppm_internacional')
    if not rule:
        return False
    profile, perms = get_profile_and_permissions()
    return user_can_access(profile, perms, rule['sistema'], rule['menu'], rule['pagina'], True)


@bp.get('/testes-dev/ppm-internacional')
@login_required
def testes_dev_ppm_internacional():
    return render_template('testes_dev/ppm_internacional.html', system_name='testes-dev', periods=PERIODS,
                           brands=sq.BRAND_LABELS, qtde_max=sq.QTDE_MAX_VALID, can_edit=_can_edit())


@bp.get('/testes-dev/ppm-internacional/api/ppm')
@login_required
def testes_dev_ppm_internacional_data():
    tipo = str(request.args.get('tipo') or '').strip().upper()
    tipo = tipo if tipo in ('MELHORIA', 'REPOSICAO') else ''
    raw_brand = request.args.get('marca')
    brand = _brand(raw_brand)
    if raw_brand and not brand:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400
    return jsonify({'ok': True, **sq.build_ppm(brasilia_now().date(), _months(), brand, tipo)})


@bp.get('/testes-dev/ppm-internacional/api/producao')
@login_required
def testes_dev_ppm_internacional_producao():
    return jsonify({'ok': True, **sq.production_grid(brasilia_now().date(), 12)})


@bp.post('/testes-dev/ppm-internacional/api/producao')
@login_required
def testes_dev_ppm_internacional_producao_salvar():
    """Ajuste manual. veiculos vazio/None remove o ajuste e volta ao valor do Financeiro."""
    payload = request.get_json(silent=True) or {}
    brand = _brand(payload.get('marca'))
    if not brand:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400
    try:
        year, month = (int(part) for part in str(payload.get('mes') or '').split('-'))
    except ValueError:
        return jsonify({'ok': False, 'error': 'Mês inválido (use AAAA-MM).'}), 400
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        return jsonify({'ok': False, 'error': 'Mês inválido (use AAAA-MM).'}), 400
    raw = payload.get('veiculos')
    vehicles = None
    if raw not in (None, ''):
        try:
            vehicles = int(str(raw).replace('.', '').strip())
        except ValueError:
            return jsonify({'ok': False, 'error': 'Informe a quantidade de veículos como número inteiro.'}), 400
        if not 0 < vehicles <= MAX_VEHICLES:
            return jsonify({'ok': False, 'error': f'Veículos deve ficar entre 1 e {MAX_VEHICLES:,}.'.replace(',', '.')}), 400
    sq.save_production(brand, year, month, vehicles, _user(), brasilia_now().isoformat(timespec='seconds'))
    return jsonify({'ok': True, **sq.production_grid(brasilia_now().date(), 12)})


@bp.post('/testes-dev/ppm-internacional/api/pecas-por-veiculo')
@login_required
def testes_dev_ppm_internacional_pecas_salvar():
    payload = request.get_json(silent=True) or {}
    brand = _brand(payload.get('marca'))
    if not brand:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400
    raw = payload.get('pecas_por_veiculo')
    pieces = None
    if raw not in (None, ''):
        try:
            pieces = float(str(raw).replace(',', '.'))
        except ValueError:
            return jsonify({'ok': False, 'error': 'Peças por veículo deve ser numérico.'}), 400
        if not (pieces == pieces and 0 < pieces <= MAX_PIECES):
            return jsonify({'ok': False, 'error': f'Peças por veículo deve ficar entre 1 e {MAX_PIECES:,}.'.replace(',', '.')}), 400
    sq.save_pieces_per_vehicle(brand, pieces, _user(), brasilia_now().isoformat(timespec='seconds'))
    return jsonify({'ok': True, **sq.production_grid(brasilia_now().date(), 12)})


@bp.get('/testes-dev/indice-fornecedor-internacional')
@login_required
def testes_dev_indice_fornecedor():
    return render_template('testes_dev/indice_fornecedor.html', system_name='testes-dev', periods=PERIODS,
                           components=sq.COMPONENTS, classes=sq.CLASSES, recurrence_days=sq.RECURRENCE_DAYS)


@bp.get('/testes-dev/indice-fornecedor-internacional/api/indice')
@login_required
def testes_dev_indice_fornecedor_data():
    return jsonify({'ok': True, **sq.build_index(brasilia_now().date(), _months())})
