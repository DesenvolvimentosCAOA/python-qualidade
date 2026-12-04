from __future__ import annotations

from datetime import date
from io import BytesIO
import logging
import os
import re
from uuid import uuid4

from flask import abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from PIL import Image, ImageOps, UnidentifiedImageError
try:
    from pillow_heif import register_heif_opener
except (ImportError, OSError):
    register_heif_opener = None
else:
    register_heif_opener()
from werkzeug.exceptions import HTTPException

from app.db_sqlite import SALVAGE_COLUMNS, get_conn, init_salvage
from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.routes.banco_dados.job_carros_model import get_job_process_availability
from app.timezone_utils import brasilia_now


PHOTO_DIR = r'D:\Salvage\Registros de Peças'
logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ID_PATTERN = re.compile(r'^SVG-\d{4}_[0-9]{2}$')
LEGACY_BQR_PATTERN = re.compile(r'^[A-Z0-9][A-Z0-9_-]{0,79}$')
ORIGIN_BUILDINGS = (
    'BODY SHOP', 'PAINT SHOP', 'TRIM SHOP', 'SMALL PARTS', 'FAI',
    'PDI', 'WH01', 'WH180', 'PRÉDIO 11', 'DOWON', 'RG LOG',
)
PART_STATUSES = ('Reparo', 'Refugo', 'Improcedente')
# Validação 1 (somente peças com status Reparo) e Validação 2 (final), conforme o esboço do fluxo.
REPAIR_RESULTS = ('Reparado', 'Não reparável')
REPAIR_TYPE_SUGGESTIONS = ('Ajuste', 'Limpeza', 'Pintura', 'Polimento', 'Retrabalho', 'Solda', 'Substituição de subparte')
FINAL_RESULTS = ('Aprovado', 'Reprovado')
FINAL_DESTINATIONS = ('Retorno à linha', 'Estoque', 'Descarte', 'Devolução ao fornecedor', 'Pós-venda')
STAGES = {
    'validacao1': 'Aguardando validação 1',
    'validacao2': 'Aguardando validação final',
    'concluido': 'Concluído',
    'cancelado': 'Cancelado',
}
# Mesma regra de _stage(), em SQL, para filtrar e contar na listagem.
STAGE_SQL = (
    "CASE WHEN arquivado = 1 THEN 'cancelado' "
    "WHEN TRIM(COALESCE(validacao2_em, '')) != '' OR TRIM(COALESCE(validacao_final, '')) != '' THEN 'concluido' "
    "WHEN \"status_peça\" = 'Reparo' AND TRIM(COALESCE(validacao1_em, '')) = '' "
    "AND TRIM(COALESCE(reparo, '')) = '' THEN 'validacao1' ELSE 'validacao2' END"
)
PHOTO_FIELDS = {'etiqueta': 'foto_etiqueta', 'peca': 'foto_peca', 'reparo': 'foto_reparo'}
IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP', 'BMP', 'GIF', 'TIFF', 'HEIF'}
MAX_IMAGE_DIMENSION = 2200


def _photo_dir() -> str:
    return os.environ.get('QAPP_SALVAGE_PHOTO_DIR') or PHOTO_DIR


def _stored_photo_path(record: dict, filename: str) -> str | None:
    base = _photo_dir()
    bqr = str(record.get('bqr') or '').strip().upper()
    locations = [record['id_svg']]
    if bqr and LEGACY_BQR_PATTERN.fullmatch(bqr):
        locations.append(bqr)
    locations.append('')
    for folder in locations:
        path = os.path.join(base, folder, filename) if folder else os.path.join(base, filename)
        if os.path.isfile(path):
            return path
    return None


def _available_versions() -> list[dict]:
    versions = []
    for brand in get_job_process_availability().get('brands', []):
        if not brand.get('enabled'):
            continue
        for car in brand.get('cars', []):
            if not car.get('enabled'):
                continue
            for version in car.get('versions', []):
                if version.get('enabled'):
                    versions.append({
                        'marca': brand['key'],
                        'marca_label': brand['label'],
                        'carro': car['label'],
                        'versao': version['versao'],
                        'table_name': version['table_name'],
                        'status_label': version.get('status_label', ''),
                    })
    return versions


def _job_part(table_name: str, part_number: str) -> dict | None:
    if not re.fullmatch(r'[A-Za-z0-9_-]+', table_name):
        return None
    conn = get_conn('banco_dados')
    try:
        row = conn.execute(
            f'SELECT part_number, part_name FROM "{table_name}" '
            'WHERE UPPER(TRIM(part_number)) = UPPER(TRIM(?)) LIMIT 1',
            (part_number,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _validated_image(upload) -> tuple[bytes, str]:
    if not upload or not upload.filename:
        raise ValueError('Envie as fotos da etiqueta e da peça.')
    content = upload.stream.read(MAX_IMAGE_BYTES + 1)
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise ValueError('Cada foto deve ter até 10 MB.')
    try:
        with Image.open(BytesIO(content)) as image:
            if image.format not in IMAGE_FORMATS:
                raise ValueError('Formato de imagem não suportado. Use JPG, PNG, WEBP ou HEIC.')
            image.seek(0)
            image.load()
            oriented = ImageOps.exif_transpose(image)
            oriented.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)
            if oriented.mode != 'RGB':
                rgba = oriented.convert('RGBA')
                rgb = Image.new('RGB', rgba.size, 'white')
                rgb.paste(rgba, mask=rgba.getchannel('A'))
            else:
                rgb = oriented
            output = BytesIO()
            rgb.save(output, format='JPEG', quality=78, optimize=True)
            return output.getvalue(), '.jpg'
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError('Não foi possível ler a foto. Use uma imagem JPG, PNG, WEBP ou HEIC válida.') from exc


def _next_id(cur, year: int) -> str:
    yy = year % 100
    for row in cur.execute(
        'SELECT numero FROM bd_svg_reusable_ids WHERE ano = ? ORDER BY liberado_em, numero',
        (year,),
    ).fetchall():
        candidate = f'SVG-{int(row[0]):04d}_{yy:02d}'
        occupied = any(cur.execute(
            f'SELECT 1 FROM "{table_name}" WHERE id_svg = ? LIMIT 1', (candidate,)
        ).fetchone() for table_name in ('bd_svg_registros', 'bd_svg_arquivo'))
        cur.execute(
            'DELETE FROM bd_svg_reusable_ids WHERE ano = ? AND numero = ?',
            (year, row[0]),
        )
        if not occupied:
            return candidate
    greatest = 0
    for table_name in ('bd_svg_registros', 'bd_svg_arquivo'):
        rows = cur.execute(
            f'SELECT id_svg FROM "{table_name}" WHERE id_svg LIKE ?',
            (f'SVG-%_{yy:02d}',),
        ).fetchall()
        for row in rows:
            match = re.fullmatch(rf'SVG-(\d{{4}})_{yy:02d}', row[0] or '')
            if match:
                greatest = max(greatest, int(match.group(1)))
    sequence = cur.execute(
        'SELECT ultimo_numero FROM bd_svg_sequence WHERE ano = ?', (year,)
    ).fetchone()
    next_number = max(greatest, int(sequence[0]) if sequence else 0) + 1
    if next_number > 9999:
        raise ValueError('A sequência anual de IDs Salvage está esgotada.')
    cur.execute(
        'INSERT INTO bd_svg_sequence (ano, ultimo_numero) VALUES (?, ?) '
        'ON CONFLICT(ano) DO UPDATE SET ultimo_numero = excluded.ultimo_numero',
        (year, next_number),
    )
    return f'SVG-{next_number:04d}_{yy:02d}'


def _find_record(conn, record_id: str) -> dict | None:
    for table_name in ('bd_svg_registros', 'bd_svg_arquivo'):
        row = conn.execute(
            f'SELECT * FROM "{table_name}" WHERE id_svg = ? LIMIT 1', (record_id,)
        ).fetchone()
        if row:
            return {**dict(row), 'arquivado': table_name == 'bd_svg_arquivo'}
    return None


def _stage(record: dict) -> str:
    if record.get('arquivado'):
        return 'cancelado'
    if str(record.get('validacao2_em') or '').strip() or str(record.get('validacao_final') or '').strip():
        return 'concluido'
    if (record.get('status_peça') == 'Reparo' and not str(record.get('validacao1_em') or '').strip()
            and not str(record.get('reparo') or '').strip()):
        return 'validacao1'
    return 'validacao2'


def _safe_photo_name(record_id: str, filename: str | None) -> str | None:
    name = str(filename or '')
    if not name or os.path.basename(name) != name or not name.startswith(record_id):
        return None
    return name


def _display_date(value: str | None) -> str:
    raw = str(value or '').strip()
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})', raw)
    return f'{match[3]}/{match[2]}/{match[1]}' if match else raw or '—'


def _display_datetime(value: str | None) -> str:
    raw = str(value or '').strip()
    match = re.match(r'^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})', raw)
    return f'{match[3]}/{match[2]}/{match[1]} {match[4]}:{match[5]}' if match else _display_date(raw)


def _creation_error(message: str):
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'ok': False, 'error': message}), 400
    flash(message, 'error')
    return redirect(url_for('main.salvage_registros_gerar_id'))


# Cada etapa é uma página própria do menu Salvage > Registros (endpoint e permissão próprios).
PAGE_ENDPOINTS = {
    'registrar': 'main.salvage_registros_gerar_id',
    'validar': 'main.salvage_registros_validacao',
    'acompanhar': 'main.salvage_registros_historico',
    'cancelar': 'main.salvage_registros_cancelar_ids',
}
PAGE_TITLES = {
    'registrar': 'Gerar ID',
    'validar': 'Validação',
    'acompanhar': 'Histórico',
    'cancelar': 'Cancelar ID',
}


def _render_ids_page(mode: str):
    init_salvage()
    query = request.args.get('q', '').strip()[:100]
    page = max(1, min(request.args.get('page', 1, type=int), 10000))
    stage_filter = request.args.get('etapa', '')
    allowed_stages = {
        'validar': ('validacao1', 'validacao2'),
        'cancelar': ('validacao1', 'validacao2', 'concluido'),
    }.get(mode, tuple(STAGES))
    if stage_filter not in allowed_stages:
        stage_filter = ''
    records = []
    total = 0
    counts = {key: 0 for key in STAGES}
    selected = None
    conn = get_conn('salvage')
    try:
        union = ' UNION ALL '.join(
            f'SELECT id_svg, part_numer, Part_name, carro, modelo, data, quantidade, '
            f'"status_peça", defeito, reparo, validacao1_em, validacao_final, validacao2_em, '
            f'destino_final, eficiencia_reparo, {1 if table == "bd_svg_arquivo" else 0} AS arquivado '
            f'FROM "{table}"'
            for table in ('bd_svg_registros', 'bd_svg_arquivo')
        )
        staged = f'SELECT *, "status_peça" AS status_peca, {STAGE_SQL} AS etapa FROM ({union})'
        for row in conn.execute(f'SELECT etapa, COUNT(*) FROM ({staged}) GROUP BY etapa').fetchall():
            counts[row[0]] = row[1]
        if mode in {'validar', 'acompanhar', 'cancelar'}:
            stages = (stage_filter,) if stage_filter else allowed_stages
            where = [f'etapa IN ({", ".join("?" for _ in stages)})']
            params = list(stages)
            if query:
                where.append('(id_svg LIKE ? OR part_numer LIKE ? OR Part_name LIKE ?)')
                params.extend((f'%{query}%',) * 3)
            filter_sql = ' WHERE ' + ' AND '.join(where)
            # Fila de validação: mais antigos primeiro; histórico e cancelamento: mais recentes primeiro.
            order = 'data ASC, id_svg ASC' if mode == 'validar' else 'data DESC, id_svg DESC'
            total = conn.execute(f'SELECT COUNT(*) FROM ({staged}){filter_sql}', params).fetchone()[0]
            records = [dict(row) for row in conn.execute(
                f'SELECT * FROM ({staged}){filter_sql} ORDER BY {order} LIMIT 25 OFFSET ?',
                (*params, (page - 1) * 25),
            ).fetchall()]
            record_id = request.args.get('view', '')
            if mode in {'validar', 'acompanhar'} and ID_PATTERN.fullmatch(record_id):
                selected = _find_record(conn, record_id)
                if selected:
                    selected['etapa'] = _stage(selected)
    finally:
        conn.close()
    return render_template(
        'salvage/registros_ids.html', system_name='salvage', mode=mode,
        page_endpoint=PAGE_ENDPOINTS[mode], page_title=PAGE_TITLES[mode],
        records=records, total=total, page=page, query=query, selected=selected,
        stage_filter=stage_filter, allowed_stages=allowed_stages, stages=STAGES, counts=counts,
        origin_buildings=ORIGIN_BUILDINGS, part_statuses=PART_STATUSES,
        repair_results=REPAIR_RESULTS, repair_types=REPAIR_TYPE_SUGGESTIONS,
        final_results=FINAL_RESULTS, final_destinations=FINAL_DESTINATIONS,
        today=brasilia_now().date().isoformat(),
        can_delete=bool(get_profile_and_permissions()[0].get('is_admin')),
        display_date=_display_date, display_datetime=_display_datetime,
    )


@bp.get('/salvage/registros/gerar-id')
@login_required
def salvage_registros_gerar_id():
    return _render_ids_page('registrar')


@bp.get('/salvage/registros/validacao')
@login_required
def salvage_registros_validacao():
    return _render_ids_page('validar')


@bp.get('/salvage/registros/historico')
@login_required
def salvage_registros_historico():
    return _render_ids_page('acompanhar')


@bp.get('/salvage/registros/cancelar')
@login_required
def salvage_registros_cancelar_ids():
    return _render_ids_page('cancelar')


@bp.get('/salvage/registros/ids')
@login_required
def salvage_registros_ids():
    """Endereço antigo (página única com ?modo=): redireciona para a página separada equivalente."""
    mode = request.args.get('modo', '')
    endpoint = PAGE_ENDPOINTS.get(mode, PAGE_ENDPOINTS['acompanhar'])
    kept = {key: request.args[key] for key in ('q', 'etapa', 'page', 'view') if request.args.get(key)}
    return redirect(url_for(endpoint, **kept))


@bp.get('/salvage/registros/ids/catalogo')
@login_required
def salvage_registros_catalogo():
    return jsonify({'ok': True, 'versions': _available_versions()})


@bp.get('/salvage/registros/ids/pecas')
@login_required
def salvage_registros_pecas():
    table_name = request.args.get('table', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', table_name) or table_name not in {
        item['table_name'] for item in _available_versions()
    }:
        return jsonify({'ok': False, 'error': 'Versão indisponível.'}), 400
    query = request.args.get('q', '').strip()[:80]
    conn = get_conn('banco_dados')
    try:
        rows = conn.execute(
            f"SELECT part_number, MAX(COALESCE(part_name, '')) AS part_name "
            f"FROM \"{table_name}\" WHERE TRIM(COALESCE(part_number, '')) != '' "
            'AND (part_number LIKE ? OR part_name LIKE ?) '
            'GROUP BY UPPER(TRIM(part_number)) ORDER BY part_number LIMIT 60',
            (f'%{query}%', f'%{query}%'),
        ).fetchall()
        return jsonify({'ok': True, 'items': [dict(row) for row in rows]})
    finally:
        conn.close()


@bp.post('/salvage/registros/ids/criar')
@login_required
def salvage_registros_criar():
    table_name = request.form.get('table_name', '')
    version = next((item for item in _available_versions() if item['table_name'] == table_name), None)
    part_number = request.form.get('part_number', '').strip()
    part = _job_part(table_name, part_number) if version and part_number else None
    predio = request.form.get('predio_origem', '').strip()
    status = request.form.get('status_peca', '').strip()
    defeito = request.form.get('defeito', '').strip()[:2000]
    colaborador = ' '.join(request.form.get('colaborador', '').split())[:120] or session.get('username', '')
    try:
        quantity = int(request.form.get('quantidade', '0'))
    except ValueError:
        quantity = 0
    if (not version or not part or predio not in ORIGIN_BUILDINGS
            or status not in PART_STATUSES
            or not defeito or quantity < 1):
        return _creation_error('Confira a peça, o prédio, o status, a quantidade e o defeito.')
    try:
        label_image, label_ext = _validated_image(request.files.get('foto_etiqueta'))
        part_image, part_ext = _validated_image(request.files.get('foto_peca'))
    except ValueError as exc:
        return _creation_error(str(exc))

    init_salvage()
    conn = get_conn('salvage')
    saved_paths = []
    try:
        conn.execute('BEGIN IMMEDIATE')
        now = brasilia_now()
        record_id = _next_id(conn.cursor(), now.year)
        filename_label = f'{record_id}etiqueta{label_ext}'
        filename_part = f'{record_id}peça{part_ext}'
        directory = os.path.join(_photo_dir(), record_id)
        os.makedirs(directory, exist_ok=True)
        for filename, content in ((filename_label, label_image), (filename_part, part_image)):
            path = os.path.join(directory, filename)
            with open(path, 'xb') as output:
                saved_paths.append(path)
                output.write(content)
        conn.execute(
            'INSERT INTO bd_svg_registros '
            '(id_svg, part_numer, Part_name, predio_origem, modelo, data, quantidade, '
            'defeito, "status_peça", marca, carro, versao, foto_etiqueta, foto_peca, created_by, colaborador) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (record_id, part['part_number'], part['part_name'], predio,
             version['versao'], now.isoformat(timespec='seconds'), quantity,
             defeito, status, version['marca_label'], version['carro'],
             version['versao'], filename_label, filename_part,
             session.get('username', ''), colaborador),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        for path in saved_paths:
            try:
                os.remove(path)
            except OSError:
                pass
        logger.exception('Falha ao registrar ID de Salvage')
        return _creation_error('Não foi possível registrar o ID. Tente novamente ou contate o suporte.')
    finally:
        conn.close()
    destination = url_for('main.salvage_registros_historico', view=record_id)
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'ok': True, 'id': record_id, 'redirect': destination})
    flash(f'{record_id} registrado com sucesso.', 'success')
    return redirect(destination)




def _validation_response(record_id: str, message: str, *, ok: bool, status: int = 200):
    destination = url_for('main.salvage_registros_validacao', view=record_id)
    if request.accept_mimetypes.best == 'application/json':
        payload = {'ok': ok, 'redirect': destination}
        payload['message' if ok else 'error'] = message
        return jsonify(payload), status
    flash(message, 'success' if ok else 'error')
    return redirect(destination)


def _clean_text(name: str, limit: int) -> str:
    return ' '.join(request.form.get(name, '').split())[:limit]


@bp.post('/salvage/registros/ids/<record_id>/validacao-1')
@login_required
def salvage_registros_validacao1(record_id: str):
    """Validação 1: resultado do reparo, tipo, subparte usada e foto do reparo (só status Reparo)."""
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    reparo = request.form.get('reparo', '').strip()
    tipo_reparo = _clean_text('tipo_reparo', 120)
    subparte = _clean_text('subparte', 200)
    if reparo not in REPAIR_RESULTS:
        return _validation_response(record_id, 'Informe se a peça foi reparada.', ok=False, status=400)
    if reparo == 'Reparado' and not tipo_reparo:
        return _validation_response(record_id, 'Informe o tipo de reparo realizado.', ok=False, status=400)
    upload = request.files.get('foto_reparo')
    repair_image = None
    if upload and upload.filename:
        try:
            repair_image, repair_ext = _validated_image(upload)
        except ValueError as exc:
            return _validation_response(record_id, str(exc), ok=False, status=400)

    init_salvage()
    conn = get_conn('salvage')
    saved_path = None
    old_photo = None
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            return _validation_response(record_id, 'ID não encontrado entre os registros ativos.', ok=False, status=404)
        record = {**dict(row), 'arquivado': False}
        if record.get('status_peça') != 'Reparo':
            conn.rollback()
            return _validation_response(record_id, 'A validação 1 se aplica somente a peças com status Reparo.',
                                        ok=False, status=409)
        if _stage(record) == 'concluido':
            conn.rollback()
            return _validation_response(record_id, 'Este ID já foi concluído na validação final.', ok=False, status=409)
        current_photo = _safe_photo_name(record_id, record.get('foto_reparo'))
        if reparo == 'Reparado' and not repair_image and not current_photo:
            conn.rollback()
            return _validation_response(record_id, 'Envie a foto do reparo.', ok=False, status=400)
        photo_name = current_photo
        if repair_image:
            # Nome novo a cada troca: o arquivo anterior só é removido depois do commit.
            suffix = '' if not current_photo else f'-{uuid4().hex[:8]}'
            photo_name = f'{record_id}reparo{suffix}{repair_ext}'
            directory = os.path.join(_photo_dir(), record_id)
            os.makedirs(directory, exist_ok=True)
            path = os.path.join(directory, photo_name)
            with open(path, 'xb') as output:
                saved_path = path
                output.write(repair_image)
            old_photo = current_photo
        conn.execute(
            'UPDATE bd_svg_registros SET reparo = ?, tipo_reparo = ?, subcomponente = ?, foto_reparo = ?, '
            'validacao1_em = ?, validacao1_por = ? WHERE id_svg = ?',
            (reparo, tipo_reparo or None, subparte or None, photo_name,
             brasilia_now().isoformat(timespec='seconds'), session.get('username', ''), record_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        if saved_path:
            try:
                os.remove(saved_path)
            except OSError:
                pass
        logger.exception('Falha na validação 1 do Salvage %s', record_id)
        return _validation_response(record_id, 'Não foi possível salvar a validação 1. Tente novamente.',
                                    ok=False, status=500)
    finally:
        conn.close()
    if old_photo:
        old_path = os.path.join(_photo_dir(), record_id, old_photo)
        try:
            if os.path.isfile(old_path):
                os.remove(old_path)
        except OSError:
            logger.exception('Falha ao remover foto de reparo substituída %s', old_path)
    return _validation_response(record_id, f'Validação 1 de {record_id} salva.', ok=True)


@bp.post('/salvage/registros/ids/<record_id>/validacao-2')
@login_required
def salvage_registros_validacao2(record_id: str):
    """Validação 2 (final): eficiência do reparo, resultado, data e destino final. Conclui o ID."""
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    resultado = request.form.get('validacao_final', '').strip()
    destino = request.form.get('destino_final', '').strip()
    data_validacao = request.form.get('data_validacao', '').strip()
    if resultado not in FINAL_RESULTS or destino not in FINAL_DESTINATIONS:
        return _validation_response(record_id, 'Informe o resultado da validação final e o destino.',
                                    ok=False, status=400)
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', data_validacao):
        return _validation_response(record_id, 'Informe a data da validação final.', ok=False, status=400)
    try:
        validation_date = date.fromisoformat(data_validacao)
    except ValueError:
        return _validation_response(record_id, 'Data da validação final inválida.', ok=False, status=400)
    now = brasilia_now()
    if validation_date > now.date():
        return _validation_response(record_id, 'A data da validação final não pode estar no futuro.',
                                    ok=False, status=400)

    init_salvage()
    conn = get_conn('salvage')
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            return _validation_response(record_id, 'ID não encontrado entre os registros ativos.', ok=False, status=404)
        record = {**dict(row), 'arquivado': False}
        stage = _stage(record)
        if stage == 'concluido':
            conn.rollback()
            return _validation_response(record_id, 'Este ID já foi concluído na validação final.', ok=False, status=409)
        if stage == 'validacao1':
            conn.rollback()
            return _validation_response(record_id, 'Conclua a validação 1 (reparo) antes da validação final.',
                                        ok=False, status=409)
        created = str(record.get('data') or '')[:10]
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', created) and data_validacao < created:
            conn.rollback()
            return _validation_response(record_id, 'A data da validação final é anterior ao registro do ID.',
                                        ok=False, status=400)
        recovered = None
        efficiency = None
        if record.get('status_peça') == 'Reparo':
            # Eficiência derivada no servidor: peças recuperadas / quantidade do ID.
            total_qty = int(record.get('quantidade') or 0)
            if record.get('reparo') == 'Reparado':
                try:
                    recovered = int(request.form.get('quantidade_recuperada', ''))
                except ValueError:
                    recovered = -1
                if total_qty < 1 or not 0 <= recovered <= total_qty:
                    conn.rollback()
                    return _validation_response(
                        record_id, f'Informe a quantidade recuperada entre 0 e {total_qty}.', ok=False, status=400)
            else:
                recovered = 0
            efficiency = round(recovered * 100.0 / total_qty, 1) if total_qty else None
        conn.execute(
            'UPDATE bd_svg_registros SET validacao_final = ?, data_validacao = ?, destino_final = ?, '
            'quantidade_recuperada = ?, eficiencia_reparo = ?, validacao2_em = ?, validacao2_por = ? '
            'WHERE id_svg = ?',
            (resultado, data_validacao, destino, recovered, efficiency,
             now.isoformat(timespec='seconds'), session.get('username', ''), record_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception('Falha na validação final do Salvage %s', record_id)
        return _validation_response(record_id, 'Não foi possível salvar a validação final. Tente novamente.',
                                    ok=False, status=500)
    finally:
        conn.close()
    return _validation_response(record_id, f'{record_id} concluído: {resultado} · {destino}.', ok=True)


@bp.post('/salvage/registros/ids/<record_id>/cancelar')
@login_required
def salvage_registros_cancelar(record_id: str):
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    init_salvage()
    conn = get_conn('salvage')
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT 1 FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            abort(404)
        columns = ', '.join(f'"{name}"' for name in SALVAGE_COLUMNS)
        conn.execute(
            f'INSERT INTO bd_svg_arquivo ({columns}) '
            f'SELECT {columns} FROM bd_svg_registros WHERE id_svg = ?',
            (record_id,),
        )
        conn.execute(
            'UPDATE bd_svg_arquivo SET "status_peça" = ?, cancelado_em = ?, cancelado_por = ? '
            'WHERE id_svg = ?',
            ('Cancelado', brasilia_now().isoformat(timespec='seconds'),
             session.get('username', ''), record_id),
        )
        conn.execute('DELETE FROM bd_svg_registros WHERE id_svg = ?', (record_id,))
        conn.commit()
    finally:
        conn.close()
    flash(f'{record_id} cancelado e preservado no arquivo.', 'success')
    return redirect(url_for('main.salvage_registros_historico', view=record_id))


@bp.post('/salvage/registros/ids/<record_id>/excluir')
@login_required
def salvage_registros_excluir(record_id: str):
    if not get_profile_and_permissions()[0].get('is_admin'):
        abort(403)
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)

    init_salvage()
    conn = get_conn('salvage')
    staged = []
    committed = False
    try:
        conn.execute('BEGIN IMMEDIATE')
        record = _find_record(conn, record_id)
        if not record:
            abort(404)
        for filename in (record.get('foto_etiqueta'), record.get('foto_peca'), record.get('foto_reparo')):
            if not filename:
                continue
            if os.path.basename(filename) != filename or not filename.startswith(record_id):
                raise ValueError('Nome de foto inválido para este ID.')
            source = _stored_photo_path(record, filename)
            if source:
                target = os.path.join(_photo_dir(), f'.excluido-{uuid4().hex}-{filename}')
                os.rename(source, target)
                staged.append((source, target))
        table_name = 'bd_svg_arquivo' if record['arquivado'] else 'bd_svg_registros'
        conn.execute(f'DELETE FROM "{table_name}" WHERE id_svg = ?', (record_id,))
        year = 2000 + int(record_id[-2:])
        number = int(record_id[4:8])
        conn.execute(
            'INSERT OR IGNORE INTO bd_svg_reusable_ids (ano, numero, liberado_em) VALUES (?, ?, ?)',
            (year, number, brasilia_now().isoformat(timespec='microseconds')),
        )
        conn.commit()
        committed = True
    except HTTPException:
        raise
    except (OSError, ValueError):
        logger.exception('Falha ao excluir ID de Salvage %s', record_id)
        flash('Não foi possível excluir o ID e suas fotos. Tente novamente.', 'error')
        return redirect(url_for('main.salvage_registros_historico', view=record_id))
    finally:
        if conn.in_transaction:
            conn.rollback()
        if not committed:
            for source, target in reversed(staged):
                try:
                    os.rename(target, source)
                except OSError:
                    logger.exception('Falha ao restaurar foto de Salvage %s', source)
        conn.close()
    for _source, target in staged:
        try:
            os.remove(target)
        except OSError:
            logger.exception('Falha ao remover foto excluída de Salvage %s', target)
    flash(f'{record_id} excluído. O número ficará disponível para o próximo ID deste ano.', 'success')
    return redirect(url_for('main.salvage_registros_historico'))


@bp.get('/salvage/registros/ids/<record_id>/foto/<tipo>')
@login_required
def salvage_registros_foto(record_id: str, tipo: str):
    if not ID_PATTERN.fullmatch(record_id) or tipo not in PHOTO_FIELDS:
        abort(404)
    conn = get_conn('salvage')
    try:
        record = _find_record(conn, record_id)
    finally:
        conn.close()
    if not record:
        abort(404)
    filename = _safe_photo_name(record_id, record.get(PHOTO_FIELDS[tipo]))
    if not filename:
        abort(404)
    path = _stored_photo_path(record, filename)
    if not path:
        abort(404)
    response = send_file(path, conditional=True, max_age=3600)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
