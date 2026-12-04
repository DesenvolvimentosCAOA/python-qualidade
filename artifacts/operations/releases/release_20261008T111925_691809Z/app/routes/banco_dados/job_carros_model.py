from ...db_sqlite import get_conn, get_schema_lock
from typing import List, Dict, Optional
import logging
import re
from datetime import datetime


JOB_SCHEMA = """
    seq TEXT,
    data_it TEXT,
    predio TEXT,
    aps TEXT,
    titulo_op TEXT,
    part_number TEXT,
    part_name_eng TEXT,
    part_name TEXT,
    versao TEXT,
    estacao TEXT,
    lado TEXT,
    grupo_envio TEXT,
    range TEXT,
    qtd_carro INTEGER,
    imagem_url TEXT,
    grau_peca TEXT,
    marca TEXT,
    carro TEXT
"""

NC_BRAND_TABLES = {
    'chery': 'job_nc_chery',
    'changan': 'job_nc_changan',
}

NC_BRAND_CATALOG = {
    'chery': {
        'label': 'Chery',
        'cars': {
            'tiggo5': ['T19_48V_ADAS', 'T19_ICE_LC', 'T19_ICE_HC', 'T19_FL2'],
            'tiggo7': [
                'T1E_48V_ADAS',
                'T1E_ADAS',
                'T1E_ICE_LC',
                'T1E_MY-LC',
                'T1E_MY-ADAS',
            ],
            'tiggo8': ['T18_FL3'],
        },
    },
    'changan': {
        'label': 'Changan',
        'cars': {
            's202': ['comum', 'lv2', 'lv4'],
            'c928': ['comum', 'lv2', 'lv4'],
            'c655': ['comum', 'lv2', 'lv4'],
        },
    },
}

JOB_BRAND_LABELS = {
    'chery': 'Chery',
    'changan': 'Changan',
    'hyundai': 'Hyundai',
    'nacional': 'Nacional',
}

JOB_IDENTITY_MIGRATION_TABLE = '_job_model_meta'
JOB_IDENTITY_MIGRATION_KEY = 'identity_migration_v4'
JOB_PROCESS_CONTROL_TABLE = '_job_process_control'
JOB_PROCESS_SCOPE_TABLE = '_job_process_scope'
JOB_PROCESS_STATUSES = {
    'producao': 'Produção',
    'phase_out': 'Phase Out',
    'obsoleto': 'Obsoleto',
}
_JOB_INIT_LOCK = get_schema_lock('banco_dados')
_JOB_STRUCTURES_READY = False


def _job_columns_from_schema() -> list[tuple[str, str]]:
    columns: list[tuple[str, str]] = []
    for raw_line in (JOB_SCHEMA or '').splitlines():
        line = str(raw_line or '').strip().rstrip(',')
        if not line:
            continue
        match = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z0-9_]+)$', line)
        if not match:
            continue
        columns.append((match.group(1), match.group(2).upper()))
    return columns


JOB_COLUMNS = [name for name, _kind in _job_columns_from_schema()]
MASTER_MUTABLE_COLUMNS = list(JOB_COLUMNS)


def _ensure_table_columns(conn, table_name: str):
    cur = conn.cursor()
    cur.execute(f'PRAGMA table_info("{table_name}")')
    existing = {row[1] for row in (cur.fetchall() or [])}
    for column_name, column_type in _job_columns_from_schema():
        if column_name in existing:
            continue
        cur.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {column_type}')


def _create_table_if_not_exists(conn, table_name: str):
    cur = conn.cursor()
    cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({JOB_SCHEMA})')
    _ensure_table_columns(conn, table_name)


def _discover_version_table_names(cur) -> list[str]:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    names = [str(row[0] or '') for row in (cur.fetchall() or [])]
    output = []
    for name in names:
        if name == 'Master' or name.endswith('_nc') or name.startswith('job_nc_'):
            continue
        if name.startswith(('job_changan_', 'job_chery_', 'job_hyundai_')):
            output.append(name)
    return sorted(output)


def _ensure_job_process_control(conn):
    cur = conn.cursor()
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS "{JOB_PROCESS_CONTROL_TABLE}" (
            table_name TEXT PRIMARY KEY,
            marca TEXT NOT NULL DEFAULT '',
            carro TEXT NOT NULL DEFAULT '',
            versao TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'producao',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT ''
        )
        '''
    )
    for table_name in _discover_version_table_names(cur):
        identity = resolve_job_row_identity({}, table_name=table_name)
        cur.execute(
            f'''
            INSERT OR IGNORE INTO "{JOB_PROCESS_CONTROL_TABLE}"
                (table_name, marca, carro, versao, status)
            VALUES (?, ?, ?, ?, 'producao')
            ''',
            (
                table_name,
                str(identity.get('marca') or '').strip(),
                str(identity.get('carro') or '').strip(),
                str(identity.get('versao') or '').strip(),
            ),
        )


def _process_scope_key(scope_type: str, marca: str, carro: str = '') -> str:
    brand_key = _normalize_job_identity_token(marca)
    if scope_type == 'marca':
        return brand_key
    return f'{brand_key}:{_normalize_job_identity_token(carro)}'


def _ensure_job_process_scopes(conn):
    cur = conn.cursor()
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS "{JOB_PROCESS_SCOPE_TABLE}" (
            scope_type TEXT NOT NULL,
            scope_key TEXT NOT NULL,
            marca TEXT NOT NULL DEFAULT '',
            carro TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'producao',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (scope_type, scope_key)
        )
        '''
    )
    identities = [
        resolve_job_row_identity({}, table_name=table_name)
        for table_name in _discover_version_table_names(cur)
    ]
    brands = sorted({_normalize_job_identity_token(item.get('marca')) for item in identities if item.get('marca')})
    cars = sorted({
        (
            _normalize_job_identity_token(item.get('marca')),
            str(item.get('carro') or '').strip(),
        )
        for item in identities
        if item.get('marca') and item.get('carro')
    })
    for marca in brands:
        cur.execute(
            f'''
            INSERT OR IGNORE INTO "{JOB_PROCESS_SCOPE_TABLE}"
                (scope_type, scope_key, marca, carro, status)
            VALUES ('marca', ?, ?, '', 'producao')
            ''',
            (_process_scope_key('marca', marca), marca),
        )
    for marca, carro in cars:
        cur.execute(
            f'''
            INSERT OR IGNORE INTO "{JOB_PROCESS_SCOPE_TABLE}"
                (scope_type, scope_key, marca, carro, status)
            VALUES ('carro', ?, ?, ?, 'producao')
            ''',
            (_process_scope_key('carro', marca, carro), marca, carro),
        )


def _load_job_scope_statuses(cur) -> dict[tuple[str, str], str]:
    cur.execute(
        f'SELECT scope_type, scope_key, status FROM "{JOB_PROCESS_SCOPE_TABLE}"'
    )
    statuses = {}
    for row in cur.fetchall() or []:
        status = str(row['status'] or 'producao').strip().lower()
        statuses[(str(row['scope_type'] or ''), str(row['scope_key'] or ''))] = (
            status if status in JOB_PROCESS_STATUSES else 'producao'
        )
    return statuses


def _ensure_job_meta_table(conn):
    cur = conn.cursor()
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS "{JOB_IDENTITY_MIGRATION_TABLE}" (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        )
        '''
    )


def _job_identity_migration_done(conn) -> bool:
    _ensure_job_meta_table(conn)
    cur = conn.cursor()
    cur.execute(
        f'SELECT value FROM "{JOB_IDENTITY_MIGRATION_TABLE}" WHERE key = ?',
        (JOB_IDENTITY_MIGRATION_KEY,),
    )
    row = cur.fetchone()
    return bool(row and str(row[0] or '').strip() == 'done')


def _mark_job_identity_migration_done(conn):
    _ensure_job_meta_table(conn)
    cur = conn.cursor()
    cur.execute(
        f'''
        INSERT INTO "{JOB_IDENTITY_MIGRATION_TABLE}" (key, value)
        VALUES (?, 'done')
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        ''',
        (JOB_IDENTITY_MIGRATION_KEY,),
    )


def _table_has_all_job_columns(cur, table_name: str) -> bool:
    try:
        cur.execute(f'PRAGMA table_info("{table_name}")')
        cols = {row[1] for row in (cur.fetchall() or [])}
    except Exception:
        return False
    return set(JOB_COLUMNS).issubset(cols)


def _migrate_job_identity_fields(conn):
    if _job_identity_migration_done(conn):
        return

    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    table_names = [row[0] for row in (cur.fetchall() or [])]

    targets = []
    for table_name in table_names:
        if table_name != 'Master' and not str(table_name).startswith('job_'):
            continue
        if not _table_has_all_job_columns(cur, table_name):
            continue
        targets.append(table_name)

    for table_name in targets:
        cur.execute(f'SELECT rowid, {", ".join(JOB_COLUMNS)} FROM "{table_name}"')
        updates = []
        for row in (cur.fetchall() or []):
            current = {column: row[idx + 1] for idx, column in enumerate(JOB_COLUMNS)}
            resolved = resolve_job_row_identity(current, table_name=table_name)
            new_values = (
                str(resolved.get('versao') or '').strip(),
                str(resolved.get('marca') or '').strip(),
                str(resolved.get('carro') or '').strip(),
            )
            current_values = (
                str(current.get('versao') or '').strip(),
                str(current.get('marca') or '').strip(),
                str(current.get('carro') or '').strip(),
            )
            if new_values == current_values:
                continue
            updates.append((*new_values, row[0]))

        if updates:
            cur.executemany(
                f'UPDATE "{table_name}" SET versao = ?, marca = ?, carro = ? WHERE rowid = ?',
                updates,
            )

    _mark_job_identity_migration_done(conn)


def _init_job_structures():
    conn = get_conn('banco_dados')
    try:
        _create_table_if_not_exists(conn, 'Master')

        # Versão e modelo das mizera dos carro
        chery = {
            'tiggo5': ['T19_48V_ADAS', 'T19_ICE_LC', 'T19_ICE_HC', 'T19_FL2'],
            'tiggo7': [
                'T1E_48V_ADAS',
                'T1E_ADAS',
                'T1E_ICE_LC',
                'T1E_MY-LC',
                'T1E_MY-ADAS',
            ],
            'tiggo8': ['T18_FL3'],
        }
        hyundai = {
            'tucson': ['TL_FLPE'],
            'hr': ['HR_D984', 'HR_DBLE'],
        }
        #Verificar as versões do C655
        changan = {
            's202': ['comum', 'lv2', 'lv4'],
            'c928': ['comum', 'lv2', 'lv4'],
            'c655': ['comum', 'lv2', 'lv4'],
        }

        changan_allowed = {f'job_changan_{model}_{ver}' for model, vers in changan.items() for ver in vers}
        changan_allowed.add('job_changan_nc')
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'job_changan_%'")
        existing_changan = [r[0] for r in cur.fetchall()]
        for tbl in existing_changan:
            if tbl not in changan_allowed:
                cur.execute(f'DROP TABLE IF EXISTS "{tbl}"')


        for model, versions in chery.items():
            clean_versions = sorted({(v or '').strip() for v in versions if (v or '').strip()})

            if model == 'tiggo5':
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'job_chery_tiggo5_T19_FL2%' ")
                for r in cur.fetchall():
                    if r[0] != 'job_chery_tiggo5_T19_FL2':
                        cur.execute(f'DROP TABLE IF EXISTS "{r[0]}"')
            for version in clean_versions:
                _create_table_if_not_exists(conn, f'job_chery_{model}_{version}')


        for model, versions in hyundai.items():
            for version in versions:
                _create_table_if_not_exists(conn, f'job_hyundai_{model}_{version}')

        for model, versions in changan.items():
            for version in versions:
                _create_table_if_not_exists(conn, f'job_changan_{model}_{version}')

        _create_table_if_not_exists(conn, 'job_chery_nc')
        _create_table_if_not_exists(conn, 'job_hyundai_nc')
        _create_table_if_not_exists(conn, 'job_changan_nc')
        _create_table_if_not_exists(conn, 'job_nc_chery')
        _create_table_if_not_exists(conn, 'job_nc_changan')

        _migrate_job_identity_fields(conn)
        _ensure_job_process_control(conn)
        _ensure_job_process_scopes(conn)

        conn.commit()
    finally:
        conn.close()


def init_job_structures():
    global _JOB_STRUCTURES_READY
    if _JOB_STRUCTURES_READY:
        return
    with _JOB_INIT_LOCK:
        if _JOB_STRUCTURES_READY:
            return
        _init_job_structures()
        _JOB_STRUCTURES_READY = True

def init_job_carros():
    init_job_structures()

    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS job_carros (
            seq TEXT,
            data_it TEXT,
            predio TEXT,
            aps TEXT,
            titulo_op TEXT,
            part_number TEXT,
            part_name_eng TEXT,
            part_name TEXT,
            versao TEXT,
            estacao TEXT,
            lado TEXT,
            grupo_envio TEXT,
            range TEXT,
            qtd_carro INTEGER,
            imagem_url TEXT,
            grau_peca TEXT
        )
        """
    )
    conn.commit()
    conn.close()

def get_all_job_carros():
    init_job_carros()
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute('SELECT seq, data_it, predio, aps, titulo_op, part_number, part_name_eng, part_name, versao, estacao, lado, grupo_envio, range, qtd_carro, imagem_url, grau_peca FROM job_carros')
    rows = cur.fetchall()
    conn.close()
    return [
        {
            'seq': row[0],
            'data_it': row[1],
            'predio': row[2],
            'aps': row[3],
            'titulo_op': row[4],
            'part_number': row[5],
            'part_name_eng': row[6],
            'part_name': row[7],
            'versao': row[8],
            'estacao': row[9],
            'lado': row[10],
            'grupo_envio': row[11],
            'range': row[12],
            'qtd_carro': row[13],
            'imagem_url': row[14],
            'grau_peca': row[15],
        } for row in rows
    ]

def insert_job_carro(data):
    init_job_carros()
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO job_carros (seq, data_it, predio, aps, titulo_op, part_number, part_name_eng, part_name, versao, estacao, lado, grupo_envio, range, qtd_carro, imagem_url, grau_peca)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        data.get('seq'), data.get('data_it'), data.get('predio'), data.get('aps'), data.get('titulo_op'),
        data.get('part_number'), data.get('part_name_eng'), data.get('part_name'), data.get('versao'),
        data.get('estacao'), data.get('lado'), data.get('grupo_envio'), data.get('range'),
        data.get('qtd_carro'), data.get('imagem_url'), data.get('grau_peca')
    ))
    conn.commit()
    conn.close()

def delete_job_carro(seq):
    init_job_carros()
    conn = get_conn('core')
    cur = conn.cursor()
    cur.execute('DELETE FROM job_carros WHERE seq = ?', (seq,))
    conn.commit()
    conn.close()

def export_job_carros():
    return get_all_job_carros()


def get_master_rows():
    init_job_structures()
    conn = get_conn('banco_dados')
    cur = conn.cursor()
    cur.execute(f'SELECT rowid, {", ".join(JOB_COLUMNS)} FROM Master')
    rows = cur.fetchall()
    conn.close()
    return [
        {
            'rowid': row[0],
            **{column: row[idx + 1] for idx, column in enumerate(JOB_COLUMNS)},
        } for row in rows
    ]


def _list_master_source_tables(cur) -> list[str]:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    all_tables = [r[0] for r in (cur.fetchall() or [])]
    required = set(MASTER_MUTABLE_COLUMNS)
    out = []
    for table_name in all_tables:
        if table_name == 'Master' or not str(table_name).startswith('job_'):
            continue
        try:
            cur.execute(f'PRAGMA table_info("{table_name}")')
            cols = {row[1] for row in (cur.fetchall() or [])}
        except Exception:
            continue
        if required.issubset(cols):
            out.append(table_name)
    out.sort()
    return out


def _build_exact_match_clause(row_data: dict) -> tuple[str, list]:
    clauses = []
    params = []
    for col in MASTER_MUTABLE_COLUMNS:
        value = row_data.get(col)
        if value is None:
            clauses.append(f'"{col}" IS NULL')
        else:
            clauses.append(f'"{col}" = ?')
            params.append(value)
    return ' AND '.join(clauses), params


def _merge_master_row_data(old_row: dict, data: dict) -> dict:
    merged = {}
    for col in MASTER_MUTABLE_COLUMNS:
        merged[col] = data[col] if col in data else old_row.get(col)
    return merged


def _sync_master_update_to_source_tables(cur, old_row: dict, new_row: dict) -> dict:
    where_sql, where_params = _build_exact_match_clause(old_row)
    set_sql = ', '.join([f'"{col}" = ?' for col in MASTER_MUTABLE_COLUMNS])
    set_values = [new_row.get(col) for col in MASTER_MUTABLE_COLUMNS]

    synced_rows = 0
    synced_tables = []

    for table_name in _list_master_source_tables(cur):
        cur.execute(
            f'UPDATE "{table_name}" SET {set_sql} WHERE {where_sql}',
            [*set_values, *where_params],
        )
        changed = int(cur.rowcount or 0)
        if changed > 0:
            synced_rows += changed
            synced_tables.append(table_name)

    return {'rows': synced_rows, 'tables': synced_tables}


def update_master_row(rowid: int, data: dict):
    init_job_structures()
    conn = get_conn('banco_dados')
    cur = conn.cursor()
    cur.execute(
        f'SELECT {", ".join(MASTER_MUTABLE_COLUMNS)} FROM Master WHERE rowid = ?',
        (rowid,)
    )
    existing = cur.fetchone()
    if not existing:
        conn.close()
        return {'updated_master': 0, 'synced_rows': 0, 'synced_tables': []}

    old_row = {col: existing[idx] for idx, col in enumerate(MASTER_MUTABLE_COLUMNS)}
    new_row = _merge_master_row_data(old_row, data)

    set_sql = ', '.join([f'"{col}" = ?' for col in MASTER_MUTABLE_COLUMNS])
    cur.execute(
        f'UPDATE Master SET {set_sql} WHERE rowid = ?',
        [new_row.get(col) for col in MASTER_MUTABLE_COLUMNS] + [rowid],
    )

    updated_master = int(cur.rowcount or 0)
    sync_result = {'rows': 0, 'tables': []}
    if updated_master > 0:
        sync_result = _sync_master_update_to_source_tables(cur, old_row, new_row)

    conn.commit()
    conn.close()
    return {
        'updated_master': updated_master,
        'synced_rows': int(sync_result.get('rows') or 0),
        'synced_tables': list(sync_result.get('tables') or []),
    }


def delete_master_row(rowid: int):
    init_job_structures()
    conn = get_conn('banco_dados')
    cur = conn.cursor()
    cur.execute('DELETE FROM Master WHERE rowid = ?', (rowid,))
    conn.commit()
    conn.close()


def get_master_row(rowid: int):
    init_job_structures()
    conn = get_conn('banco_dados')
    cur = conn.cursor()
    cur.execute(f'SELECT rowid, {", ".join(JOB_COLUMNS)} FROM Master WHERE rowid = ?', (rowid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    return {
        'rowid': row[0],
        **{column: row[idx + 1] for idx, column in enumerate(JOB_COLUMNS)},
    }



def list_version_tables(include_inactive: bool = False):
    init_job_structures()
    conn = get_conn('banco_dados')
    cur = conn.cursor()
    names = _discover_version_table_names(cur)
    if not include_inactive:
        cur.execute(
            f'SELECT table_name FROM "{JOB_PROCESS_CONTROL_TABLE}" WHERE status = ?',
            ('obsoleto',),
        )
        obsolete = {str(row[0] or '') for row in (cur.fetchall() or [])}
        scope_statuses = _load_job_scope_statuses(cur)
        enabled_names = []
        for name in names:
            identity = resolve_job_row_identity({}, table_name=name)
            marca = _normalize_job_identity_token(identity.get('marca'))
            carro = str(identity.get('carro') or '').strip()
            brand_status = scope_statuses.get(('marca', _process_scope_key('marca', marca)), 'producao')
            car_status = scope_statuses.get(('carro', _process_scope_key('carro', marca, carro)), 'producao')
            if name not in obsolete and brand_status != 'obsoleto' and car_status != 'obsoleto':
                enabled_names.append(name)
        names = enabled_names
    conn.close()
    return names


def get_job_process_controls() -> list[dict]:
    init_job_structures()
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        table_names = _discover_version_table_names(cur)
        cur.execute(
            f'''
            SELECT table_name, marca, carro, versao, status, updated_at, updated_by
              FROM "{JOB_PROCESS_CONTROL_TABLE}"
            '''
        )
        controls = {str(row['table_name']): dict(row) for row in (cur.fetchall() or [])}
        scope_statuses = _load_job_scope_statuses(cur)
        items = []
        for table_name in table_names:
            item = controls.get(table_name) or {}
            identity = resolve_job_row_identity({}, table_name=table_name)
            try:
                cur.execute(f'SELECT COUNT(1) FROM "{table_name}"')
                row_count = int((cur.fetchone() or [0])[0] or 0)
            except Exception:
                row_count = 0
            status = str(item.get('status') or 'producao').strip().lower()
            if status not in JOB_PROCESS_STATUSES:
                status = 'producao'
            marca = str(item.get('marca') or identity.get('marca') or '').strip()
            carro = str(item.get('carro') or identity.get('carro') or '').strip()
            brand_status = scope_statuses.get(('marca', _process_scope_key('marca', marca)), 'producao')
            car_status = scope_statuses.get(('carro', _process_scope_key('carro', marca, carro)), 'producao')
            inherited_enabled = brand_status != 'obsoleto' and car_status != 'obsoleto'
            items.append({
                'table_name': table_name,
                'marca': marca,
                'marca_label': str(identity.get('marca_label') or '').strip(),
                'carro': carro,
                'versao': str(item.get('versao') or identity.get('versao') or '').strip(),
                'status': status,
                'status_label': JOB_PROCESS_STATUSES[status],
                'habilitado': status != 'obsoleto' and inherited_enabled,
                'brand_status': brand_status,
                'car_status': car_status,
                'inherited_disabled': not inherited_enabled,
                'row_count': row_count,
                'updated_at': str(item.get('updated_at') or '').strip(),
                'updated_by': str(item.get('updated_by') or '').strip(),
            })
        return sorted(
            items,
            key=lambda item: (
                item['marca_label'].lower(),
                item['carro'].lower(),
                item['versao'].lower(),
            ),
        )
    finally:
        conn.close()


def get_job_process_availability() -> dict:
    init_job_structures()
    controls = get_job_process_controls()
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        scope_statuses = _load_job_scope_statuses(cur)
        cur.execute(
            f'''
            SELECT scope_type, scope_key, marca, carro, status, updated_at, updated_by
              FROM "{JOB_PROCESS_SCOPE_TABLE}"
            '''
        )
        scope_rows = {(str(row['scope_type']), str(row['scope_key'])): dict(row) for row in (cur.fetchall() or [])}
    finally:
        conn.close()

    brands: dict[str, dict] = {}
    for item in controls:
        marca = _normalize_job_identity_token(item.get('marca'))
        carro = str(item.get('carro') or '').strip()
        brand_key = _process_scope_key('marca', marca)
        car_key = _process_scope_key('carro', marca, carro)
        brand_status = scope_statuses.get(('marca', brand_key), 'producao')
        car_status = scope_statuses.get(('carro', car_key), 'producao')
        brand = brands.setdefault(marca, {
            'key': marca,
            'scope_key': brand_key,
            'label': str(item.get('marca_label') or _job_brand_label(marca)),
            'status': brand_status,
            'status_label': JOB_PROCESS_STATUSES[brand_status],
            'enabled': brand_status != 'obsoleto',
            'cars': {},
            **{key: str((scope_rows.get(('marca', brand_key)) or {}).get(key) or '') for key in ('updated_at', 'updated_by')},
        })
        car_node = brand['cars'].setdefault(carro, {
            'key': carro,
            'scope_key': car_key,
            'label': _job_car_label(carro),
            'status': car_status,
            'status_label': JOB_PROCESS_STATUSES[car_status],
            'enabled': brand['enabled'] and car_status != 'obsoleto',
            'versions': [],
            **{key: str((scope_rows.get(('carro', car_key)) or {}).get(key) or '') for key in ('updated_at', 'updated_by')},
        })
        car_node['versions'].append({
            **item,
            'enabled': bool(item.get('habilitado')),
        })

    brand_items = []
    for brand in brands.values():
        car_items = []
        for car in brand.pop('cars').values():
            car['versions'] = sorted(car['versions'], key=lambda row: normalized_sort_key(row.get('versao')))
            car_items.append(car)
        brand['cars'] = sorted(car_items, key=lambda row: normalized_sort_key(row.get('label')))
        brand_items.append(brand)
    return {'brands': sorted(brand_items, key=lambda row: normalized_sort_key(row.get('label')))}


def normalized_sort_key(value: object) -> str:
    return str(value or '').strip().lower()


def update_job_process_scope_status(
    scope_type: str,
    scope_key: str,
    status: str,
    updated_by: str = '',
) -> dict:
    safe_type = str(scope_type or '').strip().lower()
    safe_key = str(scope_key or '').strip().lower()
    safe_status = str(status or '').strip().lower()
    if safe_type not in {'marca', 'carro'}:
        raise ValueError('Nível de processo inválido.')
    if safe_status not in JOB_PROCESS_STATUSES:
        raise ValueError('Status de processo inválido.')

    init_job_structures()
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT marca, carro
              FROM "{JOB_PROCESS_SCOPE_TABLE}"
             WHERE scope_type = ? AND scope_key = ?
            ''',
            (safe_type, safe_key),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError('Marca ou carro não encontrado.')
        updated_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cur.execute(
            f'''
            UPDATE "{JOB_PROCESS_SCOPE_TABLE}"
               SET status = ?, updated_at = ?, updated_by = ?
             WHERE scope_type = ? AND scope_key = ?
            ''',
            (safe_status, updated_at, str(updated_by or '').strip(), safe_type, safe_key),
        )
        conn.commit()
        entity_label = _job_brand_label(row['marca']) if safe_type == 'marca' else _job_car_label(row['carro'])
    finally:
        conn.close()

    master_total = rebuild_master_from_versions()
    return {
        'ok': True,
        'scope_type': safe_type,
        'scope_key': safe_key,
        'entity_label': entity_label,
        'status': safe_status,
        'status_label': JOB_PROCESS_STATUSES[safe_status],
        'habilitado': safe_status != 'obsoleto',
        'updated_at': updated_at,
        'updated_by': str(updated_by or '').strip(),
        'master_total': master_total,
    }


def update_job_process_status(table_name: str, status: str, updated_by: str = '') -> dict:
    safe_table = str(table_name or '').strip()
    safe_status = str(status or '').strip().lower()
    if safe_status not in JOB_PROCESS_STATUSES:
        raise ValueError('Status de processo inválido.')

    allowed = set(list_version_tables(include_inactive=True))
    if safe_table not in allowed:
        raise ValueError('Job de versão não encontrado.')

    identity = resolve_job_row_identity({}, table_name=safe_table)
    updated_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            INSERT INTO "{JOB_PROCESS_CONTROL_TABLE}"
                (table_name, marca, carro, versao, status, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(table_name) DO UPDATE SET
                marca = excluded.marca,
                carro = excluded.carro,
                versao = excluded.versao,
                status = excluded.status,
                updated_at = excluded.updated_at,
                updated_by = excluded.updated_by
            ''',
            (
                safe_table,
                str(identity.get('marca') or '').strip(),
                str(identity.get('carro') or '').strip(),
                str(identity.get('versao') or '').strip(),
                safe_status,
                updated_at,
                str(updated_by or '').strip(),
            ),
        )
        conn.commit()
    finally:
        conn.close()

    master_total = rebuild_master_from_versions()
    return {
        'ok': True,
        'table_name': safe_table,
        'status': safe_status,
        'status_label': JOB_PROCESS_STATUSES[safe_status],
        'habilitado': safe_status != 'obsoleto',
        'updated_at': updated_at,
        'updated_by': str(updated_by or '').strip(),
        'master_total': master_total,
    }


def bulk_import_to_table(table_name: str, rows: List[Dict]):
    allowed = set(list_version_tables(include_inactive=True))
    if table_name not in allowed:
        logging.warning(f"Tentativa de importação em massa para tabela não permitida: {table_name}")
        return

    init_job_structures()
    conn = get_conn('banco_dados')
    cur = conn.cursor()
    _create_table_if_not_exists(conn, table_name)
    cols = list(JOB_COLUMNS)
    placeholders = ','.join(['?']*len(cols))
    collist = ','.join(cols)
    to_insert = []
    for r in rows:
        item = resolve_job_row_identity({column: r.get(column) for column in cols}, table_name=table_name)
        to_insert.append([item.get(column) for column in cols])
    if to_insert:
        cur.executemany(f'INSERT INTO "{table_name}" ({collist}) VALUES ({placeholders})', to_insert)
    conn.commit()
    conn.close()


def rebuild_master_from_versions() -> int:
    init_job_structures()
    source_tables = list_version_tables()
    active_brands = {
        _normalize_job_identity_token(resolve_job_row_identity({}, table_name=table_name).get('marca'))
        for table_name in source_tables
    }
    for brand, nc_table in (('chery', 'job_nc_chery'), ('changan', 'job_nc_changan')):
        if brand in active_brands and nc_table not in source_tables:
            source_tables.append(nc_table)

    conn = get_conn('banco_dados')
    cur = conn.cursor()

    cur.execute('DELETE FROM Master')
    cols = ', '.join(JOB_COLUMNS)

    for t in source_tables:
        try:
            cur.execute(f'SELECT {cols} FROM "{t}"')
            source_rows = [
                resolve_job_row_identity(dict(row), table_name=t)
                for row in (cur.fetchall() or [])
            ]
            if not source_rows:
                continue
            placeholders = ','.join(['?'] * len(JOB_COLUMNS))
            values = [[item.get(column) for column in JOB_COLUMNS] for item in source_rows]
            cur.executemany(f'INSERT INTO Master ({cols}) VALUES ({placeholders})', values)
        except Exception as e:
            logging.error(f"Falha ao importar a tabela '{t}' para Master: {e}")
            continue
    conn.commit()
    cur.execute('SELECT COUNT(1) FROM Master')
    total = cur.fetchone()[0]
    conn.close()
    return int(total)


def drop_version_table(table_name: str) -> bool:
    allowed = set(list_version_tables(include_inactive=True))
    if table_name not in allowed:
        return False
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        _create_table_if_not_exists(conn, table_name)
        cur.execute(f'DELETE FROM "{table_name}"')
        conn.commit()
        return True
    finally:
        conn.close()


def get_nc_cadastro_catalog() -> dict:
    active_tables = set(list_version_tables())
    process_brands = {
        str(item.get('key') or '').strip().lower(): item
        for item in (get_job_process_availability().get('brands') or [])
    }
    catalog = {}
    for brand, data in NC_BRAND_CATALOG.items():
        process_brand = process_brands.get(brand) or {}
        if not process_brand.get('enabled'):
            continue
        cars = {}
        car_statuses = {}
        version_statuses = {}
        process_cars = {
            str(item.get('key') or '').strip().lower(): item
            for item in (process_brand.get('cars') or [])
        }
        for car, versions in (data.get('cars') or {}).items():
            active_versions = [
                version
                for version in (versions or [])
                if f'job_{brand}_{car}_{version}' in active_tables
            ]
            if not active_versions:
                continue
            process_car = process_cars.get(car) or {}
            process_versions = {
                str(item.get('table_name') or ''): item
                for item in (process_car.get('versions') or [])
            }
            cars[car] = active_versions
            car_statuses[car] = {
                'status': process_car.get('status', 'producao'),
                'status_label': process_car.get('status_label', 'Produção'),
            }
            version_statuses[car] = {
                version: {
                    'status': (process_versions.get(f'job_{brand}_{car}_{version}') or {}).get('status', 'producao'),
                    'status_label': (process_versions.get(f'job_{brand}_{car}_{version}') or {}).get('status_label', 'Produção'),
                }
                for version in active_versions
            }
        if not cars:
            continue
        catalog[brand] = {
            'label': data.get('label') or brand.title(),
            'table': NC_BRAND_TABLES.get(brand, ''),
            'status': process_brand.get('status', 'producao'),
            'status_label': process_brand.get('status_label', 'Produção'),
            'cars': cars,
            'car_statuses': car_statuses,
            'version_statuses': version_statuses,
        }
    return catalog


def _nc_brand_table(brand: str) -> str:
    token = str(brand or '').strip().lower()
    if token not in NC_BRAND_TABLES:
        raise ValueError('Marca inválida para cadastro NC.')
    return NC_BRAND_TABLES[token]


def _normalize_part_numbers(raw_value: str) -> list[str]:
    tokens = re.split(r'[\n,;\r]+', str(raw_value or ''))
    cleaned = []
    seen = set()
    for token in tokens:
        value = str(token or '').strip().upper()
        if not value or value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
    return cleaned


def _safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _normalize_job_identity_token(value: str | None) -> str:
    return str(value or '').strip().lower()


def _job_brand_label(token: str) -> str:
    normalized = _normalize_job_identity_token(token)
    if not normalized:
        return ''
    return JOB_BRAND_LABELS.get(normalized, normalized.title())


def _format_job_label_token(value: str | None) -> str:
    return re.sub(r'\s+', ' ', str(value or '').replace('_', ' ').strip()).strip().upper()


def _job_car_label(value: str | None) -> str:
    token = _normalize_job_identity_token(value)
    labels = {
        'tiggo5': 'Tiggo 5',
        'tiggo7': 'Tiggo 7',
        'tiggo8': 'Tiggo 8',
        'tucson': 'New Tucson',
        'hr': 'HR',
        's202': 'S202',
        'c928': 'C928',
        'c655': 'C655',
    }
    return labels.get(token, _format_job_label_token(value).title())


def _format_job_version_label(car: str | None, version: str | None) -> str:
    version_label = _format_job_label_token(version)
    if not version_label:
        return ''

    car_label = _format_job_label_token(car)
    if not car_label:
        return version_label

    if version_label == car_label or version_label.startswith(f'{car_label} '):
        return version_label

    if re.fullmatch(r'(COMUM|LV\d+)', version_label):
        return f'{car_label} {version_label}'

    return version_label


def _infer_car_from_brand_and_version(brand: str | None, version: str | None) -> str:
    brand_token = _normalize_job_identity_token(brand)
    version_label = _format_job_label_token(version)
    if not brand_token or not version_label:
        return ''

    brand_catalog = NC_BRAND_CATALOG.get(brand_token) or {}
    cars = brand_catalog.get('cars') or {}
    for car_name in cars:
        car_label = _format_job_label_token(car_name)
        if car_label and (version_label == car_label or version_label.startswith(f'{car_label} ')):
            return str(car_name or '').strip()

    matches = []
    for car_name, versions in cars.items():
        normalized_versions = {_format_job_label_token(item) for item in (versions or []) if _format_job_label_token(item)}
        if version_label in normalized_versions:
            matches.append(str(car_name or '').strip())
    if len(matches) == 1:
        return matches[0]
    return ''


def _infer_brand_from_row(row: Optional[Dict]) -> str:
    if not isinstance(row, dict):
        return ''

    explicit = _normalize_job_identity_token(row.get('grupo_envio'))
    if explicit in JOB_BRAND_LABELS:
        return explicit

    haystack = ' '.join(
        str(row.get(key) or '').strip().upper()
        for key in ('versao', 'titulo_op', 'part_name', 'grupo_envio', 'part_number')
    )
    if any(token in haystack for token in ('HYUNDAI', 'TUCSON', 'HR_D984', 'HR_DBLE', 'TL_FLPE')):
        return 'hyundai'
    if any(token in haystack for token in ('CHERY', 'TIGGO', 'T19', 'T1E', 'T18')):
        return 'chery'
    if any(token in haystack for token in ('CHANGAN', 'S202', 'C928', 'C655', 'CS75', 'UNI', 'AVATR')):
        return 'changan'
    return ''


def _infer_job_identity_from_table_name(table_name: str) -> dict:
    raw_name = str(table_name or '').strip()
    normalized = raw_name.lower()
    empty = {'marca': '', 'carro': '', 'versao': ''}
    if not normalized.startswith('job_'):
        return empty

    if normalized.startswith('job_nc_'):
        return {
            'marca': _normalize_job_identity_token(raw_name[len('job_nc_'):]),
            'carro': '',
            'versao': '',
        }

    parts = raw_name.split('_')
    if len(parts) >= 3 and str(parts[-1] or '').lower() == 'nc':
        return {
            'marca': _normalize_job_identity_token(parts[1] if len(parts) > 1 else ''),
            'carro': '',
            'versao': '',
        }

    if len(parts) >= 4:
        return {
            'marca': _normalize_job_identity_token(parts[1]),
            'carro': str(parts[2] or '').strip(),
            'versao': '_'.join(str(part or '').strip() for part in parts[3:] if str(part or '').strip()),
        }

    return empty


def resolve_job_row_identity(row: Optional[Dict], table_name: str = '') -> dict:
    item = dict(row or {})
    table_identity = _infer_job_identity_from_table_name(table_name)

    table_marca = _normalize_job_identity_token(table_identity.get('marca'))
    table_car = str(table_identity.get('carro') or '').strip()
    table_versao = str(table_identity.get('versao') or '').strip()

    marca = (
        table_marca
        or _normalize_job_identity_token(item.get('marca'))
        or _infer_brand_from_row(item)
    )
    versao = table_versao or str(item.get('versao') or '').strip()
    inferred_car = _infer_car_from_brand_and_version(marca, versao)
    explicit_car = table_car or str(item.get('carro') or '').strip()
    if explicit_car and inferred_car:
        if _format_job_label_token(explicit_car) == _format_job_label_token(versao):
            explicit_car = inferred_car
    carro = explicit_car or inferred_car or str(item.get('titulo_op') or '').strip()
    versao = _format_job_version_label(carro, versao)

    item['marca'] = marca
    item['carro'] = carro
    item['versao'] = versao
    item['marca_label'] = _job_brand_label(marca)
    return item


def _build_nc_row(
    brand: str,
    car: str,
    version: str,
    part_number: str,
    seq_index: int,
    row_payload: Optional[Dict] = None,
) -> dict:
    now = datetime.now()
    payload = row_payload or {}
    seq = f"NC-{brand.upper()}-{now.strftime('%Y%m%d%H%M%S')}-{seq_index:03d}"
    part_number_value = str(part_number or payload.get('part_number') or '').strip().upper()
    part_name_value = str(payload.get('part_name') or '').strip()
    part_name_eng_value = str(payload.get('part_name_eng') or '').strip()
    version_label = _format_job_version_label(car, version)
    return {
        'seq': str(payload.get('seq') or '').strip() or seq,
        'data_it': str(payload.get('data_it') or '').strip() or now.strftime('%Y-%m-%d'),
        'predio': str(payload.get('predio') or '').strip(),
        'aps': str(payload.get('aps') or '').strip(),
        'titulo_op': str(payload.get('titulo_op') or '').strip() or str(car or '').strip(),
        'part_number': part_number_value,
        'part_name_eng': part_name_eng_value,
        'part_name': part_name_value,
        'versao': version_label,
        'estacao': str(payload.get('estacao') or '').strip(),
        'lado': str(payload.get('lado') or '').strip(),
        'grupo_envio': str(payload.get('grupo_envio') or '').strip() or str(brand or '').strip().upper(),
        'range': str(payload.get('range') or '').strip(),
        'qtd_carro': _safe_int(payload.get('qtd_carro'), 0),
        'imagem_url': str(payload.get('imagem_url') or '').strip(),
        'grau_peca': str(payload.get('grau_peca') or '').strip() or 'NC',
        'marca': str(brand or '').strip().lower(),
        'carro': str(car or '').strip(),
    }


def insert_nc_part_numbers(
    brand: str,
    car: str,
    version: str,
    parts_input: str = '',
    row_payload: Optional[Dict] = None,
) -> dict:
    init_job_structures()
    brand_token = str(brand or '').strip().lower()
    if brand_token not in NC_BRAND_CATALOG:
        raise ValueError('Marca inválida.')

    valid_cars = NC_BRAND_CATALOG[brand_token].get('cars') or {}
    car_token = str(car or '').strip().lower()
    if car_token not in valid_cars:
        raise ValueError('Carro inválido para a marca selecionada.')

    version_token = str(version or '').strip()
    if version_token not in set(valid_cars.get(car_token) or []):
        raise ValueError('Versão inválida para o carro selecionado.')

    table_name = _nc_brand_table(brand_token)
    cols = list(JOB_COLUMNS)
    placeholders = ','.join(['?'] * len(cols))
    values = []
    created_items = []

    if row_payload:
        part_number = str((row_payload or {}).get('part_number') or '').strip().upper()
        part_name = str((row_payload or {}).get('part_name') or '').strip()
        if not part_number:
            raise ValueError('Part Number é obrigatório.')
        if not part_name:
            raise ValueError('Part Name é obrigatório.')

        item = _build_nc_row(brand_token, car_token, version_token, part_number, 1, row_payload=row_payload)
        created_items.append(item)
        values.append([item.get(col) for col in cols])
    else:
        part_numbers = _normalize_part_numbers(parts_input)
        if not part_numbers:
            raise ValueError('Informe pelo menos um Part Number para cadastro.')

        for idx, pn in enumerate(part_numbers, start=1):
            item = _build_nc_row(brand_token, car_token, version_token, pn, idx)
            created_items.append(item)
            values.append([item.get(col) for col in cols])

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.executemany(
            f'INSERT INTO "{table_name}" ({", ".join(cols)}) VALUES ({placeholders})',
            values,
        )
        cur.executemany(
            f'INSERT INTO "Master" ({", ".join(cols)}) VALUES ({placeholders})',
            values,
        )
        conn.commit()
    finally:
        conn.close()

    return {
        'ok': True,
        'table': table_name,
        'created': len(created_items),
        'items': created_items,
    }


def list_nc_part_numbers(brand: str, q: str = '', limit: int = 50, offset: int = 0) -> dict:
    init_job_structures()
    table_name = _nc_brand_table(brand)

    safe_limit = max(min(int(limit or 50), 500), 1)
    safe_offset = max(int(offset or 0), 0)
    query = str(q or '').strip()

    where_sql = ''
    params: list = []
    if query:
        like = f'%{query}%'
        where_sql = 'WHERE UPPER(COALESCE(part_number, "")) LIKE UPPER(?) OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) OR UPPER(COALESCE(part_name_eng, "")) LIKE UPPER(?) OR UPPER(COALESCE(titulo_op, "")) LIKE UPPER(?) OR UPPER(COALESCE(versao, "")) LIKE UPPER(?) OR UPPER(COALESCE(marca, "")) LIKE UPPER(?) OR UPPER(COALESCE(carro, "")) LIKE UPPER(?)'
        params = [like, like, like, like, like, like, like]

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM "{table_name}" {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT rowid as row_id, {", ".join(JOB_COLUMNS)}
              FROM "{table_name}"
              {where_sql}
             ORDER BY rowid DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, safe_limit, safe_offset],
        )
        items = [resolve_job_row_identity(dict(row), table_name=table_name) for row in (cur.fetchall() or [])]
    finally:
        conn.close()

    return {
        'ok': True,
        'table': table_name,
        'total': total,
        'limit': safe_limit,
        'offset': safe_offset,
        'items': items,
    }


def delete_nc_part_number(brand: str, row_id: int) -> dict:
    init_job_structures()
    table_name = _nc_brand_table(brand)

    safe_row_id = int(row_id or 0)
    if safe_row_id <= 0:
        raise ValueError('Row ID inválido.')

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(
            f'SELECT {", ".join(JOB_COLUMNS)} FROM "{table_name}" WHERE rowid = ?',
            (safe_row_id,),
        )
        row = cur.fetchone()
        if not row:
            return {
                'ok': False,
                'deleted': 0,
                'deleted_master': 0,
                'table': table_name,
                'row_id': safe_row_id,
            }

        row_values = [row[index] for index, _column in enumerate(JOB_COLUMNS)]

        cur.execute(f'DELETE FROM "{table_name}" WHERE rowid = ?', (safe_row_id,))
        deleted = int(cur.rowcount or 0)

        deleted_master = 0
        if deleted:
            where_parts = []
            params: list = []
            for column, value in zip(JOB_COLUMNS, row_values):
                if value is None:
                    where_parts.append(f'"{column}" IS NULL')
                else:
                    where_parts.append(f'"{column}" = ?')
                    params.append(value)

            cur.execute(
                f'SELECT rowid FROM "Master" WHERE {" AND ".join(where_parts)} ORDER BY rowid DESC LIMIT 1',
                params,
            )
            master_row = cur.fetchone()
            if master_row:
                cur.execute('DELETE FROM "Master" WHERE rowid = ?', (master_row[0],))
                deleted_master = int(cur.rowcount or 0)

        conn.commit()
        return {
            'ok': True,
            'deleted': deleted,
            'deleted_master': deleted_master,
            'table': table_name,
            'row_id': safe_row_id,
        }
    finally:
        conn.close()
