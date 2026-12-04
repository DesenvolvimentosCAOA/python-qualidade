from __future__ import annotations

import mimetypes
import os
import re
from io import BytesIO
from pathlib import Path

from flask import flash, jsonify, redirect, render_template, request, send_file, session, url_for

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.banco_dados.job_carros_model import get_job_process_availability, list_version_tables
from app.timezone_utils import brasilia_timestamp


TABELA_SUBPARTES = 'bd_subpartes'
TABELA_SUBPARTES_ESTOQUE = 'bd_subpartes_estoque'
TABELA_SUBPARTES_MOVIMENTACAO = 'bd_subpartes_movimentacao'
TABELA_SUBPARTES_PEDIDOS = 'bd_subpartes_pedidos'
LEGACY_COMPONENT_TABLES = (
    'bd_galpao_componentes',
    'bd_galpao_estoque_componentes',
    'bd_galpao_solicitacoes_componentes',
    'bd_galpao_componentes_movimento',
)
PHOTO_BASE_DIR = Path(os.environ.get('QAPP_SUBPART_PHOTO_DIR') or r'D:\Cadastros\Componente')


BRAND_LABELS = {
    'chery': 'Chery',
    'changan': 'Changan',
    'hyundai': 'Hyundai',
}


BRAND_BY_LABEL = {
    'chery': 'chery',
    'changan': 'changan',
    'hyundai': 'hyundai',
}

MOVIMENTACAO_COLUMNS = {
    'Tipo': 'TEXT',
    'Part_Number': 'TEXT',
    'Part_Name': 'TEXT',
    'Sub_Number': 'TEXT',
    'Sub_Name': 'TEXT',
    'Data': 'TEXT',
    'Endereço': 'TEXT',
    'Motivo': 'TEXT',
    'Origem': 'TEXT',
    'Qtd': 'INTEGER',
    'Colaborador': 'TEXT',
}

PEDIDO_STATUS_OPEN = {
    'PENDENTE',
    'AGUARDANDO_ESTOQUE',
}

PEDIDO_STATUS_ALLOWED = {
    'PENDENTE',
    'APROVADO',
    'NEGADO',
    'AGUARDANDO_ESTOQUE',
}


def _quote_identifier(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _brand_label(value: str) -> str:
    return BRAND_LABELS.get(value, str(value or '').title())


def _session_colaborador() -> str:
    return _normalize_text(session.get('username')) or 'sistema'


def _session_colaborador_label() -> str:
    username = _normalize_text(session.get('username'))
    if username.isdigit():
        try:
            from app.routes.usuarios.bd_usuarios import get_user_by_matricula

            user = get_user_by_matricula(int(username))
            if user:
                label = _normalize_text(user.get('Colaborador'))
                if label:
                    return label
        except Exception:
            pass
    return username or 'sistema'


def _normalize_level_token(value: object) -> str:
    token = _normalize_text(value).lower()
    token = token.translate(str.maketrans('áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc'))
    return token.replace(' ', '').replace('_', '').replace('-', '')


def _can_view_all_pedidos(profile: dict) -> bool:
    if profile.get('is_admin'):
        return True
    level = _normalize_level_token(profile.get('nivel'))
    return level in {'avancado', 'lideranca', 'altalideranca', 'administrador'}


def _can_manage_pedidos(profile: dict) -> bool:
    return _can_view_all_pedidos(profile)


def _pedido_history_append(existing: str, collaborator: str, action: str, note: str = '') -> str:
    base = _normalize_text(existing)
    suffix = f' ({_normalize_text(note)})' if _normalize_text(note) else ''
    line = f'{brasilia_timestamp()} - {collaborator}: {action}{suffix}'
    if not base:
        return line
    return f'{base}\n{line}'


def _is_basic_user() -> bool:
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return False
    return (_normalize_text(profile.get('nivel')) or '').lower() == 'basico'


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas administrador pode executar esta ação.'}), 403


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _ensure_table(cur, table_name: str, columns: dict[str, str]) -> None:
    columns_sql = ',\n            '.join(f'{column_name} {column_type}' for column_name, column_type in columns.items())
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {table_name} (
            {columns_sql}
        )
        '''
    )

    cur.execute(f'PRAGMA table_info({table_name})')
    existing = {row[1] for row in (cur.fetchall() or [])}
    for column_name, column_type in columns.items():
        if column_name not in existing:
            cur.execute(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}')


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    return str(value).strip()


def _normalize_brand_key(value: object) -> str:
    token = _normalize_text(value).lower()
    return token if token in BRAND_LABELS else ''


def _brand_key_from_any(value: object) -> str:
    key = _normalize_brand_key(value)
    if key:
        return key
    token = _normalize_text(value).lower()
    return BRAND_BY_LABEL.get(token, '')


def _friendly_model(model_key: str) -> str:
    mk = _normalize_text(model_key).lower().replace(' ', '')
    if mk.startswith('tiggo'):
        suffix = mk.replace('tiggo', '', 1)
        if suffix.isdigit():
            return f'Tiggo {int(suffix)}'
    if mk in {'s202', 'c928', 'c655', 'hr'}:
        return mk.upper()
    if mk == 'tucson':
        return 'New Tucson'
    return model_key.upper() if model_key else ''


def _friendly_version(version_key: str) -> str:
    return _normalize_text(version_key).replace('_', ' ')


def _parse_version_table(name: str):
    table_name = _normalize_text(name)
    if not table_name.startswith('job_'):
        return None
    if table_name.startswith('job_nc_') or table_name.endswith('_nc'):
        return None
    parts = table_name.split('_')
    if len(parts) < 4:
        return None
    brand = parts[1].lower()
    model = parts[2].lower()
    version = '_'.join(parts[3:]).strip()
    if not version:
        return None
    return brand, model, version


def _build_table_name(brand_key: str, model_key: str, version_key: str) -> str:
    return f'job_{brand_key}_{model_key}_{version_key}'


def _safe_token(value: object) -> str:
    text = _normalize_text(value)
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', text)
    return text.strip('-._').upper()


def _safe_file_stem(value: object) -> str:
    text = _normalize_text(value)
    text = re.sub(r'[^A-Za-z0-9._-]+', '-', text)
    text = text.strip('-._')
    return text or 'arquivo'


def _resolve_component_photo_path(brand_key: str, sub_number: str) -> Path | None:
    safe_brand = _brand_key_from_any(brand_key)
    safe_sub = _safe_file_stem(sub_number)
    if not safe_brand or not safe_sub:
        return None

    brand_label = BRAND_LABELS.get(safe_brand, safe_brand.title())
    target_dir = PHOTO_BASE_DIR / brand_label
    if not target_dir.exists():
        return None

    preferred = ('.jpg', '.jpeg', '.png', '.webp')
    for ext in preferred:
        candidate = target_dir / f'{safe_sub}{ext}'
        if candidate.exists() and candidate.is_file():
            return candidate

    candidates = sorted(target_dir.glob(f'{safe_sub}.*'))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _component_photo_url(brand_value: str, sub_number: str) -> str:
    brand_key = _brand_key_from_any(brand_value)
    sub_token = _normalize_text(sub_number)
    if not brand_key or not sub_token:
        return ''
    return url_for('main.sq_subpartes_foto', marca=brand_key, sub_number=sub_token)


def _next_sequential_sub_number(cur, part_number: str) -> str:
    base = _safe_token(part_number)
    cur.execute(
        f'SELECT sub_number FROM {TABELA_SUBPARTES} WHERE UPPER(COALESCE(sub_number, "")) LIKE UPPER(?)',
        (f'{base}-%',),
    )
    max_seq = 0
    pattern = re.compile(rf'^{re.escape(base)}-(\d+)$', re.IGNORECASE)
    for row in (cur.fetchall() or []):
        current = _normalize_text(row[0] if not isinstance(row, dict) else row.get('sub_number'))
        match = pattern.match(current)
        if not match:
            continue
        try:
            max_seq = max(max_seq, int(match.group(1)))
        except ValueError:
            continue
    return f'{base}-{max_seq + 1}'


def _save_photo_file(upload, brand_key: str, sub_number: str) -> str:
    if upload is None or not getattr(upload, 'filename', ''):
        return ''

    brand_label = BRAND_LABELS.get(brand_key, brand_key.title())
    target_dir = PHOTO_BASE_DIR / brand_label
    target_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(str(upload.filename or '')).suffix.lower()
    if not ext or len(ext) > 10:
        ext = '.jpg'

    file_stem = _safe_file_stem(sub_number)
    for existing_file in target_dir.glob(f'{file_stem}.*'):
        if existing_file.is_file():
            try:
                existing_file.unlink()
            except OSError:
                pass

    filename = f'{file_stem}{ext}'
    target_path = target_dir / filename
    upload.save(target_path)
    return str(target_path)


def ensure_bd_subpartes_tables() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()

        # Remove legado de componentes do Galpao.
        for table_name in LEGACY_COMPONENT_TABLES:
            cur.execute(f'DROP TABLE IF EXISTS {table_name}')

        _ensure_table(
            cur,
            TABELA_SUBPARTES,
            {
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'modelo': 'TEXT',
                'marca': 'TEXT',
            },
        )

        _ensure_table(
            cur,
            TABELA_SUBPARTES_ESTOQUE,
            {
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'modelo': 'TEXT',
                'marca': 'TEXT',
                'qtd': 'INTEGER',
                'endereco': 'TEXT',
                'data_entrada': 'TEXT',
            },
        )

        columns_sql = ',\n            '.join(
            f'{_quote_identifier(column_name)} {column_type}'
            for column_name, column_type in MOVIMENTACAO_COLUMNS.items()
        )
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} (
                {columns_sql}
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)})')
        existing_mov_cols = {row[1] for row in (cur.fetchall() or [])}
        for column_name, column_type in MOVIMENTACAO_COLUMNS.items():
            if column_name not in existing_mov_cols:
                cur.execute(
                    f'ALTER TABLE {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} '
                    f'ADD COLUMN {_quote_identifier(column_name)} {column_type}'
                )

        _ensure_table(
            cur,
            TABELA_SUBPARTES_PEDIDOS,
            {
                'Colaborador': 'TEXT',
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'quantidade': 'INTEGER',
                'status': 'TEXT',
                'historico': 'TEXT',
                'solicitante_user': 'TEXT',
                'created_at': 'TEXT',
                'updated_at': 'TEXT',
                'updated_by': 'TEXT',
            },
        )

        conn.commit()
    finally:
        conn.close()


def _context(page_title: str) -> dict:
    ensure_bd_subpartes_tables()
    profile, _perms = get_profile_and_permissions()
    active_brands = {
        str(item.get('key') or '').strip().lower(): item
        for item in (get_job_process_availability().get('brands') or [])
        if item.get('enabled') and any(
            car.get('enabled') and any(version.get('enabled') for version in (car.get('versions') or []))
            for car in (item.get('cars') or [])
        )
    }
    return {
        'system_name': 'sqe',
        'page_title': page_title,
        'table_subpartes': TABELA_SUBPARTES,
        'table_subpartes_estoque': TABELA_SUBPARTES_ESTOQUE,
        'table_subpartes_movimentacao': TABELA_SUBPARTES_MOVIMENTACAO,
        'table_subpartes_pedidos': TABELA_SUBPARTES_PEDIDOS,
        'is_admin_user': bool(profile.get('is_admin')),
        'is_basic_user': (_normalize_text(profile.get('nivel')) or '').lower() == 'basico' and not bool(profile.get('is_admin')),
        'can_view_all_pedidos': _can_view_all_pedidos(profile),
        'can_manage_pedidos': _can_manage_pedidos(profile),
        'brand_options': [
            {'key': key, 'label': label}
            | {
                'status': active_brands[key].get('status'),
                'status_label': active_brands[key].get('status_label'),
            }
            for key, label in BRAND_LABELS.items()
            if key in active_brands
        ],
    }


def _ensure_subpartes_bqr_tables() -> None:
    from app.routes.sqe.reclamacoes.id import ensure_id_subpartes_tables
    from app.routes.sqe.reclamacoes.pendencias import ensure_pendencias_table

    ensure_id_subpartes_tables()
    ensure_pendencias_table()


def _subpartes_bqr_date_expr(alias: str = 's') -> str:
    return (
        f"CASE "
        f"WHEN COALESCE({alias}.\"Data\", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
        f"THEN substr({alias}.\"Data\", 7, 4) || '-' || substr({alias}.\"Data\", 4, 2) || '-' || substr({alias}.\"Data\", 1, 2) "
        f"WHEN COALESCE({alias}.\"Data\", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
        f"THEN substr({alias}.\"Data\", 1, 10) "
        f"ELSE '' END"
    )


def _subpartes_bqr_filters(args) -> tuple[str, list]:
    where: list[str] = []
    params: list = []
    search = _normalize_text(args.get('q'))
    brand = _normalize_text(args.get('marca'))
    model = _normalize_text(args.get('modelo'))
    status = _normalize_text(args.get('status')).upper()
    pendencia = _normalize_text(args.get('pendencia')).upper()
    year = _safe_int(args.get('ano'), 0)
    date_from = _normalize_text(args.get('data_inicial'))
    date_to = _normalize_text(args.get('data_final'))

    if search:
        like = f'%{search}%'
        where.append(
            '('
            'UPPER(COALESCE(s."BQR", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Part number", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Part Name", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Sub Number", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Sub Name", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Lote", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Motivo", "")) LIKE UPPER(?) OR '
            'UPPER(COALESCE(s."Colaborador", "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like] * 8)
    if brand:
        where.append('UPPER(TRIM(COALESCE(s."Marca", ""))) = UPPER(?)')
        params.append(brand)
    if model:
        where.append('UPPER(TRIM(COALESCE(s."Modelo", ""))) = UPPER(?)')
        params.append(model)
    if status:
        where.append("UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) = ?")
        params.append(status)
    if year:
        where.append('COALESCE(s.ano, 0) = ?')
        params.append(year)
    if pendencia == 'ABERTA':
        where.append("COALESCE(p.pendencia_status, '') = 'ABERTA'")
    elif pendencia == 'SEM_PENDENCIA':
        where.append("COALESCE(p.pendencia_status, '') <> 'ABERTA'")
    if date_from:
        where.append(f'{_subpartes_bqr_date_expr()} >= ?')
        params.append(date_from)
    if date_to:
        where.append(f'{_subpartes_bqr_date_expr()} <= ?')
        params.append(date_to)

    return (f"WHERE {' AND '.join(where)}" if where else ''), params


def _subpartes_bqr_query_parts(args) -> tuple[str, str, list]:
    where_sql, params = _subpartes_bqr_filters(args)
    join_sql = '''
        LEFT JOIN (
            SELECT bqr,
                   CASE
                       WHEN SUM(CASE WHEN UPPER(COALESCE(status, '')) = 'ABERTA' THEN 1 ELSE 0 END) > 0
                       THEN 'ABERTA'
                       WHEN COUNT(1) > 0 THEN 'FECHADA'
                       ELSE ''
                   END AS pendencia_status,
                   MAX(COALESCE(tipo_pendencia, '')) AS tipo_pendencia,
                   MAX(COALESCE(item_pendencia, '')) AS item_pendencia
              FROM pendencias_sqe
             GROUP BY bqr
        ) p ON p.bqr = s."BQR"
    '''
    return join_sql, where_sql, params


@bp.get('/sqe/sub-partes')
@login_required
def sq_subpartes_index():
    ensure_bd_subpartes_tables()
    return redirect(url_for('main.sq_subpartes_cadastro'))


@bp.get('/sqe/sub-partes/foto')
@login_required
def sq_subpartes_foto():
    brand_key = _brand_key_from_any(request.args.get('marca'))
    sub_number = _normalize_text(request.args.get('sub_number'))
    if not brand_key or not sub_number:
        return ('', 404)

    target_path = _resolve_component_photo_path(brand_key, sub_number)
    if target_path is None:
        return ('', 404)
    return send_file(str(target_path))


@bp.get('/sqe/sub-partes/cadastro')
@login_required
def sq_subpartes_cadastro():
    return render_template('sqe/subpartes/cadastro.html', **_context('Cadastro'))


@bp.get('/sqe/sub-partes/cadastro/modelos')
@login_required
def sq_subpartes_cadastro_modelos():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    if not brand_key:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400

    process_brands = {
        str(item.get('key') or '').strip().lower(): item
        for item in (get_job_process_availability().get('brands') or [])
    }
    car_statuses = {
        str(car.get('key') or '').strip().lower(): car
        for car in ((process_brands.get(brand_key) or {}).get('cars') or [])
        if car.get('enabled')
    }
    models = {}
    for table_name in list_version_tables():
        parsed = _parse_version_table(table_name)
        if not parsed:
            continue
        brand, model, _version = parsed
        if brand != brand_key:
            continue
        models[model] = _friendly_model(model)

    items = [
        {
            'key': model_key,
            'label': label,
            'status': (car_statuses.get(model_key) or {}).get('status', 'producao'),
            'status_label': (car_statuses.get(model_key) or {}).get('status_label', 'Produção'),
        }
        for model_key, label in sorted(models.items(), key=lambda item: item[1].lower())
    ]
    return jsonify({'ok': True, 'items': items})


@bp.get('/sqe/sub-partes/cadastro/versoes')
@login_required
def sq_subpartes_cadastro_versoes():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    model_key = _normalize_text(request.args.get('modelo')).lower().replace(' ', '')
    if not brand_key or not model_key:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos.'}), 400

    version_process = {
        str(version.get('table_name') or ''): version
        for brand in (get_job_process_availability().get('brands') or [])
        for car in (brand.get('cars') or [])
        for version in (car.get('versions') or [])
    }
    versions = {}
    for table_name in list_version_tables():
        parsed = _parse_version_table(table_name)
        if not parsed:
            continue
        brand, model, version = parsed
        if brand != brand_key or model != model_key:
            continue
        versions[version] = {
            'label': _friendly_version(version),
            'process': version_process.get(table_name) or {},
        }

    items = [
        {
            'key': version_key,
            'label': data['label'],
            'status': data['process'].get('status', 'producao'),
            'status_label': data['process'].get('status_label', 'Produção'),
        }
        for version_key, data in sorted(versions.items(), key=lambda item: item[1]['label'].lower())
    ]
    return jsonify({'ok': True, 'items': items})


@bp.get('/sqe/sub-partes/cadastro/pecas')
@login_required
def sq_subpartes_cadastro_pecas():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    model_key = _normalize_text(request.args.get('modelo')).lower().replace(' ', '')
    version_key = _normalize_text(request.args.get('versao'))
    if not brand_key or not model_key or not version_key:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos.'}), 400

    table_name = _build_table_name(brand_key, model_key, version_key)
    allowed = set(list_version_tables())
    if table_name not in allowed:
        return jsonify({'ok': False, 'error': 'Tabela da versão não encontrada.'}), 404

    query = _normalize_text(request.args.get('q'))
    try:
        limit = int(request.args.get('limit') or 24)
    except Exception:
        limit = 24
    try:
        offset = int(request.args.get('offset') or 0)
    except Exception:
        offset = 0

    safe_limit = max(min(limit, 100), 1)
    safe_offset = max(offset, 0)

    where_parts = ['TRIM(COALESCE(part_number, "")) <> ""']
    params: list = []
    if query:
        like = f'%{query}%'
        where_parts.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name_eng, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like])
    where_sql = f"WHERE {' AND '.join(where_parts)}"

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()

        cur.execute(
            f'''
            SELECT COUNT(1)
            FROM (
                SELECT 1
                FROM "{table_name}"
                {where_sql}
                GROUP BY UPPER(TRIM(COALESCE(part_number, "")))
            ) grouped
            ''',
            params,
        )
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT
                UPPER(TRIM(COALESCE(part_number, ""))) AS part_number,
                MAX(COALESCE(NULLIF(TRIM(part_name), ""), NULLIF(TRIM(part_name_eng), ""), "")) AS part_name,
                MAX(COALESCE(TRIM(imagem_url), "")) AS imagem_url
            FROM "{table_name}"
            {where_sql}
            GROUP BY UPPER(TRIM(COALESCE(part_number, "")))
            ORDER BY part_number
            LIMIT ? OFFSET ?
            ''',
            [*params, safe_limit, safe_offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = []
    for row in rows:
        part_number = _normalize_text(row[0] if not isinstance(row, dict) else row.get('part_number')).upper()
        if not part_number:
            continue
        part_name = _normalize_text(row[1] if not isinstance(row, dict) else row.get('part_name'))
        image_url = _normalize_text(row[2] if not isinstance(row, dict) else row.get('imagem_url'))
        items.append(
            {
                'part_number': part_number,
                'part_name': part_name,
                'imagem_url': image_url,
            }
        )

    return jsonify(
        {
            'ok': True,
            'items': items,
            'table': table_name,
            'total': total,
            'limit': safe_limit,
            'offset': safe_offset,
            'has_more': (safe_offset + len(items)) < total,
        }
    )


@bp.post('/sqe/sub-partes/cadastro/salvar')
@login_required
def sq_subpartes_cadastro_salvar():
    ensure_bd_subpartes_tables()
    payload = request.form or {}

    brand_key = _normalize_brand_key(payload.get('marca'))
    model_key = _normalize_text(payload.get('modelo')).lower().replace(' ', '')
    version_key = _normalize_text(payload.get('versao'))
    part_number = _safe_token(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    sub_name = _normalize_text(payload.get('sub_name'))

    if not brand_key or not model_key or not version_key:
        return jsonify({'ok': False, 'error': 'Marca, veículo e versão são obrigatórios.'}), 400
    if not part_number or not part_name:
        return jsonify({'ok': False, 'error': 'Part number e part name são obrigatórios.'}), 400
    if not sub_name:
        return jsonify({'ok': False, 'error': 'Sub name é obrigatório.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()

        sub_number = _next_sequential_sub_number(cur, part_number)

        cur.execute(
            f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} WHERE UPPER(COALESCE(sub_number, "")) = UPPER(?)',
            (sub_number,),
        )
        exists = int((cur.fetchone() or [0])[0] or 0)
        if exists:
            return jsonify({'ok': False, 'error': 'Sub number já existe. Use outro valor.'}), 400

        photo_file = request.files.get('foto')
        photo_path = _save_photo_file(photo_file, brand_key, sub_number)

        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES}
            (part_number, part_name, sub_number, sub_name, modelo, marca)
            VALUES (?, ?, ?, ?, ?, ?)
            ''',
            (
                part_number,
                part_name,
                sub_number,
                sub_name,
                _friendly_model(model_key),
                BRAND_LABELS.get(brand_key, brand_key.title()),
            ),
        )
        conn.commit()
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    finally:
        conn.close()

    return jsonify(
        {
            'ok': True,
            'message': 'Sub-parte cadastrada com sucesso.',
            'sub_number': sub_number,
            'foto_path': photo_path,
        }
    )


def _safe_int(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


@bp.get('/sqe/sub-partes/movimentacoes/subpartes')
@login_required
def sq_subpartes_movimentacoes_subpartes():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    if not brand_key:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400

    q = _normalize_text(request.args.get('q'))
    limit = max(min(_safe_int(request.args.get('limit'), 30), 100), 1)
    offset = max(_safe_int(request.args.get('offset'), 0), 0)

    where = ['UPPER(COALESCE(marca, "")) = UPPER(?)']
    params = [_brand_label(brand_key)]
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(where)}"

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT part_number, part_name, sub_number, sub_name, modelo, marca
            FROM {TABELA_SUBPARTES}
            {where_sql}
            ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(sub_name, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]

    return jsonify(
        {
            'ok': True,
            'items': items,
            'total': total,
            'limit': limit,
            'offset': offset,
        }
    )


@bp.get('/sqe/sub-partes/movimentacoes/estoque')
@login_required
def sq_subpartes_movimentacoes_estoque_data():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    if not brand_key:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400

    q = _normalize_text(request.args.get('q'))
    limit = max(min(_safe_int(request.args.get('limit'), 30), 100), 1)
    offset = max(_safe_int(request.args.get('offset'), 0), 0)

    where = ['UPPER(COALESCE(marca, "")) = UPPER(?)', 'COALESCE(qtd, 0) > 0']
    params = [_brand_label(brand_key)]
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(endereco, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like, like])

    where_sql = f"WHERE {' AND '.join(where)}"

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES_ESTOQUE} {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT
                rowid AS estoque_id,
                part_number,
                part_name,
                sub_number,
                sub_name,
                modelo,
                marca,
                qtd,
                endereco,
                data_entrada
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(endereco, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'estoque_id': int(row['estoque_id'] or 0),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd': _safe_int(row['qtd'], 0),
            'endereco': _normalize_text(row['endereco']),
            'data_entrada': _normalize_text(row['data_entrada']),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]

    return jsonify(
        {
            'ok': True,
            'items': items,
            'total': total,
            'limit': limit,
            'offset': offset,
        }
    )


def _insert_movimentacao(
    cur,
    tipo: str,
    part_number: str,
    part_name: str,
    sub_number: str,
    sub_name: str,
    endereco: str,
    motivo: str,
    origem: str,
    qtd: int,
    colaborador: str,
) -> None:
    cols = list(MOVIMENTACAO_COLUMNS.keys())
    quoted_cols = ', '.join(_quote_identifier(col) for col in cols)
    placeholders = ', '.join(['?'] * len(cols))
    values = [
        tipo,
        part_number,
        part_name,
        sub_number,
        sub_name,
        brasilia_timestamp(),
        endereco,
        motivo,
        origem,
        int(qtd),
        colaborador,
    ]
    cur.execute(
        f'INSERT INTO {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} ({quoted_cols}) VALUES ({placeholders})',
        values,
    )


@bp.post('/sqe/sub-partes/movimentacoes/entrada')
@login_required
def sq_subpartes_movimentacoes_entrada():
    ensure_bd_subpartes_tables()
    payload = request.get_json(silent=True) or {}

    brand_key = _normalize_brand_key(payload.get('marca'))
    sub_number = _normalize_text(payload.get('sub_number'))
    qtd = _safe_int(payload.get('qtd'), 0)
    endereco = _normalize_text(payload.get('endereco'))
    origem = _normalize_text(payload.get('origem'))

    if not brand_key:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400
    if not sub_number:
        return jsonify({'ok': False, 'error': 'Sub Number é obrigatório.'}), 400
    if qtd <= 0:
        return jsonify({'ok': False, 'error': 'Quantidade deve ser maior que zero.'}), 400
    if not endereco:
        return jsonify({'ok': False, 'error': 'Endereço é obrigatório.'}), 400
    if not origem:
        return jsonify({'ok': False, 'error': 'Origem é obrigatória.'}), 400

    marca_label = _brand_label(brand_key)
    colaborador = _session_colaborador()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT part_number, part_name, sub_number, sub_name, modelo, marca
            FROM {TABELA_SUBPARTES}
            WHERE UPPER(COALESCE(marca, '')) = UPPER(?)
              AND UPPER(COALESCE(sub_number, '')) = UPPER(?)
            LIMIT 1
            ''',
            (marca_label, sub_number),
        )
        base_item = cur.fetchone()
        if not base_item:
            return jsonify({'ok': False, 'error': 'Sub-parte não encontrada para a marca selecionada.'}), 404

        cur.execute(
            f'''
            SELECT rowid AS estoque_id, COALESCE(qtd, 0) AS qtd
            FROM {TABELA_SUBPARTES_ESTOQUE}
            WHERE UPPER(COALESCE(marca, '')) = UPPER(?)
              AND UPPER(COALESCE(sub_number, '')) = UPPER(?)
              AND UPPER(COALESCE(endereco, '')) = UPPER(?)
            LIMIT 1
            ''',
            (marca_label, sub_number, endereco),
        )
        estoque_row = cur.fetchone()
        now = brasilia_timestamp()
        if estoque_row:
            cur.execute(
                f'''
                UPDATE {TABELA_SUBPARTES_ESTOQUE}
                SET qtd = COALESCE(qtd, 0) + ?,
                    data_entrada = ?
                WHERE rowid = ?
                ''',
                (qtd, now, int(estoque_row['estoque_id'])),
            )
        else:
            cur.execute(
                f'''
                INSERT INTO {TABELA_SUBPARTES_ESTOQUE}
                (part_number, part_name, sub_number, sub_name, modelo, marca, qtd, endereco, data_entrada)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    _normalize_text(base_item['part_number']),
                    _normalize_text(base_item['part_name']),
                    _normalize_text(base_item['sub_number']),
                    _normalize_text(base_item['sub_name']),
                    _normalize_text(base_item['modelo']),
                    marca_label,
                    qtd,
                    endereco,
                    now,
                ),
            )

        _insert_movimentacao(
            cur,
            tipo='Entrada',
            part_number=_normalize_text(base_item['part_number']),
            part_name=_normalize_text(base_item['part_name']),
            sub_number=_normalize_text(base_item['sub_number']),
            sub_name=_normalize_text(base_item['sub_name']),
            endereco=endereco,
            motivo='-',
            origem=origem,
            qtd=qtd,
            colaborador=colaborador,
        )

        conn.commit()
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    finally:
        conn.close()

    return jsonify({'ok': True, 'message': 'Entrada registrada com sucesso.'})


@bp.post('/sqe/sub-partes/movimentacoes/saida')
@login_required
def sq_subpartes_movimentacoes_saida():
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode registrar saída.'}), 403

    payload = request.get_json(silent=True) or {}

    estoque_id = _safe_int(payload.get('estoque_id'), 0)
    qtd = _safe_int(payload.get('qtd'), 0)
    motivo = _normalize_text(payload.get('motivo'))

    if estoque_id <= 0:
        return jsonify({'ok': False, 'error': 'Sub-parte de estoque inválida.'}), 400
    if qtd <= 0:
        return jsonify({'ok': False, 'error': 'Quantidade deve ser maior que zero.'}), 400
    if motivo not in {'Reparo', 'Descarte', 'Entrega'}:
        return jsonify({'ok': False, 'error': 'Motivo inválido.'}), 400

    colaborador = _session_colaborador()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT
                rowid AS estoque_id,
                part_number,
                part_name,
                sub_number,
                sub_name,
                modelo,
                marca,
                COALESCE(qtd, 0) AS qtd,
                endereco
            FROM {TABELA_SUBPARTES_ESTOQUE}
            WHERE rowid = ?
            LIMIT 1
            ''',
            (estoque_id,),
        )
        estoque_row = cur.fetchone()
        if not estoque_row:
            return jsonify({'ok': False, 'error': 'Item de estoque não encontrado.'}), 404

        current_qtd = _safe_int(estoque_row['qtd'], 0)
        if qtd > current_qtd:
            return jsonify({'ok': False, 'error': f'Quantidade máxima disponível: {current_qtd}.'}), 400

        remaining = current_qtd - qtd
        if remaining > 0:
            cur.execute(
                f'UPDATE {TABELA_SUBPARTES_ESTOQUE} SET qtd = ? WHERE rowid = ?',
                (remaining, estoque_id),
            )
        else:
            cur.execute(
                f'DELETE FROM {TABELA_SUBPARTES_ESTOQUE} WHERE rowid = ?',
                (estoque_id,),
            )

        _insert_movimentacao(
            cur,
            tipo='Saída',
            part_number=_normalize_text(estoque_row['part_number']),
            part_name=_normalize_text(estoque_row['part_name']),
            sub_number=_normalize_text(estoque_row['sub_number']),
            sub_name=_normalize_text(estoque_row['sub_name']),
            endereco=_normalize_text(estoque_row['endereco']),
            motivo=motivo,
            origem='-',
            qtd=qtd,
            colaborador=colaborador,
        )

        conn.commit()
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    finally:
        conn.close()

    return jsonify({'ok': True, 'message': 'Saída registrada com sucesso.', 'qtd_restante': remaining})


@bp.get('/sqe/sub-partes/movimentacoes/historico')
@login_required
def sq_subpartes_movimentacoes_historico():
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode acessar histórico.'}), 403

    q = _normalize_text(request.args.get('q'))
    limit = max(min(_safe_int(request.args.get('limit'), 100), 500), 1)
    offset = max(_safe_int(request.args.get('offset'), 0), 0)

    where = []
    params = []
    if q:
        like = f'%{q}%'
        where.append(
            '('
            f'UPPER(COALESCE({_quote_identifier("Part_Number")}, "")) LIKE UPPER(?) '
            f'OR UPPER(COALESCE({_quote_identifier("Part_Name")}, "")) LIKE UPPER(?) '
            f'OR UPPER(COALESCE({_quote_identifier("Sub_Number")}, "")) LIKE UPPER(?) '
            f'OR UPPER(COALESCE({_quote_identifier("Sub_Name")}, "")) LIKE UPPER(?) '
            f'OR UPPER(COALESCE({_quote_identifier("Origem")}, "")) LIKE UPPER(?) '
            f'OR UPPER(COALESCE({_quote_identifier("Motivo")}, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like, like, like])
    where_sql = f"WHERE {' AND '.join(where)}" if where else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'SELECT COUNT(1) FROM {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} {where_sql}',
            params,
        )
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT
                rowid AS id,
                {_quote_identifier('Tipo')} AS tipo,
                {_quote_identifier('Part_Number')} AS part_number,
                {_quote_identifier('Part_Name')} AS part_name,
                {_quote_identifier('Sub_Number')} AS sub_number,
                {_quote_identifier('Sub_Name')} AS sub_name,
                {_quote_identifier('Data')} AS data,
                {_quote_identifier('Endereço')} AS endereco,
                {_quote_identifier('Motivo')} AS motivo,
                {_quote_identifier('Origem')} AS origem,
                {_quote_identifier('Qtd')} AS qtd,
                {_quote_identifier('Colaborador')} AS colaborador
            FROM {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)}
            {where_sql}
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'id': _safe_int(row['id'], 0),
            'tipo': _normalize_text(row['tipo']),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'data': _normalize_text(row['data']),
            'endereco': _normalize_text(row['endereco']),
            'motivo': _normalize_text(row['motivo']),
            'origem': _normalize_text(row['origem']),
            'qtd': _safe_int(row['qtd'], 0),
            'colaborador': _normalize_text(row['colaborador']),
        }
        for row in (rows or [])
    ]

    return jsonify({'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset})


@bp.get('/sqe/sub-partes/subcomponentes')
@login_required
def sq_subpartes_subcomponentes():
    return render_template('sqe/subpartes/subcomponentes.html', **_context('Subcomponentes'))


@bp.get('/sqe/sub-partes/subcomponentes/data')
@login_required
def sq_subpartes_subcomponentes_data():
    ensure_bd_subpartes_tables()
    q = _normalize_text(request.args.get('q'))
    marca_filter = _normalize_text(request.args.get('marca'))
    modelo_filter = _normalize_text(request.args.get('modelo'))
    limit = max(min(_safe_int(request.args.get('limit'), 200), 1000), 1)
    offset = max(_safe_int(request.args.get('offset'), 0), 0)

    where = []
    params = []
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(modelo, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(marca, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like, like, like])
    if marca_filter:
        where.append('UPPER(COALESCE(marca, "")) = UPPER(?)')
        params.append(marca_filter)
    if modelo_filter:
        where.append('UPPER(COALESCE(modelo, "")) LIKE UPPER(?)')
        params.append(f'%{modelo_filter}%')
    where_sql = f"WHERE {' AND '.join(where)}" if where else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT rowid as row_id, part_number, part_name, sub_number, sub_name, modelo, marca
            FROM {TABELA_SUBPARTES}
            {where_sql}
            ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(part_number, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'row_id': _safe_int(row['row_id'], 0),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]
    return jsonify({'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset})


@bp.post('/sqe/sub-partes/subcomponentes/foto')
@login_required
def sq_subpartes_subcomponentes_foto():
    ensure_bd_subpartes_tables()
    sub_number = _safe_token(request.form.get('sub_number'))
    marca = _normalize_text(request.form.get('marca'))
    photo_file = request.files.get('foto')

    if not sub_number:
        return jsonify({'ok': False, 'error': 'Sub Number obrigatorio.'}), 400
    brand_key = _brand_key_from_any(marca)
    if not brand_key:
        return jsonify({'ok': False, 'error': 'Marca invalida.'}), 400
    if not photo_file or not getattr(photo_file, 'filename', ''):
        return jsonify({'ok': False, 'error': 'Selecione uma foto para upload.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT sub_number, marca
            FROM {TABELA_SUBPARTES}
            WHERE UPPER(COALESCE(sub_number, '')) = UPPER(?)
              AND UPPER(COALESCE(marca, '')) = UPPER(?)
            LIMIT 1
            ''',
            (sub_number, _brand_label(brand_key)),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return jsonify({'ok': False, 'error': 'Subcomponente nao encontrado para a marca informada.'}), 404

    try:
        photo_path = _save_photo_file(photo_file, brand_key, sub_number)
    except Exception as exc:
        return jsonify({'ok': False, 'error': f'Falha ao salvar foto: {exc}'}), 400

    return jsonify({
        'ok': True,
        'message': 'Foto atualizada com sucesso.',
        'foto_path': photo_path,
        'foto_url': _component_photo_url(_brand_label(brand_key), sub_number),
    })


@bp.get('/sqe/sub-partes/subcomponentes/exportar')
@login_required
def sq_subpartes_subcomponentes_exportar():
    admin_denied = _require_admin_json()
    if admin_denied is not None:
        return admin_denied

    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT part_number, part_name, sub_number, sub_name, modelo, marca
            FROM {TABELA_SUBPARTES}
            ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(part_number, ''))
            '''
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    try:
        from openpyxl import Workbook
    except Exception:
        return jsonify({'ok': False, 'error': 'openpyxl não instalado.'}), 500

    wb = Workbook()
    ws = wb.active
    ws.title = 'Subcomponentes'
    headers = ['part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca']
    ws.append(headers)
    for row in (rows or []):
        ws.append([
            _normalize_text(row['part_number']),
            _normalize_text(row['part_name']),
            _normalize_text(row['sub_number']),
            _normalize_text(row['sub_name']),
            _normalize_text(row['modelo']),
            _normalize_text(row['marca']),
        ])

    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    from flask import send_file

    return send_file(
        stream,
        as_attachment=True,
        download_name='subcomponentes.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.post('/sqe/sub-partes/subcomponentes/importar')
@login_required
def sq_subpartes_subcomponentes_importar():
    admin_denied = _require_admin_json()
    if admin_denied is not None:
        return admin_denied

    ensure_bd_subpartes_tables()
    upload = request.files.get('file')
    if not upload or not _normalize_text(upload.filename).lower().endswith('.xlsx'):
        return jsonify({'ok': False, 'error': 'Envie um arquivo XLSX válido.'}), 400

    try:
        from openpyxl import load_workbook
    except Exception:
        return jsonify({'ok': False, 'error': 'openpyxl não instalado.'}), 500

    try:
        wb = load_workbook(upload, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        header_row = next(rows_iter, None)
        if not header_row:
            return jsonify({'ok': False, 'error': 'Arquivo sem cabeçalho.'}), 400

        raw_headers = [_normalize_text(col).lower() for col in header_row]
        idx_map = {name: idx for idx, name in enumerate(raw_headers)}
        required = ['part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca']
        missing = [name for name in required if name not in idx_map]
        if missing:
            return jsonify({'ok': False, 'error': f'Cabeçalho inválido. Faltando: {", ".join(missing)}'}), 400

        parsed_rows = []
        for row in rows_iter:
            if row is None:
                continue
            item = {
                'part_number': _safe_token(row[idx_map['part_number']] if idx_map['part_number'] < len(row) else ''),
                'part_name': _normalize_text(row[idx_map['part_name']] if idx_map['part_name'] < len(row) else ''),
                'sub_number': _safe_token(row[idx_map['sub_number']] if idx_map['sub_number'] < len(row) else ''),
                'sub_name': _normalize_text(row[idx_map['sub_name']] if idx_map['sub_name'] < len(row) else ''),
                'modelo': _normalize_text(row[idx_map['modelo']] if idx_map['modelo'] < len(row) else ''),
                'marca': _normalize_text(row[idx_map['marca']] if idx_map['marca'] < len(row) else ''),
            }
            if not item['sub_number']:
                continue
            parsed_rows.append(item)
    except Exception as exc:
        return jsonify({'ok': False, 'error': f'Falha ao processar XLSX: {exc}'}), 400

    if not parsed_rows:
        return jsonify({'ok': False, 'error': 'Nenhum registro válido encontrado no arquivo.'}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        imported = 0
        for item in parsed_rows:
            cur.execute(
                f'SELECT rowid FROM {TABELA_SUBPARTES} WHERE UPPER(COALESCE(sub_number, "")) = UPPER(?) LIMIT 1',
                (item['sub_number'],),
            )
            existing = cur.fetchone()
            if existing:
                cur.execute(
                    f'''
                    UPDATE {TABELA_SUBPARTES}
                    SET part_number = ?, part_name = ?, sub_name = ?, modelo = ?, marca = ?
                    WHERE rowid = ?
                    ''',
                    (
                        item['part_number'],
                        item['part_name'],
                        item['sub_name'],
                        item['modelo'],
                        item['marca'],
                        int(existing['rowid']),
                    ),
                )
            else:
                cur.execute(
                    f'''
                    INSERT INTO {TABELA_SUBPARTES}
                    (part_number, part_name, sub_number, sub_name, modelo, marca)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ''',
                    (
                        item['part_number'],
                        item['part_name'],
                        item['sub_number'],
                        item['sub_name'],
                        item['modelo'],
                        item['marca'],
                    ),
                )
            imported += 1
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'message': f'{imported} registro(s) importado(s) com sucesso.'})


@bp.post('/sqe/sub-partes/subcomponentes/limpar')
@login_required
def sq_subpartes_subcomponentes_limpar():
    admin_denied = _require_admin_json()
    if admin_denied is not None:
        return admin_denied

    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {TABELA_SUBPARTES}')
        deleted = int(cur.rowcount or 0)
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'message': f'Tabela limpa com sucesso. {deleted} registro(s) removido(s).'})


@bp.get('/sqe/sub-partes/movimentacoes')
@login_required
def sq_subpartes_movimentacoes():
    return render_template('sqe/subpartes/movimentacoes.html', **_context('Movimentações'))


@bp.get('/sqe/sub-partes/estoque')
@login_required
def sq_subpartes_estoque():
    return render_template('sqe/subpartes/estoque.html', **_context('Estoque'))


@bp.get('/sqe/sub-partes/controle-bqrs')
@login_required
def sq_subpartes_controle_bqrs():
    _ensure_subpartes_bqr_tables()
    return render_template(
        'sqe/subpartes/controle_bqrs.html',
        **_context('Controle de BQRs'),
    )


@bp.get('/sqe/sub-partes/controle-bqrs/data')
@login_required
def sq_subpartes_controle_bqrs_data():
    _ensure_subpartes_bqr_tables()
    page = max(_safe_int(request.args.get('page'), 1), 1)
    per_page = max(min(_safe_int(request.args.get('per_page'), 25), 100), 10)
    join_sql, where_sql, params = _subpartes_bqr_query_parts(request.args)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) AS total,
                   COALESCE(SUM(COALESCE(s."Qtd_Subparte", 0)), 0) AS quantidade,
                   SUM(CASE WHEN UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) = 'ATIVO' THEN 1 ELSE 0 END) AS ativos,
                   SUM(CASE WHEN UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) = 'CANCELADO' THEN 1 ELSE 0 END) AS cancelados,
                   SUM(CASE WHEN COALESCE(p.pendencia_status, '') = 'ABERTA' THEN 1 ELSE 0 END) AS pendentes
              FROM id_subpartes s
              {join_sql}
              {where_sql}
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = int(summary_row['total'] or 0)
        total_pages = max(1, -(-total // per_page))
        page = min(page, total_pages)
        offset = (page - 1) * per_page

        cur.execute(
            f'''
            SELECT s.id,
                   COALESCE(s."BQR", '') AS bqr,
                   COALESCE(s."Part number", '') AS part_number,
                   COALESCE(s."Part Name", '') AS part_name,
                   COALESCE(s."Modelo", '') AS modelo,
                   COALESCE(s."Sub Number", '') AS sub_number,
                   COALESCE(s."Sub Name", '') AS sub_name,
                   COALESCE(s."Qtd_Subparte", 0) AS quantidade,
                   COALESCE(s."Lote", '') AS lote,
                   COALESCE(s."Motivo", '') AS motivo,
                   COALESCE(s."Data", '') AS data,
                   COALESCE(s."Marca", '') AS marca,
                   COALESCE(s."Colaborador", '') AS colaborador,
                   COALESCE(s.created_by, '') AS created_by,
                   UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) AS status,
                   COALESCE(s.cancelado_em, '') AS cancelado_em,
                   COALESCE(s.cancelado_por, '') AS cancelado_por,
                   COALESCE(s.emitted_at, '') AS emitted_at,
                   COALESCE(p.pendencia_status, '') AS pendencia_status,
                   COALESCE(p.tipo_pendencia, '') AS tipo_pendencia,
                   COALESCE(p.item_pendencia, '') AS item_pendencia
              FROM id_subpartes s
              {join_sql}
              {where_sql}
             ORDER BY {_subpartes_bqr_date_expr()} DESC, s.id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        rows = cur.fetchall()

        cur.execute(
            '''
            SELECT DISTINCT COALESCE("Marca", '') AS value
              FROM id_subpartes
             WHERE TRIM(COALESCE("Marca", '')) <> ''
             ORDER BY UPPER("Marca")
            '''
        )
        brands = [row['value'] for row in cur.fetchall()]
        cur.execute(
            '''
            SELECT DISTINCT COALESCE("Modelo", '') AS value
              FROM id_subpartes
             WHERE TRIM(COALESCE("Modelo", '')) <> ''
             ORDER BY UPPER("Modelo")
            '''
        )
        models = [row['value'] for row in cur.fetchall()]
        cur.execute(
            '''
            SELECT DISTINCT COALESCE(ano, 0) AS value
              FROM id_subpartes
             WHERE COALESCE(ano, 0) > 0
             ORDER BY ano DESC
            '''
        )
        years = [int(row['value']) for row in cur.fetchall()]
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'items': [dict(row) for row in rows],
        'summary': {
            'total': total,
            'quantidade': int(summary_row['quantidade'] or 0),
            'ativos': int(summary_row['ativos'] or 0),
            'cancelados': int(summary_row['cancelados'] or 0),
            'pendentes': int(summary_row['pendentes'] or 0),
        },
        'filters': {
            'brands': brands,
            'models': models,
            'years': years,
        },
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': total_pages,
            'start': offset + 1 if total else 0,
            'end': min(offset + per_page, total),
        },
    })


@bp.get('/sqe/sub-partes/controle-bqrs/<int:record_id>/detail')
@login_required
def sq_subpartes_controle_bqrs_detail(record_id: int):
    _ensure_subpartes_bqr_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT id,
                   COALESCE("BQR", '') AS bqr,
                   'SUB-PARTES' AS tipo_id,
                   COALESCE(id_ano, id) AS id_ano,
                   COALESCE(ano, 0) AS ano,
                   COALESCE("Data", '') AS data,
                   COALESCE("Colaborador", '') AS colaborador,
                   COALESCE(created_by, '') AS created_by,
                   COALESCE("Marca", '') AS marca,
                   COALESCE("Modelo", '') AS modelo,
                   COALESCE("Part number", '') AS part_number,
                   COALESCE("Part Name", '') AS part_name,
                   COALESCE("Sub Number", '') AS sub_number,
                   COALESCE("Sub Name", '') AS sub_name,
                   COALESCE("Qtd_Subparte", 0) AS qtde,
                   COALESCE("Lote", '') AS lote,
                   COALESCE("Motivo", '') AS descricao_problema,
                   UPPER(COALESCE(NULLIF(TRIM(status_registro), ''), 'ATIVO')) AS status_registro,
                   COALESCE(cancelado_em, '') AS cancelado_em,
                   COALESCE(cancelado_por, '') AS cancelado_por,
                   COALESCE(emitted_at, '') AS emitted_at
              FROM id_subpartes
             WHERE id = ?
            ''',
            (record_id,),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return jsonify({'ok': False, 'error': 'BQR de Subparte não encontrado.'}), 404

    from app.routes.sqe.reclamacoes.enviadas import (
        SUBPARTE_EVIDENCE_GROUP_META,
        _detect_evidence_group,
        _fetch_pendencia_by_bqr,
        _format_file_size,
    )
    from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir

    record = dict(row)
    folder_path, tipo_dir = _resolve_evidence_target_dir(record['bqr'], record['tipo_id'])
    groups = {
        key: {'key': key, 'label': label, 'items': []}
        for key, label in SUBPARTE_EVIDENCE_GROUP_META
    }
    total_evidence = 0
    folder = Path(folder_path)
    try:
        files = sorted((path for path in folder.iterdir() if path.is_file()), key=lambda path: path.name.lower()) if folder.is_dir() else []
    except OSError:
        files = []

    for file_path in files:
        group_key = _detect_evidence_group(file_path.name)
        if group_key not in groups:
            group_key = 'evidencias'
        mime_type, _encoding = mimetypes.guess_type(file_path.name)
        kind = 'file'
        if (mime_type or '').startswith('image/'):
            kind = 'image'
        elif (mime_type or '').startswith('video/'):
            kind = 'video'
        groups[group_key]['items'].append({
            'name': file_path.name,
            'size': _format_file_size(file_path.stat().st_size),
            'kind': kind,
            'url': url_for(
                'main.sq_subpartes_controle_bqrs_evidence_file',
                record_id=record_id,
                filename=file_path.name,
            ),
        })
        total_evidence += 1

    return jsonify({
        'ok': True,
        'record': record,
        'evidence': {
            'total': total_evidence,
            'available': True,
            'tipo_dir': tipo_dir,
            'groups': [
                {
                    'key': group['key'],
                    'label': group['label'],
                    'count': len(group['items']),
                    'items': group['items'],
                }
                for group in groups.values()
            ],
        },
        'pendencia': _fetch_pendencia_by_bqr(record['bqr']),
    })


@bp.get('/sqe/sub-partes/controle-bqrs/<int:record_id>/evidencias/<path:filename>')
@login_required
def sq_subpartes_controle_bqrs_evidence_file(record_id: int, filename: str):
    _ensure_subpartes_bqr_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT COALESCE("BQR", "") AS bqr FROM id_subpartes WHERE id = ?', (record_id,))
        row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        return ('', 404)

    safe_name = Path(filename).name
    if safe_name != filename:
        return ('', 404)
    from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir

    folder_path, _tipo_dir = _resolve_evidence_target_dir(row['bqr'], 'SUB-PARTES')
    folder = Path(folder_path).resolve()
    file_path = (folder / safe_name).resolve()
    if file_path.parent != folder or not file_path.is_file():
        return ('', 404)
    return send_file(str(file_path))


@bp.get('/sqe/sub-partes/controle-bqrs/exportar')
@login_required
def sq_subpartes_controle_bqrs_exportar():
    _ensure_subpartes_bqr_tables()
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
    except ImportError:
        return jsonify({'ok': False, 'error': 'openpyxl não instalado.'}), 500

    join_sql, where_sql, params = _subpartes_bqr_query_parts(request.args)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COALESCE(s."BQR", '') AS bqr,
                   UPPER(COALESCE(NULLIF(TRIM(s.status_registro), ''), 'ATIVO')) AS status,
                   COALESCE(s."Data", '') AS data,
                   COALESCE(s."Marca", '') AS marca,
                   COALESCE(s."Modelo", '') AS modelo,
                   COALESCE(s."Part number", '') AS part_number,
                   COALESCE(s."Part Name", '') AS part_name,
                   COALESCE(s."Sub Number", '') AS sub_number,
                   COALESCE(s."Sub Name", '') AS sub_name,
                   COALESCE(s."Qtd_Subparte", 0) AS quantidade,
                   COALESCE(s."Lote", '') AS lote,
                   COALESCE(s."Motivo", '') AS motivo,
                   COALESCE(s."Colaborador", '') AS colaborador,
                   COALESCE(p.pendencia_status, '') AS pendencia,
                   COALESCE(s.cancelado_em, '') AS cancelado_em,
                   COALESCE(s.cancelado_por, '') AS cancelado_por
              FROM id_subpartes s
              {join_sql}
              {where_sql}
             ORDER BY {_subpartes_bqr_date_expr()} DESC, s.id DESC
            ''',
            params,
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    headers = [
        'BQR', 'Status', 'Data', 'Marca', 'Modelo', 'Part Number', 'Part Name',
        'Sub Number', 'Sub Name', 'Quantidade', 'Lote', 'Motivo', 'Colaborador',
        'Pendência', 'Cancelado em', 'Cancelado por',
    ]
    wb = Workbook()
    ws = wb.active
    ws.title = 'BQRs de Subparte'
    ws.append(headers)
    for row in rows:
        ws.append([row[key] for key in row.keys()])

    header_fill = PatternFill('solid', fgColor='132238')
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    widths = [18, 14, 13, 13, 16, 20, 32, 22, 32, 12, 18, 48, 32, 15, 21, 28]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + index)].width = width

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f'controle_bqrs_subparte_{brasilia_timestamp().replace("/", "-").replace(":", "-").replace(" ", "_")}.xlsx'
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.get('/sqe/sub-partes/estoque/data')
@login_required
def sq_subpartes_estoque_data():
    ensure_bd_subpartes_tables()
    q = _normalize_text(request.args.get('q') or '')
    page = max(_safe_int(request.args.get('page'), 1), 1)
    per_page = max(min(_safe_int(request.args.get('per_page'), 25), 200), 1)
    offset = (page - 1) * per_page

    where = []
    params: list = []
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(modelo, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(marca, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(endereco, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like] * 7)

    where_sql = f"WHERE {' AND '.join(where)}" if where else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) FROM (
                SELECT 1 FROM {TABELA_SUBPARTES_ESTOQUE}
                {where_sql}
                GROUP BY part_number, part_name, sub_number, sub_name, modelo, marca
                HAVING SUM(COALESCE(qtd, 0)) > 0
            )
            ''',
            params,
        )
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT
                part_number,
                part_name,
                sub_number,
                sub_name,
                modelo,
                marca,
                SUM(COALESCE(qtd, 0)) AS qtd_total
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            GROUP BY part_number, part_name, sub_number, sub_name, modelo, marca
            HAVING SUM(COALESCE(qtd, 0)) > 0
            ORDER BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    total_pages = max(1, -(-total // per_page))
    items = [
        {
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd_total': _safe_int(row['qtd_total'], 0),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]

    return jsonify({
        'ok': True,
        'items': items,
        'total': total,
        'page': page,
        'total_pages': total_pages,
        'per_page': per_page,
        'start': offset + 1 if total > 0 else 0,
        'end': min(offset + per_page, total),
    })


def _load_subpartes_stock(q: str = '', limit: int = 80) -> list[dict]:
    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        params = []
        where = ['COALESCE(qtd, 0) > 0']
        query = _normalize_text(q)
        if query:
            like = f'%{query}%'
            where.append(
                '('
                'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(modelo, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(marca, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(endereco, "")) LIKE UPPER(?)'
                ')'
            )
            params.extend([like, like, like, like, like, like, like])
        where_sql = f"WHERE {' AND '.join(where)}" if where else ''
        query_params = list(params)
        limit_sql = ''
        if limit > 0:
            limit_sql = 'LIMIT ?'
            query_params.append(limit)
        cur.execute(
            f'''
            SELECT
                part_number,
                part_name,
                sub_number,
                sub_name,
                modelo,
                marca,
                SUM(COALESCE(qtd, 0)) AS qtd_disponivel
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            GROUP BY part_number, part_name, sub_number, sub_name, modelo, marca
            ORDER BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            {limit_sql}
            ''' ,
            query_params,
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    return [
        {
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd_disponivel': _safe_int(row['qtd_disponivel'], 0),
        }
        for row in (rows or [])
    ]


def _load_subpartes_pedidos(current_user: str, can_view_all: bool, q: str = '', status: str = '') -> list[dict]:
    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        params = []
        where = []
        if not can_view_all:
            where.append('COALESCE(solicitante_user, "") = ?')
            params.append(current_user)

        query = _normalize_text(q)
        if query:
            like = f'%{query}%'
            where.append(
                '('
                f'UPPER(COALESCE({_quote_identifier("Colaborador")}, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
                'OR UPPER(COALESCE(status, "")) LIKE UPPER(?)'
                ')'
            )
            params.extend([like, like, like, like, like, like])

        status_filter = _normalize_text(status).upper()
        if status_filter in PEDIDO_STATUS_ALLOWED:
            where.append('UPPER(COALESCE(status, "")) = ?')
            params.append(status_filter)

        where_sql = f"WHERE {' AND '.join(where)}" if where else ''
        cur.execute(
            f'''
            SELECT
                rowid AS pedido_id,
                {_quote_identifier('Colaborador')} AS colaborador,
                part_number,
                part_name,
                sub_number,
                sub_name,
                quantidade,
                status,
                historico,
                created_at,
                updated_at,
                updated_by,
                solicitante_user
            FROM {TABELA_SUBPARTES_PEDIDOS}
            {where_sql}
            ORDER BY rowid DESC
            ''',
            params,
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    return [
        {
            'pedido_id': _safe_int(row['pedido_id'], 0),
            'colaborador': _normalize_text(row['colaborador']),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'quantidade': _safe_int(row['quantidade'], 0),
            'status': _normalize_text(row['status']).upper() or 'PENDENTE',
            'historico': _normalize_text(row['historico']),
            'created_at': _normalize_text(row['created_at']),
            'updated_at': _normalize_text(row['updated_at']),
            'updated_by': _normalize_text(row['updated_by']),
            'solicitante_user': _normalize_text(row['solicitante_user']),
        }
        for row in (rows or [])
    ]


@bp.get('/sqe/sub-partes/solicitar')
@login_required
def sq_subpartes_solicitar():
    profile, _perms = get_profile_and_permissions()
    user_name = _normalize_text(session.get('username'))
    can_view_all = _can_view_all_pedidos(profile)

    stock_query = _normalize_text(request.args.get('q_stock'))
    pedidos_query = _normalize_text(request.args.get('q_pedidos'))
    pedidos_status = _normalize_text(request.args.get('status')).upper()

    stock_items = _load_subpartes_stock(stock_query)
    pedidos_items = _load_subpartes_pedidos(user_name, can_view_all, pedidos_query, pedidos_status)

    return render_template(
        'sqe/subpartes/solicitar.html',
        **_context('Solicitar'),
        stock_items=stock_items,
        pedidos_items=pedidos_items,
        q_stock=stock_query,
        q_pedidos=pedidos_query,
        status_filter=pedidos_status,
        pedidos_status_allowed=sorted(PEDIDO_STATUS_ALLOWED),
    )


@bp.post('/sqe/sub-partes/solicitar/pedido')
@login_required
def sq_subpartes_solicitar_pedido():
    ensure_bd_subpartes_tables()
    payload = request.form or {}

    part_number = _normalize_text(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    sub_number = _normalize_text(payload.get('sub_number'))
    sub_name = _normalize_text(payload.get('sub_name'))
    quantidade = _safe_int(payload.get('quantidade'), 0)

    if not part_number or not sub_number:
        flash('Part Number e Sub Number são obrigatórios para solicitar.', 'warning')
        return redirect(url_for('main.sq_subpartes_solicitar', view='solicitar'))
    if quantidade <= 0:
        flash('Quantidade deve ser maior que zero.', 'warning')
        return redirect(url_for('main.sq_subpartes_solicitar', view='solicitar'))

    user_name = _normalize_text(session.get('username'))
    collaborator = _session_colaborador_label()
    now = brasilia_timestamp()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT SUM(COALESCE(qtd, 0)) AS qtd_disponivel
            FROM {TABELA_SUBPARTES_ESTOQUE}
            WHERE UPPER(COALESCE(part_number, '')) = UPPER(?)
              AND UPPER(COALESCE(sub_number, '')) = UPPER(?)
            ''',
            (part_number, sub_number),
        )
        stock_row = cur.fetchone()
        available = _safe_int(stock_row['qtd_disponivel'], 0) if stock_row else 0
        if available <= 0:
            flash('Não existe estoque disponível para esta sub-parte no momento.', 'warning')
            return redirect(url_for('main.sq_subpartes_solicitar', view='solicitar'))
        if quantidade > available:
            flash(f'Quantidade solicitada maior que o estoque disponível ({available}).', 'warning')
            return redirect(url_for('main.sq_subpartes_solicitar', view='solicitar'))

        history = _pedido_history_append('', collaborator, 'Pedido criado', f'quantidade {quantidade}')
        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES_PEDIDOS}
            ({_quote_identifier('Colaborador')}, part_number, part_name, sub_number, sub_name, quantidade, status, historico, solicitante_user, created_at, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                collaborator,
                part_number,
                part_name,
                sub_number,
                sub_name,
                quantidade,
                'PENDENTE',
                history,
                user_name,
                now,
                now,
                collaborator,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    flash('Pedido de solicitação aberto com sucesso.', 'success')
    return redirect(url_for('main.sq_subpartes_solicitar', view='pedidos'))


@bp.get('/sqe/sub-partes/pedidos')
@login_required
def sq_subpartes_pedidos():
    profile, _perms = get_profile_and_permissions()
    user_name = _normalize_text(session.get('username'))

    can_view_all = _can_view_all_pedidos(profile)
    q = _normalize_text(request.args.get('q'))
    status = _normalize_text(request.args.get('status')).upper()

    pedidos_items = _load_subpartes_pedidos(user_name, can_view_all, q, status)

    return render_template(
        'sqe/subpartes/pedidos.html',
        **_context('Pedidos'),
        pedidos_items=pedidos_items,
        pedidos_status_open=PEDIDO_STATUS_OPEN,
        q=q,
        status_filter=status,
    )


@bp.post('/sqe/sub-partes/pedidos/<int:pedido_id>/status')
@login_required
def sq_subpartes_pedidos_status(pedido_id: int):
    profile, _perms = get_profile_and_permissions()
    if not _can_manage_pedidos(profile):
        flash('Você não tem permissão para atualizar o status dos pedidos.', 'danger')
        return redirect(url_for('main.sq_subpartes_pedidos'))

    new_status = _normalize_text(request.form.get('status')).upper()
    observacao = _normalize_text(request.form.get('observacao'))
    if new_status not in PEDIDO_STATUS_ALLOWED:
        flash('Status inválido para atualização.', 'warning')
        return redirect(url_for('main.sq_subpartes_pedidos'))

    editor = _session_colaborador_label()
    now = brasilia_timestamp()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT
                {_quote_identifier('Colaborador')} AS colaborador,
                part_number,
                sub_number,
                quantidade,
                status,
                historico
            FROM {TABELA_SUBPARTES_PEDIDOS}
            WHERE rowid = ?
            LIMIT 1
            ''',
            (pedido_id,),
        )
        row = cur.fetchone()
        if not row:
            flash('Pedido não encontrado.', 'warning')
            return redirect(url_for('main.sq_subpartes_pedidos'))

        current_status = _normalize_text(row['status']).upper() or 'PENDENTE'
        history = _pedido_history_append(
            _normalize_text(row['historico']),
            editor,
            f'Status alterado de {current_status} para {new_status}',
            observacao,
        )

        cur.execute(
            f'''
            UPDATE {TABELA_SUBPARTES_PEDIDOS}
            SET status = ?, historico = ?, updated_at = ?, updated_by = ?
            WHERE rowid = ?
            ''',
            (new_status, history, now, editor, pedido_id),
        )
        conn.commit()
    finally:
        conn.close()

    flash('Status do pedido atualizado com sucesso.', 'success')
    return redirect(url_for('main.sq_subpartes_pedidos'))
