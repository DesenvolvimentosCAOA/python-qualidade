"""HTTPS do QAPP pelo nome do computador. O navegador só libera o microfone (voz da Auditoria) em https.

O certificado é autoassinado e fica em instance/certs. Vale para o nome da máquina (descoberto sozinho), para o apelido
QAPP_NOME, se houver, e para os IPs do momento. Troca de IP não gera outro: pelo nome, ele continua valendo."""
from __future__ import annotations

import datetime as dt
import ipaddress
import logging
import os
import socket
from pathlib import Path

PASTA = Path(__file__).resolve().parents[2] / 'instance' / 'certs'


def nomes() -> list[str]:
    """Nomes de acesso; o primeiro é o que o QAPP anuncia."""
    apelido = os.environ.get('QAPP_NOME', '').strip()
    return list(dict.fromkeys(n.lower() for n in (apelido, socket.gethostname(), socket.getfqdn(), 'localhost') if n))


def _ips() -> list[str]:
    from app.services.rede import ip_do_servidor

    ips = {'127.0.0.1', ip_do_servidor()}            # o IP que o QAPP anuncia sempre entra
    try:
        ips.update(info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    return sorted(ips)


PASTA_TI = PASTA / 'ti'          # certificado fornecido pelo TI: tem prioridade e nunca é sobrescrito
_log = logging.getLogger(__name__)


def _carregar_cert(dados: bytes):
    from cryptography import x509
    try:
        return x509.load_pem_x509_certificates(dados)          # PEM (pode vir com a cadeia do TI)
    except ValueError:
        return [x509.load_der_x509_certificate(dados)]          # .cer binário (DER)


def certificado_ti(pasta: Path = PASTA_TI) -> tuple[str, str] | None:
    """(certificado, chave) do TI em instance/certs/ti, ou None se não houver (ou estiver inválido: motivo vai ao log).

    Aceita .pfx/.p12 (senha em QAPP_TLS_SENHA, se tiver) ou o par .crt/.cer/.pem + .key. O .pfx é convertido para
    PEM em ti/convertido (o servidor HTTPS só lê PEM); os arquivos do TI não são alterados."""
    if not pasta.is_dir():
        return None
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import pkcs12

    arquivos = sorted(p for p in pasta.iterdir() if p.is_file())
    pfx = [p for p in arquivos if p.suffix.lower() in ('.pfx', '.p12')]
    certs = [p for p in arquivos if p.suffix.lower() in ('.crt', '.cer', '.pem')]
    chaves = [p for p in arquivos if p.suffix.lower() == '.key']
    try:
        senha = os.environ.get('QAPP_TLS_SENHA', '').encode() or None
        if pfx:
            chave, cert, cadeia = pkcs12.load_key_and_certificates(pfx[0].read_bytes(), senha)
            if chave is None or cert is None:
                raise ValueError(f'{pfx[0].name} não tem certificado e chave privada juntos')
            lista = [cert, *(cadeia or [])]
            origem = pfx[0].name
        elif certs and chaves:
            lista = _carregar_cert(certs[0].read_bytes())
            chave = serialization.load_pem_private_key(chaves[0].read_bytes(), senha)
            origem = f'{certs[0].name} + {chaves[0].name}'
        else:
            if arquivos:
                _log.error('Certificado do TI ignorado: em %s coloque um .pfx/.p12 ou um .crt/.cer/.pem com o .key.', pasta)
            return None
        cert = lista[0]
        pub = serialization.PublicFormat.SubjectPublicKeyInfo
        if cert.public_key().public_bytes(serialization.Encoding.PEM, pub) != chave.public_key().public_bytes(serialization.Encoding.PEM, pub):
            raise ValueError('a chave privada não é a deste certificado')
        agora = dt.datetime.now(dt.timezone.utc)
        if cert.not_valid_after_utc <= agora:
            raise ValueError(f'venceu em {cert.not_valid_after_utc:%d/%m/%Y}')
        if cert.not_valid_after_utc - agora < dt.timedelta(days=30):
            _log.warning('Certificado do TI vence em %s: peça a renovação.', f'{cert.not_valid_after_utc:%d/%m/%Y}')
        saida = pasta / 'convertido'
        saida.mkdir(exist_ok=True)
        crt, key = saida / 'qapp_ti.crt', saida / 'qapp_ti.key'
        crt.write_bytes(b''.join(c.public_bytes(serialization.Encoding.PEM) for c in lista))
        key.write_bytes(chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                            serialization.NoEncryption()))
        _log.info('HTTPS com o certificado do TI (%s), válido até %s.', origem, f'{cert.not_valid_after_utc:%d/%m/%Y}')
        return str(crt), str(key)
    except Exception as exc:                     # senha errada, arquivo corrompido etc.: o QAPP sobe com o próprio
        _log.error('Certificado do TI em %s não pôde ser usado (%s). Usando o certificado gerado pelo QAPP.', pasta, exc)
        return None


def certificado(pasta: Path = PASTA) -> tuple[str, str]:
    """(certificado, chave). O do TI (instance/certs/ti) vem primeiro; senão o próprio do QAPP, que é reaproveitado e
    só é refeito se faltar um nome ou o IP, ou estiver perto de vencer."""
    if pasta == PASTA:
        ti = certificado_ti()
        if ti:
            return ti
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    crt, chave_pem = pasta / 'qapp.crt', pasta / 'qapp.key'
    agora = dt.datetime.now(dt.timezone.utc)
    if crt.is_file() and chave_pem.is_file():
        atual = x509.load_pem_x509_certificate(crt.read_bytes())
        alt = atual.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        cobertos = alt.get_values_for_type(x509.DNSName)
        ips_cobertos = {str(i) for i in alt.get_values_for_type(x509.IPAddress)}
        from app.services.rede import ip_do_servidor
        # IP novo (acesso por https://IP) também pede certificado novo; nome e validade como antes.
        if (set(nomes()) <= set(cobertos) and ip_do_servidor() in ips_cobertos
                and atual.not_valid_after_utc - agora > dt.timedelta(days=30)):
            return str(crt), str(chave_pem)

    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, nomes()[0][:64])])
    alternativos = [x509.DNSName(n) for n in nomes()] + [x509.IPAddress(ipaddress.ip_address(i)) for i in _ips()]
    cert = (x509.CertificateBuilder()
            .subject_name(nome).issuer_name(nome).public_key(chave.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(agora - dt.timedelta(days=1)).not_valid_after(agora + dt.timedelta(days=825))
            .add_extension(x509.SubjectAlternativeName(alternativos), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(chave, hashes.SHA256()))
    pasta.mkdir(parents=True, exist_ok=True)
    chave_pem.write_bytes(chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                              serialization.NoEncryption()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return str(crt), str(chave_pem)


def servir(app, host: str, porta: int, threads: int) -> None:
    """Atende só em HTTPS, até o processo ser encerrado."""
    from cheroot.ssl.builtin import BuiltinSSLAdapter
    from cheroot.wsgi import Server

    servidor = Server((host, porta), app, numthreads=threads, server_name='QAPP')
    servidor.ssl_adapter = BuiltinSSLAdapter(*certificado())
    try:
        servidor.start()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.stop()
