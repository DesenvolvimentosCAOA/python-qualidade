"""Auditoria: utilitários compartilhados pelas rotas (conexão, usuário, arquivos)."""
from __future__ import annotations

import os
import re
import secrets
import sqlite3
import threading
import time

from flask import jsonify

from app import paths
from app.access_control import get_profile_and_permissions
from app.common.bancos import uma_vez_por_banco
from app.db_sqlite import get_conn
from app.schema.schema_audit_veicular import BIND, ensure_audit_veicular
from app.services.audit_veicular import responsaveis
from app.services.audit_veicular.regras import RegraErro, fechar_vencidas
from app.services.whatsapp import gatilhos as whatsapp_gatilhos

FOTOS_DIR = os.environ.get('QAPP_AUDIT_PHOTO_DIR') or paths.AUDIT_VEICULAR_FOTOS_DIR
MAX_ARQUIVO = 10 * 1024 * 1024
CAMINHO_FOTO = re.compile(r'^\d{1,18}/[A-Za-z0-9_\-]+\.webp$')
CAMINHO_ACAO = re.compile(r'^acao/\d{1,18}/[A-Za-z0-9_\-]+\.[a-z0-9]{1,5}$')


def _imagem_webp(b: bytes) -> bool:
    return b[:4] == b'RIFF' and b[8:12] == b'WEBP'


def _zip(b: bytes) -> bool:
    return b.startswith(b'PK\x03\x04')


def _office_antigo(b: bytes) -> bool:
    return b.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1')


# Foto de defeito nova só entra em WEBP (a tela converte antes de enviar); anexos de ação aceitam mais tipos.
TIPOS_FOTO = {'.webp': _imagem_webp}
TIPOS_EVIDENCIA = {'.webp': _imagem_webp, '.pdf': lambda b: b.startswith(b'%PDF-'), '.xlsx': _zip, '.docx': _zip,
                   '.xls': _office_antigo, '.doc': _office_antigo,
                   '.csv': lambda b: b'\x00' not in b and not b.lstrip().startswith(b'<')}


def preparar() -> None:
    uma_vez_por_banco('audit_veicular', BIND, ensure_audit_veicular)


INTERVALO_VENCIDAS = 600          # segundos entre verificações das auditorias com prazo vencido
_vencidas = {'quando': 0.0}
_trava_vencidas = threading.Lock()


def usuarios_qapp() -> list[dict]:
    """Usuários do cadastro do QAPP (exceto cadastros ainda pendentes de aprovação)."""
    conn = get_conn('core')
    try:
        linhas = conn.execute('SELECT Nome, Matricula, Setor, Cargo, Estacao, Turno FROM usuarios ORDER BY Nome').fetchall()
    finally:
        conn.close()
    return [dict(zip(('Nome', 'Matricula', 'Setor', 'Cargo', 'Estacao', 'Turno'), r)) for r in linhas
            if 'PENDENTE' not in str(r[4] or '').upper() and r[1] is not None]


def sugestor(conn, usuarios: list[dict] | None = None):
    """Função (código do departamento, turno) → {'nome', 'matricula'} do responsável sugerido: do setor/estação do departamento e, se possível, do turno."""
    mapa = responsaveis.mapa_departamentos(conn)
    lista = usuarios if usuarios is not None else usuarios_qapp()
    return lambda departamento, turno='': responsaveis.sugerir(lista, mapa.get(departamento, []), turno)


def contar_acoes_do_usuario() -> int:
    """Sino: ações não concluídas do meu setor/estação ou com a minha matrícula (0 se algo falhar)."""
    conn = None
    try:
        conn = conexao()
        return responsaveis.contar_do_usuario(conn, get_profile_and_permissions()[0])
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


def _fechar_vencidas_com_intervalo(conn) -> None:
    """Não há agendador: as auditorias vencidas (quinta 16h) são fechadas na primeira conexão após o prazo."""
    agora = time.monotonic()
    if agora - _vencidas['quando'] < INTERVALO_VENCIDAS or not _trava_vencidas.acquire(blocking=False):
        return
    try:
        _vencidas['quando'] = agora
        fechadas: list = []
        if fechar_vencidas(conn, sugestor(conn), fechadas):
            conn.commit()
            for auditoria_id in fechadas:      # WhatsApp: fluxos do evento "Auditoria fechada" (em segundo plano)
                whatsapp_gatilhos.auditoria_fechada(auditoria_id, automatico=True)
    except Exception:                       # nunca impede a tela de abrir
        conn.rollback()
    finally:
        _trava_vencidas.release()


def conexao() -> sqlite3.Connection:
    preparar()
    conn = get_conn(BIND)
    _fechar_vencidas_com_intervalo(conn)
    return conn


def usuario() -> tuple[str, str]:
    profile, _perms = get_profile_and_permissions()
    return str(profile.get('username') or ''), str(profile.get('nome') or profile.get('username') or '')


def erro(exc: Exception, status: int = 400):
    return jsonify({'ok': False, 'error': str(exc)}), status


def ler_arquivo(storage, tipos: dict) -> tuple[bytes, str]:
    """Bytes e extensão de um arquivo enviado, conferindo tipo e conteúdo; levanta RegraErro se não servir."""
    nome = str(getattr(storage, 'filename', '') or '')
    ext = '.' + nome.rsplit('.', 1)[-1].lower() if '.' in nome else ''
    dados = storage.read(MAX_ARQUIVO + 1)
    if not dados:
        raise RegraErro('Arquivo vazio.')
    if len(dados) > MAX_ARQUIVO:
        raise RegraErro('O arquivo passa de 10 MB.')
    if ext not in tipos or not tipos[ext](dados):
        raise RegraErro('Tipo de arquivo não aceito: ' + ', '.join(sorted(tipos)) + '.')
    return dados, ext


def gravar_arquivo(subpasta: str, dados: bytes, ext: str) -> str:
    """Grava em FOTOS_DIR/<subpasta>/<token><ext> e devolve o caminho relativo (com barras)."""
    pasta = os.path.join(FOTOS_DIR, *subpasta.split('/'))
    os.makedirs(pasta, exist_ok=True)
    nome = secrets.token_hex(12) + ext
    with open(os.path.join(pasta, nome), 'wb') as arq:
        arq.write(dados)
    return f'{subpasta}/{nome}'


def remover_arquivo(caminho: str) -> None:
    alvo = os.path.realpath(os.path.join(FOTOS_DIR, *caminho.split('/')))
    raiz = os.path.realpath(FOTOS_DIR)
    if os.path.commonpath([raiz, alvo]) == raiz and os.path.isfile(alvo):
        os.remove(alvo)
