"""
Envio de e-mail pelo SMTP (Gmail) para o link de redefinição de senha.
USO: Configuração arquivo config/email.private.json
  QAPP_SMTP_USER      remetente         
  QAPP_SMTP_PASSWORD  senha de app gerada no Google
  QAPP_SMTP_HOST      padrão smtp.gmail.com
  QAPP_SMTP_PORT      padrão 587 (STARTTLS); 465 usa SSL direto
  QAPP_SMTP_FROM_NAME padrão QAPP
  QAPP_PUBLIC_URL     forçar um nome fixo (ex.: http://qapp.empresa.local:8080) desabilitado - IP é descoberto
Doc completa: docs/seguranca_e_autenticacao.md
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from urllib.parse import urlsplit, urlunsplit

from app.services.rede import ip_do_servidor

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")
EMAIL_MAX_LENGTH = 120
ARQUIVO_CONFIG = Path(__file__).resolve().parents[2] / 'config' / 'email.private.json'
CHAVES = ('QAPP_SMTP_USER', 'QAPP_SMTP_PASSWORD', 'QAPP_SMTP_HOST', 'QAPP_SMTP_PORT', 'QAPP_SMTP_FROM_NAME', 'QAPP_PUBLIC_URL')


def normalizar_email(valor: object) -> str:
    email = str(valor or '').strip().lower()
    if not email:
        return ''
    if len(email) > EMAIL_MAX_LENGTH or not EMAIL_RE.match(email):
        raise ValueError('E-mail inválido. Use o formato nome@caoamontadora.com.br')
    return email


def mascarar(email: str) -> str:
    # Mostrar na tela sem expor o endereço
    local, _, dominio = str(email or '').partition('@')
    return f"{local[:1]}{'*' * max(len(local) - 1, 1)}@{dominio}" if dominio else ''


def _ler_arquivo(arquivo) -> dict:
   # Arquivo de configuração, arquivo ausente ou inválido = nenhum valor, envio desligado
    try:
        dados = json.loads(Path(arquivo).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return {k: str(dados[k]) for k in CHAVES if isinstance(dados, dict) and dados.get(k) not in (None, '')}


def configuracao(env=None, arquivo=None) -> dict | None:
    # Configuração do SMTP ou None quando usuário/senha não foram definidos
    if env is None:
        env = {**_ler_arquivo(arquivo or ARQUIVO_CONFIG), **{k: os.environ[k] for k in CHAVES if os.environ.get(k)}}
    elif arquivo:
        env = {**_ler_arquivo(arquivo), **env}
    usuario = (env.get('QAPP_SMTP_USER') or '').strip()
    senha = (env.get('QAPP_SMTP_PASSWORD') or '').replace(' ', '')  
    if not usuario or not senha:
        return None
    try:
        porta = int(env.get('QAPP_SMTP_PORT') or 587)
    except ValueError:
        porta = 587
    return {
        'usuario': usuario, 'senha': senha, 'host': (env.get('QAPP_SMTP_HOST') or 'smtp.gmail.com').strip(),
        'porta': porta, 'nome': (env.get('QAPP_SMTP_FROM_NAME') or 'QAPP').strip(),
        'url_publica': (env.get('QAPP_PUBLIC_URL') or '').strip().rstrip('/'),
    }


def enviar(destino: str, assunto: str, texto: str, *, config: dict, smtp_ssl=smtplib.SMTP_SSL, smtp=smtplib.SMTP) -> None:
    # Envia um e-mail de texto, levanta a exceção do smtplib em caso de falha 
    msg = EmailMessage()
    msg['From'] = formataddr((config['nome'], config['usuario']))
    msg['To'] = destino
    msg['Subject'] = assunto
    msg.set_content(texto)
    contexto = ssl.create_default_context()
    if config['porta'] == 465:
        servidor = smtp_ssl(config['host'], config['porta'], timeout=20, context=contexto)
    else:
        servidor = smtp(config['host'], config['porta'], timeout=20)
    with servidor as conexao:
        if config['porta'] != 465:
            conexao.starttls(context=contexto)
        conexao.login(config['usuario'], config['senha'])
        conexao.send_message(msg)


def url_acessivel(url: str, config: dict | None = None, *, ip=ip_do_servidor) -> str:
    # Endereço para outras máquinas consegue abrir
    config = configuracao() if config is None else config
    base = (config or {}).get('url_publica') or ''
    original = urlsplit(url)
    if base:
        alvo = urlsplit(base)
        return urlunsplit((alvo.scheme or original.scheme, alvo.netloc or original.netloc, original.path, original.query, ''))
    if (original.hostname or '').lower() in ('localhost', '127.0.0.1', '::1', '0.0.0.0'):
        porta = f':{original.port}' if original.port else ''
        return urlunsplit((original.scheme, f'{ip()}{porta}', original.path, original.query, ''))
    return url


def enviar_link_redefinicao(destino: str, url: str, expira_em: str, *, nome: str = '', config: dict | None = None,
                            **transporte) -> tuple[bool, str]:
    # Envio de link para e-mail cadastrado
    if not destino:
        return False, 'O usuário não tem e-mail cadastrado; entregue o link manualmente.'
    config = config or configuracao()
    if not config:
        return False, 'Envio de e-mail não configurado no servidor; entregue o link manualmente.'
    saudacao = f'Olá, {nome}.' if nome else 'Olá.'
    texto = (
        f'{saudacao}\n\nRedefinição de senha solicitada para seu usuário em QAPP. Para seguir com a redefinição, abra o link:\n\n'
        f'{url_acessivel(url, config)}\n\nO link vale até {expira_em} e só pode ser usado uma vez.\n'
        'Se você não pediu a redefinição, ignore este e-mail: a sua senha continua a mesma.\n'
    )
    try:
        enviar(destino, 'QAPP - redefinição de senha', texto, config=config, **transporte)
    except smtplib.SMTPAuthenticationError:
        return False, 'O Google recusou o login do envio (confira usuário e senha de app); entregue o link manualmente.'
    except Exception:
        return False, 'Não foi possível enviar o e-mail agora; entregue o link manualmente.'
    return True, ''
