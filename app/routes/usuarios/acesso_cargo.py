"""Usuários › Acessos: permissões por cargo (somam-se às de setor/nível e às individuais)."""
from __future__ import annotations

from flask import jsonify, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.services.usuarios.index import _normalize_cargo, _sanitize_access_items
from app.services.usuarios import index as _servico
from .bd_usuarios import ensure_schema, get_cargo_access, save_cargo_access


def _can_manage_access_policies(require_interact: bool = False) -> bool:
    return _servico._can_manage_access_policies(
        require_interact,
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


@bp.get('/usuarios/api/access-cargo/<cargo>')
@login_required
def usuarios_api_get_access_cargo(cargo: str):
    ensure_schema()
    cargo_key = _normalize_cargo(cargo)
    if not cargo_key:
        return jsonify({'ok': False, 'error': 'Cargo inválido.'}), 400
    try:
        return jsonify({'ok': True, 'items': get_cargo_access(cargo_key), 'cargo': cargo_key})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/access-cargo/<cargo>')
@login_required
def usuarios_api_save_access_cargo(cargo: str):
    ensure_schema()
    cargo_key = _normalize_cargo(cargo)
    if not cargo_key:
        return jsonify({'ok': False, 'error': 'Cargo inválido.'}), 400
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    payload = request.get_json(silent=True) or {}
    try:
        save_cargo_access(cargo_key, _sanitize_access_items(payload.get('items') or []))
        return jsonify({'ok': True, 'cargo': cargo_key})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500
