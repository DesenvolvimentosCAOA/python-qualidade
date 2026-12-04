from __future__ import annotations

import mimetypes
import os
import re
from io import BytesIO
from pathlib import Path

from flask import flash, jsonify, redirect, render_template, request, send_file, session, url_for

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.banco_dados.job_carros_model import get_job_process_availability, list_version_tables
from app.timezone_utils import brasilia_timestamp


TABELA_SUBPARTES = 'bd_subpartes'
TABELA_SUBPARTES_ESTOQUE = 'bd_subpartes_estoque'
TABELA_SUBPARTES_MOVIMENTACAO = 'bd_subpartes_movimentacao'
TABELA_SUBPARTES_PEDIDOS = 'bd_subpartes_pedidos'
TABELA_SUBPARTES_EXCLUSOES = 'bd_subpartes_exclusoes'  # auditoria das exclusões do cadastro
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
    'Pedido_ID': 'INTEGER',  # saída que atendeu um pedido (SC - Gestão de Movimentação)
}

# Decisão ainda possível pelo gestor (aprovar, aguardar, negar).
PEDIDO_STATUS_OPEN = {
    'PENDENTE',
    'AGUARDANDO_ESTOQUE',
}

# Pedidos que reservam saldo até a entrega: a reserva é a quantidade ainda não entregue.
PEDIDO_STATUS_RESERVA = {
    'PENDENTE',
    'AGUARDANDO_ESTOQUE',
    'APROVADO',
}

# Status aceitos em filtros; ENTREGUE só é atribuído pela saída vinculada ao pedido.
PEDIDO_STATUS_ALLOWED = {
    'PENDENTE',
    'APROVADO',
    'NEGADO',
    'AGUARDANDO_ESTOQUE',
    'ENTREGUE',
}

PEDIDO_STATUS_MANUAL = PEDIDO_STATUS_ALLOWED - {'ENTREGUE'}


def _quote_identifier(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _brand_label(value: str) -> str:
    return BRAND_LABELS.get(value, str(value or '').title())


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
    """Qualquer nível acima do básico (operação, assistência, avançado, liderança...) vê e gere todos os pedidos."""
    if profile.get('is_admin'):
        return True
    level = _normalize_level_token(profile.get('nivel'))
    return level not in {'', 'basico'}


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


def _require_subcomponentes_interact_json():
    profile, perms = get_profile_and_permissions()
    if user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'Subcomponentes', True):
        return None
    return jsonify({'ok': False, 'error': 'Sem permissão para alterar subcomponentes.'}), 403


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
                'qtd_entregue': 'INTEGER',
                'status': 'TEXT',
                'historico': 'TEXT',
                'solicitante_user': 'TEXT',
                'created_at': 'TEXT',
                'updated_at': 'TEXT',
                'updated_by': 'TEXT',
            },
        )

        _ensure_table(
            cur,
            TABELA_SUBPARTES_EXCLUSOES,
            {
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'modelo': 'TEXT',
                'marca': 'TEXT',
                'motivo': 'TEXT',
                'foto_arquivada': 'TEXT',
                'excluido_por': 'TEXT',
                'excluido_em': 'TEXT',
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
        'can_manage_subcomponentes': user_can_access(profile, _perms, 'sqe', 'Sub-Partes', 'Subcomponentes', True),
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

    where = ['UPPER(COALESCE(s.marca, "")) = UPPER(?)']
    params = [_brand_label(brand_key)]
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(s.part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_name, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(where)}"

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} s {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT s.part_number, s.part_name, s.sub_number, s.sub_name, s.modelo, s.marca,
                   COALESCE(e.qtd_estoque, 0) AS qtd_estoque, COALESCE(e.enderecos, 0) AS enderecos
            FROM {TABELA_SUBPARTES} s
            LEFT JOIN (
                SELECT UPPER(COALESCE(marca, '')) AS marca_key, UPPER(COALESCE(sub_number, '')) AS sub_key,
                       SUM(COALESCE(qtd, 0)) AS qtd_estoque, COUNT(1) AS enderecos
                FROM {TABELA_SUBPARTES_ESTOQUE}
                WHERE COALESCE(qtd, 0) > 0
                GROUP BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            ) e ON e.marca_key = UPPER(COALESCE(s.marca, '')) AND e.sub_key = UPPER(COALESCE(s.sub_number, ''))
            {where_sql}
            ORDER BY UPPER(COALESCE(s.sub_number, '')), UPPER(COALESCE(s.sub_name, ''))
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
            'qtd_estoque': _safe_int(row['qtd_estoque'], 0),
            'enderecos': _safe_int(row['enderecos'], 0),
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
            SELECT e.*, COALESCE(tot.saldo_sub, 0) AS saldo_sub, COALESCE(res.reservado, 0) AS reservado
            FROM (
                SELECT rowid AS estoque_id, part_number, part_name, sub_number, sub_name, modelo, marca, qtd, endereco, data_entrada
                FROM {TABELA_SUBPARTES_ESTOQUE}
                {where_sql}
                ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(endereco, ''))
                LIMIT ? OFFSET ?
            ) e
            LEFT JOIN (
                SELECT {_key_sql('part_number')} AS part_key, {_key_sql('sub_number')} AS sub_key, SUM(COALESCE(qtd, 0)) AS saldo_sub
                FROM {TABELA_SUBPARTES_ESTOQUE} WHERE COALESCE(qtd, 0) > 0 GROUP BY 1, 2
            ) tot ON tot.part_key = {_key_sql('e.part_number')} AND tot.sub_key = {_key_sql('e.sub_number')}
            {_reserva_join('e')}
            ORDER BY UPPER(COALESCE(e.sub_number, '')), UPPER(COALESCE(e.endereco, ''))
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'qtd_reservada_sub': _safe_int(row['reservado'], 0),
            'qtd_livre_sub': max(_safe_int(row['saldo_sub'], 0) - _safe_int(row['reservado'], 0), 0),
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


def _pedido_status_sql(column: str = 'status') -> str:
    return f"UPPER(COALESCE(NULLIF(TRIM({column}), ''), 'PENDENTE'))"


def _status_list_sql(statuses) -> str:
    return ', '.join(f"'{status}'" for status in sorted(statuses))


def _key_sql(column: str) -> str:
    return f"UPPER(TRIM(COALESCE({column}, '')))"


def _reserved_qty(cur, part_number: str, sub_number: str, exclude_pedido_id: int | None = None) -> int:
    """Quantidade ainda não entregue de pedidos que reservam saldo (chave: part number + sub number)."""
    params: list = [_normalize_text(part_number), _normalize_text(sub_number)]
    exclude_sql = ''
    if exclude_pedido_id:
        exclude_sql = 'AND rowid <> ?'
        params.append(int(exclude_pedido_id))
    cur.execute(
        f'''
        SELECT COALESCE(SUM(MAX(COALESCE(quantidade, 0) - COALESCE(qtd_entregue, 0), 0)), 0) AS reservado
        FROM {TABELA_SUBPARTES_PEDIDOS}
        WHERE {_key_sql('part_number')} = UPPER(TRIM(?)) AND {_key_sql('sub_number')} = UPPER(TRIM(?))
          AND {_pedido_status_sql()} IN ({_status_list_sql(PEDIDO_STATUS_RESERVA)}) {exclude_sql}
        ''',
        params,
    )
    return _safe_int(cur.fetchone()['reservado'], 0)


def _stock_qty(cur, part_number: str, sub_number: str) -> int:
    cur.execute(
        f'''
        SELECT COALESCE(SUM(COALESCE(qtd, 0)), 0) AS saldo FROM {TABELA_SUBPARTES_ESTOQUE}
        WHERE {_key_sql('part_number')} = UPPER(TRIM(?)) AND {_key_sql('sub_number')} = UPPER(TRIM(?)) AND COALESCE(qtd, 0) > 0
        ''',
        (_normalize_text(part_number), _normalize_text(sub_number)),
    )
    return _safe_int(cur.fetchone()['saldo'], 0)


def _reserva_join(alias: str, join_alias: str = 'res') -> str:
    """LEFT JOIN com a reserva por part number + sub number (colunas reservado e pedidos_reserva)."""
    return f'''
        LEFT JOIN (
            SELECT {_key_sql('part_number')} AS part_key, {_key_sql('sub_number')} AS sub_key,
                   SUM(MAX(COALESCE(quantidade, 0) - COALESCE(qtd_entregue, 0), 0)) AS reservado,
                   COUNT(1) AS pedidos_reserva
            FROM {TABELA_SUBPARTES_PEDIDOS}
            WHERE {_pedido_status_sql()} IN ({_status_list_sql(PEDIDO_STATUS_RESERVA)})
            GROUP BY 1, 2
        ) {join_alias} ON {join_alias}.part_key = {_key_sql(f'{alias}.part_number')}
                      AND {join_alias}.sub_key = {_key_sql(f'{alias}.sub_number')}
    '''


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
    pedido_id: int | None = None,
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
        pedido_id,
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
    colaborador = _session_colaborador_label()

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

    colaborador = _session_colaborador_label()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')  # leitura do saldo e baixa na mesma transação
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
        # Saída comum não pode consumir saldo reservado por pedidos (Pendente, Aguardando ou Aprovado).
        saldo_total = _stock_qty(cur, estoque_row['part_number'], estoque_row['sub_number'])
        reservado = _reserved_qty(cur, estoque_row['part_number'], estoque_row['sub_number'])
        livre = max(saldo_total - reservado, 0)
        if qtd > livre:
            return jsonify({
                'ok': False,
                'error': (f'Somente {livre} un. livres desta sub-parte: {reservado} un. estão reservadas para pedidos. '
                          'Atenda o pedido em SC - Gestão de Movimentação ou negue-o antes.'),
            }), 409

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

    limit = max(min(_safe_int(request.args.get('limit'), 100), 500), 1)
    offset = max(_safe_int(request.args.get('offset'), 0), 0)
    where_sql, params = _movimentacao_where(request.args)
    table = _quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)
    qtd_col = _quote_identifier('Qtd')
    tipo_col = _quote_identifier('Tipo')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) AS total,
                   COALESCE(SUM(CASE WHEN UPPER({tipo_col}) = 'ENTRADA' THEN COALESCE({qtd_col}, 0) ELSE 0 END), 0) AS entradas,
                   COALESCE(SUM(CASE WHEN UPPER({tipo_col}) <> 'ENTRADA' THEN COALESCE({qtd_col}, 0) ELSE 0 END), 0) AS saidas
            FROM {table} {where_sql}
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = _safe_int(summary_row['total'], 0)
        cur.execute(
            f'''
            SELECT {_movimentacao_select_columns()}
            FROM {table}
            {where_sql}
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [_movimentacao_item(row) for row in (rows or [])]
    labels = _colaborador_labels(item['colaborador'] for item in items)
    for item in items:
        item['colaborador_label'] = labels.get(item['colaborador'], item['colaborador'])

    return jsonify({
        'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset,
        'summary': {
            'movimentacoes': total,
            'qtd_entradas': _safe_int(summary_row['entradas'], 0),
            'qtd_saidas': _safe_int(summary_row['saidas'], 0),
        },
    })


def _movimentacao_date_expr() -> str:
    data_col = _quote_identifier('Data')
    return (
        f"CASE "
        f"WHEN COALESCE({data_col}, '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' THEN substr({data_col}, 1, 10) "
        f"WHEN COALESCE({data_col}, '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
        f"THEN substr({data_col}, 7, 4) || '-' || substr({data_col}, 4, 2) || '-' || substr({data_col}, 1, 2) "
        f"ELSE '' END"
    )


def _movimentacao_where(args) -> tuple[str, list]:
    """Busca livre, tipo (entrada/saída) e período (YYYY-MM-DD, data local da movimentação)."""
    where: list[str] = []
    params: list = []
    q = _normalize_text(args.get('q'))
    if q:
        like = f'%{q}%'
        columns = ('Part_Number', 'Part_Name', 'Sub_Number', 'Sub_Name', 'Origem', 'Motivo', 'Endereço', 'Colaborador')
        where.append('(' + ' OR '.join(f'UPPER(COALESCE({_quote_identifier(col)}, "")) LIKE UPPER(?)' for col in columns) + ')')
        params.extend([like] * len(columns))
    tipo = _normalize_level_token(args.get('tipo'))
    if tipo == 'entrada':
        where.append(f"UPPER({_quote_identifier('Tipo')}) = 'ENTRADA'")
    elif tipo == 'saida':
        where.append(f"UPPER({_quote_identifier('Tipo')}) <> 'ENTRADA'")
    for key, operator in (('data_inicial', '>='), ('data_final', '<=')):
        value = _normalize_text(args.get(key))
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            where.append(f'{_movimentacao_date_expr()} {operator} ?')
            params.append(value)
    return (f"WHERE {' AND '.join(where)}" if where else ''), params


def _movimentacao_select_columns() -> str:
    columns = (('rowid', 'id'), ('Tipo', 'tipo'), ('Part_Number', 'part_number'), ('Part_Name', 'part_name'),
               ('Sub_Number', 'sub_number'), ('Sub_Name', 'sub_name'), ('Data', 'data'), ('Endereço', 'endereco'),
               ('Motivo', 'motivo'), ('Origem', 'origem'), ('Qtd', 'qtd'), ('Colaborador', 'colaborador'),
               ('Pedido_ID', 'pedido_id'))
    return ', '.join(f'{"rowid" if col == "rowid" else _quote_identifier(col)} AS {alias}' for col, alias in columns)


def _movimentacao_item(row) -> dict:
    return {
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
        'pedido_id': _safe_int(row['pedido_id'], 0) or None,
    }


def _colaborador_labels(values) -> dict[str, str]:
    """Matrícula -> 'matrícula - nome' para exibição; sem cadastro, a tela mostra o valor gravado."""
    originals = {_normalize_text(value) for value in values if _normalize_text(value).isdigit()}
    try:
        from app.routes.usuarios.bd_usuarios import get_colaborador_labels

        labels = get_colaborador_labels(originals)
    except Exception:
        return {}
    # A matrícula pode estar gravada com zeros à esquerda ('0118892'); o cadastro guarda o número.
    return {value: labels[str(int(value))] for value in originals if str(int(value)) in labels}


@bp.get('/sqe/sub-partes/movimentacoes/historico/exportar')
@login_required
def sq_subpartes_movimentacoes_historico_exportar():
    """Histórico completo do filtro atual (sem paginação), para nível acima de básico."""
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode acessar histórico.'}), 403
    where_sql, params = _movimentacao_where(request.args)
    conn = _get_conn()
    try:
        rows = conn.execute(
            f'''
            SELECT {_movimentacao_select_columns()}
            FROM {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)}
            {where_sql}
            ORDER BY rowid DESC
            ''',
            params,
        ).fetchall() or []
    finally:
        conn.close()

    items = [_movimentacao_item(row) for row in rows]
    labels = _colaborador_labels(item['colaborador'] for item in items)

    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = 'Movimentações'
    headers = ['Data', 'Tipo', 'Part Number', 'Part Name', 'Sub Number', 'Sub Name', 'Qtd', 'Endereço', 'Origem', 'Motivo', 'Pedido', 'Colaborador']
    ws.append(headers)
    for item in items:
        ws.append([
            _xlsx_datetime(item['data']), _xlsx_text(item['tipo']), _xlsx_text(item['part_number']),
            _xlsx_text(item['part_name']), _xlsx_text(item['sub_number']), _xlsx_text(item['sub_name']),
            item['qtd'], _xlsx_text(item['endereco']), _xlsx_text(item['origem']), _xlsx_text(item['motivo']),
            item['pedido_id'], _xlsx_text(labels.get(item['colaborador'], item['colaborador'])),
        ])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for cell in ws['A'][1:]:
        cell.number_format = 'DD/MM/YYYY HH:MM'
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = ws.dimensions
    for column, width in zip('ABCDEFGHIJKL', (17, 9, 18, 30, 20, 30, 8, 14, 22, 12, 9, 30)):
        ws.column_dimensions[column].width = width

    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = f"movimentacoes_subpartes_{brasilia_timestamp()[:10].replace('-', '')}.xlsx"
    return send_file(stream, as_attachment=True, download_name=filename,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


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
    part_number_filter = _safe_token(request.args.get('part_number'))
    limit = max(min(_safe_int(request.args.get('limit'), 200), 1000), 1)
    offset = max(_safe_int(request.args.get('offset'), 0), 0)

    where = []
    params = []
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(s.part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.modelo, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.marca, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like, like, like])
    if marca_filter:
        where.append('UPPER(COALESCE(s.marca, "")) = UPPER(?)')
        params.append(marca_filter)
    if modelo_filter and _normalize_text(request.args.get('modelo_exato')) == '1':
        where.append('UPPER(TRIM(COALESCE(s.modelo, ""))) = UPPER(?)')
        params.append(modelo_filter)
    elif modelo_filter:
        where.append('UPPER(COALESCE(s.modelo, "")) LIKE UPPER(?)')
        params.append(f'%{modelo_filter}%')
    if part_number_filter:
        # Cadastro: sub-partes já existentes da peça escolhida (part_number gravado via _safe_token).
        where.append('UPPER(TRIM(COALESCE(s.part_number, ""))) = UPPER(?)')
        params.append(part_number_filter)
    where_sql = f"WHERE {' AND '.join(where)}" if where else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} s {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        # Saldo atual somado por marca + sub number (mesma chave das movimentações).
        cur.execute(
            f'''
            SELECT s.rowid as row_id, s.part_number, s.part_name, s.sub_number, s.sub_name, s.modelo, s.marca,
                   COALESCE(e.qtd_estoque, 0) AS qtd_estoque
            FROM {TABELA_SUBPARTES} s
            LEFT JOIN (
                SELECT UPPER(COALESCE(marca, '')) AS marca_key,
                       UPPER(COALESCE(sub_number, '')) AS sub_key,
                       SUM(COALESCE(qtd, 0)) AS qtd_estoque
                FROM {TABELA_SUBPARTES_ESTOQUE}
                GROUP BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            ) e ON e.marca_key = UPPER(COALESCE(s.marca, '')) AND e.sub_key = UPPER(COALESCE(s.sub_number, ''))
            {where_sql}
            ORDER BY UPPER(COALESCE(s.sub_number, '')), UPPER(COALESCE(s.part_number, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
        facets = _subpartes_facets(cur, TABELA_SUBPARTES, marca_filter)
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
            'qtd_estoque': _safe_int(row['qtd_estoque'], 0),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]
    return jsonify({'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset, 'facets': facets})


def _subpartes_facets(cur, table_name: str, marca_filter: str = '', only_positive: bool = False) -> dict:
    """Marcas e modelos distintos para os filtros; modelos restritos à marca escolhida."""
    base_where = 'COALESCE(qtd, 0) > 0' if only_positive else '1 = 1'
    cur.execute(
        f'''
        SELECT DISTINCT TRIM(marca) AS value FROM {table_name}
        WHERE {base_where} AND TRIM(COALESCE(marca, '')) <> ''
        ORDER BY UPPER(TRIM(marca))
        '''
    )
    marcas = [_normalize_text(row['value']) for row in (cur.fetchall() or [])]
    params: list = []
    marca_sql = ''
    if marca_filter:
        marca_sql = 'AND UPPER(TRIM(COALESCE(marca, ""))) = UPPER(?)'
        params.append(marca_filter)
    cur.execute(
        f'''
        SELECT DISTINCT TRIM(modelo) AS value FROM {table_name}
        WHERE {base_where} AND TRIM(COALESCE(modelo, '')) <> '' {marca_sql}
        ORDER BY UPPER(TRIM(modelo))
        ''',
        params,
    )
    modelos = [_normalize_text(row['value']) for row in (cur.fetchall() or [])]
    return {'marcas': marcas, 'modelos': modelos}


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


def _archive_component_photo(brand_key: str, sub_number: str) -> str:
    """Move a foto do Sub Number para _excluidos/<Marca>/ (não apaga). Retorna o novo caminho ou ''."""
    photo = _resolve_component_photo_path(brand_key, sub_number)
    if photo is None:
        return ''
    brand_dir = (PHOTO_BASE_DIR / BRAND_LABELS.get(brand_key, brand_key.title())).resolve()
    photo = photo.resolve()
    # Só a foto exata deste Sub Number, dentro da pasta da marca.
    if photo.parent != brand_dir or photo.stem.upper() != _safe_file_stem(sub_number).upper():
        return ''
    target_dir = PHOTO_BASE_DIR / '_excluidos' / brand_dir.name
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = brasilia_timestamp().replace('-', '').replace(':', '').replace(' ', 'T')
    target = target_dir / f'{photo.stem}_{stamp}{photo.suffix}'
    photo.replace(target)
    return str(target)


@bp.post('/sqe/sub-partes/subcomponentes/<int:row_id>/editar')
@login_required
def sq_subpartes_subcomponentes_editar(row_id: int):
    denied = _require_subcomponentes_interact_json()
    if denied is not None:
        return denied
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get('sub_name'), str):
        return jsonify({'ok': False, 'error': 'Informe o nome do subcomponente.'}), 400
    name = _normalize_text(payload['sub_name'])
    number = _normalize_text(payload.get('sub_number'))
    if not name or len(name) > 200 or not number:
        return jsonify({'ok': False, 'error': 'Informe o Sub Number e um nome de 1 a 200 caracteres.'}), 400
    ensure_bd_subpartes_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        row = cur.execute(f'SELECT sub_number, marca FROM {TABELA_SUBPARTES} WHERE rowid = ?', (row_id,)).fetchone()
        if not row or _normalize_text(row['sub_number']).upper() != number.upper():
            return jsonify({'ok': False, 'error': 'Subcomponente não encontrado. Atualize a lista.'}), 404
        cur.execute(f'UPDATE {TABELA_SUBPARTES} SET sub_name = ? WHERE rowid = ?', (name, row_id))
        # Atualiza o nome no saldo atual, preservando os nomes registrados no histórico.
        cur.execute(
            f'UPDATE {TABELA_SUBPARTES_ESTOQUE} SET sub_name = ? '
            'WHERE UPPER(COALESCE(marca, \'\')) = UPPER(COALESCE(?, \'\')) '
            'AND UPPER(COALESCE(sub_number, \'\')) = UPPER(COALESCE(?, \'\'))',
            (name, row['marca'], row['sub_number']),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': 'Nome do subcomponente atualizado.', 'sub_name': name})


def _catalog_stock_qty(cur, row):
    # Mesma chave e soma do catálogo: marca + sub_number, inclusive saldos negativos.
    return cur.execute(
        f'SELECT COALESCE(SUM(COALESCE(qtd, 0)), 0) FROM {TABELA_SUBPARTES_ESTOQUE} '
        'WHERE UPPER(COALESCE(marca, \'\')) = UPPER(COALESCE(?, \'\')) '
        'AND UPPER(COALESCE(sub_number, \'\')) = UPPER(COALESCE(?, \'\'))',
        (row['marca'], row['sub_number']),
    ).fetchone()[0]


@bp.post('/sqe/sub-partes/subcomponentes/<int:row_id>/excluir')
@login_required
def sq_subpartes_subcomponentes_excluir(row_id: int):
    """Exclui uma sub-parte do cadastro com permissão de interação.

    Bloqueia se houver saldo em estoque ou pedido que reserva saldo. Movimentações e pedidos finalizados
    permanecem como histórico; a foto é arquivada e a exclusão fica registrada em bd_subpartes_exclusoes.
    """
    denied = _require_subcomponentes_interact_json()
    if denied is not None:
        return denied
    ensure_bd_subpartes_tables()
    payload = request.get_json(silent=True) or {}
    sub_number = _normalize_text(payload.get('sub_number'))
    motivo = _normalize_text(payload.get('motivo'))[:300]
    if not sub_number:
        return jsonify({'ok': False, 'error': 'Sub Number não informado.'}), 400

    conn = _get_conn()
    archived = ''
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        row = cur.execute(
            f'SELECT rowid AS row_id, part_number, part_name, sub_number, sub_name, modelo, marca FROM {TABELA_SUBPARTES} WHERE rowid = ?',
            (row_id,),
        ).fetchone()
        # O rowid precisa continuar sendo o mesmo Sub Number que a tela mostrou.
        if not row or _normalize_text(row['sub_number']).upper() != sub_number.upper():
            return jsonify({'ok': False, 'error': 'Sub-parte não encontrada (a lista pode estar desatualizada). Atualize a página.'}), 404

        saldo = _catalog_stock_qty(cur, row)
        if saldo != 0:
            return jsonify({'ok': False, 'error': f"{row['sub_number']} tem saldo de {saldo} un. em estoque. O estoque deve ser 0 para excluir."}), 409
        reservado = _reserved_qty(cur, row['part_number'], row['sub_number'])
        if reservado > 0:
            return jsonify({'ok': False, 'error': f"{row['sub_number']} tem pedidos em aberto ({reservado} un. reservadas). Negue ou entregue os pedidos antes de excluir."}), 409

        cur.execute(f'DELETE FROM {TABELA_SUBPARTES} WHERE rowid = ?', (row_id,))
        # Sem outra linha com o mesmo Sub Number e marca, a foto deixa de pertencer a um cadastro ativo.
        still_used = cur.execute(
            f'SELECT 1 FROM {TABELA_SUBPARTES} WHERE UPPER(TRIM(sub_number)) = UPPER(TRIM(?)) AND UPPER(TRIM(marca)) = UPPER(TRIM(?)) LIMIT 1',
            (row['sub_number'], row['marca']),
        ).fetchone()
        brand_key = _brand_key_from_any(row['marca'])
        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES_EXCLUSOES}
            (part_number, part_name, sub_number, sub_name, modelo, marca, motivo, foto_arquivada, excluido_por, excluido_em)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (row['part_number'], row['part_name'], row['sub_number'], row['sub_name'], row['modelo'], row['marca'],
             motivo, '', _session_colaborador_label(), brasilia_timestamp()),
        )
        audit_id = cur.lastrowid
        conn.commit()
        # Só depois da exclusão gravada: arquiva a foto e anota o destino na auditoria.
        if not still_used and brand_key:
            try:
                archived = _archive_component_photo(brand_key, _normalize_text(row['sub_number']))
            except OSError:
                archived = ''  # foto presa por outro processo: fica onde está
            if archived:
                conn.execute(f'UPDATE {TABELA_SUBPARTES_EXCLUSOES} SET foto_arquivada = ? WHERE rowid = ?', (archived, audit_id))
                conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'message': f"Sub-parte {row['sub_number']} excluída do cadastro.", 'foto_arquivada': bool(archived)})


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
        cur.execute('BEGIN IMMEDIATE')
        rows = cur.execute(f'SELECT part_number, sub_number, marca FROM {TABELA_SUBPARTES}').fetchall()
        for row in rows:
            if _catalog_stock_qty(cur, row) != 0 or _reserved_qty(cur, row['part_number'], row['sub_number']) > 0:
                return jsonify({'ok': False, 'error': 'O catálogo possui componentes com estoque diferente de 0 ou pedidos em aberto. Nenhum registro foi excluído.'}), 409
        cur.execute(f'DELETE FROM {TABELA_SUBPARTES}')
        deleted = int(cur.rowcount or 0)
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'message': f'Tabela limpa com sucesso. {deleted} registro(s) removido(s).'})


@bp.get('/sqe/sub-partes/movimentacoes')
@login_required
def sq_subpartes_movimentacoes():
    """Endereço antigo (página única com abas): redireciona para a página SC equivalente."""
    targets = {
        'saida': 'main.sq_subpartes_sc_saida',
        'historico': 'main.sq_subpartes_sc_historico',
        'gestao': 'main.sq_subpartes_sc_gestao',
    }
    return redirect(url_for(targets.get(_normalize_text(request.args.get('aba')).lower(), 'main.sq_subpartes_sc_entradas')))


def _sc_page(mode: str, title: str, blocked_for_basic: bool):
    context = _context(title)
    blocked = blocked_for_basic and context.get('is_basic_user')
    return render_template(
        'sqe/subpartes/sc_movimentacao.html', **context, sc_mode=mode, sc_title=title,
        sc_blocked=bool(blocked),
    )


@bp.get('/sqe/sub-partes/sc/entradas')
@login_required
def sq_subpartes_sc_entradas():
    return _sc_page('entrada', 'SC - Entradas', blocked_for_basic=False)


@bp.get('/sqe/sub-partes/sc/saida')
@login_required
def sq_subpartes_sc_saida():
    return _sc_page('saida', 'SC - Saída', blocked_for_basic=True)


@bp.get('/sqe/sub-partes/sc/historico')
@login_required
def sq_subpartes_sc_historico():
    return _sc_page('historico', 'SC - Histórico de Movimentação', blocked_for_basic=True)


@bp.get('/sqe/sub-partes/sc/gestao')
@login_required
def sq_subpartes_sc_gestao():
    return _sc_page('gestao', 'SC - Gestão de Movimentação', blocked_for_basic=True)


def _iso_date(value: object, default: str) -> str:
    text = _normalize_text(value)
    return text if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text) else default


@bp.get('/sqe/sub-partes/sc/gestao/data')
@login_required
def sq_subpartes_sc_gestao_data():
    """Saldo x movimentos por sub-parte: reserva, período, conciliação e alertas (parado / crítico)."""
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode acessar a gestão de movimentação.'}), 403
    from datetime import date, datetime, timedelta

    hoje = datetime.strptime(brasilia_timestamp()[:10], '%Y-%m-%d').date()
    data_fim = _iso_date(request.args.get('data_final'), hoje.isoformat())
    data_ini = _iso_date(request.args.get('data_inicial'), (hoje - timedelta(days=29)).isoformat())
    if data_ini > data_fim:
        data_ini, data_fim = data_fim, data_ini
    dias_parado = max(min(_safe_int(request.args.get('dias_parado'), 60), 3650), 1)
    limite_parado = (hoje - timedelta(days=dias_parado)).isoformat()

    mov = _quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)
    pn, sn, tipo, qtd, motivo = (_quote_identifier(col) for col in ('Part_Number', 'Sub_Number', 'Tipo', 'Qtd', 'Motivo'))
    data_expr = _movimentacao_date_expr()
    reserva = _status_list_sql(PEDIDO_STATUS_RESERVA)
    sql = f'''
        WITH keys AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk FROM {TABELA_SUBPARTES_ESTOQUE} WHERE COALESCE(qtd, 0) > 0
            UNION SELECT {_key_sql(pn)}, {_key_sql(sn)} FROM {mov}
            UNION SELECT {_key_sql('part_number')}, {_key_sql('sub_number')} FROM {TABELA_SUBPARTES_PEDIDOS}
                  WHERE {_pedido_status_sql()} IN ({reserva})
        ),
        est AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk, SUM(COALESCE(qtd, 0)) AS saldo,
                   COUNT(1) AS enderecos, MAX(marca) AS marca, MAX(modelo) AS modelo, MAX(part_name) AS part_name,
                   MAX(sub_name) AS sub_name
            FROM {TABELA_SUBPARTES_ESTOQUE} WHERE COALESCE(qtd, 0) > 0 GROUP BY 1, 2
        ),
        res AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk,
                   SUM(MAX(COALESCE(quantidade, 0) - COALESCE(qtd_entregue, 0), 0)) AS reservado, COUNT(1) AS pedidos
            FROM {TABELA_SUBPARTES_PEDIDOS} WHERE {_pedido_status_sql()} IN ({reserva}) GROUP BY 1, 2
        ),
        mov_all AS (
            SELECT {_key_sql(pn)} AS pk, {_key_sql(sn)} AS sk,
                   SUM(CASE WHEN UPPER({tipo}) = 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS ent_total,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_total,
                   MAX({data_expr}) AS ultima, MAX({_quote_identifier('Part_Name')}) AS part_name,
                   MAX({_quote_identifier('Sub_Name')}) AS sub_name
            FROM {mov} GROUP BY 1, 2
        ),
        mov_per AS (
            SELECT {_key_sql(pn)} AS pk, {_key_sql(sn)} AS sk,
                   SUM(CASE WHEN UPPER({tipo}) = 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS ent_p,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_p,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' AND UPPER({motivo}) = 'REPARO' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_reparo,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' AND UPPER({motivo}) = 'DESCARTE' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_descarte,
                   SUM(CASE WHEN UPPER({tipo}) <> 'ENTRADA' AND UPPER({motivo}) = 'ENTREGA' THEN COALESCE({qtd}, 0) ELSE 0 END) AS sai_entrega
            FROM {mov} WHERE {data_expr} BETWEEN ? AND ? GROUP BY 1, 2
        ),
        cat AS (
            SELECT {_key_sql('part_number')} AS pk, {_key_sql('sub_number')} AS sk, MAX(part_name) AS part_name,
                   MAX(sub_name) AS sub_name, MAX(modelo) AS modelo, MAX(marca) AS marca
            FROM {TABELA_SUBPARTES} GROUP BY 1, 2
        )
        SELECT k.pk AS part_number, k.sk AS sub_number,
               COALESCE(cat.sub_name, est.sub_name, ma.sub_name, '') AS sub_name,
               COALESCE(cat.part_name, est.part_name, ma.part_name, '') AS part_name,
               COALESCE(cat.modelo, est.modelo, '') AS modelo, COALESCE(cat.marca, est.marca, '') AS marca,
               COALESCE(est.saldo, 0) AS saldo, COALESCE(est.enderecos, 0) AS enderecos,
               COALESCE(res.reservado, 0) AS reservado, COALESCE(res.pedidos, 0) AS pedidos,
               COALESCE(ma.ent_total, 0) AS ent_total, COALESCE(ma.sai_total, 0) AS sai_total, COALESCE(ma.ultima, '') AS ultima,
               COALESCE(mp.ent_p, 0) AS ent_p, COALESCE(mp.sai_p, 0) AS sai_p, COALESCE(mp.sai_reparo, 0) AS sai_reparo,
               COALESCE(mp.sai_descarte, 0) AS sai_descarte, COALESCE(mp.sai_entrega, 0) AS sai_entrega
        FROM keys k
        LEFT JOIN est ON est.pk = k.pk AND est.sk = k.sk
        LEFT JOIN res ON res.pk = k.pk AND res.sk = k.sk
        LEFT JOIN mov_all ma ON ma.pk = k.pk AND ma.sk = k.sk
        LEFT JOIN mov_per mp ON mp.pk = k.pk AND mp.sk = k.sk
        LEFT JOIN cat ON cat.pk = k.pk AND cat.sk = k.sk
        WHERE k.sk <> ''
    '''
    conn = _get_conn()
    try:
        cur = conn.cursor()
        rows = cur.execute(sql, (data_ini, data_fim)).fetchall() or []
        pedidos_fila = cur.execute(
            f'''SELECT COUNT(1) AS total FROM {TABELA_SUBPARTES_PEDIDOS}
                WHERE {_pedido_status_sql()} = 'APROVADO' AND COALESCE(quantidade, 0) > COALESCE(qtd_entregue, 0)'''
        ).fetchone()['total']
    finally:
        conn.close()

    marca_filter = _normalize_text(request.args.get('marca')).upper()
    query = _normalize_text(request.args.get('q')).upper()
    alerta = _normalize_text(request.args.get('alerta')).lower()
    items = []
    for row in rows:
        saldo = _safe_int(row['saldo'], 0)
        reservado = _safe_int(row['reservado'], 0)
        ultima = _normalize_text(row['ultima'])
        diferenca = saldo - (_safe_int(row['ent_total'], 0) - _safe_int(row['sai_total'], 0))
        dias_sem_mov = (hoje - date.fromisoformat(ultima)).days if re.fullmatch(r'\d{4}-\d{2}-\d{2}', ultima) else None
        item = {
            'part_number': _normalize_text(row['part_number']), 'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']), 'part_name': _normalize_text(row['part_name']),
            'modelo': _normalize_text(row['modelo']), 'marca': _normalize_text(row['marca']),
            'saldo': saldo, 'enderecos': _safe_int(row['enderecos'], 0), 'reservado': reservado,
            'disponivel': max(saldo - reservado, 0), 'pedidos': _safe_int(row['pedidos'], 0),
            'entradas_total': _safe_int(row['ent_total'], 0), 'saidas_total': _safe_int(row['sai_total'], 0),
            'entradas_periodo': _safe_int(row['ent_p'], 0), 'saidas_periodo': _safe_int(row['sai_p'], 0),
            'saidas_reparo': _safe_int(row['sai_reparo'], 0), 'saidas_descarte': _safe_int(row['sai_descarte'], 0),
            'saidas_entrega': _safe_int(row['sai_entrega'], 0),
            'ultima_movimentacao': ultima, 'dias_sem_movimento': dias_sem_mov,
            'diferenca': diferenca,
            'alerta_divergencia': diferenca != 0,
            'alerta_parado': saldo > 0 and (not ultima or ultima < limite_parado),
            'alerta_critico': reservado > saldo,
        }
        item['foto_url'] = _component_photo_url(item['marca'], item['sub_number'])
        if marca_filter and item['marca'].upper() != marca_filter:
            continue
        if query and query not in ' '.join((item['part_number'], item['sub_number'], item['sub_name'], item['part_name'], item['modelo'])).upper():
            continue
        flags = {'divergencia': item['alerta_divergencia'], 'parado': item['alerta_parado'], 'critico': item['alerta_critico']}
        if alerta == 'qualquer' and not any(flags.values()):
            continue
        if alerta in flags and not flags[alerta]:
            continue
        items.append(item)

    summary = {
        'itens': len(items),
        'saldo': sum(item['saldo'] for item in items),
        'reservado': sum(item['reservado'] for item in items),
        'disponivel': sum(item['disponivel'] for item in items),
        'entradas_periodo': sum(item['entradas_periodo'] for item in items),
        'saidas_periodo': sum(item['saidas_periodo'] for item in items),
        'divergencias': sum(1 for item in items if item['alerta_divergencia']),
        'parados': sum(1 for item in items if item['alerta_parado']),
        'criticos': sum(1 for item in items if item['alerta_critico']),
        'pedidos_aguardando_retirada': _safe_int(pedidos_fila, 0),
    }
    sort = _normalize_text(request.args.get('sort')) or 'alerta'
    sorters = {
        'alerta': lambda item: (not item['alerta_critico'], not item['alerta_divergencia'], not item['alerta_parado'], -item['saldo'], item['sub_number']),
        'saldo_desc': lambda item: (-item['saldo'], item['sub_number']),
        'saidas_desc': lambda item: (-item['saidas_periodo'], item['sub_number']),
        'parado_desc': lambda item: (-(item['dias_sem_movimento'] if item['dias_sem_movimento'] is not None else 10**6) if item['saldo'] else 0, item['sub_number']),
        'sub': lambda item: item['sub_number'],
    }
    items.sort(key=sorters.get(sort, sorters['alerta']))
    page = max(_safe_int(request.args.get('page'), 1), 1)
    per_page = max(min(_safe_int(request.args.get('per_page'), 25), 200), 1)
    total = len(items)
    marcas = sorted({_normalize_text(row['marca']) for row in rows if _normalize_text(row['marca'])}, key=str.upper)
    return jsonify({
        'ok': True, 'items': items[(page - 1) * per_page: page * per_page], 'total': total, 'page': page,
        'per_page': per_page, 'total_pages': max(1, -(-total // per_page)), 'summary': summary,
        'periodo': {'data_inicial': data_ini, 'data_final': data_fim}, 'dias_parado': dias_parado,
        'facets': {'marcas': marcas},
    })


@bp.get('/sqe/sub-partes/sc/gestao/pedidos')
@login_required
def sq_subpartes_sc_gestao_pedidos():
    """Pedidos aprovados com quantidade a entregar e os endereços com saldo da sub-parte."""
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode atender pedidos.'}), 403
    conn = _get_conn()
    try:
        cur = conn.cursor()
        pedidos = cur.execute(
            f'''
            SELECT rowid AS pedido_id, {_quote_identifier('Colaborador')} AS colaborador, part_number, part_name,
                   sub_number, sub_name, COALESCE(quantidade, 0) AS quantidade, COALESCE(qtd_entregue, 0) AS qtd_entregue,
                   created_at, updated_at, historico
            FROM {TABELA_SUBPARTES_PEDIDOS}
            WHERE {_pedido_status_sql()} = 'APROVADO' AND COALESCE(quantidade, 0) > COALESCE(qtd_entregue, 0)
            ORDER BY rowid
            '''
        ).fetchall() or []
        enderecos: dict[tuple[str, str], list[dict]] = {}
        for row in pedidos:
            key = (_normalize_text(row['part_number']).upper(), _normalize_text(row['sub_number']).upper())
            if key in enderecos:
                continue
            enderecos[key] = [
                {'estoque_id': _safe_int(est['estoque_id'], 0), 'endereco': _normalize_text(est['endereco']),
                 'qtd': _safe_int(est['qtd'], 0), 'data_entrada': _normalize_text(est['data_entrada']),
                 'marca': _normalize_text(est['marca'])}
                for est in cur.execute(
                    f'''
                    SELECT rowid AS estoque_id, endereco, COALESCE(qtd, 0) AS qtd, data_entrada, marca
                    FROM {TABELA_SUBPARTES_ESTOQUE}
                    WHERE {_key_sql('part_number')} = ? AND {_key_sql('sub_number')} = ? AND COALESCE(qtd, 0) > 0
                    ORDER BY COALESCE(data_entrada, ''), UPPER(COALESCE(endereco, ''))
                    ''',
                    key,
                ).fetchall() or []
            ]
    finally:
        conn.close()

    items = []
    for row in pedidos:
        key = (_normalize_text(row['part_number']).upper(), _normalize_text(row['sub_number']).upper())
        addresses = enderecos.get(key, [])
        items.append({
            'pedido_id': _safe_int(row['pedido_id'], 0), 'colaborador': _normalize_text(row['colaborador']),
            'part_number': _normalize_text(row['part_number']), 'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']), 'sub_name': _normalize_text(row['sub_name']),
            'quantidade': _safe_int(row['quantidade'], 0), 'qtd_entregue': _safe_int(row['qtd_entregue'], 0),
            'qtd_a_entregar': _safe_int(row['quantidade'], 0) - _safe_int(row['qtd_entregue'], 0),
            'created_at': _normalize_text(row['created_at']), 'updated_at': _normalize_text(row['updated_at']),
            'historico': _normalize_text(row['historico']),
            'saldo_atual': sum(addr['qtd'] for addr in addresses), 'enderecos': addresses,
            'foto_url': _component_photo_url(addresses[0]['marca'] if addresses else '', _normalize_text(row['sub_number'])),
        })
    return jsonify({'ok': True, 'items': items, 'total': len(items)})


@bp.post('/sqe/sub-partes/sc/gestao/pedidos/<int:pedido_id>/atender')
@login_required
def sq_subpartes_sc_gestao_atender(pedido_id: int):
    """Saída vinculada ao pedido aprovado: baixa o endereço, registra a entrega e libera a reserva."""
    ensure_bd_subpartes_tables()
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode atender pedidos.'}), 403
    payload = request.get_json(silent=True) or {}
    estoque_id = _safe_int(payload.get('estoque_id'), 0)
    qtd = _safe_int(payload.get('qtd'), 0)
    if estoque_id <= 0:
        return jsonify({'ok': False, 'error': 'Escolha o endereço de onde a peça vai sair.'}), 400
    if qtd <= 0:
        return jsonify({'ok': False, 'error': 'Quantidade deve ser maior que zero.'}), 400

    colaborador = _session_colaborador_label()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        pedido = cur.execute(
            f'''
            SELECT rowid AS pedido_id, part_number, part_name, sub_number, sub_name, COALESCE(quantidade, 0) AS quantidade,
                   COALESCE(qtd_entregue, 0) AS qtd_entregue, {_pedido_status_sql()} AS status, historico
            FROM {TABELA_SUBPARTES_PEDIDOS} WHERE rowid = ? LIMIT 1
            ''',
            (pedido_id,),
        ).fetchone()
        if not pedido:
            return jsonify({'ok': False, 'error': 'Pedido não encontrado.'}), 404
        if pedido['status'] != 'APROVADO':
            return jsonify({'ok': False, 'error': f"Só pedidos aprovados podem ser atendidos (pedido #{pedido_id} está {pedido['status']})."}), 409
        a_entregar = _safe_int(pedido['quantidade'], 0) - _safe_int(pedido['qtd_entregue'], 0)
        if qtd > a_entregar:
            return jsonify({'ok': False, 'error': f'Faltam entregar {a_entregar} un. neste pedido.'}), 400
        estoque = cur.execute(
            f'''
            SELECT rowid AS estoque_id, part_number, part_name, sub_number, sub_name, COALESCE(qtd, 0) AS qtd, endereco
            FROM {TABELA_SUBPARTES_ESTOQUE} WHERE rowid = ? LIMIT 1
            ''',
            (estoque_id,),
        ).fetchone()
        same_item = estoque and (
            _normalize_text(estoque['part_number']).upper() == _normalize_text(pedido['part_number']).upper()
            and _normalize_text(estoque['sub_number']).upper() == _normalize_text(pedido['sub_number']).upper()
        )
        if not same_item:
            return jsonify({'ok': False, 'error': 'O endereço escolhido não tem esta sub-parte.'}), 409
        if qtd > _safe_int(estoque['qtd'], 0):
            return jsonify({'ok': False, 'error': f"O endereço {estoque['endereco']} tem só {estoque['qtd']} un."}), 409

        restante = _safe_int(estoque['qtd'], 0) - qtd
        if restante > 0:
            cur.execute(f'UPDATE {TABELA_SUBPARTES_ESTOQUE} SET qtd = ? WHERE rowid = ?', (restante, estoque_id))
        else:
            cur.execute(f'DELETE FROM {TABELA_SUBPARTES_ESTOQUE} WHERE rowid = ?', (estoque_id,))
        _insert_movimentacao(
            cur, tipo='Saída', part_number=_normalize_text(estoque['part_number']), part_name=_normalize_text(estoque['part_name']),
            sub_number=_normalize_text(estoque['sub_number']), sub_name=_normalize_text(estoque['sub_name']),
            endereco=_normalize_text(estoque['endereco']), motivo='Entrega', origem=f'Pedido #{pedido_id}',
            qtd=qtd, colaborador=colaborador, pedido_id=pedido_id,
        )
        entregue = _safe_int(pedido['qtd_entregue'], 0) + qtd
        concluido = entregue >= _safe_int(pedido['quantidade'], 0)
        history = _pedido_history_append(_normalize_text(pedido['historico']), colaborador,
                                         f"Entrega de {qtd} un. (endereço {_normalize_text(estoque['endereco'])})",
                                         'pedido entregue' if concluido else f'faltam {a_entregar - qtd} un.')
        cur.execute(
            f'''
            UPDATE {TABELA_SUBPARTES_PEDIDOS}
            SET qtd_entregue = ?, status = ?, historico = ?, updated_at = ?, updated_by = ?
            WHERE rowid = ?
            ''',
            (entregue, 'ENTREGUE' if concluido else 'APROVADO', history, brasilia_timestamp(), colaborador, pedido_id),
        )
        conn.commit()
    finally:
        conn.close()

    message = (f'Pedido #{pedido_id} entregue.' if concluido
               else f'Entrega parcial registrada no pedido #{pedido_id}: faltam {a_entregar - qtd} un.')
    return jsonify({'ok': True, 'message': message, 'concluido': concluido, 'qtd_a_entregar': a_entregar - qtd})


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


ESTOQUE_GROUP_COLUMNS = 'part_number, part_name, sub_number, sub_name, modelo, marca'
ESTOQUE_SORTS = {
    'marca': "UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))",
    'qtd_desc': "qtd_total DESC, UPPER(COALESCE(sub_number, ''))",
    'entrada_desc': "ultima_entrada DESC, UPPER(COALESCE(sub_number, ''))",
    'entrada_asc': "ultima_entrada ASC, UPPER(COALESCE(sub_number, ''))",
}


def _subpartes_estoque_where(args) -> tuple[str, list]:
    """Filtros do estoque; sempre somente endereços com saldo positivo."""
    where = ['COALESCE(qtd, 0) > 0']
    params: list = []
    q = _normalize_text(args.get('q'))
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
    marca = _normalize_text(args.get('marca'))
    if marca:
        where.append('UPPER(TRIM(COALESCE(marca, ""))) = UPPER(?)')
        params.append(marca)
    modelo = _normalize_text(args.get('modelo'))
    if modelo:
        where.append('UPPER(TRIM(COALESCE(modelo, ""))) = UPPER(?)')
        params.append(modelo)
    return f"WHERE {' AND '.join(where)}", params


def _parse_enderecos(raw: object) -> list[dict]:
    enderecos = []
    for chunk in _normalize_text(raw).split('\x1e'):
        if not chunk:
            continue
        endereco, qtd, data_entrada = (chunk.split('\x1f') + ['', '', ''])[:3]
        enderecos.append({
            'endereco': _normalize_text(endereco),
            'qtd': _safe_int(qtd, 0),
            'data_entrada': _normalize_text(data_entrada),
        })
    return sorted(enderecos, key=lambda item: item['endereco'].upper())


@bp.get('/sqe/sub-partes/estoque/data')
@login_required
def sq_subpartes_estoque_data():
    ensure_bd_subpartes_tables()
    page = max(_safe_int(request.args.get('page'), 1), 1)
    per_page = max(min(_safe_int(request.args.get('per_page'), 25), 200), 1)
    offset = (page - 1) * per_page
    sort_key = _normalize_text(request.args.get('sort')) or 'marca'
    order_sql = ESTOQUE_SORTS.get(sort_key, ESTOQUE_SORTS['marca'])
    where_sql, params = _subpartes_estoque_where(request.args)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) AS itens, COALESCE(SUM(qtd_total), 0) AS pecas FROM (
                SELECT SUM(COALESCE(qtd, 0)) AS qtd_total FROM {TABELA_SUBPARTES_ESTOQUE}
                {where_sql}
                GROUP BY {ESTOQUE_GROUP_COLUMNS}
            )
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = _safe_int(summary_row['itens'], 0)
        cur.execute(
            f'''
            SELECT COUNT(DISTINCT UPPER(TRIM(COALESCE(endereco, '')))) AS enderecos
            FROM {TABELA_SUBPARTES_ESTOQUE} {where_sql}
            ''',
            params,
        )
        enderecos_total = _safe_int((cur.fetchone() or {'enderecos': 0})['enderecos'], 0)

        # Endereços de cada sub-parte em uma coluna (separadores de controle ASCII, sem colisão com texto).
        cur.execute(
            f'''
            SELECT
                {ESTOQUE_GROUP_COLUMNS},
                SUM(COALESCE(qtd, 0)) AS qtd_total,
                MAX(COALESCE(data_entrada, '')) AS ultima_entrada,
                GROUP_CONCAT(
                    COALESCE(endereco, '') || char(31) || COALESCE(qtd, 0) || char(31) || COALESCE(data_entrada, ''),
                    char(30)
                ) AS enderecos_raw
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            GROUP BY {ESTOQUE_GROUP_COLUMNS}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        rows = cur.fetchall()
        facets = _subpartes_facets(cur, TABELA_SUBPARTES_ESTOQUE, _normalize_text(request.args.get('marca')), only_positive=True)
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
            'ultima_entrada': _normalize_text(row['ultima_entrada']),
            'enderecos': _parse_enderecos(row['enderecos_raw']),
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
        'summary': {'itens': total, 'pecas': _safe_int(summary_row['pecas'], 0), 'enderecos': enderecos_total},
        'facets': facets,
    })


def _xlsx_text(value: object) -> str:
    text = _normalize_text(value)
    return f"'{text}" if text.startswith(('=', '+', '-', '@')) else text


def _xlsx_datetime(value: object):
    from datetime import datetime

    text = _normalize_text(value)
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return _xlsx_text(text) or None


@bp.get('/sqe/sub-partes/estoque/exportar')
@login_required
def sq_subpartes_estoque_exportar():
    """Toda a seleção filtrada (sem paginação): saldo por endereço e saldo por sub-parte."""
    ensure_bd_subpartes_tables()
    where_sql, params = _subpartes_estoque_where(request.args)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT marca, modelo, part_number, part_name, sub_number, sub_name, endereco,
                   COALESCE(qtd, 0) AS qtd, data_entrada
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            ORDER BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(endereco, ''))
            ''',
            params,
        )
        detail_rows = cur.fetchall() or []
        cur.execute(
            f'''
            SELECT {ESTOQUE_GROUP_COLUMNS}, SUM(COALESCE(qtd, 0)) AS qtd_total,
                   COUNT(DISTINCT UPPER(TRIM(COALESCE(endereco, '')))) AS enderecos,
                   MAX(COALESCE(data_entrada, '')) AS ultima_entrada
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            GROUP BY {ESTOQUE_GROUP_COLUMNS}
            ORDER BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            ''',
            params,
        )
        summary_rows = cur.fetchall() or []
    finally:
        conn.close()

    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = 'Estoque por endereço'
    ws.append(['Marca', 'Modelo', 'Part Number', 'Part Name', 'Sub Number', 'Sub Name', 'Endereço', 'Qtd', 'Data de entrada'])
    for row in detail_rows:
        ws.append([
            _xlsx_text(row['marca']), _xlsx_text(row['modelo']), _xlsx_text(row['part_number']),
            _xlsx_text(row['part_name']), _xlsx_text(row['sub_number']), _xlsx_text(row['sub_name']),
            _xlsx_text(row['endereco']), _safe_int(row['qtd'], 0), _xlsx_datetime(row['data_entrada']),
        ])
    summary = wb.create_sheet('Saldo por sub-parte')
    summary.append(['Marca', 'Modelo', 'Part Number', 'Part Name', 'Sub Number', 'Sub Name', 'Qtd total', 'Endereços', 'Última entrada'])
    for row in summary_rows:
        summary.append([
            _xlsx_text(row['marca']), _xlsx_text(row['modelo']), _xlsx_text(row['part_number']),
            _xlsx_text(row['part_name']), _xlsx_text(row['sub_number']), _xlsx_text(row['sub_name']),
            _safe_int(row['qtd_total'], 0), _safe_int(row['enderecos'], 0), _xlsx_datetime(row['ultima_entrada']),
        ])
    for sheet, date_col in ((ws, 'I'), (summary, 'I')):
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for cell in sheet[date_col][1:]:
            cell.number_format = 'DD/MM/YYYY HH:MM'
        sheet.freeze_panes = 'A2'
        sheet.auto_filter.ref = sheet.dimensions
        for column, width in zip('ABCDEFGHI', (12, 18, 18, 34, 20, 34, 14, 11, 17)):
            sheet.column_dimensions[column].width = width

    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = f"estoque_subpartes_{brasilia_timestamp()[:10].replace('-', '')}.xlsx"
    return send_file(
        stream,
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def _wants_json() -> bool:
    return request.accept_mimetypes.best_match(['application/json', 'text/html']) == 'application/json'


@bp.get('/sqe/sub-partes/solicitar')
@login_required
def sq_subpartes_solicitar():
    profile, _perms = get_profile_and_permissions()
    initial_view = 'pedidos' if _normalize_text(request.args.get('view')) == 'pedidos' else 'solicitar'
    return render_template(
        'sqe/subpartes/solicitar.html',
        **_context('Solicitar'),
        initial_view=initial_view,
        initial_q=_normalize_text(request.args.get('q_stock') or request.args.get('q')),
        pedidos_status_allowed=sorted(PEDIDO_STATUS_ALLOWED),
        can_open_pedidos_page=_can_view_all_pedidos(profile),
    )


@bp.get('/sqe/sub-partes/solicitar/estoque')
@login_required
def sq_subpartes_solicitar_estoque():
    """Estoque disponível para solicitação, por sub-parte, com o volume já pedido e ainda em aberto."""
    ensure_bd_subpartes_tables()
    page = max(_safe_int(request.args.get('page'), 1), 1)
    per_page = max(min(_safe_int(request.args.get('per_page'), 25), 100), 1)
    where_sql, params = _subpartes_estoque_where(request.args)
    group_cols = ', '.join(f'e.{col.strip()}' for col in ESTOQUE_GROUP_COLUMNS.split(','))
    conn = _get_conn()
    try:
        cur = conn.cursor()
        base = f'''
            FROM {TABELA_SUBPARTES_ESTOQUE} e
            {_alias_estoque_where(where_sql)}
            GROUP BY {group_cols}
        '''
        cur.execute(f'SELECT COUNT(1) AS total FROM (SELECT 1 {base})', params)
        total = _safe_int(cur.fetchone()['total'], 0)
        cur.execute(
            f'''
            SELECT g.*, COALESCE(res.reservado, 0) AS reservado, COALESCE(res.pedidos_reserva, 0) AS pedidos_reserva
            FROM (
                SELECT {group_cols}, SUM(COALESCE(e.qtd, 0)) AS qtd_estoque, COUNT(1) AS enderecos
                {base}
            ) g
            {_reserva_join('g')}
            ORDER BY UPPER(COALESCE(g.marca, '')), UPPER(COALESCE(g.sub_number, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, per_page, (page - 1) * per_page],
        )
        rows = cur.fetchall() or []
        facets = _subpartes_facets(cur, TABELA_SUBPARTES_ESTOQUE, _normalize_text(request.args.get('marca')), only_positive=True)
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
            'qtd_estoque': _safe_int(row['qtd_estoque'], 0),
            'qtd_reservada': _safe_int(row['reservado'], 0),
            # Disponível para pedir = estoque - quantidade reservada por pedidos ainda não entregues.
            'qtd_disponivel': max(_safe_int(row['qtd_estoque'], 0) - _safe_int(row['reservado'], 0), 0),
            'enderecos': _safe_int(row['enderecos'], 0),
            'pedidos_abertos': _safe_int(row['pedidos_reserva'], 0),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in rows
    ]
    return jsonify({
        'ok': True, 'items': items, 'total': total, 'page': page, 'per_page': per_page,
        'total_pages': max(1, -(-total // per_page)), 'facets': facets,
    })


def _alias_estoque_where(where_sql: str) -> str:
    """Prefixa as colunas do filtro de estoque com o alias 'e' (consultas com JOIN)."""
    for column in ('part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca', 'endereco', 'qtd'):
        where_sql = re.sub(rf'(?<![\w.]){column}(?!\w)', f'e.{column}', where_sql)
    return where_sql


@bp.post('/sqe/sub-partes/solicitar/pedido')
@login_required
def sq_subpartes_solicitar_pedido():
    """Abre um pedido. Responde JSON para a tela atual e redirect + flash para formulários antigos."""
    ensure_bd_subpartes_tables()
    payload = request.get_json(silent=True) if request.is_json else None
    payload = payload or request.form or {}

    def respond(ok: bool, message: str, status: int = 200, view: str = 'solicitar', **extra):
        if _wants_json():
            return jsonify({'ok': ok, ('message' if ok else 'error'): message, **extra}), status
        flash(message, 'success' if ok else 'warning')
        return redirect(url_for('main.sq_subpartes_solicitar', view=view))

    part_number = _normalize_text(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    sub_number = _normalize_text(payload.get('sub_number'))
    sub_name = _normalize_text(payload.get('sub_name'))
    quantidade = _safe_int(payload.get('quantidade'), 0)

    if not part_number or not sub_number:
        return respond(False, 'Part Number e Sub Number são obrigatórios para solicitar.', 400)
    if quantidade <= 0:
        return respond(False, 'Quantidade deve ser maior que zero.', 400)

    user_name = _normalize_text(session.get('username'))
    collaborator = _session_colaborador_label()
    now = brasilia_timestamp()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')  # dois pedidos simultâneos não disputam o mesmo saldo
        stock = _stock_qty(cur, part_number, sub_number)
        reservado = _reserved_qty(cur, part_number, sub_number)
        available = max(stock - reservado, 0)
        if stock <= 0:
            return respond(False, 'Não existe estoque disponível para esta sub-parte no momento.', 409)
        if available <= 0:
            return respond(False, f'Todo o saldo ({stock} un.) já está reservado para outros pedidos.', 409)
        if quantidade > available:
            return respond(False, f'Disponível para pedido: {available} un. ({reservado} un. já reservadas em outros pedidos).', 409)

        history = _pedido_history_append('', collaborator, 'Pedido criado', f'quantidade {quantidade}')
        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES_PEDIDOS}
            ({_quote_identifier('Colaborador')}, part_number, part_name, sub_number, sub_name, quantidade, status, historico, solicitante_user, created_at, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (collaborator, part_number, part_name, sub_number, sub_name, quantidade, 'PENDENTE', history,
             user_name, now, now, collaborator),
        )
        pedido_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    return respond(True, 'Pedido de solicitação aberto com sucesso.', view='pedidos', pedido_id=pedido_id)


@bp.get('/sqe/sub-partes/pedidos')
@login_required
def sq_subpartes_pedidos():
    profile, _perms = get_profile_and_permissions()
    initial_status = _normalize_text(request.args.get('status')).upper()
    return render_template(
        'sqe/subpartes/pedidos.html',
        **_context('Pedidos'),
        initial_q=_normalize_text(request.args.get('q')),
        initial_status=initial_status if initial_status in PEDIDO_STATUS_ALLOWED else '',
    )


@bp.get('/sqe/sub-partes/pedidos/data')
@login_required
def sq_subpartes_pedidos_data():
    """Pedidos com paginação e contagem por status. 'escopo=todos' só para quem pode ver todos."""
    ensure_bd_subpartes_tables()
    profile, _perms = get_profile_and_permissions()
    can_view_all = _can_view_all_pedidos(profile)
    scope_all = can_view_all and _normalize_text(request.args.get('escopo')).lower() != 'meus'
    user_name = _normalize_text(session.get('username'))
    page = max(_safe_int(request.args.get('page'), 1), 1)
    per_page = max(min(_safe_int(request.args.get('per_page'), 25), 200), 1)
    status_filter = _normalize_text(request.args.get('status')).upper()
    status_expr = "UPPER(COALESCE(NULLIF(TRIM(status), ''), 'PENDENTE'))"

    where: list[str] = []
    params: list = []
    if not scope_all:
        where.append('COALESCE(solicitante_user, "") = ?')
        params.append(user_name)
    query = _normalize_text(request.args.get('q'))
    if query:
        like = f'%{query}%'
        columns = (_quote_identifier('Colaborador'), 'part_number', 'part_name', 'sub_number', 'sub_name', 'status', 'CAST(rowid AS TEXT)')
        where.append('(' + ' OR '.join(f'UPPER(COALESCE({col}, "")) LIKE UPPER(?)' for col in columns) + ')')
        params.extend([like] * len(columns))
    base_where = f"WHERE {' AND '.join(where)}" if where else ''
    list_where, list_params = base_where, list(params)
    if status_filter in PEDIDO_STATUS_ALLOWED:
        list_where = f"{base_where} {'AND' if base_where else 'WHERE'} {status_expr} = ?"
        list_params.append(status_filter)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {status_expr} AS status, COUNT(1) AS total FROM {TABELA_SUBPARTES_PEDIDOS} {base_where} GROUP BY 1', params)
        counts = {status: 0 for status in sorted(PEDIDO_STATUS_ALLOWED)}
        for row in cur.fetchall() or []:
            counts[_normalize_text(row['status'])] = _safe_int(row['total'], 0)
        cur.execute(f'SELECT COUNT(1) AS total FROM {TABELA_SUBPARTES_PEDIDOS} {list_where}', list_params)
        total = _safe_int(cur.fetchone()['total'], 0)
        cur.execute(
            f'''
            SELECT ped.*, COALESCE(est.qtd, 0) AS qtd_estoque_atual
            FROM (
                SELECT rowid AS pedido_id, {_quote_identifier('Colaborador')} AS colaborador, part_number, part_name,
                       sub_number, sub_name, quantidade, COALESCE(qtd_entregue, 0) AS qtd_entregue,
                       {status_expr} AS status, historico, created_at, updated_at,
                       updated_by, solicitante_user
                FROM {TABELA_SUBPARTES_PEDIDOS}
                {list_where}
                ORDER BY CASE WHEN {status_expr} IN ({_status_list_sql(PEDIDO_STATUS_OPEN)}) THEN 0
                              WHEN {status_expr} = 'APROVADO' THEN 1 ELSE 2 END,
                         rowid DESC
                LIMIT ? OFFSET ?
            ) ped
            LEFT JOIN (
                SELECT UPPER(COALESCE(part_number, '')) AS part_key, UPPER(COALESCE(sub_number, '')) AS sub_key,
                       SUM(COALESCE(qtd, 0)) AS qtd
                FROM {TABELA_SUBPARTES_ESTOQUE}
                GROUP BY UPPER(COALESCE(part_number, '')), UPPER(COALESCE(sub_number, ''))
            ) est ON est.part_key = UPPER(COALESCE(ped.part_number, '')) AND est.sub_key = UPPER(COALESCE(ped.sub_number, ''))
            ''',
            [*list_params, per_page, (page - 1) * per_page],
        )
        rows = cur.fetchall() or []
    finally:
        conn.close()

    items = [
        {
            'pedido_id': _safe_int(row['pedido_id'], 0),
            'colaborador': _normalize_text(row['colaborador']),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'quantidade': _safe_int(row['quantidade'], 0),
            'status': _normalize_text(row['status']) or 'PENDENTE',
            'historico': _normalize_text(row['historico']),
            'created_at': _normalize_text(row['created_at']),
            'updated_at': _normalize_text(row['updated_at']),
            'updated_by': _normalize_text(row['updated_by']),
            'qtd_estoque_atual': _safe_int(row['qtd_estoque_atual'], 0),
            'qtd_entregue': _safe_int(row['qtd_entregue'], 0),
            'qtd_a_entregar': max(_safe_int(row['quantidade'], 0) - _safe_int(row['qtd_entregue'], 0), 0),
            'is_open': (_normalize_text(row['status']) or 'PENDENTE') in PEDIDO_STATUS_OPEN,
            # Aprovado sem nenhuma entrega ainda pode ser negado (libera a reserva).
            'can_cancel': (_normalize_text(row['status']) == 'APROVADO' and _safe_int(row['qtd_entregue'], 0) == 0),
        }
        for row in rows
    ]
    return jsonify({
        'ok': True, 'items': items, 'total': total, 'page': page, 'per_page': per_page,
        'total_pages': max(1, -(-total // per_page)), 'counts': counts,
        'escopo': 'todos' if scope_all else 'meus',
        'can_view_all': can_view_all, 'can_manage': _can_manage_pedidos(profile),
    })


@bp.post('/sqe/sub-partes/pedidos/<int:pedido_id>/status')
@login_required
def sq_subpartes_pedidos_status(pedido_id: int):
    payload = (request.get_json(silent=True) if request.is_json else None) or request.form or {}

    def respond(ok: bool, message: str, status: int = 200, **extra):
        if _wants_json():
            return jsonify({'ok': ok, ('message' if ok else 'error'): message, **extra}), status
        flash(message, 'success' if ok else ('danger' if status == 403 else 'warning'))
        return redirect(url_for('main.sq_subpartes_pedidos'))

    profile, _perms = get_profile_and_permissions()
    if not _can_manage_pedidos(profile):
        return respond(False, 'Você não tem permissão para atualizar o status dos pedidos.', 403)

    new_status = _normalize_text(payload.get('status')).upper()
    observacao = _normalize_text(payload.get('observacao'))[:500]
    if new_status not in PEDIDO_STATUS_MANUAL:
        return respond(False, 'Status inválido para atualização.', 400)

    editor = _session_colaborador_label()
    now = brasilia_timestamp()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(
            f'SELECT status, historico, COALESCE(qtd_entregue, 0) AS qtd_entregue FROM {TABELA_SUBPARTES_PEDIDOS} WHERE rowid = ? LIMIT 1',
            (pedido_id,),
        )
        row = cur.fetchone()
        if not row:
            return respond(False, 'Pedido não encontrado.', 404)

        current_status = _normalize_text(row['status']).upper() or 'PENDENTE'
        # Pendente/Aguardando: qualquer decisão. Aprovado sem entrega: só pode ser negado (cancela a reserva).
        # Negado e Entregue são finais.
        cancel_approved = current_status == 'APROVADO' and new_status == 'NEGADO' and _safe_int(row['qtd_entregue'], 0) == 0
        if current_status not in PEDIDO_STATUS_OPEN and not cancel_approved:
            if current_status == 'APROVADO':
                message = (f'O pedido #{pedido_id} já foi aprovado' + (' e teve entrega registrada' if _safe_int(row['qtd_entregue'], 0) else '')
                           + '; só um aprovado sem entrega pode ser negado.')
            else:
                message = f'O pedido #{pedido_id} já foi finalizado ({current_status}) e não pode mudar de status.'
            return respond(False, message, 409)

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

    return respond(True, 'Status do pedido atualizado com sucesso.', status_novo=new_status)
