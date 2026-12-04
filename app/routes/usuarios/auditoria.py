"""Usuários › Gestão › Auditoria: trilha de quem acessou, baixou, editou ou excluiu (somente administrador)."""
import re
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app import audit_log, nav
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now
from .bd_usuarios import list_all_users

EXPORT_LIMIT = 100_000
_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _names() -> dict:
    try:
        return {f"{int(u['Matricula']):07d}": (u.get('Nome') or '').strip() for u in list_all_users()
                if str(u.get('Matricula') or '').isdigit()}
    except Exception:
        return {}


def _filters(names: dict) -> dict:
    args = request.args
    f = {
        'de': args.get('de', '') if _DATE.match(args.get('de', '')) else '',
        'ate': args.get('ate', '') if _DATE.match(args.get('ate', '')) else '',
        'categoria': args.get('categoria', ''),
        'resultado': args.get('resultado', ''),
        'q': (args.get('q') or '').strip()[:80],
    }
    pessoa = (args.get('usuario') or '').strip()
    if pessoa:
        termo = pessoa.casefold()
        digits = pessoa.lstrip('0')
        f['matriculas'] = [m for m, nome in names.items()
                           if termo in nome.casefold() or (digits and digits in m.lstrip('0'))]
        if pessoa.isdigit():
            f['matriculas'].append(audit_log.normalize_username(pessoa))
    return f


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


@bp.route('/usuarios/auditoria')
@login_required
def usuarios_auditoria():
    return render_template('usuarios/auditoria.html', system_name='usuarios', categorias=audit_log.CATEGORIAS)


@bp.get('/usuarios/api/auditoria')
@login_required
def usuarios_api_auditoria():
    names = _names()
    try:
        page = max(1, int(request.args.get('page') or 1))
        per_page = min(200, max(10, int(request.args.get('per_page') or 50)))
    except ValueError:
        return jsonify({'ok': False, 'error': 'Paginação inválida.'}), 400
    data = audit_log.query_events(_filters(names), page=page, per_page=per_page)
    response = jsonify({'ok': True, 'total': data['total'], 'page': page, 'per_page': per_page,
                        'pages': max(1, -(-data['total'] // per_page)), 'resumo': data['resumo'],
                        'items': [_enrich(i, names) for i in data['items']]})
    response.headers['Cache-Control'] = 'no-store'
    return response


def _safe(value):
    if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + value
    return value


@bp.get('/usuarios/auditoria/export')
@login_required
def usuarios_auditoria_export():
    names = _names()
    data = audit_log.query_events(_filters(names), limit_all=EXPORT_LIMIT)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Auditoria'
    header = ['Data/hora', 'Matrícula', 'Nome', 'Ação', 'Resultado', 'Página', 'Método', 'Caminho', 'Consulta',
              'Status HTTP', 'Detalhe', 'IP']
    ws.append(header)
    for cell in ws[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill('solid', fgColor='1F5EA8')
    for item in data['items']:
        e = _enrich(item, names)
        ws.append([_safe(v) for v in (e['data_hora'], e['matricula'], e['nome'], e['categoria_label'], e['resultado'],
                                      e['pagina'], e['metodo'], e['caminho'], e['consulta'], e['status'],
                                      e['detalhe'], e['ip'])])
    for col, width in zip('ABCDEFGHIJKL', (20, 11, 28, 26, 11, 36, 9, 50, 30, 11, 40, 16)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    out = BytesIO()
    wb.save(out)
    out.seek(0)
    filename = f"auditoria_qapp_{brasilia_now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(out, as_attachment=True, download_name=filename,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
