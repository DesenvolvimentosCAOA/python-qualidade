"""Regras de negocio de testes_dev_fornecedor (sem HTTP).

Usado pelas rotas em app/routes/testes_dev_fornecedor.py; pode ser testado sem Flask."""
from __future__ import annotations
from app import nav


def _can_edit(*, get_profile_and_permissions, user_can_access) -> bool:
    """Mesma regra do backend (POST exige Interagir na página); só controla a exibição dos campos."""
    rule = nav.ENDPOINT_ACCESS.get('main.testes_dev_ppm_internacional')
    if not rule:
        return False
    profile, perms = get_profile_and_permissions()
    return user_can_access(profile, perms, rule['sistema'], rule['menu'], rule['pagina'], True)
