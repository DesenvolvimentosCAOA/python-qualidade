"""Regras de negocio de salvage > registros: criar ID, validações 1 e final, cancelar, excluir e buscar peças (sem HTTP).

Usado pelas rotas em app/routes/salvage/registros.py; pode ser testado sem Flask.
`get_conn`, `garantir_schema`, `agora`, `pasta_fotos`, `abrir` (open) e os auxiliares que os testes trocam na rota vêm da rota.
As validações devolvem (ok, mensagem, status); criar devolve (id, erro)."""
from __future__ import annotations

import logging
import os
import re
from datetime import date
from uuid import uuid4

from app.db_sqlite import SALVAGE_COLUMNS
from app.services.salvage.registros import (
    _find_record,
    _next_id,
    _safe_photo_name,
    _stage,
    _validated_image,
)

logger = logging.getLogger(__name__)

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


def _limpar(form, name: str, limit: int) -> str:
    return ' '.join(form.get(name, '').split())[:limit]


def listar_pecas(args, *, disponiveis, get_conn):
    """Peças (part_number/nome) de uma versão de JOB disponível. Devolve (corpo, status)."""
    table_name = args.get('table', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', table_name) or table_name not in {
        item['table_name'] for item in disponiveis()
    }:
        return {'ok': False, 'error': 'Versão indisponível.'}, 400
    query = args.get('q', '').strip()[:80]
    conn = get_conn('banco_dados')
    try:
        rows = conn.execute(
            f"SELECT part_number, MAX(COALESCE(part_name, '')) AS part_name "
            f"FROM \"{table_name}\" WHERE TRIM(COALESCE(part_number, '')) != '' "
            'AND (part_number LIKE ? OR part_name LIKE ?) '
            'GROUP BY UPPER(TRIM(part_number)) ORDER BY part_number LIMIT 60',
            (f'%{query}%', f'%{query}%'),
        ).fetchall()
        return {'ok': True, 'items': [dict(row) for row in rows]}, 200
    finally:
        conn.close()


def criar_registro(form, files, usuario: str, *, get_conn, garantir_schema, agora, pasta_fotos, abrir,
                   disponiveis, buscar_peca):
    """Cria o ID SVG com as fotos. Devolve (record_id, None) ou (None, mensagem_de_erro)."""
    table_name = form.get('table_name', '')
    version = next((item for item in disponiveis() if item['table_name'] == table_name), None)
    part_number = form.get('part_number', '').strip()
    part = buscar_peca(table_name, part_number) if version and part_number else None
    predio = form.get('predio_origem', '').strip()
    status = form.get('status_peca', '').strip()
    defeito = form.get('defeito', '').strip()[:2000]
    colaborador = ' '.join(form.get('colaborador', '').split())[:120] or usuario
    try:
        quantity = int(form.get('quantidade', '0'))
    except ValueError:
        quantity = 0
    if (not version or not part or predio not in ORIGIN_BUILDINGS
            or status not in PART_STATUSES
            or not defeito or quantity < 1):
        return None, 'Confira a peça, o prédio, o status, a quantidade e o defeito.'
    try:
        label_image, label_ext = _validated_image(files.get('foto_etiqueta'))
        part_image, part_ext = _validated_image(files.get('foto_peca'))
    except ValueError as exc:
        return None, str(exc)

    garantir_schema()
    conn = get_conn('salvage')
    saved_paths = []
    try:
        conn.execute('BEGIN IMMEDIATE')
        now = agora()
        record_id = _next_id(conn.cursor(), now.year)
        filename_label = f'{record_id}etiqueta{label_ext}'
        filename_part = f'{record_id}peça{part_ext}'
        directory = os.path.join(pasta_fotos(), record_id)
        os.makedirs(directory, exist_ok=True)
        for filename, content in ((filename_label, label_image), (filename_part, part_image)):
            path = os.path.join(directory, filename)
            with abrir(path, 'xb') as output:
                saved_paths.append(path)
                output.write(content)
        conn.execute(
            'INSERT INTO bd_svg_registros '
            '(id_svg, part_numer, Part_name, predio_origem, modelo, data, quantidade, '
            'defeito, status_peca, marca, carro, versao, foto_etiqueta, foto_peca, created_by, colaborador) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (record_id, part['part_number'], part['part_name'], predio,
             version['versao'], now.isoformat(timespec='seconds'), quantity,
             defeito, status, version['marca_label'], version['carro'],
             version['versao'], filename_label, filename_part,
             usuario, colaborador),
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
        return None, 'Não foi possível registrar o ID. Tente novamente ou contate o suporte.'
    finally:
        conn.close()
    return record_id, None


def validar_reparo(record_id: str, form, files, usuario: str, *, get_conn, garantir_schema, agora, pasta_fotos, abrir):
    """Validação 1: resultado do reparo, tipo, subparte usada e foto do reparo. Devolve (ok, mensagem, status)."""
    reparo = form.get('reparo', '').strip()
    tipo_reparo = _limpar(form, 'tipo_reparo', 120)
    subparte = _limpar(form, 'subparte', 200)
    if reparo not in REPAIR_RESULTS:
        return False, 'Informe se a peça foi reparada.', 400
    if reparo == 'Reparado' and not tipo_reparo:
        return False, 'Informe o tipo de reparo realizado.', 400
    upload = files.get('foto_reparo')
    repair_image = None
    if upload and upload.filename:
        try:
            repair_image, repair_ext = _validated_image(upload)
        except ValueError as exc:
            return False, str(exc), 400

    garantir_schema()
    conn = get_conn('salvage')
    saved_path = None
    old_photo = None
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            return False, 'ID não encontrado entre os registros ativos.', 404
        record = {**dict(row), 'arquivado': False}
        if record.get('status_peca') != 'Reparo':
            conn.rollback()
            return False, 'A validação 1 se aplica somente a peças com status Reparo.', 409
        if _stage(record) == 'concluido':
            conn.rollback()
            return False, 'Este ID já foi concluído na validação final.', 409
        current_photo = _safe_photo_name(record_id, record.get('foto_reparo'))
        if reparo == 'Reparado' and not repair_image and not current_photo:
            conn.rollback()
            return False, 'Envie a foto do reparo.', 400
        photo_name = current_photo
        if repair_image:
            # Nome novo a cada troca: o arquivo anterior só é removido depois do commit.
            suffix = '' if not current_photo else f'-{uuid4().hex[:8]}'
            photo_name = f'{record_id}reparo{suffix}{repair_ext}'
            directory = os.path.join(pasta_fotos(), record_id)
            os.makedirs(directory, exist_ok=True)
            path = os.path.join(directory, photo_name)
            with abrir(path, 'xb') as output:
                saved_path = path
                output.write(repair_image)
            old_photo = current_photo
        conn.execute(
            'UPDATE bd_svg_registros SET reparo = ?, tipo_reparo = ?, subcomponente = ?, foto_reparo = ?, '
            'validacao1_em = ?, validacao1_por = ? WHERE id_svg = ?',
            (reparo, tipo_reparo or None, subparte or None, photo_name,
             agora().isoformat(timespec='seconds'), usuario, record_id),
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
        return False, 'Não foi possível salvar a validação 1. Tente novamente.', 500
    finally:
        conn.close()
    if old_photo:
        old_path = os.path.join(pasta_fotos(), record_id, old_photo)
        try:
            if os.path.isfile(old_path):
                os.remove(old_path)
        except OSError:
            logger.exception('Falha ao remover foto de reparo substituída %s', old_path)
    return True, f'Validação 1 de {record_id} salva.', 200


def validar_final(record_id: str, form, usuario: str, *, get_conn, garantir_schema, agora):
    """Validação 2 (final): eficiência do reparo, resultado, data e destino final. Conclui o ID. Devolve (ok, mensagem, status)."""
    resultado = form.get('validacao_final', '').strip()
    destino = form.get('destino_final', '').strip()
    data_validacao = form.get('data_validacao', '').strip()
    if resultado not in FINAL_RESULTS or destino not in FINAL_DESTINATIONS:
        return False, 'Informe o resultado da validação final e o destino.', 400
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', data_validacao):
        return False, 'Informe a data da validação final.', 400
    try:
        validation_date = date.fromisoformat(data_validacao)
    except ValueError:
        return False, 'Data da validação final inválida.', 400
    now = agora()
    if validation_date > now.date():
        return False, 'A data da validação final não pode estar no futuro.', 400

    garantir_schema()
    conn = get_conn('salvage')
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            return False, 'ID não encontrado entre os registros ativos.', 404
        record = {**dict(row), 'arquivado': False}
        stage = _stage(record)
        if stage == 'concluido':
            conn.rollback()
            return False, 'Este ID já foi concluído na validação final.', 409
        if stage == 'validacao1':
            conn.rollback()
            return False, 'Conclua a validação 1 (reparo) antes da validação final.', 409
        created = str(record.get('data') or '')[:10]
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', created) and data_validacao < created:
            conn.rollback()
            return False, 'A data da validação final é anterior ao registro do ID.', 400
        recovered = None
        efficiency = None
        if record.get('status_peca') == 'Reparo':
            # Eficiência derivada no servidor: peças recuperadas / quantidade do ID.
            total_qty = int(record.get('quantidade') or 0)
            if record.get('reparo') == 'Reparado':
                try:
                    recovered = int(form.get('quantidade_recuperada', ''))
                except ValueError:
                    recovered = -1
                if total_qty < 1 or not 0 <= recovered <= total_qty:
                    conn.rollback()
                    return False, f'Informe a quantidade recuperada entre 0 e {total_qty}.', 400
            else:
                recovered = 0
            efficiency = round(recovered * 100.0 / total_qty, 1) if total_qty else None
        conn.execute(
            'UPDATE bd_svg_registros SET validacao_final = ?, data_validacao = ?, destino_final = ?, '
            'quantidade_recuperada = ?, eficiencia_reparo = ?, validacao2_em = ?, validacao2_por = ? '
            'WHERE id_svg = ?',
            (resultado, data_validacao, destino, recovered, efficiency,
             now.isoformat(timespec='seconds'), usuario, record_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception('Falha na validação final do Salvage %s', record_id)
        return False, 'Não foi possível salvar a validação final. Tente novamente.', 500
    finally:
        conn.close()
    return True, f'{record_id} concluído: {resultado} · {destino}.', 200


def cancelar(record_id: str, usuario: str, *, get_conn, garantir_schema, agora) -> bool:
    """Move o ID para o arquivo como Cancelado. False se o ID ativo não existe."""
    garantir_schema()
    conn = get_conn('salvage')
    try:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT 1 FROM bd_svg_registros WHERE id_svg = ?', (record_id,)).fetchone()
        if not row:
            conn.rollback()
            return False
        columns = ', '.join(f'"{name}"' for name in SALVAGE_COLUMNS)
        conn.execute(
            f'INSERT INTO bd_svg_arquivo ({columns}) '
            f'SELECT {columns} FROM bd_svg_registros WHERE id_svg = ?',
            (record_id,),
        )
        conn.execute(
            'UPDATE bd_svg_arquivo SET status_peca = ?, cancelado_em = ?, cancelado_por = ? '
            'WHERE id_svg = ?',
            ('Cancelado', agora().isoformat(timespec='seconds'), usuario, record_id),
        )
        conn.execute('DELETE FROM bd_svg_registros WHERE id_svg = ?', (record_id,))
        conn.commit()
    finally:
        conn.close()
    return True


def excluir(record_id: str, *, get_conn, garantir_schema, agora, pasta_fotos, caminho_foto) -> str:
    """Apaga o ID e as fotos (as fotos voltam ao lugar se algo falhar) e libera o número. Devolve 'ok', 'inexistente' ou 'erro'."""
    garantir_schema()
    conn = get_conn('salvage')
    staged = []
    committed = False
    try:
        conn.execute('BEGIN IMMEDIATE')
        record = _find_record(conn, record_id)
        if not record:
            return 'inexistente'
        for filename in (record.get('foto_etiqueta'), record.get('foto_peca'), record.get('foto_reparo')):
            if not filename:
                continue
            if os.path.basename(filename) != filename or not filename.startswith(record_id):
                raise ValueError('Nome de foto inválido para este ID.')
            source = caminho_foto(record, filename)
            if source:
                target = os.path.join(pasta_fotos(), f'.excluido-{uuid4().hex}-{filename}')
                os.rename(source, target)
                staged.append((source, target))
        table_name = 'bd_svg_arquivo' if record['arquivado'] else 'bd_svg_registros'
        conn.execute(f'DELETE FROM "{table_name}" WHERE id_svg = ?', (record_id,))
        year = 2000 + int(record_id[-2:])
        number = int(record_id[4:8])
        conn.execute(
            'INSERT OR IGNORE INTO bd_svg_reusable_ids (ano, numero, liberado_em) VALUES (?, ?, ?)',
            (year, number, agora().isoformat(timespec='microseconds')),
        )
        conn.commit()
        committed = True
    except (OSError, ValueError):
        logger.exception('Falha ao excluir ID de Salvage %s', record_id)
        return 'erro'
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
    return 'ok'
