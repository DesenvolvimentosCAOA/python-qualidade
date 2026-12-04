"""Local, read-only UI preview. Does not initialize or access QAPP databases."""
from pathlib import Path
import atexit
import shutil
import sys
import tempfile

from flask import Flask, render_template, request, jsonify, session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Some route modules create schemas at import time (e.g. sqe/registros/lancamento.py).
# Point every bind at a throwaway directory before importing them, so the preview
# and the tests that import it never open the real dbfiles/.
from app import db_sqlite as _db_sqlite  # noqa: E402

PREVIEW_DB_DIR = Path(tempfile.mkdtemp(prefix='qapp_preview_db_'))
for _bind in list(_db_sqlite._BINDS):
    _db_sqlite._BINDS[_bind] = str(PREVIEW_DB_DIR / _bind / 'app.db')
atexit.register(shutil.rmtree, PREVIEW_DB_DIR, True)

from app.nav import ENDPOINT_ACCESS, NAV_CONFIG, SYSTEM_TITLES  # noqa: E402
from app.routes import bp
from app.routes.sqe.galpao.dashboard_estoque import _build_disposal_monthly
from datetime import date


def _redirect_hardcoded_db_paths() -> None:
    """Some modules keep absolute paths in constants (e.g. BANCO_DADOS_DB_PATH).
    Rewrite every module-level *.db path under dbfiles/ to the preview directory."""
    # Alguns caminhos relativos sobem uma pasta a mais e caem em <unidade>\dbfiles (ex.: nacionais).
    real_roots = [(ROOT / 'dbfiles').resolve(), (ROOT.parent / 'dbfiles').resolve()]
    for name, module in list(sys.modules.items()):
        if not (name == 'app' or name.startswith('app.')) or module is None:
            continue
        for attr, value in list(vars(module).items()):
            if not isinstance(value, str) or not value.lower().endswith('.db'):
                continue
            relative = None
            for real_root in real_roots:
                try:
                    relative = Path(value).resolve().relative_to(real_root)
                    break
                except (OSError, ValueError):
                    continue
            if relative is None:
                continue
            target = PREVIEW_DB_DIR / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            setattr(module, attr, str(target))


_redirect_hardcoded_db_paths()

app = Flask(__name__, template_folder=str(ROOT / 'templates'), static_folder=str(ROOT / 'static'))
app.secret_key = 'local-preview-not-production'
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.register_blueprint(bp)


def _preview_master_items(kind, brand):
    """Synthetic rows for the SQE master lists (no database)."""
    import random
    rng = random.Random(f'{kind}-{brand}')
    parts = [('CH-2034-1101', 'Painel de instrumentos'), ('CH-5510-0042', 'Para-choque dianteiro'),
             ('CN-8801-0310', 'Chicote elétrico da porta'), ('CH-1203-7710', 'Farol esquerdo LED'),
             ('CN-4402-0098', 'Moldura da grade'), ('CH-9011-2201', 'Retrovisor externo direito')]
    items = []
    for index in range(1, 138):
        pn, name = rng.choice(parts)
        year = rng.choice(['2026', '2026', '2025', ''])
        data = f'{rng.randint(1, 28):02d}/{rng.randint(1, 9):02d}/{year}' if year else ''
        item = {'row_id': index, '_row_key': f'atual:{index}', 'is_archived': False, 'bqr': f'{brand[:2].upper()}-BQRC-{index:03d}-26',
                'marca': brand, 'tipo': kind.upper(), 'part_number': pn, 'part_name': name,
                'qtde': rng.randint(1, 40), 'lote': f'L{rng.randint(100, 999)}', 'data': data}
        if kind == 'reposicao':
            item.update(dms=f'DMS{rng.randint(10000, 99999)}', status_dms=rng.choice(['Agreed', 'Agreed', 'Reject', 'PARA ENVIAR', 'Enviado', 'Erro IDMS', 'Cancelado', 'Return']),
                        feedback=rng.choice(['', 'Fornecedor confirmou reposição no próximo lote.', 'Aguardando análise.']),
                        descricao_problema='Peça com avaria na embalagem e risco na superfície.', modo_falha='Avaria')
        else:
            status = rng.choice(['Enviado', 'Enviado', 'Concluido', 'Validação BP', 'Improcedente', 'PARA ENVIAR'])
            item.update(status_melhoria=status, data_email=f'{rng.randint(1, 28):02d}/0{rng.randint(1, 9)}/2026' if status != 'PARA ENVIAR' else '',
                        resposta_email='' if status in ('Enviado', 'PARA ENVIAR') else '30/09/2026',
                        causa_raiz=rng.choice(['', 'Ajuste incorreto do dispositivo de montagem no fornecedor.']),
                        acoes_contencao='Inspeção 100% no recebimento.', acoes_definitivas='', observacoes='', breakpoint='',
                        fonte_registro='Atual')
        items.append(item)
    return items


_ESTOQUE_SEEDED = False


def _seed_estoque_preview():
    """Fill the *temporary* preview database with synthetic warehouse rows (never dbfiles/)."""
    global _ESTOQUE_SEEDED
    if _ESTOQUE_SEEDED:
        return
    import random
    from datetime import timedelta
    from app.routes.sqe.galpao import estoque
    from app.routes.sqe.reclamacoes.id import ensure_id_ckd_tables
    from app.routes.sqe.administrativo import lista_mestra as sqe_lm
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
    estoque.ensure_bd_galpao_estoque_table()
    ensure_id_ckd_tables()
    rng = random.Random(7)
    today = date.today()
    conn = _db_sqlite.get_conn('sqe')
    try:
        cur = conn.cursor()
        sqe_lm._ensure_table_with_fields(cur, 'bd_sqe_lm_reposicao', sqe_lm.MASTER_LIST_DEFS['reposicao']['fields'])
        id_columns = {row[1] for row in cur.execute('PRAGMA table_info(id_ckd)')}
        models = ['T1E MY ADAS', 'T19 FL2', 'S202 LV4', 'C928 COMUM', 'T18 FL3', '']
        parts = ['Painel de instrumentos', 'Para-choque dianteiro', 'Farol esquerdo LED', 'Chicote da porta', 'Moldura da grade']
        for index in range(1, 141):
            brand = rng.choice(['CH', 'CG', 'CG'])
            kind = rng.choice(['BQRC', 'BQRC', 'BQRC', 'LQRC', 'SP', 'MOV'])
            bqr = f'{brand}-{kind}-{index:03d}-26'
            tipo = {'BQRC': 'REPOSIÇÃO', 'LQRC': 'LOG C', 'SP': 'SUB-PARTE', 'MOV': 'MOVIMENTACAO'}[kind]
            collected = today - timedelta(days=rng.randint(0, 160)) if rng.random() > .04 else None
            cur.execute(
                f'INSERT INTO {estoque.TABLE_NAME} (id, bqr, part_number, part_name, qtde, tipo, coletado, data_coleta, endereco, obs_transferencia) '
                'VALUES (?,?,?,?,?,?,?,?,?,?)',
                (index, bqr, f'{brand}-{rng.randint(1000, 9999)}-{rng.randint(100, 999)}', rng.choice(parts), rng.randint(1, 40), tipo,
                 'SIM' if collected else 'NAO', collected.strftime('%d/%m/%Y') if collected else '',
                 rng.choice([f'11CAIXA{rng.randint(1, 40)}', f'11CHANGAN{rng.randint(1, 40)}', '11CASEVD', f'DESC{rng.randint(10, 20)}/SET26']) if rng.random() > .12 else '',
                 'Transferido do prédio 11' if rng.random() < .15 else ''),
            )
            status = 'CANCELADO' if rng.random() < .07 else 'ATIVO'
            values = {'bqr': bqr, 'tipo_id': tipo, 'status_registro': status, 'modelo': rng.choice(models),
                      'descricao_problema': 'Peça com avaria superficial identificada na inspeção.'}
            columns = [column for column in values if column in id_columns]
            cur.execute(f'INSERT INTO id_ckd ({", ".join(columns)}) VALUES ({", ".join("?" for _ in columns)})',
                        [values[column] for column in columns])
            if kind == 'BQRC':
                dms = rng.choice(['Pago por Email', 'Pago por Email', '', 'Rejeitado mas Reposto'])
                cur.execute('INSERT INTO bd_sqe_lm_reposicao ("BQR", "Marca", "DMS") VALUES (?,?,?)', (bqr, 'Chery', dms))
        # Saídas fictícias (descartes e outras) para a gestão de descarte do dashboard.
        cur.execute('CREATE TABLE IF NOT EXISTS bd_galpao_saidas (id INTEGER PRIMARY KEY, bqr TEXT, part_number TEXT, part_name TEXT, '
                    'qtde INTEGER, tipo_saida TEXT, data_saida TEXT, estoque_tipo TEXT, estoque_coletado TEXT, estoque_data_coleta TEXT)')
        for index in range(1, 61):
            collected = today - timedelta(days=rng.randint(60, 360))
            leaving = collected + timedelta(days=rng.randint(20, 120))
            if leaving > today:
                leaving = today
            cur.execute('INSERT INTO bd_galpao_saidas (bqr, part_number, part_name, qtde, tipo_saida, data_saida, estoque_tipo, '
                        'estoque_coletado, estoque_data_coleta) VALUES (?,?,?,?,?,?,?,?,?)',
                        (f'CH-BQRC-9{index:02d}-25', f'CH-{rng.randint(1000, 9999)}-100', rng.choice(parts), rng.randint(1, 25),
                         rng.choice(['Descarte', 'Descarte', 'Reparo', 'Devolução']), leaving.strftime('%d/%m/%Y'),
                         'REPOSIÇÃO', 'SIM', collected.strftime('%d/%m/%Y')))
            cur.execute('INSERT INTO bd_sqe_lm_reposicao ("BQR", "Marca", "DMS") VALUES (?,?,?)', (f'CH-BQRC-9{index:02d}-25', 'Chery', 'Pago por Email'))
        conn.commit()
    finally:
        conn.close()
    _ESTOQUE_SEEDED = True


def _preview_estoque(path):
    from app.routes.sqe.galpao import estoque
    if not path.startswith('/sqe/galpao/estoque') or request.method != 'GET':
        return None
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    _seed_estoque_preview()
    if path == '/sqe/galpao/estoque':
        return render_template(
            'sqe/galpao/estoque.html', system_name='sqe', is_admin=True, bi_copy_token='',
            aging_filters=estoque.AGING_FILTERS, approval_filters=estoque.APPROVAL_FILTERS,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Galpão', 'page_title': 'Estoque'},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


def _preview_improvements_dashboard():
    """Synthetic improvement rows passed through the real dashboard normalizer."""
    import random
    from datetime import timedelta
    from app.routes.sqe.registros import controle_melhorias as cm
    rng = random.Random(42)
    today = date(2026, 10, 9)
    scope = request.args.get('fonte', 'atual')
    raw_rows, opened_map = [], {}
    for index in range(1, 181):
        opened = today - timedelta(days=rng.randint(0, 520))
        bqr = f'BQR-{index:04d}-26'
        roll = rng.random()
        email = opened + timedelta(days=rng.randint(1, 15)) if roll > .08 else None
        email = email if email and email <= today else None
        response = email + timedelta(days=rng.randint(2, 40)) if email and roll > .3 else None
        response = response if response and response <= today else None
        status = ('PARA ENVIAR' if not email else 'Enviado' if not response
                  else rng.choice(['Concluido', 'Concluido', 'Concluido', 'Validação BP', 'Improcedente']))
        raw_rows.append({'bqr': bqr, 'marca': rng.choice(['Chery', 'Changan', 'Changan']), 'part_number': f'CH-{rng.randint(1000, 9999)}-{rng.randint(100, 999)}',
                         'part_name': rng.choice(['Painel de instrumentos', 'Para-choque dianteiro', 'Farol esquerdo LED', 'Chicote da porta']),
                         'qtde': rng.randint(1, 30), 'status_melhoria': status,
                         'data_email': email.isoformat() if email else '', 'resposta_email': response.isoformat() if response else ''})
        if index % 25:  # alguns sem data de abertura
            opened_map[bqr.upper()] = {'data': opened.strftime('%d/%m/%Y')}
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    return render_template(
        'dashboards/sqe/controle_melhorias.html', system_name='dashboards',
        items=cm.build_dashboard_items(raw_rows, opened_map, today), brands=list(cm.BRANDS),
        data_scope=scope if scope in cm.DATA_SCOPES else 'atual', data_scope_label=cm.DATA_SCOPES.get(scope, cm.DATA_SCOPES['atual'])[1],
        today=today.isoformat(), generated_at='09/10/2026 09:00', overdue_days=cm.OVERDUE_DAYS,
        NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES, USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True},
        USER_PERMISSIONS={}, CURRENT_ROUTE_META={'system_name': 'dashboards', 'system_title': SYSTEM_TITLES.get('dashboards'),
                                                 'section_title': 'SQE', 'page_title': 'Controle de Melhorias'},
    )


def _preview_master_list(path):
    from app.routes.sqe.administrativo import lista_mestra as sqe_lm
    base = '/sqe/administrativo/'
    if not path.startswith(base + 'lista_'):
        return None
    rest = path[len(base):]
    kind = 'reposicao' if rest.startswith('lista_reposicao') else 'melhoria' if rest.startswith('lista_melhoria') else ''
    if not kind:
        return None
    archived = '/arquivo' in rest
    brand = request.args.get('marca') or sqe_lm.ALLOWED_BRANDS[0]
    if rest.endswith('/data'):
        return jsonify(ok=True, items=_preview_master_items(kind, brand), brand=brand)
    if rest.endswith('/dms-preview'):
        return jsonify(ok=True, status_dms='Agreed', feedback='')
    if request.method != 'GET':
        return jsonify(ok=False, error='Previa somente leitura'), 403
    if rest.endswith('/bqr-detail'):
        bqr = request.args.get('bqr') or ''
        item = {'bqr': bqr, 'tipo_id': kind.upper(), 'data': '2026-09-18', 'colaborador': '0001234 - Colaborador Demo',
                'marca': brand, 'modelo': 'Tiggo 7', 'part_number': 'CH-2034-1101', 'part_name': 'Painel de instrumentos',
                'qtde': 4, 'lote': 'L512', 'lote_case': '', 'origem': 'TRIM SHOP', 'grupo_falha': 'Aparência',
                'predio': 'Prédio 11', 'modo_falha': 'Risco', 'status_registro': 'ATIVO', 'fonte_banco': 'Atual',
                'descricao_problema': 'Risco profundo na superfície frontal do painel, visível na inspeção final.'}
        evidence = None
        if request.args.get('include_evidence') == '1':
            evidence = {'available': True, 'total': 3, 'groups': [
                {'key': 'evidencias', 'label': 'Evidências', 'count': 2, 'items': [
                    {'name': 'foto_frontal.jpg', 'size': '48 KB', 'kind': 'image',
                     'url': '/static/img/system-icon/thumb/sistema_sqe-192.png'},
                    {'name': 'foto_lateral_indisponivel.jpg', 'size': '51 KB', 'kind': 'image', 'url': '/static/img/nao-existe.jpg'}]},
                {'key': 'documentos', 'label': 'Documentos', 'count': 1, 'items': [
                    {'name': 'relatorio_8d.pdf', 'size': '210 KB', 'kind': 'file', 'url': ''}]}]}
        return jsonify(ok=True, item=item, evidence=evidence, master_item={})
    if rest.endswith('/export'):
        return jsonify(ok=False, error='Indisponivel na previa'), 404
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    config = sqe_lm.MASTER_LIST_DEFS[kind]
    base_path = config['base_path']
    is_archive_view = kind == 'reposicao' and archived
    scope = f'{base_path}/arquivo' if is_archive_view else base_path
    meta = ENDPOINT_ACCESS.get(config['endpoint'], {})
    return render_template(
        'sqe/administrativo/lista_mestra.html', system_name='sqe',
        page_title=f"{config['page_title']} - Arquivo" if is_archive_view else config['page_title'],
        kind=kind, brands=sqe_lm.ALLOWED_BRANDS, fields=config['fields'],
        table_fields=sqe_lm._visible_master_fields(config['fields'], kind), is_admin='limited' not in request.args,
        bi_copy_token='', read_only=is_archive_view,
        switch_view_url=(base_path if is_archive_view else f'{base_path}/arquivo') if kind == 'reposicao' else '',
        switch_view_label='Ver Atual' if is_archive_view else 'Ver Arquivo',
        data_url=f'{scope}/data', save_url='' if is_archive_view else f'{base_path}/save',
        delete_url_template='' if is_archive_view else f'{base_path}/__ROW_ID__/delete',
        export_url=f'{scope}/export', import_url=f'{scope}/import', detail_url=f'{base_path}/bqr-detail',
        dms_preview_url=f'{base_path}/dms-preview' if kind == 'reposicao' and not is_archive_view else '',
        use_improvement_filters=kind == 'melhoria' and not is_archive_view, default_filter_year='2026',
        NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
        USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
        CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                            'section_title': meta.get('menu'), 'page_title': meta.get('pagina')},
    )


_PECAS_SEEDED = False


def _seed_consulta_pecas():
    """Tabela Master fictícia no banco temporário (placeholders de imagem incluídos de propósito)."""
    global _PECAS_SEEDED
    if _PECAS_SEEDED:
        return
    from app.db_sqlite import get_conn
    conn = get_conn('banco_dados')
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS Master (titulo_op TEXT, part_number TEXT, part_name_eng TEXT, part_name TEXT,
            versao TEXT, estacao TEXT, qtd_carro TEXT, imagem_url TEXT, marca TEXT, carro TEXT)""")
        conn.execute('DELETE FROM Master')
        names = ['FAROL DIANTEIRO ESQUERDO', 'PARA-CHOQUE TRASEIRO', 'CHICOTE DO PAINEL', 'ACABAMENTO DA PORTA', 'BORRACHA DE VEDAÇÃO',
                 'SUPORTE DO RADIADOR', 'MAÇANETA EXTERNA', 'TAMPA DO PORTA-MALAS', 'GRADE FRONTAL', 'LANTERNA TRASEIRA DIREITA']
        english = ['LEFT HEADLAMP', 'REAR BUMPER', 'INSTRUMENT PANEL HARNESS', 'DOOR TRIM', 'WEATHER STRIP',
                   'RADIATOR BRACKET', 'OUTSIDE HANDLE', 'TRUNK LID', 'FRONT GRILLE', 'RIGHT TAIL LAMP']
        images = ['/static/img/cars/tiggo5.png', '-', '0', None, '/static/img/cars/HR.png', ' - ',
                  'https://images2.imgbox.com/24/ee/atvzCoUQ_o.jpg', '', 'None', '/static/img/cars/tiggo7.png']
        catalog = [('chery', 'tiggo5', ['T19 ICE HC', 'T19 FL2']), ('chery', 'tiggo7', ['T1E ADAS', 'T1E ICE LC']),
                   ('changan', 's202', ['S202 LV2']), ('changan', 'c655', ['C655 COMUM'])]
        rows = []
        for index in range(1, 61):
            marca, carro, versions = catalog[index % len(catalog)]
            pn = f'{"J" if marca == "chery" else "S"}{index:03d}-{5400000 + index * 13}'
            for version in versions:
                for station in ([f'TRIM-{index % 7 + 1:02d}', f'FINAL-{index % 3 + 1:02d}'] if index % 4 == 0 else [f'BODY-{index % 5 + 1:02d}']):
                    rows.append((f'{carro.upper()} {version}', pn, english[index % 10], names[index % 10] + (' COM DESCRIÇÃO LONGA PARA TESTAR TRUNCAMENTO' if index % 11 == 0 else ''),
                                 version.replace(' ', '_'), station, str(index % 4 + 1), images[index % len(images)], marca, carro))
        conn.executemany('INSERT INTO Master VALUES (?,?,?,?,?,?,?,?,?,?)', rows)
        conn.commit()
    finally:
        conn.close()
    _PECAS_SEEDED = True


def _preview_consulta_pecas(path):
    if path not in ('/sqe/consultas/pecas', '/sqe/consultas/pecas/data') or request.method != 'GET':
        return None
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    _seed_consulta_pecas()
    if path.endswith('/data'):
        return app.view_functions['main.sq_consultas_pecas_data'].__wrapped__()
    return render_template('sqe/reclamacoes/pecas.html', system_name='sqe',
                           NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                           USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
                           CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                               'section_title': 'Consultas', 'page_title': 'Peças'})


def _preview_account_pages(path):
    """Login, Perfil e Status com dados fictícios; nenhuma autenticação ou gravação real."""
    from flask import flash
    shell = dict(NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES, USER_PERMISSIONS={},
                 USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True})
    if path == '/login':
        session.clear()
        if request.method == 'POST':
            flash('Matrícula ou senha inválida.', 'danger')
        return render_template('login.html', CURRENT_ROUTE_META={}, **{**shell, 'USER_PROFILE': {}, 'NAV_CONFIG': {}})
    if path == '/usuarios/registro':
        # View real sobre os bancos temporários da prévia (validação, mensagens e formulário preenchido).
        from unittest.mock import patch as _patch
        from app.routes.usuarios import index as usuarios_index
        _db_sqlite.ensure_dirs()
        _db_sqlite.init_core()
        session.clear()
        public_shell = {**shell, 'USER_PROFILE': {}, 'NAV_CONFIG': {}, 'CURRENT_ROUTE_META': {}}
        with _patch.object(usuarios_index, 'render_template',
                           side_effect=lambda template, **ctx: render_template(template, **{**public_shell, **ctx})):
            return usuarios_index.usuarios_registro()
    if path == '/user/perfil' and request.method == 'GET':
        session.update(user_id=1, username='1234567', perfil='')
        if request.args.get('flash'):
            flash('Senha atualizada com sucesso.', 'success')
        groups = [dict(sistema=key, sistema_label=SYSTEM_TITLES.get(key, key), total_pages=total, active_pages=active, interact_pages=inter)
                  for key, total, active, inter in [('sqe', 31, 24, 12), ('logistica', 18, 6, 2), ('dashboards', 8, 8, 0),
                                                     ('banco-dados', 8, 0, 0), ('financeiro', 6, 2, 1)]]
        summary = dict(cards=dict(total_pages=71, active_pages=40, interact_pages=15, view_only_pages=25, blocked_pages=31,
                                  systems_with_access=4, global_rules=3, scope_rules=12, level_rules=0, user_rules=2),
                       groups=groups, highlights=[], scope={'setor': 'QUALIDADE QA', 'nivel': 'intermediario'})
        user = dict(username='1234567', matricula='1234567', nome='Mariana Coutinho Prado', email='', perfil='',
                    setor='QUALIDADE QA', cargo='ANALISTA DE QUALIDADE', nivel='intermediario', colaborador='MARIANA PRADO')
        return render_template('user/perfil.html', user=user, summary=summary, system_name='usuarios',
                               CURRENT_ROUTE_META={'system_name': 'usuarios', 'system_title': SYSTEM_TITLES.get('usuarios'),
                                                   'section_title': 'Conta', 'page_title': 'Perfil'}, **shell)
    if path == '/user/perfil/change-password':
        flash('Prévia: a senha não foi alterada.', 'info')
        from flask import redirect
        return redirect('/user/perfil')
    if path in ('/usuarios/status', '/usuarios/api/online'):
        from datetime import datetime, timedelta
        now = datetime.now()
        people = [('Mariana Coutinho Prado', 1234567, 'QUALIDADE QA', 'ANALISTA DE QUALIDADE', 'intermediario', 'SQE', 'Amostrais', '/sqe/registros/amostrais', 12, 95),
                  ('Rafael Antunes Lobo', 2045311, 'LOGISTICA', 'LIDER DE LOGISTICA', 'avancado', 'Logística', 'Lista Mestra Reposição', '/logistica/administrativo/lista-mestra', 48, 210),
                  ('Bianca Toledo Ferraz', 1876002, 'QUALIDADE QA', 'INSPETORA', 'basico', 'SQE', 'Reclamações por ID', '/sqe/reclamacoes/id', 130, 40),
                  ('Diego Saraiva Nunes', 1500870, 'ENGENHARIA', 'ENGENHEIRO DE PROCESSO', 'avancado', 'Dashboards', 'Controle de Melhorias', '/sqe/dashboards/controle-melhorias', 4, 380),
                  ('Usuário sem página', 1999001, '', '', '', '', '', '', 170, 15)]
        items = []
        for nome, mat, setor, cargo, nivel, sistema, pagina, caminho, age, minutes in people:
            last = now - timedelta(seconds=age)
            since = now - timedelta(minutes=minutes)
            state = 'online' if age <= 90 else 'recent'
            items.append(dict(Nome=nome, Matricula=mat, Setor=setor, Cargo=cargo, Nivel_User=nivel,
                              since_iso=since.isoformat(), since_display=since.strftime('%d/%m/%Y %H:%M:%S'),
                              last_seen_iso=last.isoformat(), last_seen_display=last.strftime('%d/%m/%Y %H:%M:%S'),
                              last_seen_age_seconds=age, presence_state=state,
                              presence_label='Ativo agora' if state == 'online' else 'Atividade recente',
                              ip='10.20.%d.%d' % (mat % 7, mat % 200), sistema=sistema, pagina=pagina, caminho=caminho))
        if path.endswith('/online'):
            return jsonify(ok=True, items=items)
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('usuarios/status.html', system_name='usuarios', online_users=items,
                               CURRENT_ROUTE_META={'system_name': 'usuarios', 'system_title': SYSTEM_TITLES.get('usuarios'),
                                                   'section_title': 'Usuários', 'page_title': 'Status'}, **shell)
    return None


def _preview_amostrais(path):
    """Amostrais com versões, peças e gravação simuladas; nada é persistido."""
    if path == '/sqe/registros/amostrais' and request.method == 'GET':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template(
            'sqe/registros/amostrais.html', system_name='sqe',
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Registros', 'page_title': 'Amostrais'},
        )
    if path == '/sqe/registros/amostrais' and request.method == 'POST':
        payload = request.get_json(silent=True) or {}
        if request.args.get('falhar') or payload.get('lote') == 'ERRO':
            return jsonify(ok=False, error='Falha simulada ao salvar (prévia).'), 500
        return jsonify(ok=True, id=4821)
    if path == '/sqe/registros/amostrais/job_versoes':
        return jsonify(ok=True, items=[
            dict(key='T1E_ADAS', label='T1E ADAS', status='producao'),
            dict(key='T1E_ICE_LC', label='T1E ICE LC', status='phase_out'),
        ])
    if path == '/sqe/registros/amostrais/job_pecas':
        photos = ['static/img/brands/chery.png', '', '/static/img/preview-sem-arquivo.png']
        items = [dict(part_number=f'J{index:02d}-5403010', part_name=f'PAINEL DEMONSTRATIVO {index:02d}'
                      + (' COM NOME LONGO PARA TESTAR TRUNCAMENTO' if index % 9 == 0 else ''),
                      titulo_op='Tiggo 7', versao='T1E ADAS', imagem_url=photos[index % 3] and '/' + photos[index % 3].lstrip('/'),
                      is_nacional=False)
                 for index in range(1, 31)]
        # PN do Job Allotment Nacional: lote livre.
        items[1].update(part_number='BR-5403099', part_name='TAPETE ASSOALHO (PN NACIONAL)', is_nacional=True)
        return jsonify(ok=True, items=items, table='job_preview')
    return None


_RECLAMACAO_PAGES = {
    '/sqe/reclamacoes/id': ('sqe/reclamacoes/id.html', 'sqe', 'Reclamações', 'Por ID'),
    '/logistica/reclamacoes/id': ('logistica/reclamacoes_id_logistica.html', 'logistica', 'Reclamações', 'Por ID'),
}


def _preview_job_catalog():
    def version(name, table, status='producao'):
        return dict(versao=name, enabled=True, table_name=table, status=status)
    cars = {
        'chery': [('Tiggo 5', [version('T19 ICE HC', 'job_chery_tiggo5_T19_ICE_HC'),
                               version('T19 FL2', 'job_chery_tiggo5_T19_FL2', 'phase_out')]),
                  ('Tiggo 7', [version('T1E ADAS', 'job_chery_tiggo7_T1E_ADAS')]),
                  ('Tiggo 8', [version('T18 FL3', 'job_chery_tiggo8_T18_FL3')])],
        'changan': [('S202', [version('S202 LV2', 'job_changan_s202_lv2')]),
                    ('C655', [version('C655 Comum', 'job_changan_c655_comum')])],
        'hyundai': [('HR', [version('DBLE', 'job_hyundai_hr_HR_DBLE')]),
                    ('Carro sem foto', [version('Versão com nome bastante longo para teste de quebra', 'job_hyundai_x')])],
    }
    return [dict(key=key, enabled=True, status='producao',
                 cars=[dict(label=label, enabled=True, status='phase_out' if label == 'Tiggo 5' else 'producao',
                            versions=versions) for label, versions in items])
            for key, items in cars.items()]


def _preview_reclamacoes_id(path):
    """Synthetic, read-only data for Reclamações › Por ID (SQE/LOG). Nothing is persisted."""
    page = _RECLAMACAO_PAGES.get(path)
    if page and request.method == 'GET':
        template, system, section, title = page
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template(
            template, system_name=system, colaborador_prefill='1234567 - USUÁRIO DEMONSTRATIVO',
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': system, 'system_title': SYSTEM_TITLES.get(system),
                                'section_title': section, 'page_title': title},
        )
    if path == '/banco-dados/api/job-process-availability':
        return jsonify(ok=True, brands=_preview_job_catalog())
    if path.startswith('/banco-dados/api/tabela/') and path.endswith('/rows'):
        if path.endswith('_nc/rows') or '_nc_' in path:
            return jsonify(items=[])
        photos = ['static/img/brands/hyundai.png', '', 'static/img/preview-sem-arquivo.png']
        items = [dict(part_number=f'PN{index:05d}-PREV', part_name=(f'PEÇA DEMONSTRATIVA {index:02d}'
                      + (' COM DESCRIÇÃO LONGA PARA VALIDAR TRUNCAMENTO NA LISTA' if index % 7 == 0 else '')),
                      imagem_url=photos[index % 3]) for index in range(1, 65)]
        return jsonify(items=items)
    if path == '/banco-dados/api/check-nacionais':
        return jsonify(nacionais=['PN00002-PREV'])
    if path == '/sqe/reclamacoes/id/subpartes/list':
        items = [dict(sub_number=f'SUB-{index:03d}', sub_name=f'SUB PEÇA DEMONSTRATIVA {index}', modelo='Tiggo 7 T1E ADAS',
                      foto_url='/static/img/brands/chery.png' if index % 2 else '') for index in range(1, 9)]
        return jsonify(ok=True, items=items)
    if path in ('/sqe/reclamacoes/id/submit', '/sqe/reclamacoes/id/subpartes/submit', '/logistica/reclamacoes/id/submit'):
        # Simula a resposta de sucesso para exibir o resumo; nada é gravado.
        return jsonify(ok=True, record_id=0, bqr='BQR-PREVIEW', tipo_id='PREVIEW')
    if '/reclamacoes/id/evidencias/' in path or '/reclamacoes/enviadas/' in path:
        return jsonify(ok=False, error='Prévia somente leitura'), 403
    return None


def _preview_fila_items():
    """Synthetic IDs for Pendências/Cancelamento (SQE). Nothing is persisted."""
    pendencias = [
        ('ABERTA', [dict(tipo_pendencia='FALTA_EVIDENCIA', tipo_pendencia_label='Falta Evidência',
                         itens_pendencia=['pecang', 'lote'], itens_pendencia_labels=['Peça NG', 'Lote'])],
         'Foto da peça NG desfocada; reenviar com etiqueta legível.'),
        ('FECHADA', [dict(tipo_pendencia='INFO_INCORRETA', tipo_pendencia_label='Informações Incoerentes/Erradas',
                          itens_pendencia=['qtde'], itens_pendencia_labels=['Quantidade'])], 'Corrigido pelo emissor.'),
        ('', [], ''),
        ('ABERTA', [dict(tipo_pendencia='FALTA_EVIDENCIA', tipo_pendencia_label='Falta Evidência',
                         itens_pendencia=['evidencias'], itens_pendencia_labels=['Evidências']),
                    dict(tipo_pendencia='INFO_INCORRETA', tipo_pendencia_label='Informações Incoerentes/Erradas',
                         itens_pendencia=['origem', 'descricao_problema'], itens_pendencia_labels=['Origem', 'Descrição'])], ''),
    ]
    items = []
    for index in range(1, 38):
        status, entries, comment = pendencias[index % len(pendencias)]
        tipo = ('CKD', 'SUB-PARTES', 'CBU')[index % 3]
        items.append(dict(
            id=index, bqr=f'BQR-{2600 + index}-26', tipo_id=tipo, data=f'2026-10-{(index % 13) + 1:02d} 08:{index:02d}:00',
            colaborador='1234567 - USUÁRIO DEMONSTRATIVO' if index % 2 else '7654321 - OUTRO COLABORADOR',
            marca=('CHERY', 'CHANGAN', 'HYUNDAI')[index % 3], modelo=('Tiggo 7 T1E ADAS', 'S202 LV2', 'HR DBLE')[index % 3],
            part_number=f'J{index:03d}-5400{index:03d}',
            part_name='PEÇA DEMONSTRATIVA ' + ('COM NOME BASTANTE LONGO PARA VALIDAR QUEBRA DE LINHA NA TABELA' if index % 5 == 0 else str(index)),
            pendencia_status=status, pendencias=entries, comentario=comment,
            data_abertura='2026-10-10 09:00:00' if status else '', data_fechamento='2026-10-12 15:30:00' if status == 'FECHADA' else '',
            source_table='id_subpartes' if tipo == 'SUB-PARTES' else 'id_ckd',
            qtde=index % 4 + 1, status_registro='CANCELADO' if index % 9 == 0 else 'ATIVO',
            cancelado_em='2026-10-11 10:00:00' if index % 9 == 0 else '', cancelado_por='ui_preview' if index % 9 == 0 else '',
            report_generated=index % 4 == 0, report_generated_at='2026-10-12 08:00:00' if index % 4 == 0 else '',
            can_cancel=index % 4 != 0, cancel_locked_reason='O relatório deste ID já foi gerado e ele não pode mais ser cancelado.' if index % 4 == 0 else '',
        ))
    return items


def _preview_fila_reclamacoes(path):
    from app.routes.sqe.reclamacoes import cancelamento as cancel_mod, pendencias as pend_mod
    pages = {'/sqe/reclamacoes/pendencias': ('sqe/reclamacoes/pendencias.html', 'Pendências', {'can_manage_all': True}),
             '/sqe/reclamacoes/cancelamento': ('sqe/reclamacoes/cancelamento.html', 'Cancelamento',
                                              {'can_manage_all': True, 'allow_cancel_after_report': False}),
             # Logística reaproveita o script de cancelamento com o markup anterior.
             '/logistica/reclamacoes/cancelamento': ('logistica/reclamacoes/cancelamento.html', 'Cancelamento',
                                                     {'can_manage_all': True})}
    if path in pages and request.method == 'GET':
        template, title, extra = pages[path]
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template(template, system_name='sqe', NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                               USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
                               CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                                   'section_title': 'Reclamações', 'page_title': title}, **extra)
    if path in ('/sqe/reclamacoes/pendencias/data', '/sqe/reclamacoes/cancelamento/data', '/logistica/reclamacoes/cancelamento/data'):
        args = request.args
        q = (args.get('q') or '').lower()
        items = [item for item in _preview_fila_items() if not q or q in str(item).lower()]
        if path.endswith('pendencias/data'):
            items = [item for item in items if item['status_registro'] != 'CANCELADO']
            filtered, filters = pend_mod._apply_reclamacao_filters(items, args.get('tipo') or '', args.get('marca') or '',
                                                                   args.get('data') or '', args.get('status') or '')
            module = pend_mod
        else:
            filtered, filters = cancel_mod._apply_reclamacao_filters(items, args.get('tipo') or '', args.get('marca') or '',
                                                                     args.get('data') or '')
            module = cancel_mod
        page = module._parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
        per_page = module._parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)
        return jsonify(ok=True, filters=filters, can_manage_all=True, **module._paginate_items(filtered, page, per_page))
    if path == '/sqe/reclamacoes/pendencias/get':
        item = next((i for i in _preview_fila_items() if i['bqr'] == request.args.get('bqr')), None)
        record = dict(marca=item['marca'], modelo=item['modelo'], part_number=item['part_number'], part_name=item['part_name'],
                      qtde=item['qtde'], tipo_id=item['tipo_id'], source_table=item['source_table']) if item else {}
        if not item or not item['pendencia_status']:
            return jsonify(ok=True, item=None, record=record)
        pendencias = [dict(entry) for entry in item['pendencias']]
        if item['pendencia_status'] == 'ABERTA' and not any(e['tipo_pendencia'] == 'INFO_INCORRETA' for e in pendencias):
            pendencias.append(dict(tipo_pendencia='INFO_INCORRETA', tipo_pendencia_label='Informações Incoerentes/Erradas',
                                   itens_pendencia=['part_number', 'qtde'], itens_pendencia_labels=['Part Number', 'Quantidade']))
        return jsonify(ok=True, record=record, item=dict(pendencias=pendencias, comentario=item['comentario'], status=item['pendencia_status']))
    if path == '/sqe/reclamacoes/pendencias/corrigir':
        # Simula a correção; nada é gravado.
        body = request.get_json(silent=True) or {}
        part = body.get('part') or {}
        record = dict(part_number=part.get('part_number', 'J001-5400001'), part_name=part.get('part_name', 'PEÇA'),
                      modelo=part.get('modelo', 'S202 LV2'), qtde=body.get('qtde', 2), marca='CHERY')
        return jsonify(ok=True, bqr=body.get('bqr'), record=record, updated={'total': 3})
    if path.startswith('/sqe/reclamacoes/enviadas/') and path.endswith('/detail'):
        demo = [dict(kind='image', name=f'evidencia_{n}.png', url='/static/img/brands/chery.png', size='120 KB') for n in range(1, 4)]
        record = dict(bqr='CH-BQRC-02-26', tipo_id='REPOSIÇÃO', data='18/10/2026', colaborador='0000101 - Ana Souza', marca='CHERY',
                      modelo='Tiggo 7 T1E ADAS', part_number='J002-5400002', part_name='PAINEL DEMONSTRATIVO 2', qtde=8, lote='L0002',
                      origem='Fornecedor', grupo_falha='Aparência', modo_falha='Risco', predio='WH01', teste_aba='sim',
                      resultado_aba='Reprovado 2/5', descricao_problema='Risco profundo na face visível.', diferenca_okng='OK sem risco; NG com risco.',
                      contencao='Inspeção 100%')
        pendencia = dict(status='ABERTA', resumo='Falta Evidência: Peça NG', comentario='Reenviar foto com etiqueta legível.',
                         pendencias=[dict(tipo_pendencia='FALTA_EVIDENCIA', itens_pendencia=['pecang'], tipo_pendencia_label='Falta Evidência', itens_pendencia_labels=['Peça NG'])])
        return jsonify(ok=True, record=record, pendencia=pendencia, can_edit_corrections=True, can_edit_info_fields=False,
                       evidence=dict(total=3, folder='(prévia) sem pasta real',
                                     groups=[dict(label='Peça NG', count=2, items=demo[:2]),
                                             dict(label='Lote', count=1, items=demo[2:])]))
    if path in ('/sqe/reclamacoes/pendencias/save', '/sqe/reclamacoes/cancelamento/cancel'):
        # Simula sucesso para exibir o retorno da tela; nada é gravado.
        return jsonify(ok=True, pendencias=[], action_label='PRÉVIA')
    return None


def _preview_admin_registros(path):
    """Synthetic data for SQE › Administrativo › Registros e Relatórios. Nothing is persisted."""
    pages = {'/sqe/administrativo/registros': ('sqe/administrativo/registros.html', 'Registros'),
             '/sqe/administrativo/relatorios': ('sqe/administrativo/relatorios.html', 'Relatórios')}
    if path in pages and request.method == 'GET':
        template, title = pages[path]
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template(template, system_name='sqe', NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                               USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
                               CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                                   'section_title': 'Administrativo', 'page_title': title})
    tipos = ('REPOSIÇÃO', 'MELHORIA', 'SUB-PARTES')

    def rows(arquivo=False):
        out = []
        for item in _preview_fila_items():
            tipo = tipos[item['id'] % 3]
            out.append(dict(item, tipo_id=tipo, id_ano=item['id'] + 100, ano=2026, part_name_eng=f"DEMO PART {item['id']}",
                            source_table=('id_subpartes' if tipo == 'SUB-PARTES' else 'id_ckd') + ('_arquivo' if arquivo else ''),
                            teste_aba='sim' if item['id'] % 2 else 'nao'))
        return out[:12] if arquivo else out
    if path in ('/sqe/administrativo/registros/data', '/sqe/administrativo/registros/arquivo/data'):
        args = request.args
        items = rows('arquivo' in path)
        q = (args.get('q') or '').lower()
        items = [i for i in items if (not q or q in str(i).lower()) and (not args.get('tipo') or i['tipo_id'] == args.get('tipo'))
                 and (not args.get('marca') or i['marca'] == args.get('marca'))
                 and (not args.get('status') or i['status_registro'] == args.get('status'))]
        key = args.get('sort_by') or 'id'
        items.sort(key=lambda i: str(i.get(key) if key not in ('id', 'qtde', 'id_ano') else f"{int(i.get(key) or 0):08d}"),
                   reverse=(args.get('sort_dir') or 'desc') == 'desc')
        page, per = int(args.get('page') or 1), int(args.get('per_page') or 20)
        return jsonify(ok=True, items=items[(page - 1) * per: page * per], total=len(items), page=page, per_page=per,
                       filters=dict(tipos=list(tipos), marcas=['CHERY', 'CHANGAN', 'HYUNDAI'],
                                    colaboradores=sorted({i['colaborador'] for i in items}), statuses=['ATIVO', 'CANCELADO']))
    if path.startswith('/sqe/administrativo/registros/') and path.endswith('/detail'):
        rid = int(path.split('/')[-2]) if path.split('/')[-2].isdigit() else 0
        item = next((i for i in rows('arquivo' in path) if i['id'] == rid), None)
        if not item:
            return jsonify(ok=False, error='ID não encontrado'), 404
        return jsonify(ok=True, item=dict(item, lote='L2026-10', lote_case='C-01', origem='Fornecedor', predio='Prédio 3',
                                          grupo_falha='Aparência', modo_falha='Risco', local_problema='Face A',
                                          descricao_problema='Risco profundo na face visível da peça, perceptível a 1 m. Encontrado na inspeção de recebimento.',
                                          diferenca_okng='Peça OK sem marcas; NG com risco de 4 cm.', resultado_aba='Reprovado em 3 de 5 amostras.' if item['teste_aba'] == 'sim' else '',
                                          contencao='Inspeção 100% do lote.', titulo_concatenado=''))
    if path == '/sqe/administrativo/relatorios/status':
        ids = [int(x) for x in (request.args.get('ids') or '').split(',') if x.isdigit()]
        return jsonify(ok=True, statuses={str(i): dict(generated=i % 3 == 0, downloaded=i % 6 == 0, generated_at='2026-10-12 09:30:00' if i % 3 == 0 else '',
                                                       downloaded_at='2026-10-12 09:31:00' if i % 6 == 0 else '') for i in ids})
    if path == '/sqe/reclamacoes/pendencias/status':
        bqrs = (request.args.get('bqrs') or '').split(',')
        return jsonify(ok=True, statuses={b: dict(has_open=b.endswith(('3-26', '7-26')), status='ABERTA', resumo='Falta Evidência: Peça NG') for b in bqrs if b})
    if path == '/sqe/administrativo/relatorios/translate':
        return jsonify(ok=True, text_translated='[EN] ' + ((request.get_json(silent=True) or {}).get('text') or ''))
    if path.startswith('/sqe/administrativo/') and request.method == 'POST':
        if path.endswith('/xlsx'):
            from flask import Response
            return Response(b'PK-preview', mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            headers={'Content-Disposition': 'attachment; filename="report_preview.xlsx"', 'X-Has-Videos': '0'})
        # Simula sucesso de arquivar/excluir/editar/importar/limpar; nada é gravado.
        return jsonify(ok=True, archived_count=1, archived=[], missing=[], deleted_count=0, inserted=0, bqr='PRÉVIA', updated={'total': 1})
    return None


@app.context_processor
def _preview_shell_context():
    # Valores-padrão do shell (em produção vêm do context processor da factory); render_template explícito prevalece.
    return dict(NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES, USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True},
                USER_PERMISSIONS={}, CURRENT_ROUTE_META={})


_COLLAB_SEEDED = False


def _preview_acompanhamento(path):
    """Synthetic SQE launches and users (temporary preview DBs) for Acompanhamento - Colaboradores."""
    global _COLLAB_SEEDED
    if path != '/dashboards/acompanhamento-colaboradores':
        return None
    import random
    import sqlite3 as _sqlite3
    from datetime import datetime as _dt, time as _time, timedelta as _td
    from app.db_sqlite import (SQE_ATENDIMENTO_LINHA_TABLE, SQE_ROTAS_ATIVIDADES_TABLE, get_db_path,
                               init_sqe_atendimento_linha, init_sqe_rotas)
    from app.routes.dashboards import acompanhamento_colaboradores as dash
    from app.routes.sqe.registros import rotas_atividades as rota_mod
    from app.routes.usuarios import bd_usuarios
    if not _COLLAB_SEEDED:
        bd_usuarios.ensure_schema()
        init_sqe_rotas()
        init_sqe_atendimento_linha()
        people = [(101, 'Ana Souza', 'INSPETOR', '1°'), (102, 'Bruno Lima', 'INSPETOR', '2°'), (103, 'Carla Dias', 'INSPETOR', ''),
                  (104, 'Diego Reis', 'INSPETOR', '3°'), (201, 'Eva Matos', 'RECUPERADOR', '1°'), (202, 'Fabio Nunes', 'RECUPERADOR', '12*36'),
                  (203, 'Gabi Rocha', 'RECUPERADOR', 'ADM'), (301, 'Heitor Alves', 'ANALISTA', 'ADM')]
        with _sqlite3.connect(bd_usuarios.DB_PATH) as conn:
            for mat, nome, cargo, turno in people:
                conn.execute('INSERT OR IGNORE INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User, Turno) VALUES (?,?,?,?,?,?,?)',
                             (nome, mat, 'x', 'QUALIDADE QA', cargo, 'basico', turno))
        rnd = random.Random(7)
        today = date.today()
        with _sqlite3.connect(get_db_path('sqe')) as conn:
            for offset in range(30):
                day = today - _td(days=offset)
                if day.weekday() == 6:
                    continue
                for mat, nome, cargo, _ in people:
                    if mat == 103 or (mat == 104 and offset < 9):
                        continue  # sem lançamento recente / no período
                    who = f'{mat:07d} - {nome}'
                    for _ in range(rnd.randint(3, 8)):
                        hour = rnd.randint(6, 16)
                        stamp = f"{day.strftime('%d/%m/%Y')} {hour:02d}:{rnd.randint(0, 59):02d}"
                        if cargo == 'INSPETOR' or (cargo == 'ANALISTA' and rnd.random() < .2):
                            ng = rnd.randint(0, 4); ok = rnd.randint(20, 120)
                            conn.execute('INSERT INTO bd_inputdados_inspecao (data, colaborador, qtd_ok, qtd_ng, qtd_ttl, tempo, part_number, predio) VALUES (?,?,?,?,?,?,?,?)',
                                         (stamp, who, ok, ng, ok + ng, rnd.choice(['00:00:30', '00:00:45', '00:01:00', '']), f'PN-{rnd.randint(1, 40)}', rnd.choice(['WH01', 'PRÉDIO 11'])))
                        elif cargo == 'RECUPERADOR':
                            qty = 900 if (mat == 202 and offset == 3) else rnd.randint(2, 25)
                            conn.execute('INSERT INTO bd_inputdados_retrabalho (data, colaborador, qtd, tempo, part_number, predio) VALUES (?,?,?,?,?,?)',
                                         (stamp, who, qty, rnd.choice(['00:02:00', '00:05:00', '00:03:30']), f'PN-{rnd.randint(1, 40)}', 'BODY SHOP'))
                    if cargo != 'INSPETOR':
                        continue
                    # Rotas (tempo cronometrado, horas) e Atendimento a Linha (tempo informado, minutos).
                    for _ in range(rnd.randint(0, 2)):
                        begin = _dt.combine(day, _time(rnd.randint(6, 15), rnd.randint(0, 59)))
                        minutes = rnd.randint(8, 70)
                        ng = rnd.choice([0, 0, 0, rnd.randint(1, 6)])
                        status, end_text, hours = ('NG' if ng else 'OK'), (begin + _td(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S'), minutes / 60
                        if mat == 102 and offset == 4:
                            status, end_text, hours = rota_mod.AUTO_CLOSE_STATUS, (begin + _td(hours=4)).strftime('%Y-%m-%d %H:%M:%S'), 4.0
                        conn.execute(f'INSERT INTO {SQE_ROTAS_ATIVIDADES_TABLE} (id_rota, turno, part_number, part_name, modelo, predio, data, data_inicio, data_fim, status, qtd_ok, qtd_ng, colaborador, tempo_gasto, usuario) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                     (f'Rota-{rnd.randint(1, 12):03d}-26', '1o Turno', f'PN-{rnd.randint(1, 40)}', 'PEÇA DE ROTA', 'Tiggo 7', rnd.choice(['Predio 01', 'Predio 180']),
                                      day.isoformat(), begin.strftime('%Y-%m-%d %H:%M:%S'), end_text, status, rnd.randint(20, 80), ng, who, hours, str(mat)))
                    for _ in range(rnd.choice([0, 0, 1, 2])):
                        stamp_at = _dt.combine(day, _time(rnd.randint(6, 16), rnd.randint(0, 59))).strftime('%Y-%m-%d %H:%M:%S')
                        conn.execute(f'INSERT INTO {SQE_ATENDIMENTO_LINHA_TABLE} (colaborador, data, predio, nome_solicitante, peca_inspecionada, resultado_inspecao, tempo_gasto_min, usuario) VALUES (?,?,?,?,?,?,?,?)',
                                     (who, stamp_at, rnd.choice(['Trim Shop', 'Body Shop', 'WH180']), 'Líder fictício', rnd.choice(['Para-choque', 'Pedal de freio', 'Manta do assoalho']),
                                      rnd.choice(['Problema Fornecedor', 'Problema Processo', 'Improcedente', 'Alarme Falso']), rnd.choice([10, 15, 20, 30, 45]), str(mat)))
            # Rota em andamento hoje (não soma horas).
            conn.execute(f"INSERT INTO {SQE_ROTAS_ATIVIDADES_TABLE} (id_rota, data, data_inicio, data_fim, status, qtd_ok, qtd_ng, colaborador, predio, part_number, usuario) VALUES ('Rota-001-26', ?, ?, '', '', 0, 0, '0000101 - Ana Souza', 'Predio 01', 'PN-1', '101')",
                         (today.isoformat(), f'{today.isoformat()} 07:30:00'))
        with _sqlite3.connect(bd_usuarios.DB_PATH) as conn:
            # Acessos fictícios: Ana todo dia, Diego parou há 9 dias, Carla nunca acessou.
            for mat, nome, cargo, _ in people:
                if mat == 103:
                    continue
                last = None
                for offset in range(30):
                    day = today - _td(days=offset)
                    if (mat == 104 and offset < 9) or (mat != 101 and rnd.random() < .25):
                        continue
                    stamp = f"{day.isoformat()} 0{rnd.randint(6, 9)}:{rnd.randint(10, 59)}:00"
                    conn.execute('INSERT OR REPLACE INTO user_access_daily (matricula, dia, logins, hits, first_seen, last_seen) VALUES (?,?,?,?,?,?)',
                                 (mat, day.isoformat(), rnd.randint(0, 2), rnd.randint(3, 40), stamp, stamp))
                    last = last or stamp
                if last:
                    conn.execute('INSERT OR REPLACE INTO user_sessions (matricula, nome, since, last_seen) VALUES (?,?,?,?)', (mat, nome, last, last))
        _COLLAB_SEEDED = True
    session.update(user_id=1, username='0000000', perfil='Administrador')
    return dash.dashboards_acompanhamento_colaboradores()


_RECLAMACOES_SEEDED = False
_RECLAMACOES_PATHS = ('/sqe/reclamacoes/enviadas', '/sqe/reclamacoes/report-diario', '/sqe/galpao/coleta')


def _preview_reclamacoes_reais(path):
    """IDs fictícios no banco temporário e as rotas reais de Enviadas, Report Diário e Coleta."""
    global _RECLAMACOES_SEEDED
    if not path.startswith(_RECLAMACOES_PATHS):
        return None
    if any(token in path for token in ('/detail', 'evidence', 'create-folder', 'upload', 'update-field')):
        return None  # evidências podem apontar para mídia real: ficam com as respostas fictícias
    import random
    import sqlite3 as _sqlite3
    from datetime import datetime as _dt, timedelta as _td
    from app.db_sqlite import get_db_path
    from app.routes.sqe.reclamacoes import id as rid
    if not _RECLAMACOES_SEEDED:
        rid.ensure_id_ckd_tables()
        rid.ensure_id_subpartes_tables()
        from app.routes.logistica.reclamacoes import id as log_id
        log_id.ensure_id_logistica_tables()
        rnd = random.Random(11)
        now = _dt.now()
        with _sqlite3.connect(get_db_path('sqe')) as conn:
            for n in range(1, 41):
                when = now - _td(hours=n * 9)
                tipo = ('REPOSIÇÃO', 'MELHORIA')[n % 2]
                status = 'CANCELADO' if n % 11 == 0 else 'ATIVO'
                conn.execute(
                    'INSERT INTO id_ckd (bqr, tipo_id, id_ano, ano, data, colaborador, created_by, status_registro, marca, modelo, part_number, part_name, qtde, lote, origem, '
                    'grupo_falha, modo_falha, predio, descricao_problema, diferenca_okng, teste_aba, resultado_aba, contencao, emitted_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (f'CH-BQR{"C" if tipo == "REPOSIÇÃO" else "I"}-{n:02d}-26', tipo, n, 2026, when.strftime('%d/%m/%Y'),
                     '0000101 - Ana Souza' if n % 3 else '0000102 - Bruno Lima', '0000000', status, ('CHERY', 'CHANGAN')[n % 2],
                     ('Tiggo 7 T1E ADAS', 'S202 LV2')[n % 2], f'J{n:03d}-5400{n:03d}',
                     'PAINEL DEMONSTRATIVO ' + ('COM NOME LONGO PARA TESTAR QUEBRA' if n % 7 == 0 else str(n)), rnd.randint(1, 8),
                     f'L{n:04d}', 'Fornecedor', 'Aparência', 'Risco', 'WH01', 'Risco profundo na face visível.', 'OK sem risco; NG com risco.',
                     'sim' if n % 2 else 'nao', 'Reprovado 2/5' if n % 2 else '', 'Inspeção 100%', when.strftime('%Y-%m-%d %H:%M:%S')))
            for n in range(1, 9):
                when = now - _td(hours=n * 20)
                conn.execute('INSERT INTO id_subpartes ("BQR", "Part number", "Part Name", "Modelo", "Qtd_Subparte", "Data", "Marca", "Colaborador", id_ano, ano, status_registro, emitted_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                             (f'CH-BQRS-{n:02d}-26', f'S{n:03d}-1000', f'SUBPARTE DEMO {n}', 'Tiggo 7 T1E ADAS', n % 3 + 1, when.strftime('%d/%m/%Y'),
                              'CHERY', '0000103 - Carla Dias', 100 + n, 2026, 'ATIVO', when.strftime('%Y-%m-%d %H:%M:%S')))
        from app.routes.sqe.reclamacoes import pendencias as pend_mod
        pend_mod.ensure_pendencias_table()
        with _sqlite3.connect(get_db_path('sqe')) as conn:
            for bqr, status in (('CH-BQRC-02-26', 'ABERTA'), ('CH-BQRI-03-26', 'ABERTA'), ('CH-BQRC-04-26', 'FECHADA')):
                conn.execute("INSERT INTO pendencias_sqe (bqr, tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, data_abertura) VALUES (?,?,?,?,?,?,?,?)",
                             (bqr, 'FALTA_EVIDENCIA', 'pecang', '[{"tipo_pendencia": "FALTA_EVIDENCIA", "itens_pendencia": ["pecang"]}]', 'Reenviar foto', '', status, '2026-10-18 09:00:00'))
        _RECLAMACOES_SEEDED = True
    session.update(user_id=1, username='0000000', perfil='Administrador')
    view = app.view_functions.get(request.endpoint or '')
    if view is None:
        return None
    return view(**(request.view_args or {}))


_ROTAS_SEEDED = False


def _seed_cadastro_rotas_preview():
    """Tabelas JOB fictícias no banco *temporário* do preview (nunca dbfiles/)."""
    global _ROTAS_SEEDED
    if _ROTAS_SEEDED:
        return
    from app.routes.banco_dados.job_carros_model import JOB_SCHEMA
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['banco_dados']
    tables = {
        'job_chery_tiggo7_T1E_MY-LC': ('chery', 'tiggo7', 'T1E_MY-LC', 'T1E', 40),
        'job_chery_tiggo7_T1E_ADAS': ('chery', 'tiggo7', 'T1E_ADAS', 'T1E', 25),
        'job_chery_tiggo5_T19_FL2': ('chery', 'tiggo5', 'T19_FL2', 'T19', 12),
        'job_changan_s202_lv2': ('changan', 's202', 'lv2', 'S2', 18),
        'job_hyundai_hr_HR_DBLE': ('hyundai', 'hr', 'HR_DBLE', 'HR', 8),
    }
    names = ['PAINEL DE INSTRUMENTOS', 'PARA-CHOQUE DIANTEIRO', 'FAROL ESQUERDO LED',
             'CHICOTE DA PORTA DIANTEIRA ESQUERDA COM NOME LONGO PARA TESTE', 'MOLDURA DA GRADE']
    conn = _db_sqlite.get_conn('banco_dados')
    try:
        for table, (marca, carro, versao, code, count) in tables.items():
            conn.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({JOB_SCHEMA})')
            for index in range(1, count + 1):
                conn.execute(
                    f'INSERT INTO "{table}" (part_number, part_name, versao, marca, carro, predio) VALUES (?,?,?,?,?,?)',
                    (f'{code}-{5400000 + index}', names[index % len(names)], versao, marca, carro, 'P11'),
                )
        conn.execute(f'CREATE TABLE IF NOT EXISTS "job_nc_chery" ({JOB_SCHEMA})')
        conn.execute(
            'INSERT INTO "job_nc_chery" (part_number, part_name, versao, marca, carro) VALUES (?,?,?,?,?)',
            ('NC-T1E-0001', 'SUPORTE NÃO CADASTRADO NO JOB', 'T1E MY-LC', 'chery', 'tiggo7'),
        )
        conn.commit()
    finally:
        conn.close()
    _ROTAS_SEEDED = True


def _preview_cadastro_rotas(path):
    """Cadastro - Rotas com o backend real sobre o banco temporário semeado."""
    if not path.startswith('/sqe/registros/cadastro-rotas'):
        return None
    from app.routes.sqe.registros import cadastro_rotas
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    _seed_cadastro_rotas_preview()
    if path == '/sqe/registros/cadastro-rotas' and request.method == 'GET':
        _db_sqlite.init_sqe_rotas()
        return render_template(
            'sqe/registros/cadastro_rotas.html', system_name='sqe', predios=cadastro_rotas.PREDIOS, can_view_history=True,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Registros', 'page_title': 'Cadastro - Rotas'},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


_HISTORICO_ROTAS_SEEDED = False


def _preview_historico_rotas(path):
    """Histórico - Registro de Rotas: backend real sobre execuções fictícias no banco temporário."""
    global _HISTORICO_ROTAS_SEEDED
    if not path.startswith('/sqe/registros/historico-rotas'):
        return None
    from datetime import timedelta
    from unittest.mock import patch
    from app.routes.sqe.registros import cadastro_rotas, historico_rotas
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    if not _HISTORICO_ROTAS_SEEDED:
        import random
        _db_sqlite.init_sqe_rotas()
        rng = random.Random(5)
        now = historico_rotas.brasilia_now().replace(tzinfo=None, microsecond=0)
        rows = []
        for index in range(36):
            start = now - timedelta(days=rng.randint(0, 25), hours=rng.randint(0, 9), minutes=rng.randint(0, 59))
            kind = rng.choice(['OK', 'OK', 'OK', 'NG', 'running', 'auto'])
            if kind == 'running':
                start = now - timedelta(minutes=rng.randint(5, 90))
                end, status, hours, ok, ng = '', '', None, 0, 0
            elif kind == 'auto':
                end_dt = start + timedelta(hours=4)
                end, status, hours, ok, ng = end_dt.strftime('%Y-%m-%d %H:%M:%S'), 'Não informado', 4.0, 0, 0
            else:
                end_dt = start + timedelta(minutes=rng.randint(15, 150))
                hours = round((end_dt - start).total_seconds() / 3600, 4)
                ok, ng = rng.randint(5, 60), (rng.randint(1, 6) if kind == 'NG' else 0)
                end, status = end_dt.strftime('%Y-%m-%d %H:%M:%S'), kind
            route = rng.choice([('Rota-001-26', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'Tiggo 7 - T1E MY-LC', 'Trim'),
                                ('Rota-002-26', 'S2-5400010', 'PARA-CHOQUE DIANTEIRO', 'S202 - LV2', 'Paint'),
                                ('Rota-003-26', 'NC-T1E-0001', 'SUPORTE NÃO CADASTRADO NO JOB', 'Tiggo 7 - T1E MY-LC', 'Predio 11')])
            rows.append((route[0], rng.choice(['1º Turno', '2º Turno']), route[1], route[2], route[3], route[4],
                         start.strftime('%Y-%m-%d'), start.strftime('%Y-%m-%d %H:%M:%S'), end, status, ok, ng,
                         'Peças com rebarba separadas.' if ng else '', rng.choice(['1234567 - INSPETOR DEMONSTRATIVO', '7654321 - OUTRO INSPETOR']),
                         hours, 'preview'))
        conn = _db_sqlite.get_conn('sqe')
        try:
            conn.executemany(
                f'''INSERT INTO {_db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE}
                    (id_rota, turno, part_number, part_name, modelo, predio, data, data_inicio, data_fim, status,
                     qtd_ok, qtd_ng, observacao, colaborador, tempo_gasto, usuario)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', rows)
            conn.commit()
        finally:
            conn.close()
        _HISTORICO_ROTAS_SEEDED = True
    if path == '/sqe/registros/historico-rotas' and request.method == 'GET':
        return render_template(
            'sqe/registros/historico_rotas.html', system_name='sqe', predios=cadastro_rotas.PREDIOS,
            auto_close_hours=historico_rotas.AUTO_CLOSE_HOURS, default_days=historico_rotas.DEFAULT_DAYS,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Registros', 'page_title': 'Histórico - Registro de Rotas'},
        )
    view = app.view_functions.get(request.endpoint)
    if not view:
        return None
    with patch.object(historico_rotas, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})), \
         patch.object(historico_rotas, 'user_can_access', return_value=True):
        return view.__wrapped__(**(request.view_args or {}))


def _preview_cadastro_data():
    """Códigos, atividades e peças fictícios (sem banco) para Cadastro - Atividades e Lançamento."""
    codes = [
        dict(code='C-1', tipo='retrabalho', item='Polimento', conteudo='Polir riscos superficiais', atividade='Polimento de risco leve',
             atividade_eng='Light scratch polishing', tempo='00:05:00'),
        dict(code='C-2', tipo='retrabalho', item='Ajuste', conteudo='Ajustar encaixe', atividade='Ajuste de encaixe de moldura com descrição longa para testar quebra',
             atividade_eng='Trim fitting adjustment', tempo='00:12:30'),
        dict(code='I-1', tipo='inspecao', item='Visual', conteudo='Inspeção visual 100%', atividade='Inspeção visual de pintura',
             atividade_eng='Paint visual inspection', tempo='00:01:30'),
        dict(code='I-2', tipo='inspecao', item='Dimensional', conteudo='Gabarito', atividade='Conferência dimensional com gabarito',
             atividade_eng='Dimensional check', tempo='00:03:00'),
    ]
    activities = []
    samples = [
        ('REP', 'CHERY', 'T1E MY-LC', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'Risco na superfície do painel', 'C-1', 'TRIM SHOP'),
        ('REP', 'CHANGAN', 'S202 LV2', 'S2-5400010', 'PARA-CHOQUE DIANTEIRO', 'Folga no encaixe lateral', 'C-2', 'BODY SHOP'),
        ('INSP', 'CHERY', 'T19 FL2', 'T19-5400004', 'FAROL ESQUERDO LED', 'Suspeita de infiltração; inspecionar 100% do lote recebido', 'I-1', 'TRIM SHOP'),
        ('INSP', 'CHANGAN', 'C928 COMUM', 'C9-5400022', 'MOLDURA DA GRADE', 'Desvio dimensional no ponto de fixação', 'I-2', 'PAINT SHOP'),
        ('REP', 'HYUNDAI', 'HR DBLE', 'HR-5400002', 'CHICOTE DA PORTA', 'Conector solto', 'C-1', 'PRÉDIO 11'),
        # PN do Job Allotment Nacional em atividade Chery: lote livre no Lançamento.
        ('REP', 'CHERY', 'T1E MY-LC', 'BR-5400099', 'TAPETE ASSOALHO (PN NACIONAL)', 'Rebarba na borda', 'C-1', 'TRIM SHOP'),
    ]
    for index, (prefix, marca, modelo, pn, name, problema, code, predio) in enumerate(samples * 6, start=1):
        activities.append(dict(
            is_nacional=pn.startswith('BR-'),
            id=index, display_id=f'{index:03d}/{prefix}', marca=marca, modelo=modelo, part_number=pn, part_name=name,
            problema=problema, code=code, bqri=f'CH-BQRI-{index:03d}-26' if index % 3 else '', bp='BP-12' if index % 4 == 0 else '',
            predio=predio, it_asset_id=None, it_asset_label='', it_asset_name='', it_asset_url='',
            video_rep_asset_id=None, video_rep_asset_label='', video_rep_asset_name='', video_rep_asset_url='',
        ))
    parts = [
        dict(part_number=f'{code}-{5400000 + index}', part_name=name, versao=versao, marca=marca, carro=carro,
             brand_key=marca, modelo=versao, imagem_url='', estacao='E-1' if index % 2 else '', lado='LE' if index % 3 == 0 else '')
        for index, (code, name, versao, marca, carro) in enumerate([
            ('T1E', 'PAINEL DE INSTRUMENTOS', 'T1E MY-LC', 'chery', 'tiggo7'),
            ('T1E', 'MOLDURA DA PORTA DIANTEIRA ESQUERDA COM NOME BEM LONGO', 'T1E ADAS', 'chery', 'tiggo7'),
            ('T19', 'FAROL ESQUERDO LED', 'T19 FL2', 'chery', 'tiggo5'),
            ('S2', 'PARA-CHOQUE DIANTEIRO', 'S202 LV2', 'changan', 's202'),
            ('C9', 'MOLDURA DA GRADE', 'C928 COMUM', 'changan', 'c928'),
            ('HR', 'CHICOTE DA PORTA', 'HR DBLE', 'hyundai', 'hr'),
        ] * 5, start=1)
    ]
    # Peça não cadastrada (job_nc_chery) que está no Job Allotment Nacional, como o /job_master real devolve.
    parts.append(dict(part_number='SEA0000014', part_name='TAPETE (NC NACIONAL)', versao='T1E MY-LC', marca='chery', carro='tiggo7',
                      brand_key='nacional', brand_name='Nacional', is_nacional=True, isNacional=True, modelo='T1E MY-LC',
                      imagem_url='', estacao='', lado=''))
    return codes, activities, parts


def _preview_cadastro_atividades(path):
    """Cadastro - Atividades com dados fictícios; gravações respondem sucesso sem persistir."""
    if path.startswith('/sqe/registros/cadastro-rotas'):
        return None
    if not (path.startswith('/sqe/registros/cadastro') or path.startswith('/sqe/administrativo/instrucoes-trabalho/assets')):
        return None
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    codes, activities, parts = _preview_cadastro_data()
    if request.method != 'GET':
        return jsonify(ok=True, display_id='REP-999-26', code='R-99', message='Prévia: nada foi gravado.')
    if path == '/sqe/registros/cadastro':
        return render_template(
            'sqe/registros/cadastro.html', system_name='sqe',
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Registros', 'page_title': 'Cadastro - Atividades'},
        )
    if path == '/sqe/registros/cadastro/takttime':
        archived = [dict(item, id=900 + item['id'], display_id=item['display_id'].replace('/', 'A/')) for item in activities[:3]]
        return jsonify(items=codes, atividades=activities, atividades_arquivadas=archived)
    if path == '/sqe/registros/cadastro/atividades':
        return jsonify(atividades=activities)
    if path == '/sqe/registros/cadastro/job_master':
        return jsonify(items=parts)
    return jsonify(ok=True, items=[])


_DADOS_SGQ_SEEDED = False


def _preview_dados_sgq(path):
    """Dados SGQ com o backend real sobre registros fictícios no banco temporário."""
    global _DADOS_SGQ_SEEDED
    if not path.startswith('/banco-dados/impacto-manufatura/dados-sgq'):
        return None
    from app.routes.banco_dados import impacto_manufatura as impacto
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    assert str(PREVIEW_DB_DIR) in impacto.DB_PATH, impacto.DB_PATH
    impacto.ensure_impacto_tables()
    if not _DADOS_SGQ_SEEDED:
        import random
        rng = random.Random(11)
        conn = impacto._connect()
        try:
            cur = conn.cursor()
            models = ['TIGGO 5X ICE LOW2', 'TIGGO 7 MY', 'S202 LV4', 'C928 COMUM']
            parts = ['LANTERNA', 'PARA-CHOQUE DIANTEIRO', 'MOLDURA DA PORTA', 'PAINEL DE INSTRUMENTOS']
            problems = ['INFILTRACAO', 'RISCO', 'FOLGA', 'AMASSADO', 'MANCHA NA PINTURA']
            for source_key, source in impacto.SOURCE_DEFS.items():
                for index in range(1, 41):
                    values = {
                        'ID': f'{source_key[:2].upper()}{770000 + index}', 'Data': f'{rng.randint(1, 19):02d}/10/2026 {rng.randint(6, 22):02d}:15:00',
                        'Inspetor': rng.choice(['FERNANDA', 'MARCOS', 'JULIANA']), 'Barreira': rng.choice(['SHOWER', 'FINAL', 'ROAD TEST']),
                        'Barcode': f'95PBFK31DVB{100000 + index}', 'VIN/Barcode': f'95PBFK31DVB{100000 + index}',
                        'Modelo': rng.choice(models), 'Peça': rng.choice(parts), 'Posição': rng.choice(['LE', 'LD', 'RR']),
                        'Problema': rng.choice(problems), 'Estação': 'CKD', 'Resp': 'CKD', 'Criticidade': rng.choice(['N1', 'N2', 'N3']),
                    }
                    row = {column: values.get(column, '') for column in source['columns']}
                    physical = {**row, impacto.SOURCE_DEDUPE_COLUMN: impacto._source_dedupe_key(source, row)}
                    columns = ', '.join(impacto._quote(column) for column in physical)
                    cur.execute(
                        f'INSERT OR IGNORE INTO {impacto._quote(source["table"])} ({columns}) VALUES ({", ".join("?" for _ in physical)})',
                        list(physical.values()),
                    )
                    if cur.rowcount:
                        impacto._sync_master_row(cur, source, f'{source_key}-{index}', row)
            conn.commit()
        finally:
            conn.close()
        # Listas de melhoria SQE (ativa e arquivo) para os seletores de BQR, inclusive o manual.
        assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
        sqe = _db_sqlite.get_conn('sqe')
        try:
            for table, rows in (
                ('bd_sqe_lm_melhoria', [
                    ('CH-BQRI-101-26', 'T1E-5300101', 'PARA-CHOQUE DIANTEIRO', 'Em andamento', 'BP 12/2026'),
                    ('CH-BQRI-102-26', 'T1E-6100045', 'LANTERNA', 'Concluído', 'BP 10/2026'),
                    ('CH-BQRI-103-26', 'T1E-8400220', 'MOLDURA DA PORTA', 'Aberto', ''),
                ]),
                ('bd_sqe_lm_melhoria_arquivo', [
                    ('CH-BQRI-077-25', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'Concluído', 'BP 03/2025'),
                ]),
            ):
                sqe.execute(
                    f'CREATE TABLE IF NOT EXISTS "{table}" (row_ID INTEGER PRIMARY KEY AUTOINCREMENT, BQR TEXT, '
                    '[Part Number] TEXT, [Part Name] TEXT, [Status Melhoria] TEXT, BreakPoint TEXT, '
                    'Observacoes TEXT, [Causa Raiz] TEXT)'
                )
                for row in rows:
                    if not sqe.execute(f'SELECT 1 FROM "{table}" WHERE BQR = ?', (row[0],)).fetchone():
                        sqe.execute(
                            f'INSERT INTO "{table}" (BQR, [Part Number], [Part Name], [Status Melhoria], BreakPoint) '
                            'VALUES (?, ?, ?, ?, ?)', row,
                        )
            sqe.commit()
        finally:
            sqe.close()
        _DADOS_SGQ_SEEDED = True
    if path == '/banco-dados/impacto-manufatura/dados-sgq' and request.method == 'GET':
        return render_template(
            'banco_dados/impacto_dados_sgq.html', system_name='banco-dados',
            sources=impacto.SOURCE_DEFS, master_columns=impacto.MASTER_COLUMNS,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'banco-dados', 'system_title': SYSTEM_TITLES.get('banco-dados'),
                                'section_title': 'Impacto Manufatura', 'page_title': 'Dados SGQ'},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


_FQE_IMPORTADOS_SEEDED = False


def _preview_fqe_importados(path):
    """FQE › Importados com o backend real sobre JOBs e solicitações fictícios no banco temporário."""
    global _FQE_IMPORTADOS_SEEDED
    if not path.startswith('/fqe/importados'):
        return None
    from app.routes.fqe import importados
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['fqe']
    _db_sqlite.init_fqe()
    if not _FQE_IMPORTADOS_SEEDED:
        import random
        rng = random.Random(5)
        names = [('PARA-CHOQUE DIANTEIRO', 'FRONT BUMPER'), ('FAROL ESQUERDO', 'LEFT HEADLAMP'),
                 ('RETROVISOR EXTERNO DIREITO', 'RIGHT OUTSIDE MIRROR'), ('MOLDURA DA GRADE', 'GRILLE MOLDING'),
                 ('CHICOTE DA PORTA DIANTEIRA ESQUERDA COM NOME LONGO', 'FRONT LEFT DOOR HARNESS')]
        jobs = {
            'job_fqe_t1e_24lphev': ('T1E', 'TIGGO 7', 'T1E 24L PHEV', 'CHERY', 30),
            'job_fqe_t18_fl4phev': ('T18', 'TIGGO 8', 'T18 FL4 PHEV', 'CHERY', 25),
            'job_fqe_m1d_cbu': ('M1D', 'M1D', 'M1D CBU', 'CHERY', 12),
        }
        conn = _db_sqlite.get_conn('fqe')
        try:
            cur = conn.cursor()
            for table, (code, carro, versao, marca, count) in jobs.items():
                rows = []
                for index in range(1, count + 1):
                    name, name_eng = names[index % len(names)]
                    rows.append({'part_number': f'{code}-{5300000 + index}', 'part_name': name, 'part_name_eng': name_eng,
                                 'qtd_carro': rng.randint(1, 4), 'carro': carro, 'versao': versao, 'marca': marca})
                importados._insert_rows(cur, table, rows)
            importados._rebuild_master_on_cursor(cur)
            statuses = ['Solicitado', 'Pedido Emitido', 'Em Trânsito', 'Recebido', 'Recebido', 'Cancelado']
            for index in range(1, 31):
                version = rng.choice(list(importados.REQUEST_VERSIONS.values()))
                status = rng.choice(statuses)
                has_order = status != 'Solicitado'
                row = {
                    'part_number': f'T1E-{5300000 + index}', 'part_name': names[index % len(names)][0],
                    'part_name_eng': names[index % len(names)][1], 'quantidade': rng.randint(1, 3),
                    'versao': version['label'], 'model_cbu': version['model_cbu'], 'vin_cbu': f'LVTDB21B{rng.randint(1, 9)}PD{100000 + index // 3}',
                    'pedido_no': f'PO-{4500 + index}' if has_order else '', 'nota_fiscal': f'NF-{8800 + index}' if status in ('Em Trânsito', 'Recebido') else '',
                    'descricao_problema': 'Peça avariada no transporte.', 'status_pedido': status,
                    'data_solicitacao': f'2026-10-{rng.randint(1, 19):02d}', 'data_chegada_pedido': f'2026-10-{rng.randint(15, 20):02d}' if status == 'Recebido' else '',
                    'observação': '',
                }
                columns = list(importados.REQUEST_COLUMNS)
                cur.execute(
                    f'INSERT INTO solicitacao_pecas_cbu ({", ".join(importados._quote(c) for c in columns)}) VALUES ({", ".join("?" for _ in columns)})',
                    [row.get(column, '') for column in columns],
                )
            conn.commit()
        finally:
            conn.close()
        _FQE_IMPORTADOS_SEEDED = True
    pages = {
        '/fqe/importados/consulta-pecas': ('fqe/importados/consulta_pecas.html', 'Consulta - Peças', {}),
        '/fqe/importados/job-cbus': ('fqe/importados/job_cbus.html', "Job - CBU's", {'tables': [
            {'name': name, 'label': importados.TABLE_LABELS[name], 'is_master': name == importados.MASTER_TABLE}
            for name in _db_sqlite.FQE_JOB_TABLES
        ]}),
        '/fqe/importados/solicitacoes-realizadas': ('fqe/importados/solicitacoes_realizadas.html', 'Solicitações Realizadas', {}),
        '/fqe/importados/controle-pedidos': ('fqe/importados/controle_pedidos.html', 'Controle de Pedidos', {}),
    }
    if path in pages and request.method == 'GET':
        template, title, extra = pages[path]
        return render_template(
            template, system_name='fqe', **extra,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'fqe', 'system_title': SYSTEM_TITLES.get('fqe'),
                                'section_title': 'Importados', 'page_title': title},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


def _preview_mapa_caoa(path):
    """Mapa CAOA Montadora com o backend real sobre o banco temporário (elementos começam vazios)."""
    if not path.startswith('/testes-dev/mapa-caoa'):
        return None
    from app.routes import testes_dev_mapa as mapa
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS[mapa.BIND]
    if path == '/testes-dev/mapa-caoa' and request.method == 'GET':
        mapa.ensure_schema()
        return render_template(
            'testes_dev/mapa_caoa.html', system_name='testes-dev',
            base=mapa.load_base(), categories=mapa.CATEGORIES, category_colors=mapa.CATEGORY_COLORS,
            permissions={'can_edit': True, 'is_admin': True},
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'testes-dev', 'system_title': SYSTEM_TITLES.get('testes-dev'),
                                'section_title': 'Mapas', 'page_title': 'Mapa CAOA Montadora'},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


def _preview_galpao_saidas(path):
    """Saídas do galpão com o backend real no banco temporário.

    O seed fictício já reproduz IDs de linha reaproveitados (estoque 1-140 e saídas antigas 1-60).
    """
    if not path.startswith('/sqe/galpao/saidas'):
        return None
    from unittest.mock import patch
    from app.routes.sqe.galpao import saidas
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
    _seed_estoque_preview()
    if path == '/sqe/galpao/saidas' and request.method == 'GET':
        saidas.ensure_bd_galpao_saidas_table()
        return render_template(
            'sqe/galpao/saidas.html', system_name='sqe', tipo_saida_options=saidas.TIPO_SAIDA_OPTIONS,
            initial_mode=request.args.get('mode', ''), can_return=True,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Galpão', 'page_title': 'Saídas'},
        )
    view = app.view_functions.get(request.endpoint)
    if not view:
        return None
    with patch.object(saidas, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})):
        return view.__wrapped__(**(request.view_args or {}))


_LANCAMENTO_ROTAS_SEEDED = False


def _preview_lancamento_rotas(path):
    """Lançamento com o botão Rotas: backend real sobre rotas fictícias no banco temporário."""
    global _LANCAMENTO_ROTAS_SEEDED
    if not path.startswith('/sqe/registros/lancamento'):
        return None
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    if not _LANCAMENTO_ROTAS_SEEDED:
        assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
        _db_sqlite.init_sqe_rotas()
        conn = _db_sqlite.get_conn('sqe')
        try:
            conn.executemany(
                'INSERT OR IGNORE INTO bd_rotas_registro_sqe (id_rota, part_number, part_name, modelo, descricao, predio) '
                'VALUES (?,?,?,?,?,?)',
                [
                    ('Rota-001-26', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'Tiggo 7 - T1E MY-LC',
                     'Inspeção visual do painel antes da montagem.', 'Trim'),
                    ('Rota-002-26', 'S2-5400010', 'PARA-CHOQUE DIANTEIRO', 'S202 - LV2',
                     'Retrabalho de rebarba no para-choque com descrição longa para testar quebra de linha nos cards.', 'Paint'),
                    ('Rota-003-26', 'NC-T1E-0001', 'SUPORTE NÃO CADASTRADO NO JOB', 'Tiggo 7 - T1E MY-LC',
                     'Conferência de torque do suporte.', 'Predio 11'),
                ],
            )
            conn.commit()
        finally:
            conn.close()
        _LANCAMENTO_ROTAS_SEEDED = True
    if path == '/sqe/registros/lancamento' and request.method == 'GET':
        return render_template(
            'sqe/registros/lancamento.html', system_name='sqe',
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Registros', 'page_title': 'Lançamento'},
        )
    if path.startswith('/sqe/registros/lancamento/rotas'):
        view = app.view_functions.get(request.endpoint)
        return view.__wrapped__(**(request.view_args or {})) if view else None
    if path.startswith('/sqe/registros/lancamento/atendimento-linha'):
        return _preview_atendimento_view()
    return None


_DETECCAO_SEEDED = False


def _seed_deteccao_preview():
    """Ocorrências fictícias (SQE, melhorias e Impacto) nos bancos temporários; usadas pelo Motor e pelo KPI."""
    global _DETECCAO_SEEDED
    from datetime import timedelta
    from app.routes.sqe.reclamacoes.id import ensure_id_ckd_tables
    for bind in ('sqe', 'banco_dados', 'core'):
        assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS[bind]
    if not _DETECCAO_SEEDED:
        import random
        rng = random.Random(28)
        ensure_id_ckd_tables()
        today = date.today()
        parts = [('609005626AA', 'MOLDURA DA PORTA DIANTEIRA ESQUERDA'), ('402030427AAABK', 'CONSOLE CENTRAL'),
                 ('3402100MK10FM10', 'CAIXA DE DIREÇÃO'), ('551000549AA', 'TRILHO INFERIOR TRASEIRO'),
                 ('E4T15C0000E04AA', 'MÓDULO DE CONTROLE'), ('609000592AA', 'PARA-CHOQUE TRASEIRO'),
                 ('202000817AA', 'PAINEL DE INSTRUMENTOS'), ('B31331C1100', 'CHICOTE DA PORTA')]
        modos = ['RISCADO', 'DANIFICADO', 'MAL FUNCIONAMENTO', 'DEFORMADO', 'QUEBRADO', 'RUIDO', 'MAL ENCAIXADO']
        textos = {'RISCADO': 'Peça com risco na superfície pintada', 'DANIFICADO': 'Peça danificada no transporte',
                  'MAL FUNCIONAMENTO': 'Componente não funciona no teste final', 'DEFORMADO': 'Peça deformada na borda',
                  'QUEBRADO': 'Presilha quebrada na montagem', 'RUIDO': 'Ruído ao rodar o veículo', 'MAL ENCAIXADO': 'Encaixe com folga'}
        rows, seq = [], 0

        def add(pn, name, modo, days, lote=None, desc=None, table='id_ckd'):
            nonlocal seq
            seq += 1
            day = today - timedelta(days=days)
            rows.append((table, f'CH-BQRC-{seq}-{day.year % 100}', day.strftime('%d/%m/%Y'), pn, name, modo,
                         desc or textos[modo], rng.choice(['T1E MY ADAS', 'T19 FL2', 'S202 LV4']),
                         lote or f'CT1E{day:%Y%m%d}{rng.randint(1, 9)}', rng.choice(['TRIM SHOP', 'FAI', 'BODY SHOP']),
                         rng.randint(1, 6)))
        # Fundo: histórico disperso dos últimos 2 anos.
        for _ in range(260):
            pn, name = rng.choice(parts)
            add(pn, name, rng.choice(modos), rng.randint(31, 720), table=rng.choice(['id_ckd', 'id_ckd_arquivo']))
        # Pico + reincidência + lote repetido no mesmo PN.
        for i in range(9):
            add('3402100MK10FM10', 'CAIXA DE DIREÇÃO', 'MAL FUNCIONAMENTO', rng.randint(0, 25),
                lote='CT1E202610150' if i < 3 else None)
        # Reincidência simples.
        for _ in range(3):
            add('202000817AA', 'PAINEL DE INSTRUMENTOS', 'RUIDO', rng.randint(0, 20))
        # PN com melhoria concluída e novas ocorrências depois.
        add('E4T15C0000E04AA', 'MÓDULO DE CONTROLE', 'MAL FUNCIONAMENTO', 70)
        melhoria_bqr = rows[-1][1]
        for _ in range(2):
            add('E4T15C0000E04AA', 'MÓDULO DE CONTROLE', 'MAL FUNCIONAMENTO', rng.randint(1, 15))
        conn = _db_sqlite.get_conn('sqe')
        try:
            conn.execute('CREATE TABLE IF NOT EXISTS id_ckd_arquivo AS SELECT * FROM id_ckd WHERE 0')
            for table, bqr, data, pn, name, modo, desc, modelo, lote, local, qtde in rows:
                conn.execute(f'INSERT INTO {table} (bqr, data, part_number, part_name, modo_falha, descricao_problema, modelo, lote, '
                             'local_problema, qtde, tipo_id, status_registro, marca) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                             (bqr, data, pn, name, modo, desc, modelo, lote, local, qtde, 'REPOSIÇÃO', 'ATIVO', 'CHERY'))
            conn.execute('CREATE TABLE IF NOT EXISTS bd_sqe_lm_melhoria ("BQR", "Causa Raiz", "Acoes Contencao", "Acoes Definitivas", '
                         '"Status Melhoria", "Data Email", "BreakPoint")')
            conn.execute('INSERT INTO bd_sqe_lm_melhoria VALUES (?,?,?,?,?,?,?)',
                         (melhoria_bqr, 'Solda fria no conector do módulo', 'Inspeção 100% no recebimento',
                          'Ajuste do perfil de solda no fornecedor', 'Concluido', (today - timedelta(days=40)).isoformat(), 'LOT0029'))
            conn.commit()
        finally:
            conn.close()
        conn = _db_sqlite.get_conn('banco_dados')
        try:
            conn.execute('CREATE TABLE IF NOT EXISTS BD_Impacto_Master ("Origem", "Data", "Modelo", "Peça", "Problema", "Estação", '
                         '"Versão", "Part Number", "Part Name", "BQR", "Status Melhoria", "BP", "Barreira")')
            for _ in range(40):
                pn, name = rng.choice(parts)
                day = today - timedelta(days=rng.randint(0, 200))
                conn.execute('INSERT INTO BD_Impacto_Master ("Origem", "Data", "Modelo", "Peça", "Problema", "Estação", "Versão", '
                             '"Part Number", "Part Name", "BQR") VALUES (?,?,?,?,?,?,?,?,?,?)',
                             ('FAI', day.strftime('%d/%m/%Y'), 'TIGGO 7', name, rng.choice(modos), 'E-12', 'T1E MY ADAS', pn, name, ''))
            conn.commit()
        finally:
            conn.close()
        from app import detection_engine
        detection_engine._CACHE.update(signature=None, index=None)
        _DETECCAO_SEEDED = True


def _preview_motor_deteccao(path):
    """Motor de Detecção v2: backend real sobre ocorrências fictícias nos bancos temporários."""
    if not path.startswith('/testes-dev/motor-deteccao'):
        return None
    from app.routes import testes_dev_deteccao
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    _seed_deteccao_preview()
    if path == '/testes-dev/motor-deteccao' and request.method == 'GET':
        return render_template(
            'testes_dev/motor_deteccao.html', system_name='testes-dev', windows=testes_dev_deteccao.WINDOWS,
            weights=testes_dev_deteccao.engine.WEIGHTS, factor_labels=testes_dev_deteccao.engine.FACTOR_LABELS,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'testes-dev', 'system_title': SYSTEM_TITLES.get('testes-dev'),
                                'section_title': 'Qualidade', 'page_title': 'Motor de Detecção'},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


def _preview_kpi_previsao(path):
    """KPI de Previsão v2: backend real sobre as mesmas ocorrências fictícias do Motor."""
    if not path.startswith('/testes-dev/kpi-previsao'):
        return None
    from app import forecast_engine
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    _seed_deteccao_preview()
    if path == '/testes-dev/kpi-previsao' and request.method == 'GET':
        return render_template(
            'testes_dev/kpi_previsao.html', system_name='testes-dev', series=forecast_engine.SERIES,
            model_labels=forecast_engine.MODEL_LABELS, pn_window=forecast_engine.PN_WINDOW,
            pn_half_life=forecast_engine.PN_HALF_LIFE, backtest_pn=forecast_engine.BACKTEST_PN,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'testes-dev', 'system_title': SYSTEM_TITLES.get('testes-dev'),
                                'section_title': 'Qualidade', 'page_title': 'KPI de Previsão'},
        )
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


_FORNECEDOR_SEEDED = False


def _seed_fornecedor_preview():
    """PPM/Índice: reaproveita os BQRs fictícios do Motor e acrescenta Changan, JOB Master, produção e DMS."""
    global _FORNECEDOR_SEEDED
    from datetime import timedelta
    for bind in ('sqe', 'banco_dados', 'financeiro'):
        assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS[bind]
    _seed_deteccao_preview()
    if _FORNECEDOR_SEEDED:
        return
    import random
    rng = random.Random(31)
    today = date.today()
    conn = _db_sqlite.get_conn('sqe')
    try:
        parts = [('S202-5300010', 'PARA-CHOQUE DIANTEIRO'), ('S202-3746010', 'CHICOTE DO PAINEL'), ('S202-8401020', 'FAROL ESQUERDO')]
        bqrs = []
        for seq in range(1, 181):
            pn, name = rng.choice(parts)
            day = today - timedelta(days=rng.randint(31, 400))
            tipo = 'MELHORIA' if seq % 6 == 0 else 'REPOSIÇÃO'
            bqr = f'CN-BQRC-{seq}-{day.year % 100}'
            bqrs.append((bqr, tipo))
            conn.execute('INSERT INTO id_ckd (bqr, data, part_number, part_name, modo_falha, descricao_problema, modelo, lote, '
                         'local_problema, qtde, tipo_id, status_registro, marca) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                         (bqr, day.strftime('%d/%m/%Y'), pn, name, rng.choice(['RISCADO', 'DANIFICADO', 'QUEBRADO']), 'Peça com defeito',
                          'CS35 PLUS', f'CN{day:%Y%m%d}', 'TRIM SHOP', rng.randint(1, 4), tipo, 'ATIVO', 'CHANGAN'))
        conn.execute('CREATE TABLE IF NOT EXISTS bd_sqe_lm_reposicao ("BQR", "DMS")')
        dms_values = ['Pago por Email', 'Pago por Email', 'Sem Lote', '', 'Reparado']
        chery = [row[0] for row in conn.execute("SELECT bqr FROM id_ckd WHERE marca = 'CHERY' LIMIT 120")]
        for bqr in chery + [b for b, tipo in bqrs if tipo != 'MELHORIA']:
            conn.execute('INSERT INTO bd_sqe_lm_reposicao ("BQR", "DMS") VALUES (?, ?)', (bqr, rng.choice(dms_values)))
        conn.execute('CREATE TABLE IF NOT EXISTS bd_sqe_lm_melhoria ("BQR", "Causa Raiz", "Acoes Contencao", "Acoes Definitivas", '
                     '"Status Melhoria", "Data Email", "BreakPoint")')
        for bqr, tipo in bqrs:
            if tipo == 'MELHORIA':
                conn.execute('INSERT INTO bd_sqe_lm_melhoria ("BQR", "Status Melhoria") VALUES (?, ?)',
                             (bqr, rng.choice(['Concluido', 'Em andamento', 'Concluido'])))
        conn.commit()
    finally:
        conn.close()
    conn = _db_sqlite.get_conn('banco_dados')
    try:
        conn.execute('CREATE TABLE IF NOT EXISTS Master (marca TEXT, versao TEXT, part_number TEXT, qtd_carro TEXT)')
        cols = {row[1] for row in conn.execute('PRAGMA table_info(Master)')}
        assert {'marca', 'versao', 'part_number', 'qtd_carro'} <= cols
        rows = []
        for marca, versao, extra in (('CHERY', 'T1E MY ADAS', ['3402100MK10FM10', '202000817AA', 'E4T15C0000E04AA']),
                                     ('CHANGAN', 'CS35 PLUS', ['S202-5300010', 'S202-3746010', 'S202-8401020'])):
            for i in range(900 if marca == 'CHERY' else 400):
                rows.append((marca, versao, f'{marca[:2]}-FILL-{i:04d}', str(rng.choice([1, 1, 2, 4]))))
            rows += [(marca, versao, pn, '2' if j == 0 else '1') for j, pn in enumerate(extra)]
        conn.executemany('INSERT INTO Master (marca, versao, part_number, qtd_carro) VALUES (?, ?, ?, ?)', rows)
        conn.commit()
    finally:
        conn.close()
    conn = _db_sqlite.get_conn('financeiro')
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS financeiro_line_stop_monthly_inputs (
            brand TEXT NOT NULL, year INTEGER NOT NULL, month INTEGER NOT NULL, ggf_cost REAL NOT NULL DEFAULT 0,
            mo_cost REAL NOT NULL DEFAULT 0, ttl_produced INTEGER NOT NULL DEFAULT 0, ttl_work_seconds INTEGER NOT NULL DEFAULT 0,
            produce_meta INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT '', updated_by TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (brand, year, month))""")
        base = today.year * 12 + today.month - 1
        for offset in range(3, 15):  # Chery sem os 2 últimos meses fechados; Changan só alguns meses
            absolute = base - offset
            year, month = absolute // 12, absolute % 12 + 1
            conn.execute('INSERT OR IGNORE INTO financeiro_line_stop_monthly_inputs (brand, year, month, ttl_produced) VALUES (?, ?, ?, ?)',
                         ('CHERY', year, month, rng.randint(7000, 9500)))
            if offset in (3, 4, 6, 7):
                conn.execute('INSERT OR IGNORE INTO financeiro_line_stop_monthly_inputs (brand, year, month, ttl_produced) VALUES (?, ?, ?, ?)',
                             ('CHANGAN', year, month, rng.randint(900, 1600)))
        conn.commit()
    finally:
        conn.close()
    from app import supplier_quality
    supplier_quality._CACHE.update(signature=None, data=None)
    _FORNECEDOR_SEEDED = True


def _preview_fornecedor(path):
    """PPM e Índice de Fornecedor (Testes DEV): backend real sobre dados fictícios nos bancos temporários."""
    if not (path.startswith('/testes-dev/ppm-internacional') or path.startswith('/testes-dev/indice-fornecedor-internacional')):
        return None
    from app import supplier_quality
    from app.routes import testes_dev_fornecedor
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    _seed_fornecedor_preview()
    shell = dict(NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                 USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={})
    meta = {'system_name': 'testes-dev', 'system_title': SYSTEM_TITLES.get('testes-dev'), 'section_title': 'Fornecedores'}
    if request.method == 'GET' and path == '/testes-dev/ppm-internacional':
        return render_template('testes_dev/ppm_internacional.html', system_name='testes-dev', periods=testes_dev_fornecedor.PERIODS,
                               brands=supplier_quality.BRAND_LABELS, qtde_max=supplier_quality.QTDE_MAX_VALID,
                               can_edit=request.args.get('leitura') != '1',
                               CURRENT_ROUTE_META={**meta, 'page_title': 'PPM - Internacional'}, **shell)
    if request.method == 'GET' and path == '/testes-dev/indice-fornecedor-internacional':
        return render_template('testes_dev/indice_fornecedor.html', system_name='testes-dev', periods=testes_dev_fornecedor.PERIODS,
                               components=supplier_quality.COMPONENTS, classes=supplier_quality.CLASSES,
                               recurrence_days=supplier_quality.RECURRENCE_DAYS,
                               CURRENT_ROUTE_META={**meta, 'page_title': 'Índice de Fornecedor - Internacional'}, **shell)
    view = app.view_functions.get(request.endpoint)
    return view.__wrapped__(**(request.view_args or {})) if view else None


_NBR_SEEDED = False


def _preview_registros_bqr_nacionais(path):
    """Nacionais › Controle › Registros de BQR: backend real sobre NBR fictícios no banco temporário."""
    global _NBR_SEEDED
    if not path.startswith('/nacionais/controle/registros-bqr'):
        return None
    from unittest.mock import patch
    from app.routes.nacionais import controle
    from app.routes.sqe.reclamacoes.id import ensure_id_ckd_tables
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    if not _NBR_SEEDED:
        import random
        ensure_id_ckd_tables()
        rng = random.Random(23)
        conn = _db_sqlite.get_conn('sqe')
        try:
            columns = {row[1] for row in conn.execute('PRAGMA table_info(id_ckd)')}
            for seq in range(1, 131):
                year = 26 if seq > 30 else 25
                cancelled = rng.random() < .04
                values = {
                    'bqr': f'NBR-{seq if year == 26 else seq + 200}-{year}', 'tipo_id': 'CANCELADO' if cancelled else 'REPOSIÇÃO',
                    'data': f'{rng.randint(1, 28):02d}/{rng.randint(1, 10 if year == 26 else 12):02d}/20{year}',
                    'colaborador': rng.choice(['1234567 - INSPETOR DEMONSTRATIVO', '7654321 - OUTRO INSPETOR']),
                    'marca': 'NACIONAL', 'modelo': rng.choice(['T1E MY ADAS', 'S202 LV4', 'C928 COMUM', 'T19 FL2']),
                    'part_number': f'BR{rng.randint(100000, 999999)}', 'part_name': rng.choice([
                        'PARA-CHOQUE TRASEIRO', 'TAPETE ASSOALHO DIANTEIRO', 'CHICOTE PRINCIPAL DO PAINEL DE INSTRUMENTOS',
                        'BANCO TRASEIRO BIPARTIDO']),
                    'qtde': rng.randint(1, 12), 'lote': f'L{rng.randint(1000, 9999)}', 'origem': rng.choice(['Linha', 'Recebimento', 'PDI']),
                    'grupo_falha': rng.choice(['Aparência', 'Dimensional', 'Funcional']),
                    'modo_falha': rng.choice(['Risco', 'Amassado', 'Fora de medida', 'Sem fixação']),
                    'local_problema': rng.choice(['Estação 12', 'Recebimento P11', 'Inspeção final']),
                    'predio': rng.choice(['TRIM SHOP', 'BODY SHOP', 'PRÉDIO 11', 'FAI']),
                    'descricao_problema': 'Peça recebida com avaria superficial identificada na inspeção; descrição longa para testar o corte em duas linhas na tabela.',
                    'status_registro': 'CANCELADO' if cancelled else 'ATIVO', 'emitted_at': f'20{year}-10-01 08:00:00',
                }
                values = {key: value for key, value in values.items() if key in columns}
                conn.execute(f'INSERT INTO id_ckd ({", ".join(values)}) VALUES ({", ".join("?" for _ in values)})', list(values.values()))
            conn.commit()
        finally:
            conn.close()
        _NBR_SEEDED = True
    if path == '/nacionais/controle/registros-bqr':
        return render_template(
            'nacionais/controle/registros_bqr.html', system_name='nacionais',
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'nacionais', 'system_title': SYSTEM_TITLES.get('nacionais'),
                                'section_title': 'Controle', 'page_title': 'Registros de BQR'},
        )
    view = app.view_functions.get(request.endpoint)
    if not view:
        return None
    from app.routes.sqe.reclamacoes import id as sqe_id
    # Evidências fictícias em pasta temporária: o preview nunca lê D:\Evidências (mídia produtiva).
    with patch.object(controle, '_guard', return_value=None), \
         patch.object(sqe_id, 'EVIDENCIAS_BASE_DIR', _preview_nbr_evidence_dir()):
        return view.__wrapped__(**(request.view_args or {}))


_IDF_SEEDED = False


def _preview_idf_bases(path):
    """Nacionais › Fechamento IDF (Bases e Pré-fechamento): backend real sobre bases fictícias no banco temporário."""
    global _IDF_SEEDED
    if not path.startswith('/nacionais/fechamento-idf/'):
        return None
    from unittest.mock import patch
    from app import idf_nacional as idf
    from app.routes.nacionais import idf as idf_routes
    from app.routes.nacionais import idf_pre_fechamento as pre_routes
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['nacionais']
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    if not _IDF_SEEDED:
        import random
        rng = random.Random(10)

        def csv_bytes(rows):
            return ('\r\n'.join(';'.join(f'"{value}"' for value in row) for row in rows) + '\r\n').encode('utf-8-sig')

        suppliers = ['ALFA BORRACHAS', 'BETA VIDROS', 'GAMA ELÉTRICA', 'DELTA PNEUS', 'ÉPSILON QUÍMICA', 'ZETA PLÁSTICOS']
        now = '2026-11-10 09:00:00'
        idf.importar_arquivo('LISTA_IDF.csv', csv_bytes([['Fornecedor', 'Arquivo', 'Caminho']] + [
            [name, f'F0803002 - Índice de Desempenho de Fornecedores - {name}.xlsx', rf'Q:\IDF\2026\F0803002 - {name}.xlsx']
            for name in suppliers]), 'ui_preview', now)
        bom = [['Nº', 'Componente', 'Descrição componente', 'UNID', 'Fornecedor', 'UNI-T', 'C928', 'T19 ICE HIGH', 'T19 ICE LOW',
                'T1E', 'T1E 48V', 'T1A', 'QTDS PÇS CHERY', 'CHANGAN']]
        for index in range(1, 41):
            supplier = suppliers[index % 5]  # o 6º fornecedor fica sem BOM
            bom.append([index, f'BR{100000 + index}', f'PEÇA DEMONSTRATIVA {index}', 'Un', supplier.title() if index % 7 == 0 else supplier]
                       + [rng.choice(['', '1', '2', '0,5']) for _ in range(7)] + ['', ''])
        idf.importar_arquivo('BOM.csv', csv_bytes(bom), 'ui_preview', now)
        registro = [['Ano', 'RNC/AQ2', 'ID_APP', 'Data', 'Fornecedor', 'Part Number', 'Qtt Reclamada', '2- Conteção',
                     '3 - Retorno de 8D em atraso', 'Categoria da Reclamação']]
        names = suppliers[:4] + ['Delta Pneus Indústria LTDA', 'Fornecedor Fora da Carteira']
        for seq in range(1, 61):
            registro.append(['2026', f'{seq}-26', f'NBR-{seq}-26', f'{rng.randint(1, 28):02d}/{rng.randint(1, 10):02d}/2026',
                             rng.choice(names), f'BR{100000 + seq}', rng.randint(1, 9), rng.choice(['Done', 'Done', 'On Going']),
                             rng.choice(['Done', 'On Going']), 'ALERTAS DA QUALIDADE' if seq % 9 == 0 else 'RNC'])
        registro.append(registro[5])  # RNC/AQ2 repetido
        idf.importar_arquivo('BD - Master List-Nacional - Registro.csv', csv_bytes(registro), 'ui_preview', now)
        produtos = ['CONJUNTO TRIM TIGGO 7 SPORT', 'TIGGO 8 PRO', 'TIGGO 5X PRO', 'CAOACHANGAN UNI-T', 'CS75 PLUS', 'CS55 INFINITY']
        producao = [['VIN', 'Data', 'Produto']]
        for seq in range(1, 4001):
            producao.append([f'95PDEMO{seq:010d}', f'{rng.randint(1, 28):02d}/{rng.randint(1, 10):02d}/2026', rng.choice(produtos)])
        idf.importar_arquivo('Veículos Produzidos 2026.csv', csv_bytes(producao), 'ui_preview', now)
        frequencia = [['RNC/AQ2', 'Data', 'Mês', 'Fornecedor', 'Qtt Reclamada', 'Qtt reposta']]
        for row in registro[1:]:
            frequencia.append([row[1], row[3], '', row[4], row[6], ''])
        idf.importar_arquivo('Frequencia.csv', csv_bytes(frequencia), 'ui_preview', now)
        idf.importar_arquivo('FORNECEDOR.csv', csv_bytes([
            ['FORNECEDOR', 'Nome fantasia', '1 - Certificação - IATF 16949', 'Data da certificação', 'Valido até.', 'Anexa certificado.',
             '2 - Certificação - ISO 9001', 'Data da certificação.', 'Valido até.4'],
            ['ALFA BORRACHAS', 'Alfa', 'Sim', '01/01/2025', '31/12/2027', '', 'Não', '', ''],
            ['BETA VIDROS', 'Beta', 'Não', '', '', '', 'Sim', '01/01/2023', '01/08/2026'],
            ['Gama Elétrica S/A', 'Gama', 'Sim', '', '', '', 'Sim', '', ''],
            ['ÉPSILON QUÍMICA', 'Épsilon', 'Não', '', '', '', 'Não', '', '']]), 'ui_preview', now)
        _IDF_SEEDED = True
    if path == '/nacionais/fechamento-idf/bases':
        return render_template(
            'nacionais/idf/bases.html', system_name='nacionais', can_edit=True, ano=2026, bases=idf.BASES,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'nacionais', 'system_title': SYSTEM_TITLES.get('nacionais'),
                                'section_title': 'Fechamento IDF', 'page_title': 'Bases IDF'},
        )
    if path == '/nacionais/fechamento-idf/pre-fechamento':
        return render_template(
            'nacionais/idf/pre_fechamento.html', system_name='nacionais', ano=2026, mes=9, meses=idf.MESES,
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'nacionais', 'system_title': SYSTEM_TITLES.get('nacionais'),
                                'section_title': 'Fechamento IDF', 'page_title': 'Pré-fechamento IDF'},
        )
    view = app.view_functions.get(request.endpoint)
    if not view:
        return None
    with patch.object(idf_routes, '_allowed', return_value=True), patch.object(pre_routes, '_allowed', return_value=True):
        return view.__wrapped__(**(request.view_args or {}))


_NBR_EVIDENCE_DIR = None


def _preview_nbr_evidence_dir() -> str:
    global _NBR_EVIDENCE_DIR
    if _NBR_EVIDENCE_DIR:
        return _NBR_EVIDENCE_DIR
    from PIL import Image, ImageDraw
    base = PREVIEW_DB_DIR / 'evidencias_sqe'
    samples = {
        'NBR-130-26': [('lote-1.jpg', '#1d4ed8'), ('label-1.png', '#0f766e'), ('pecaok-1.jpg', '#15803d'),
                       ('pecang-1.jpg', '#b91c1c'), ('pecang-2.jpg', '#c2410c'), ('evidence-1.png', '#7c3aed'),
                       ('evidence-relatorio.txt', None)],
        'NBR-129-26': [('pecang-1.jpg', '#b91c1c')],
    }
    for bqr, files in samples.items():
        folder = base / 'REPOSICAO' / bqr
        folder.mkdir(parents=True, exist_ok=True)
        for name, color in files:
            if color is None:
                (folder / name).write_text('Relatório fictício do preview.', encoding='utf-8')
                continue
            image = Image.new('RGB', (960, 720), color)
            ImageDraw.Draw(image).text((40, 40), f'{bqr}\n{name}', fill='white')
            image.save(folder / name)
    _NBR_EVIDENCE_DIR = str(base)
    return _NBR_EVIDENCE_DIR


_ATENDIMENTO_SEEDED = False


def _preview_atendimento_view():
    """Backend real do Atendimento a Linha no banco temporário, com permissão liberada."""
    global _ATENDIMENTO_SEEDED
    from unittest.mock import patch
    from app.routes.sqe.registros import atendimento_linha as al
    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    with patch.object(al, '_guard', return_value=None):
        if not _ATENDIMENTO_SEEDED:
            import random
            from datetime import timedelta
            _db_sqlite.init_sqe_atendimento_linha()
            rng = random.Random(11)
            now = al.brasilia_now()
            rows = []
            for index in range(48):
                moment = now - timedelta(days=rng.randint(0, 40), minutes=rng.randint(0, 600))
                rows.append((rng.choice(['1234567 - INSPETOR DEMONSTRATIVO', '7654321 - OUTRO INSPETOR']),
                             moment.strftime(al.DATETIME_FORMAT), rng.choice(al.PREDIOS),
                             rng.choice(['Supervisor turno A', 'Líder de linha', 'Operador estação 12']),
                             rng.choice(['T1E-5400001 PAINEL DE INSTRUMENTOS', 'PARA-CHOQUE DIANTEIRO', 'FAROL ESQUERDO LED',
                                         'CHICOTE DA PORTA DIANTEIRA ESQUERDA COM DESCRIÇÃO LONGA PARA TESTE DE QUEBRA']),
                             rng.choice(al.RESULTADOS), rng.choice([5, 10, 12.5, 15, 20, 30, 45, 60]), 'preview'))
            conn = _db_sqlite.get_conn('sqe')
            try:
                conn.executemany(
                    f'INSERT INTO {al.TABLE_NAME} (colaborador, data, predio, nome_solicitante, peca_inspecionada, '
                    'resultado_inspecao, tempo_gasto_min, usuario) VALUES (?,?,?,?,?,?,?,?)', rows)
                conn.commit()
            finally:
                conn.close()
            _ATENDIMENTO_SEEDED = True
        if request.path == '/sqe/registros/atendimento-linha/historico':
            return render_template(
                'sqe/registros/atendimento_linha_historico.html', system_name='sqe',
                predios=al.PREDIOS, resultados=al.RESULTADOS, default_days=al.HISTORY_DEFAULT_DAYS,
                NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
                CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                    'section_title': 'Registros', 'page_title': 'Histórico - Atendimento a Linha'},
            )
        view = app.view_functions.get(request.endpoint)
        return view.__wrapped__(**(request.view_args or {})) if view else None


_SUBPARTES_SEEDED = False
_SUBPARTES_PHOTO_DIR = PREVIEW_DB_DIR / 'subpartes_fotos'


def _preview_subpartes(path):
    """Sub-Partes (Cadastro, Subcomponentes, Estoque): backend real no banco e pasta de fotos temporários."""
    global _SUBPARTES_SEEDED
    prefixes = ('/sqe/sub-partes/cadastro', '/sqe/sub-partes/subcomponentes', '/sqe/sub-partes/estoque', '/sqe/sub-partes/foto',
                '/sqe/sub-partes/movimentacoes', '/sqe/sub-partes/solicitar', '/sqe/sub-partes/pedidos', '/sqe/sub-partes/sc/')
    if not path.startswith(prefixes):
        return None
    from unittest.mock import patch
    from app.routes.sqe import subpartes as sp

    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['sqe']
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    sp.PHOTO_BASE_DIR = _SUBPARTES_PHOTO_DIR  # nunca a pasta de mídia produtiva
    _seed_cadastro_rotas_preview()
    if not _SUBPARTES_SEEDED:
        from PIL import Image, ImageDraw
        sp.ensure_bd_subpartes_tables()
        catalogo = [
            ('T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'T1E-5400001-1', 'Clip de fixação do painel', 'Tiggo 7', 'Chery'),
            ('T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'T1E-5400001-2', 'Moldura central do painel', 'Tiggo 7', 'Chery'),
            ('T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'T1E-5400001-3', 'Difusor de ar lateral esquerdo com aleta ajustável', 'Tiggo 7', 'Chery'),
            ('T19-5400004', 'FAROL ESQUERDO LED', 'T19-5400004-1', 'Lente do farol', 'Tiggo 5', 'Chery'),
            ('T19-5400004', 'FAROL ESQUERDO LED', 'T19-5400004-2', 'Suporte de fixação do farol', 'Tiggo 5', 'Chery'),
            ('S2-5400010', 'PARA-CHOQUE DIANTEIRO', 'S2-5400010-1', 'Grade inferior', 'S202', 'Changan'),
            ('S2-5400010', 'PARA-CHOQUE DIANTEIRO', 'S2-5400010-2', 'Presilha lateral', 'S202', 'Changan'),
            ('HR-5400002', 'CHICOTE DA PORTA', 'HR-5400002-1', 'Conector do chicote', 'HR', 'Hyundai'),
        ]
        catalogo += [(f'T1E-55{i:05d}', 'PEÇA DEMONSTRATIVA', f'T1E-55{i:05d}-1', f'Sub-parte demonstrativa {i}', 'Tiggo 7', 'Chery')
                     for i in range(1, 31)]
        estoque = [
            ('T1E-5400001-1', 'A-01-03', 12, '2026-10-02 08:10:00'), ('T1E-5400001-1', 'B-04-01', 6, '2026-10-27 15:40:00'),
            ('T1E-5400001-2', 'A-02-01', 3, '2026-09-15 10:00:00'), ('T19-5400004-1', 'C-01-02', 20, '2026-10-29 07:55:00'),
            ('T19-5400004-1', 'C-01-03', 4, '2026-10-12 13:20:00'), ('T19-5400004-1', 'C-02-01', 2, '2026-08-30 09:00:00'),
            ('T19-5400004-1', 'D-07-04', 1, '2026-07-21 16:45:00'), ('S2-5400010-1', 'E-03-02', 9, '2026-10-18 11:30:00'),
            ('HR-5400002-1', 'F-01-01', 5, '2026-10-25 14:05:00'),
        ]
        by_sub = {row[2]: row for row in catalogo}
        conn = _db_sqlite.get_conn('sqe')
        try:
            conn.executemany(f'INSERT INTO {sp.TABELA_SUBPARTES} (part_number, part_name, sub_number, sub_name, modelo, marca) '
                             'VALUES (?,?,?,?,?,?)', catalogo)
            conn.executemany(
                f'INSERT INTO {sp.TABELA_SUBPARTES_ESTOQUE} (part_number, part_name, sub_number, sub_name, modelo, marca, '
                'qtd, endereco, data_entrada) VALUES (?,?,?,?,?,?,?,?,?)',
                [(*by_sub[sub], qtd, endereco, data) for sub, endereco, qtd, data in estoque])
            mov_cols = ', '.join(sp._quote_identifier(col) for col in list(sp.MOVIMENTACAO_COLUMNS)[:11])
            movimentos = [
                ('Entrada', by_sub[sub][0], by_sub[sub][1], sub, by_sub[sub][3], data, endereco, '-',
                 ('Retirado de Peça', 'Peça NG', 'NF 4471 - lote CN2609')[index % 3], qtd + 2, 'ui_preview')
                for index, (sub, endereco, qtd, data) in enumerate(estoque)
            ]
            movimentos += [
                ('Saída', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'T1E-5400001-1', 'Clip de fixação do painel',
                 '2026-10-28 10:12:00', 'A-01-03', 'Reparo', '-', 2, 'ui_preview'),
                ('Saída', 'T19-5400004', 'FAROL ESQUERDO LED', 'T19-5400004-1', 'Lente do farol',
                 '2026-10-29 16:20:00', 'C-01-02', 'Descarte', '-', 1, 'outro_usuario'),
            ]
            conn.executemany(f'INSERT INTO {sp._quote_identifier(sp.TABELA_SUBPARTES_MOVIMENTACAO)} ({mov_cols}) '
                             'VALUES (?,?,?,?,?,?,?,?,?,?,?)', movimentos)
            hist = '2026-10-27 08:15:00 - {who}: Pedido criado (quantidade {q})'
            lider = '2026-10-28 15:02:00 - LÍDER QA: Status alterado de PENDENTE para {s}{obs}'
            op = '7654321 - OPERADOR TRIM'
            pedidos = [
                ('ui_preview - Usuário Demonstrativo', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'T1E-5400001-1', 'Clip de fixação do painel',
                 4, 'PENDENTE', hist.format(who='ui_preview', q=4), 'ui_preview', '2026-10-27 08:15:00', '2026-10-27 08:15:00', 'ui_preview'),
                (op, 'T19-5400004', 'FAROL ESQUERDO LED', 'T19-5400004-1', 'Lente do farol',
                 30, 'PENDENTE', hist.format(who=op, q=30), 'op', '2026-10-28 13:40:00', '2026-10-28 13:40:00', op),
                (op, 'S2-5400010', 'PARA-CHOQUE DIANTEIRO', 'S2-5400010-1', 'Grade inferior', 2, 'AGUARDANDO_ESTOQUE',
                 hist.format(who=op, q=2) + '\n' + lider.format(s='AGUARDANDO_ESTOQUE', obs=' (aguardando reposição)'),
                 'op', '2026-10-28 09:00:00', '2026-10-28 15:02:00', 'LÍDER QA'),
                ('ui_preview - Usuário Demonstrativo', 'T1E-5400001', 'PAINEL DE INSTRUMENTOS', 'T1E-5400001-2', 'Moldura central do painel',
                 1, 'APROVADO', hist.format(who='ui_preview', q=1) + '\n' + lider.format(s='APROVADO', obs=''),
                 'ui_preview', '2026-10-26 10:00:00', '2026-10-28 15:02:00', 'LÍDER QA'),
                (op, 'HR-5400002', 'CHICOTE DA PORTA', 'HR-5400002-1', 'Conector do chicote', 3, 'NEGADO',
                 hist.format(who=op, q=3) + '\n' + lider.format(s='NEGADO', obs=' (peça reservada para auditoria)'),
                 'op', '2026-10-25 16:00:00', '2026-10-28 15:02:00', 'LÍDER QA'),
            ]
            conn.executemany(
                f'INSERT INTO {sp.TABELA_SUBPARTES_PEDIDOS} (Colaborador, part_number, part_name, sub_number, sub_name, quantidade, '
                'status, historico, solicitante_user, created_at, updated_at, updated_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', pedidos)
            conn.commit()
        finally:
            conn.close()
        for sub, marca, color in (('T1E-5400001-1', 'Chery', (59, 130, 246)), ('T19-5400004-1', 'Chery', (16, 185, 129)),
                                  ('S2-5400010-1', 'Changan', (245, 158, 11))):
            target = _SUBPARTES_PHOTO_DIR / marca
            target.mkdir(parents=True, exist_ok=True)
            image = Image.new('RGB', (480, 360), (241, 245, 249))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((110, 80, 370, 280), radius=36, fill=color)
            draw.text((140, 300), f'FOTO DEMO {sub}', fill=(71, 85, 105))
            image.save(target / f'{sub}.jpg', quality=85)
        _SUBPARTES_SEEDED = True

    def version(label, table):
        return dict(versao=label, enabled=True, table_name=table, status='producao')
    availability = {'brands': [
        dict(key='chery', enabled=True, status='producao', cars=[
            dict(key='tiggo7', enabled=True, status='producao', versions=[version('T1E MY-LC', 'job_chery_tiggo7_T1E_MY-LC'),
                                                                        version('T1E ADAS', 'job_chery_tiggo7_T1E_ADAS')]),
            dict(key='tiggo5', enabled=True, status='phase_out', versions=[dict(version('T19 FL2', 'job_chery_tiggo5_T19_FL2'), status='phase_out')])]),
        dict(key='changan', enabled=True, status='producao', cars=[
            dict(key='s202', enabled=True, status='producao', versions=[version('LV2', 'job_changan_s202_lv2')])]),
        dict(key='hyundai', enabled=True, status='producao', cars=[
            dict(key='hr', enabled=True, status='producao', versions=[version('HR DBLE', 'job_hyundai_hr_HR_DBLE')])]),
    ]}
    # Nível simulado: ?nivel=basico|intermediario na URL da página (padrão: administrador).
    nivel = request.args.get('nivel') or session.get('preview_nivel') or 'administrador'
    session['preview_nivel'] = nivel
    profile = ({'is_admin': nivel == 'administrador', 'nivel': nivel}, {})

    def render_with_shell(template, **context):
        return render_template(
            template, **context, NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': nivel == 'administrador'}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'sqe', 'system_title': SYSTEM_TITLES.get('sqe'),
                                'section_title': 'Sub-Partes', 'page_title': context.get('page_title', '')},
        )

    with patch.object(sp, 'get_job_process_availability', return_value=availability), \
            patch.object(sp, 'get_profile_and_permissions', return_value=profile), \
            patch.object(sp, 'render_template', render_with_shell):
        view = app.view_functions.get(request.endpoint)
        return view.__wrapped__(**(request.view_args or {})) if view else None


def _preview_fqe_campanhas(path):
    """FQE > Campanhas: backend real no banco temporário; catálogo de veículos fictício."""
    if not path.startswith('/fqe/campanhas'):
        return None
    from unittest.mock import patch
    from app.routes.fqe import campanhas as fc

    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['fqe']
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    catalog = {
        '': {'veiculos': [{'nome': 'Tiggo 7 PHEV', 'imagem': '/static/img/cars/tiggo7phev.png'},
                          {'nome': 'Tiggo 8 PHEV', 'imagem': '/static/img/cars/tiggo8phev.png'},
                          {'nome': 'Arrizo M1D', 'imagem': '/static/img/cars/m1d.png'}], 'modelos': []},
        'Tiggo 7 PHEV': {'modelos': [{'nome': 'T1E_24LPHEV', 'imagem': '/static/img/cars/tiggo7phev.png'}]},
        'Tiggo 8 PHEV': {'modelos': [{'nome': 'T18_FL4PHEV', 'imagem': '/static/img/cars/tiggo8phev.png'}]},
        'Arrizo M1D': {'modelos': [{'nome': 'M1D_Cbu', 'imagem': '/static/img/cars/m1d.png'}]},
    }

    def render_with_shell(template, **context):
        return render_template(
            template, **context, NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'fqe', 'system_title': SYSTEM_TITLES.get('fqe'),
                                'section_title': 'Campanhas', 'page_title': context.get('page_title', '')},
        )

    with patch.object(fc, '_query_catalog', side_effect=lambda args: {'veiculos': [], 'modelos': [], **catalog.get(args.get('carro', ''), {})}),             patch.object(fc, 'render_template', render_with_shell):
        view = app.view_functions.get(request.endpoint)
        return view.__wrapped__(**(request.view_args or {})) if view else None


_SALVAGE_SEEDED = False
_SALVAGE_PHOTO_DIR = PREVIEW_DB_DIR / 'salvage_fotos'


def _preview_salvage(path):
    """Salvage > IDs: backend real com banco e pasta de fotos temporários (nunca D:\\Salvage)."""
    global _SALVAGE_SEEDED
    if not (path == '/salvage' or path.startswith('/salvage/registros/')):
        return None
    import os
    from unittest.mock import patch
    from app.routes.salvage import registros as svg
    # A home /salvage só existe se o módulo já foi importado antes do registro do blueprint.
    svg_index = sys.modules.get('app.routes.salvage.index') or svg

    assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['salvage']
    os.environ['QAPP_SALVAGE_PHOTO_DIR'] = str(_SALVAGE_PHOTO_DIR)
    session.update(user_id=1, username='ui_preview', perfil='Administrador')
    if not _SALVAGE_SEEDED:
        from PIL import Image, ImageDraw
        _db_sqlite.init_salvage()
        conn = _db_sqlite.get_conn('salvage')
        rows = [
            ('SVG-0001_26', 'T1E-5300101', 'PARA-CHOQUE DIANTEIRO', 'BODY SHOP', '2026-11-03T08:12:00', 4, 'Risco profundo na lateral', 'Reparo'),
            ('SVG-0002_26', 'T1E-8400220', 'PAINEL PORTA DIANTEIRA LE', 'TRIM SHOP', '2026-11-05T14:40:00', 2, 'Clip de fixação quebrado', 'Reparo'),
            ('SVG-0003_26', 'T1E-6100045', 'FAROL DIREITO', 'FAI', '2026-11-06T10:05:00', 1, 'Lente trincada', 'Refugo'),
            ('SVG-0004_26', 'T1E-5300777', 'GRADE DO RADIADOR', 'PAINT SHOP', '2026-11-10T09:30:00', 6, 'Mancha de tinta', 'Reparo'),
            ('SVG-0005_26', 'T1E-7700310', 'MOLDURA RETROVISOR', 'PDI', '2026-11-12T16:20:00', 3, 'Sem defeito na reinspeção', 'Improcedente'),
        ]
        for record_id, pn, name, predio, data, qtd, defeito, status in rows:
            folder = _SALVAGE_PHOTO_DIR / record_id
            folder.mkdir(parents=True, exist_ok=True)
            for kind, color in (('etiqueta', (226, 232, 240)), ('peça', (203, 213, 225))):
                image = Image.new('RGB', (480, 320), color)
                ImageDraw.Draw(image).text((24, 140), f'{record_id} {kind.upper()} (DEMO)', fill=(30, 41, 59))
                image.save(folder / f'{record_id}{kind}.jpg', quality=80)
            conn.execute(
                'INSERT OR IGNORE INTO bd_svg_registros (id_svg, part_numer, Part_name, predio_origem, modelo, data, '
                'quantidade, defeito, "status_peça", marca, carro, versao, foto_etiqueta, foto_peca, created_by, colaborador) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (record_id, pn, name, predio, 'T1E MY-LC', data, qtd, defeito, status, 'Chery', 'Tiggo 7',
                 'T1E MY-LC', f'{record_id}etiqueta.jpg', f'{record_id}peça.jpg', 'ui_preview', 'Colaborador Demonstrativo'),
            )
        conn.execute(
            "UPDATE bd_svg_registros SET reparo = 'Reparado', tipo_reparo = 'Polimento', subcomponente = 'T1E-5300101-3', "
            "validacao1_em = '2026-11-04T09:00:00', validacao1_por = 'ui_preview' WHERE id_svg = 'SVG-0001_26'"
        )
        conn.execute(
            "UPDATE bd_svg_registros SET reparo = 'Reparado', tipo_reparo = 'Pintura', validacao1_em = '2026-11-11T08:00:00', "
            "validacao1_por = 'ui_preview', validacao_final = 'Aprovado', data_validacao = '2026-11-13', "
            "destino_final = 'Retorno à linha', quantidade_recuperada = 5, eficiencia_reparo = 83.3, "
            "validacao2_em = '2026-11-13T15:00:00', validacao2_por = 'ui_preview' WHERE id_svg = 'SVG-0004_26'"
        )
        conn.commit()
        conn.close()
        assert str(PREVIEW_DB_DIR) in _db_sqlite._BINDS['banco_dados']
        job = _db_sqlite.get_conn('banco_dados')
        job.execute('CREATE TABLE IF NOT EXISTS "job_chery_tiggo7_T1E_MY-LC" (part_number TEXT, part_name TEXT)')
        if not job.execute('SELECT 1 FROM "job_chery_tiggo7_T1E_MY-LC" LIMIT 1').fetchone():
            job.executemany('INSERT INTO "job_chery_tiggo7_T1E_MY-LC" VALUES (?, ?)', [
                ('T1E-5300101', 'PARA-CHOQUE DIANTEIRO'), ('T1E-8400220', 'PAINEL PORTA DIANTEIRA LE'),
                ('T1E-6100045', 'FAROL DIREITO'),
            ])
        job.commit()
        job.close()
        _SALVAGE_SEEDED = True

    versions = [dict(marca='chery', marca_label='Chery', carro='Tiggo 7', versao='T1E MY-LC',
                     table_name='job_chery_tiggo7_T1E_MY-LC', status_label='Produção')]
    profile = ({'is_admin': True, 'nivel': 'administrador'}, {})

    def render_with_shell(template, **context):
        return render_template(
            template, **context, NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True}, USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': 'salvage', 'system_title': SYSTEM_TITLES.get('salvage'),
                                'section_title': 'Registros', 'page_title': context.get('page_title', '')},
        )

    with patch.object(svg, '_available_versions', return_value=versions), \
            patch.object(svg, '_job_part', return_value={'part_number': 'T1E-5300101', 'part_name': 'PARA-CHOQUE DIANTEIRO'}), \
            patch.object(svg, 'get_profile_and_permissions', return_value=profile), \
            patch.object(svg, 'render_template', render_with_shell), \
            patch.object(svg_index, 'render_template', render_with_shell):
        view = app.view_functions.get(request.endpoint)
        return view.__wrapped__(**(request.view_args or {})) if view else None


@app.before_request
def preview_only():
    reais = _preview_reclamacoes_reais(request.path) if request.endpoint != 'static' else None
    if reais is not None:
        return reais
    collab = _preview_acompanhamento(request.path) if request.endpoint != 'static' else None
    if collab is not None:
        return collab
    admin = _preview_admin_registros(request.path) if request.endpoint != 'static' else None
    if admin is not None:
        return admin
    fila = _preview_fila_reclamacoes(request.path) if request.endpoint != 'static' else None
    if fila is not None:
        return fila
    if request.endpoint == 'static':
        return None
    reclamacao = _preview_reclamacoes_id(request.path)
    if reclamacao is not None:
        return reclamacao
    pecas = _preview_consulta_pecas(request.path)
    if pecas is not None:
        return pecas
    account = _preview_account_pages(request.path)
    if account is not None:
        return account
    amostrais = _preview_amostrais(request.path)
    if amostrais is not None:
        return amostrais
    rotas = _preview_cadastro_rotas(request.path)
    if rotas is not None:
        return rotas
    subpartes_preview = _preview_subpartes(request.path)
    if subpartes_preview is not None:
        return subpartes_preview
    salvage_preview = _preview_salvage(request.path)
    if salvage_preview is not None:
        return salvage_preview
    fqe_campanhas = _preview_fqe_campanhas(request.path)
    if fqe_campanhas is not None:
        return fqe_campanhas
    historico_rotas = _preview_historico_rotas(request.path)
    if historico_rotas is not None:
        return historico_rotas
    lancamento_rotas = _preview_lancamento_rotas(request.path)
    if lancamento_rotas is not None:
        return lancamento_rotas
    cadastro_atividades = _preview_cadastro_atividades(request.path)
    if cadastro_atividades is not None:
        return cadastro_atividades
    dados_sgq = _preview_dados_sgq(request.path)
    if dados_sgq is not None:
        return dados_sgq
    fqe_importados = _preview_fqe_importados(request.path)
    if fqe_importados is not None:
        return fqe_importados
    mapa_caoa = _preview_mapa_caoa(request.path)
    if mapa_caoa is not None:
        return mapa_caoa
    galpao_saidas = _preview_galpao_saidas(request.path)
    if galpao_saidas is not None:
        return galpao_saidas
    if request.path.startswith('/sqe/registros/atendimento-linha'):
        return _preview_atendimento_view()
    registros_nbr = _preview_registros_bqr_nacionais(request.path)
    if registros_nbr is not None:
        return registros_nbr
    idf_bases = _preview_idf_bases(request.path)
    if idf_bases is not None:
        return idf_bases
    motor = _preview_motor_deteccao(request.path)
    if motor is not None:
        return motor
    kpi_previsao = _preview_kpi_previsao(request.path)
    if kpi_previsao is not None:
        return kpi_previsao
    fornecedor = _preview_fornecedor(request.path)
    if fornecedor is not None:
        return fornecedor
    if request.path == '/usuarios/solicitacoes-senha':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('usuarios/password_reset_requests.html', system_name='usuarios',
            can_manage_requests=True, NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True}, USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
    if request.path == '/usuarios/api/password-reset-requests':
        if request.method != 'GET':
            return jsonify(ok=False, error='Previa somente leitura'), 403
        rows = [dict(id=1, protocol_code='SEN-001-26', requester_name='Colaborador demonstrativo',
            requester_username='1234567', requester_setor='QUALIDADE QA', requester_nivel='basico',
            requested_at='2026-10-07T08:00:00-03:00', status='PENDENTE', request_reason='Esqueci minha senha de acesso.'),
            dict(id=2, protocol_code='SEN-002-26', requester_name='Outro colaborador', requester_username='7654321',
            requester_setor='LOGISTICA', requested_at='2026-10-06T14:00:00-03:00', status='LINK_GERADO',
            reset_expires_at='2026-10-06T18:00:00-03:00', reset_token='preview-only'),
            dict(id=3, protocol_code='SEN-003-26', requester_name='Exemplo atendido', requester_username='4567890',
            requester_setor='QUALIDADE QA', requested_at='2026-10-05T08:00:00-03:00', status='CONCLUIDO',
            decided_by_username='0000000', decided_at='2026-10-05T09:00:00-03:00')]
        scope = request.args.get('scope', 'open')
        q = request.args.get('q', '').lower()
        status = request.args.get('status', '')
        rows = [row for row in rows if (row['status'] in ('PENDENTE', 'LINK_GERADO')) == (scope == 'open')
            and (not status or row['status'] == status) and (not q or q in str(row).lower())]
        return jsonify(ok=True, items=rows, total=len(rows), page=1, pages=1, can_manage=True,
            summary={'total': 3, 'pending': 1, 'link_generated': 1, 'completed': 1})
    if request.path == '/usuarios/acessos':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('usuarios/acessos.html', system_name='usuarios',
                               nav_config=NAV_CONFIG, system_titles=SYSTEM_TITLES,
                               NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                               USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True},
                               USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
    if request.path.startswith('/usuarios/api/') and request.path != '/usuarios/api/presence':
        # Synthetic read-only responses: preview never persists permissions or users.
        if request.method != 'GET':
            return jsonify(ok=False, error='Previa somente leitura'), 403
        users = [dict(Matricula='1234567', Nome='Usuario demonstrativo', Setor='QUALIDADE QA',
                      Cargo='INSPETOR', Nivel_User='basico')]
        if 'access-summary' in request.path:
            return jsonify(ok=True, user=users[0], cards={'active_pages': 3, 'global_rules': 1},
                           groups=[], scope={'setor': 'QUALIDADE QA', 'nivel': 'basico'})
        return jsonify(ok=True, items=users if request.path.endswith(('catalog', 'list')) else [],
                       total=1, pages=1, summary={'filtered': 1, 'total_users': 1, 'setor_count': 1, 'scope_count': 1},
                       filters={'setores': ['QUALIDADE QA'], 'niveis': ['basico'], 'cargos': ['INSPETOR']})
    if request.path == '/sqe/dashboards/estoque':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('dashboards/sqe/estoque.html', system_name='dashboards',
                               NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                               USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True},
                               USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
    if request.path in ('/sqe/dashboards/estoque/data', '/sqe/dashboards/estoque/export'):
        # Backend real sobre o banco temporário semeado (estoque + saídas fictícias).
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        _seed_estoque_preview()
        return app.view_functions[request.endpoint].__wrapped__()
    if request.path == '/api/navegacao/paginas':
        from app.routes.system import build_navigation_pages
        return jsonify(ok=True, items=build_navigation_pages(NAV_CONFIG, list(NAV_CONFIG)))
    if request.path in ('/', '/select_system'):
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        systems = list(NAV_CONFIG) if 'limited' not in request.args else ['sqe', 'fqe']
        return render_template(
            'system_selector.html', systems=systems,
            NAV_CONFIG={key: NAV_CONFIG[key] for key in systems},
            SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': 'limited' not in request.args},
            USER_PERMISSIONS={}, CURRENT_ROUTE_META={},
        )
    if request.path == '/sqe/dashboards/controle-melhorias':
        return _preview_improvements_dashboard()
    estoque_page = _preview_estoque(request.path)
    if estoque_page is not None:
        return estoque_page
    master_page = _preview_master_list(request.path)
    if master_page is not None:
        return master_page
    route_meta = ENDPOINT_ACCESS.get(request.endpoint or '')
    if route_meta and request.method == 'GET':
        # Shell-only preview of a navigation page: real route metadata, no page body or data.
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        system = route_meta['sistema']
        return render_template(
            'system/index.html', system_name=system, system_title=SYSTEM_TITLES.get(system, system),
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'Usuário Demonstrativo', 'is_admin': True, 'nivel': 'administrador', 'setor': 'QUALIDADE QA'},
            USER_PERMISSIONS={},
            CURRENT_ROUTE_META={'system_name': system, 'system_title': SYSTEM_TITLES.get(system),
                                'section_title': route_meta['menu'], 'page_title': route_meta['pagina']},
        )
    if request.path.startswith('/system/') or request.path == '/banco-dados':
        name = request.path.rsplit('/', 1)[-1]
        return render_template(
            'banco_dados/index.html' if request.path == '/banco-dados' else 'system/index.html', system_name=name, system_title=SYSTEM_TITLES.get(name, name),
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True},
            USER_PERMISSIONS={}, CURRENT_ROUTE_META={},
        )
    return jsonify(notifications=[], unread_count=0, ok=True)


# Run before the shared blueprint hooks (presence, page access, controlled page
# mode): those read QAPP databases, and the preview must never open them.
app.before_request_funcs[None].remove(preview_only)
app.before_request_funcs[None].insert(0, preview_only)


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(sys.argv[1]) if len(sys.argv) > 1 else 5025, debug=False, use_reloader=False)
