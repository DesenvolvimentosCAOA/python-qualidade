"""FQE > Campanhas: cadastro (modelo/versão + lista de VINs + problema), lançamento por VIN e histórico.

Substitui a página única SQE > Registros > Campanhas. A tabela antiga (`bd_campanhas_reparo_inspecao`, banco SQE)
é preservada sem alterações; seus IDs continuam reservados na numeração CAM-XXX-YY.
"""
from __future__ import annotations

import re
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.routes.fqe.estoque_cbu import _query_catalog, _vehicle_image
from app.timezone_utils import brasilia_now


CAMPAIGNS_TABLE = 'bd_fqe_campanhas'
VINS_TABLE = 'bd_fqe_campanhas_vins'
LAUNCHES_TABLE = 'bd_fqe_campanhas_lancamentos'
LEGACY_TABLE = 'bd_campanhas_reparo_inspecao'  # SQE (somente leitura, para reservar IDs antigos)

RESULTS = ('Com problema', 'Sem problema')
PENDING = 'Pendente'
MAX_VINS = 5000
PAGE_SIZE = 50
# ISO 3779: 17 caracteres, sem I, O e Q.
VIN_PATTERN = re.compile(r'^[A-HJ-NPR-Z0-9]{17}$')
VIN_SUFFIX_PATTERN = re.compile(r'^[A-HJ-NPR-Z0-9]{6,16}$')
CAMPAIGN_ID_PATTERN = re.compile(r'^CAM-\d{3,}-\d{2}$')


def _text(value: Any) -> str:
    return str(value or '').strip()


def _error(message: str, status: int = 400, **extra):
    return jsonify({'ok': False, 'error': message, **extra}), status


def ensure_schema() -> None:
    with get_schema_lock('fqe'):
        conn = get_conn('fqe')
        try:
            conn.execute(f'''
                CREATE TABLE IF NOT EXISTS {CAMPAIGNS_TABLE} (
                    id_campanha TEXT PRIMARY KEY,
                    carro TEXT NOT NULL,
                    versao TEXT NOT NULL,
                    problema TEXT NOT NULL,
                    criado_em TEXT NOT NULL,
                    criado_por TEXT
                )''')
            conn.execute(f'''
                CREATE TABLE IF NOT EXISTS {VINS_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_campanha TEXT NOT NULL,
                    vin TEXT NOT NULL,
                    resultado TEXT NOT NULL DEFAULT '',
                    observacao TEXT,
                    lancado_em TEXT,
                    lancado_por TEXT,
                    UNIQUE (id_campanha, vin)
                )''')
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{VINS_TABLE}_vin ON {VINS_TABLE}(vin)')
            # Histórico de lançamentos: toda alteração de resultado fica rastreável.
            conn.execute(f'''
                CREATE TABLE IF NOT EXISTS {LAUNCHES_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_campanha TEXT NOT NULL,
                    vin TEXT NOT NULL,
                    resultado TEXT NOT NULL,
                    resultado_anterior TEXT,
                    observacao TEXT,
                    lancado_em TEXT NOT NULL,
                    lancado_por TEXT
                )''')
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{LAUNCHES_TABLE}_campanha ON {LAUNCHES_TABLE}(id_campanha, vin)'
            )
            conn.commit()
        finally:
            conn.close()


def parse_vins(raw: Any) -> dict[str, list[str]]:
    """Lista colada (linhas, vírgulas, ponto e vírgula, tabs ou espaços) -> VINs válidos, inválidos e repetidos."""
    valid: list[str] = []
    invalid: list[str] = []
    duplicated: list[str] = []
    seen: set[str] = set()
    for token in re.split(r'[\s,;]+', str(raw or '')):
        vin = token.strip().upper()
        if not vin:
            continue
        if not VIN_PATTERN.fullmatch(vin):
            invalid.append(vin)
        elif vin in seen:
            duplicated.append(vin)
        else:
            seen.add(vin)
            valid.append(vin)
    return {'valid': valid, 'invalid': invalid, 'duplicated': duplicated}


def _catalog_versions(carro: str) -> list[str]:
    return [item['nome'] for item in _query_catalog({'carro': carro}).get('modelos', [])]


def _next_campaign_id(conn, year: int) -> str:
    suffix = f'{year % 100:02d}'
    numbers = [
        row[0] for row in conn.execute(
            f'SELECT id_campanha FROM {CAMPAIGNS_TABLE} WHERE id_campanha LIKE ?', (f'CAM-%-{suffix}',)
        ).fetchall()
    ]
    legacy = get_conn('sqe')
    try:
        if legacy.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (LEGACY_TABLE,)
        ).fetchone():
            numbers += [
                row[0] for row in legacy.execute(
                    f'SELECT id_campanha FROM {LEGACY_TABLE} WHERE id_campanha LIKE ?', (f'CAM-%-{suffix}',)
                ).fetchall()
            ]
    finally:
        legacy.close()
    highest = 0
    for value in numbers:
        match = re.fullmatch(rf'CAM-(\d+)-{suffix}', _text(value))
        if match:
            highest = max(highest, int(match.group(1)))
    return f'CAM-{highest + 1:03d}-{suffix}'


def _display_datetime(value: Any) -> str:
    raw = _text(value)
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?', raw)
    if not match:
        return raw or '-'
    date_part = f'{match[3]}/{match[2]}/{match[1]}'
    return f'{date_part} {match[4]}:{match[5]}' if match[4] else date_part


def _campaign_summaries(conn, campaign_id: str | None = None) -> list[dict[str, Any]]:
    where = 'WHERE c.id_campanha = ?' if campaign_id else ''
    rows = conn.execute(f'''
        SELECT c.id_campanha, c.carro, c.versao, c.problema, c.criado_em, c.criado_por,
               COUNT(v.id) AS total,
               SUM(CASE WHEN v.resultado = 'Com problema' THEN 1 ELSE 0 END) AS com_problema,
               SUM(CASE WHEN v.resultado = 'Sem problema' THEN 1 ELSE 0 END) AS sem_problema,
               MAX(v.lancado_em) AS ultimo_lancamento
          FROM {CAMPAIGNS_TABLE} c
          LEFT JOIN {VINS_TABLE} v ON v.id_campanha = c.id_campanha
          {where}
         GROUP BY c.id_campanha
         ORDER BY c.criado_em DESC, c.id_campanha DESC
    ''', (campaign_id,) if campaign_id else ()).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        total = int(item['total'] or 0)
        com = int(item['com_problema'] or 0)
        sem = int(item['sem_problema'] or 0)
        verified = com + sem
        item.update({
            'total': total,
            'com_problema': com,
            'sem_problema': sem,
            'verificados': verified,
            'pendentes': total - verified,
            'progresso': round(verified * 100.0 / total, 1) if total else 0.0,
            'incidencia': round(com * 100.0 / verified, 1) if verified else 0.0,
            'status': 'Concluída' if total and verified == total else 'Em andamento',
            'criado_em_display': _display_datetime(item['criado_em']),
            'ultimo_lancamento_display': _display_datetime(item['ultimo_lancamento']) if item['ultimo_lancamento'] else '-',
            'imagem': _vehicle_image(item['carro'], item['versao']),
        })
        items.append(item)
    return items


# ----- Páginas -----

def _page(template: str, page_title: str):
    ensure_schema()
    return render_template(f'fqe/campanhas/{template}', system_name='fqe', page_title=page_title)


@bp.get('/fqe/campanhas/cadastrar')
@login_required
def fqe_campanhas_cadastrar():
    return _page('cadastrar.html', 'Cadastrar Campanhas')


@bp.get('/fqe/campanhas/lancar')
@login_required
def fqe_campanhas_lancar():
    return _page('lancar.html', 'Lançar Dados')


@bp.get('/fqe/campanhas/historico')
@login_required
def fqe_campanhas_historico():
    return _page('historico.html', 'Verificar Campanhas/Histórico')


# ----- API -----

@bp.get('/fqe/campanhas/catalogo')
@login_required
def fqe_campanhas_catalogo():
    catalog = _query_catalog({'carro': _text(request.args.get('carro'))})
    return jsonify({'ok': True, 'veiculos': catalog.get('veiculos', []), 'modelos': catalog.get('modelos', [])})


@bp.post('/fqe/campanhas')
@login_required
def fqe_campanhas_criar():
    payload = request.get_json(silent=True) or {}
    carro = _text(payload.get('carro'))
    versao = _text(payload.get('versao'))
    problema = ' '.join(_text(payload.get('problema')).split())[:2000]
    if not carro or not versao or versao not in _catalog_versions(carro):
        return _error('Selecione um modelo e uma versão do catálogo FQE.')
    if not problema:
        return _error('Descreva o problema a ser investigado.')
    vins = parse_vins(payload.get('vins'))
    if vins['invalid']:
        return _error(
            f'{len(vins["invalid"])} VIN(s) inválido(s). Cada VIN deve ter 17 caracteres (sem I, O e Q).',
            invalid=vins['invalid'][:50],
        )
    if not vins['valid']:
        return _error('Informe a lista de VINs da campanha.')
    if len(vins['valid']) > MAX_VINS:
        return _error(f'Uma campanha aceita até {MAX_VINS} VINs por cadastro.')

    ensure_schema()
    now = brasilia_now()
    conn = get_conn('fqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        campaign_id = _next_campaign_id(conn, now.year)
        conn.execute(
            f'INSERT INTO {CAMPAIGNS_TABLE} (id_campanha, carro, versao, problema, criado_em, criado_por) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (campaign_id, carro, versao, problema, now.isoformat(timespec='seconds'), session.get('username', '')),
        )
        conn.executemany(
            f'INSERT INTO {VINS_TABLE} (id_campanha, vin) VALUES (?, ?)',
            [(campaign_id, vin) for vin in vins['valid']],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({
        'ok': True,
        'id_campanha': campaign_id,
        'total_vins': len(vins['valid']),
        'duplicados_ignorados': len(vins['duplicated']),
        'message': f'Campanha {campaign_id} cadastrada com {len(vins["valid"])} VIN(s).',
    }), 201


@bp.get('/fqe/campanhas/lista')
@login_required
def fqe_campanhas_lista():
    ensure_schema()
    conn = get_conn('fqe')
    try:
        campaigns = _campaign_summaries(conn)
    finally:
        conn.close()
    return jsonify({'ok': True, 'campaigns': campaigns})


def _valid_campaign_id(campaign_id: str) -> bool:
    return bool(CAMPAIGN_ID_PATTERN.fullmatch(_text(campaign_id)))


@bp.get('/fqe/campanhas/<campaign_id>/vins')
@login_required
def fqe_campanhas_vins(campaign_id: str):
    if not _valid_campaign_id(campaign_id):
        return _error('Campanha não encontrada.', 404)
    status = _text(request.args.get('status'))
    query = _text(request.args.get('q')).upper()[:17]
    page = max(1, min(request.args.get('page', 1, type=int) or 1, 100000))
    ensure_schema()
    conn = get_conn('fqe')
    try:
        summary = _campaign_summaries(conn, campaign_id)
        if not summary:
            return _error('Campanha não encontrada.', 404)
        where = ['id_campanha = ?']
        params: list[Any] = [campaign_id]
        if status == PENDING:
            where.append("resultado = ''")
        elif status in RESULTS:
            where.append('resultado = ?')
            params.append(status)
        if query:
            where.append('vin LIKE ?')
            params.append(f'%{query}%')
        where_sql = ' AND '.join(where)
        total = conn.execute(f'SELECT COUNT(*) FROM {VINS_TABLE} WHERE {where_sql}', params).fetchone()[0]
        rows = conn.execute(
            f'''SELECT vin, resultado, observacao, lancado_em, lancado_por FROM {VINS_TABLE}
                 WHERE {where_sql}
                 ORDER BY CASE WHEN resultado = '' THEN 1 ELSE 0 END, lancado_em DESC, vin
                 LIMIT ? OFFSET ?''',
            (*params, PAGE_SIZE, (page - 1) * PAGE_SIZE),
        ).fetchall()
    finally:
        conn.close()
    items = [{
        **dict(row),
        'resultado': row['resultado'] or PENDING,
        'lancado_em_display': _display_datetime(row['lancado_em']) if row['lancado_em'] else '-',
    } for row in rows]
    return jsonify({
        'ok': True, 'campaign': summary[0], 'items': items, 'total': total,
        'page': page, 'pages': max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE),
    })


def _match_vin(conn, campaign_id: str, typed: str) -> tuple[dict | None, str | None]:
    """VIN completo ou final do VIN (6 a 16 caracteres, desde que único na campanha)."""
    vin = typed.strip().upper()
    if VIN_PATTERN.fullmatch(vin):
        row = conn.execute(
            f'SELECT * FROM {VINS_TABLE} WHERE id_campanha = ? AND vin = ?', (campaign_id, vin)
        ).fetchone()
        return (dict(row), None) if row else (None, f'O VIN {vin} não faz parte desta campanha.')
    if VIN_SUFFIX_PATTERN.fullmatch(vin):
        rows = conn.execute(
            f'SELECT * FROM {VINS_TABLE} WHERE id_campanha = ? AND vin LIKE ? LIMIT 2', (campaign_id, f'%{vin}')
        ).fetchall()
        if len(rows) == 1:
            return dict(rows[0]), None
        if not rows:
            return None, f'Nenhum VIN desta campanha termina com {vin}.'
        return None, f'Mais de um VIN termina com {vin}. Digite o VIN completo.'
    return None, 'Digite o VIN completo (17 caracteres) ou os últimos 6 a 16 caracteres.'


@bp.get('/fqe/campanhas/<campaign_id>/consultar')
@login_required
def fqe_campanhas_consultar(campaign_id: str):
    """Confere se o VIN pertence à campanha e mostra o resultado já lançado (sem gravar)."""
    if not _valid_campaign_id(campaign_id):
        return _error('Campanha não encontrada.', 404)
    ensure_schema()
    conn = get_conn('fqe')
    try:
        if not _campaign_summaries(conn, campaign_id):
            return _error('Campanha não encontrada.', 404)
        row, message = _match_vin(conn, campaign_id, _text(request.args.get('vin')))
    finally:
        conn.close()
    if not row:
        return _error(message, 404, in_campaign=False)
    return jsonify({
        'ok': True, 'in_campaign': True, 'vin': row['vin'],
        'resultado': row['resultado'] or PENDING, 'observacao': row['observacao'] or '',
        'lancado_em_display': _display_datetime(row['lancado_em']) if row['lancado_em'] else '-',
        'lancado_por': row['lancado_por'] or '',
    })


@bp.post('/fqe/campanhas/<campaign_id>/lancamentos')
@login_required
def fqe_campanhas_lancar_vin(campaign_id: str):
    if not _valid_campaign_id(campaign_id):
        return _error('Campanha não encontrada.', 404)
    payload = request.get_json(silent=True) or {}
    resultado = _text(payload.get('resultado'))
    if resultado not in RESULTS:
        return _error('Informe se o VIN tem o problema.')
    observacao = ' '.join(_text(payload.get('observacao')).split())[:1000]
    confirm_change = str(payload.get('confirmar_alteracao') or '').lower() in {'1', 'true', 'sim'}
    ensure_schema()
    now = brasilia_now().isoformat(timespec='seconds')
    user = session.get('username', '')
    conn = get_conn('fqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        if not conn.execute(f'SELECT 1 FROM {CAMPAIGNS_TABLE} WHERE id_campanha = ?', (campaign_id,)).fetchone():
            conn.rollback()
            return _error('Campanha não encontrada.', 404)
        row, message = _match_vin(conn, campaign_id, _text(payload.get('vin')))
        if not row:
            conn.rollback()
            return _error(message, 404, in_campaign=False)
        previous = row['resultado'] or ''
        if previous and previous != resultado and not confirm_change:
            conn.rollback()
            return _error(
                f'O VIN {row["vin"]} já foi lançado como "{previous}" em '
                f'{_display_datetime(row["lancado_em"])}. Confirme para alterar.',
                409, needs_confirmation=True, vin=row['vin'], resultado_atual=previous,
            )
        conn.execute(
            f'UPDATE {VINS_TABLE} SET resultado = ?, observacao = ?, lancado_em = ?, lancado_por = ? WHERE id = ?',
            (resultado, observacao or None, now, user, row['id']),
        )
        conn.execute(
            f'INSERT INTO {LAUNCHES_TABLE} (id_campanha, vin, resultado, resultado_anterior, observacao, lancado_em, lancado_por) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (campaign_id, row['vin'], resultado, previous or None, observacao or None, now, user),
        )
        conn.commit()
        summary = _campaign_summaries(conn, campaign_id)[0]
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()
    action = 'alterado para' if previous and previous != resultado else 'lançado como'
    return jsonify({
        'ok': True, 'vin': row['vin'], 'resultado': resultado, 'campaign': summary,
        'message': f'VIN {row["vin"]} {action} "{resultado}".',
    })
