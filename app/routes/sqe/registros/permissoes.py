"""SQE > Registros: conferência de administrador."""
from app.access_control import get_profile_and_permissions


def is_admin_sessao() -> bool:
    """Usuário da sessão com nível Administrador no cadastro."""
    profile, _perms = get_profile_and_permissions()
    return bool(profile.get('is_admin'))
