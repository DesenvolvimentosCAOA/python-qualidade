"""Regras de negocio de usuarios > auditoria (sem HTTP).

Usado pelas rotas em app/routes/usuarios/auditoria.py; pode ser testado sem Flask."""
from __future__ import annotations
from app import audit_log
from app import nav


def _names(*, list_all_users) -> dict:
    try:
        return {f"{int(u['Matricula']):07d}": (u.get('Nome') or '').strip() for u in list_all_users()
                if str(u.get('Matricula') or '').isdigit()}
    except Exception:
        return {}


def _page_label(endpoint: str) -> str:
    rule = nav.ENDPOINT_ACCESS.get(endpoint or '')
    if rule:
        return f"{nav.SYSTEM_TITLES.get(rule['sistema'], rule['sistema'])} › {rule['pagina']}"
    return {'main.login': 'Login', 'main.logout': 'Logout', 'main.usuarios_registro': 'Registro público',
            'main.user_perfil_change_password': 'Perfil › Troca de senha',
            'main.reset_password': 'Redefinição de senha'}.get(endpoint or '', endpoint or '')


def _enrich(item: dict, names: dict) -> dict:
    data = item['ts_local']
    return {
        'id': item['id'],
        'data_hora': f'{data[8:10]}/{data[5:7]}/{data[0:4]} {data[11:19]}',
        'matricula': item['matricula'],
        'nome': names.get(item['matricula'], ''),
        'categoria': item['categoria'],
        'categoria_label': audit_log.CATEGORIAS.get(item['categoria'], item['categoria']),
        'resultado': item['resultado'],
        'pagina': _page_label(item['endpoint']),
        'metodo': item['metodo'],
        'caminho': item['caminho'],
        'consulta': item['consulta'],
        'status': item['status'],
        'detalhe': item['detalhe'],
        'ip': item['ip'],
    }
