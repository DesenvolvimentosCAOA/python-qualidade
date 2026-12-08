"""Regras de negocio de sqe > registros > cadastro_rotas (sem HTTP).

Usado pelas rotas em app/routes/sqe/registros/cadastro_rotas.py; pode ser testado sem Flask."""
from __future__ import annotations

from datetime import date
from typing import Any

from app.db_sqlite import SQE_ROTAS_ATIVIDADES_TABLE, SQE_ROTAS_REGISTRO_TABLE
from datetime import datetime
from app.db_sqlite import init_sqe_rotas
from app.common.text import strip_text as _text


TABLE_NAME = SQE_ROTAS_REGISTRO_TABLE

ROUTE_ID_PREFIX = 'Rota'

PREDIOS = ('Body', 'Paint', 'Trim', 'FAI', 'PDI', 'Predio 01', 'Predio 11', 'Predio 180')

DESCRIPTION_MAX_LENGTH = 3000


def _iso_date_arg(value: Any) -> str:
    raw = _text(value)
    if not raw:
        return ''
    try:
        return date.fromisoformat(raw[:10]).isoformat()
    except ValueError:
        raise ValueError('Período inválido.') from None


def _table_parts(table_name: str) -> tuple[str, str, str]:
    """Return (marca, carro, versao) tokens from job_<marca>_<carro>_<versao>."""
    parts = table_name.split('_')
    if len(parts) < 4:
        return '', '', ''
    return parts[1].lower(), parts[2], '_'.join(part for part in parts[3:] if part)


def _modelo_label(car_label: str, version_label: str) -> str:
    car = _text(car_label)
    version = _text(version_label)
    if car and version.upper().startswith(f'{car.upper()} '):
        version = version[len(car):].strip()
    if car and version and version.upper() != car.upper():
        return f'{car} - {version}'
    return car or version


def _route_id_on_cursor(conn, year: int) -> str:
    # Considera também os IDs já usados em atividades: uma rota excluída não tem o ID
    # reaproveitado, para o histórico de execuções não se misturar com outra rota.
    suffix = f'{year % 100:02d}'
    pattern = f'{ROUTE_ID_PREFIX}-%-{suffix}'
    rows = conn.execute(
        f'''SELECT id_rota FROM {TABLE_NAME} WHERE id_rota LIKE ?
            UNION SELECT id_rota FROM {SQE_ROTAS_ATIVIDADES_TABLE} WHERE id_rota LIKE ?''',
        (pattern, pattern),
    ).fetchall()
    highest = 0
    for row in rows:
        parts = _text(row['id_rota']).split('-')
        if len(parts) == 3 and parts[1].isdigit():
            highest = max(highest, int(parts[1]))
    return f'{ROUTE_ID_PREFIX}-{highest + 1:03d}-{suffix}'


def _validated_details(payload: dict) -> tuple[str, str]:
    descricao = _text(payload.get('descricao'))
    if not descricao:
        raise ValueError('Informe a descrição da rota.')
    if len(descricao) > DESCRIPTION_MAX_LENGTH:
        raise ValueError(f'A descrição deve ter no máximo {DESCRIPTION_MAX_LENGTH} caracteres.')
    predio_key = _text(payload.get('predio')).upper()
    predio = next((item for item in PREDIOS if item.upper() == predio_key), '')
    if not predio:
        raise ValueError('Selecione um prédio válido.')
    return descricao, predio

SYSTEM_KEY = 'sqe'

MENU_NAME = 'Registros'

PAGE_NAME = 'Cadastro - Rotas'


def _permissions(*, get_profile_and_permissions, user_can_access) -> dict[str, bool]:
    """can_manage: cria/edita/arquiva/exclui rotas (Interagir na página ou ADM).
    Os registros de execução ficam em Histórico - Registro de Rotas (historico_rotas.py)."""
    profile, permissions = get_profile_and_permissions()
    return {
        'can_manage': user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, True),
        'is_admin': bool(profile.get('is_admin')),
    }


def _display_datetime(value: Any, *, DATETIME_FORMAT) -> str:
    raw = _text(value)
    try:
        return datetime.strptime(raw, DATETIME_FORMAT).strftime('%d/%m/%Y %H:%M')
    except ValueError:
        return raw


def _catalog(*, get_job_process_availability, list_version_tables) -> list[dict[str, Any]]:
    """Models with their enabled JOB versions, one entry per brand/car."""
    allowed = set(list_version_tables())
    models: list[dict[str, Any]] = []
    for brand in get_job_process_availability().get('brands') or []:
        for car in brand.get('cars') or []:
            versions = []
            for version in car.get('versions') or []:
                table_name = _text(version.get('table_name'))
                if table_name not in allowed or not version.get('enabled'):
                    continue
                version_label = _text(version.get('versao')) or _table_parts(table_name)[2]
                versions.append({
                    'table': table_name,
                    'label': version_label,
                    'modelo': _modelo_label(car.get('label'), version_label),
                    'status_label': _text(version.get('status_label')),
                    'row_count': int(version.get('row_count') or 0),
                })
            if not versions:
                continue
            models.append({
                'key': f"{_text(brand.get('key'))}:{_text(car.get('key'))}",
                'brand': _text(brand.get('label')),
                'car': _text(car.get('key')).lower(),
                'label': _text(car.get('label')),
                'versions': versions,
            })
    return models


def _version_entry(table_name: str, *, _catalog) -> dict[str, Any] | None:
    for model in _catalog():
        for version in model['versions']:
            if version['table'] == table_name:
                return {**version, 'model_label': model['label'], 'brand': model['brand']}
    return None


def _version_parts(table_name: str, *, _job_identity_key, _matching_nc_job_rows, get_conn, list_version_tables) -> list[dict[str, Any]]:
    """Unique part numbers of a JOB version, including NC parts of the same version."""
    if table_name not in set(list_version_tables()):
        return []
    marca, carro, versao = _table_parts(table_name)
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        rows = [
            dict(row) for row in cur.execute(
                f'SELECT part_number, part_name, part_name_eng, predio FROM "{table_name}"'
            ).fetchall()
        ]
        nc_rows = _matching_nc_job_rows(cur, marca, carro, versao)
    finally:
        conn.close()

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for source, group in (('JOB', rows), ('NC', nc_rows)):
        for row in group:
            part_number = _text(row.get('part_number'))
            key = _job_identity_key(part_number)
            if not key or key in seen:
                continue
            seen.add(key)
            items.append({
                'part_number': part_number,
                'part_name': _text(row.get('part_name')) or _text(row.get('part_name_eng')),
                'predio_job': _text(row.get('predio')),
                'source': source,
            })
    items.sort(key=lambda item: item['part_number'].upper())
    return items


def _routes(*, _display_datetime, get_conn) -> list[dict[str, Any]]:
    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        rows = conn.execute(
            f'''SELECT id_rota, part_number, part_name, modelo, descricao, predio,
                       COALESCE(arquivada, 0) AS arquivada, arquivada_em, arquivada_por
                  FROM {TABLE_NAME}
                 ORDER BY SUBSTR(id_rota, -2) DESC, id_rota DESC'''
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item['arquivada'] = bool(item['arquivada'])
            item['arquivada_em_display'] = _display_datetime(item.get('arquivada_em'))
            items.append(item)
        return items
    finally:
        conn.close()


def cadastro_rotas_create(corpo_json, *, TABLE_NAME, _job_identity_key, _route_id_on_cursor, _text, _validated_details, _version_entry, _version_parts, brasilia_now, get_conn, init_sqe_rotas):
    payload = corpo_json or {}
    version = _version_entry(_text(payload.get('tabela')))
    if not version:
        return {'ok': False, 'error': 'Selecione um modelo e uma versão válidos.'}, 400
    part_key = _job_identity_key(payload.get('part_number'))
    part = next(
        (item for item in _version_parts(version['table'])
         if part_key and _job_identity_key(item['part_number']) == part_key),
        None,
    )
    if not part:
        return {'ok': False, 'error': 'Selecione um Part Number da versão escolhida.'}, 400
    try:
        descricao, predio = _validated_details(payload)
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400

    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        route_id = _route_id_on_cursor(conn, brasilia_now().year)
        conn.execute(
            f'''INSERT INTO {TABLE_NAME}
                (id_rota, part_number, part_name, modelo, descricao, predio)
                VALUES (?, ?, ?, ?, ?, ?)''',
            (route_id, part['part_number'], part['part_name'], version['modelo'], descricao, predio),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'ok': True, 'id_rota': route_id, 'message': f'Rota {route_id} cadastrada.'}, 201


def cadastro_rotas_update(route_id, corpo_json, *, TABLE_NAME, _text, _validated_details, get_conn, init_sqe_rotas):
    payload = corpo_json or {}
    try:
        descricao, predio = _validated_details(payload)
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400

    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        cursor = conn.execute(
            f'UPDATE {TABLE_NAME} SET descricao=?, predio=? WHERE id_rota=?',
            (descricao, predio, _text(route_id)),
        )
        if cursor.rowcount == 0:
            return {'ok': False, 'error': 'Rota não encontrada.'}, 404
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': f'Rota {_text(route_id)} atualizada.'}, 200


def cadastro_rotas_archive(route_id, corpo_json, *, DATETIME_FORMAT, TABLE_NAME, _current_colaborador, _text, brasilia_now, get_conn, init_sqe_rotas):
    payload = corpo_json or {}
    archive = bool(payload.get('arquivar', True))
    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        if archive:
            cursor = conn.execute(
                f'''UPDATE {TABLE_NAME} SET arquivada = 1, arquivada_em = ?, arquivada_por = ?
                     WHERE id_rota = ?''',
                (brasilia_now().strftime(DATETIME_FORMAT), _current_colaborador(), _text(route_id)),
            )
        else:
            cursor = conn.execute(
                f'''UPDATE {TABLE_NAME} SET arquivada = 0, arquivada_em = NULL, arquivada_por = NULL
                     WHERE id_rota = ?''',
                (_text(route_id),),
            )
        if cursor.rowcount == 0:
            return {'ok': False, 'error': 'Rota não encontrada.'}, 404
        conn.commit()
    finally:
        conn.close()
    action = 'arquivada' if archive else 'restaurada'
    return {'ok': True, 'message': f'Rota {_text(route_id)} {action}.'}, 200


def cadastro_rotas_delete(route_id, *, TABLE_NAME, _text, get_conn, init_sqe_rotas):
    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        # Os registros de atividades guardam cópia dos dados da rota e permanecem no histórico.
        cursor = conn.execute(f'DELETE FROM {TABLE_NAME} WHERE id_rota = ?', (_text(route_id),))
        if cursor.rowcount == 0:
            return {'ok': False, 'error': 'Rota não encontrada.'}, 404
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': f'Rota {_text(route_id)} excluída.'}, 200
