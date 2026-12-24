"""Certificado do Deck para o https no Wi-Fi.

O PC cria uma autoridade só dele e, com ela, um certificado para cada endereço que ele tem na rede.
Se o usuário instalar a autoridade no celular, o aviso do navegador some e não volta quando o endereço
muda. Ela só vale para endereços de rede local: não serve para se passar por um site da internet.
"""
import ipaddress
import secrets
import shutil
import ssl
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone

from comum import SEM_JANELA
from config import DADOS

PASTA = DADOS / "certificado"
AUTORIDADE, CHAVE = PASTA / "deck-ca.pem", PASTA / "deck-ca.key"
REDES = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10")
DIAS, RENOVAR = 365, 300  # validade de cada certificado, e com quantos dias ele é trocado
_trava = threading.Lock()
_contextos = {}  # {ip: (hora do arquivo, contexto)}


def preparar():
    """Cria a autoridade na primeira vez. Sem o que é preciso para isso, o Wi-Fi continua em http."""
    with _trava:
        try:
            PASTA.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not (AUTORIDADE.is_file() and CHAVE.is_file()):
                _criar(None)
            return True
        except Exception as e:  # um problema aqui não pode impedir o Deck de abrir
            print(f"Wi-Fi sem https: {e}", flush=True)
            return False


def contexto(ip):
    """Configuração do https para quem chegou por este endereço do PC."""
    ip = str(ipaddress.ip_address(ip))
    arq = PASTA / f"{ip.replace(':', '_')}.pem"
    with _trava:
        if (not arq.is_file() or time.time() - arq.stat().st_mtime > RENOVAR * 86400
                or arq.stat().st_mtime < AUTORIDADE.stat().st_mtime):
            _criar(ip, arq)
        hora = arq.stat().st_mtime
        if _contextos.get(ip, (None,))[0] != hora:
            c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            c.load_cert_chain(arq)
            _contextos[ip] = (hora, c)
        return _contextos[ip][1]


def para_instalar():
    """A autoridade, sem a chave dela, no formato que o celular instala."""
    return ssl.PEM_cert_to_DER_cert(AUTORIDADE.read_text(encoding="ascii"))


def _criar(ip, arq=None):
    try:
        import cryptography  # noqa: F401 - vem no instalador do Windows
        criar = _com_cryptography
    except ImportError:
        if not shutil.which("openssl"):
            raise ValueError("falta o openssl no PC") from None
        criar = _com_openssl
    criar(ip, arq)


def _guardar(arq, dados):
    """Só o dono lê. O arquivo aparece pronto: uma queda no meio não deixa um pela metade."""
    novo = arq.with_suffix(".novo")
    novo.unlink(missing_ok=True)
    novo.touch(0o600)
    novo.write_bytes(dados)
    novo.replace(arq)


def _com_openssl(ip, arq):
    base = ["openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
            "-sha256"]
    texto = "[req]\ndistinguished_name=n\nprompt=no\nstring_mask=utf8only\n[n]\nO=Deck\nCN="
    regras = "[x]\nsubjectKeyIdentifier=hash\n"
    if not ip:
        redes = [ipaddress.ip_network(r) for r in REDES]
        limites = ",".join(f"permitted;IP:{r.network_address}/{r.netmask}" for r in redes) + ",permitted;DNS:deck.invalid"
        texto += (f"Deck deste PC\n{regras}basicConstraints=critical,CA:TRUE,pathlen:0\n"
                  f"keyUsage=critical,keyCertSign,cRLSign\nnameConstraints=critical,{limites}\n")
    else:
        texto += (f"Deck no Wi-Fi\n{regras}authorityKeyIdentifier=keyid\nbasicConstraints=critical,CA:FALSE\n"
                  f"keyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:{ip}\n")
    regras, chave, pedido, pronto = (PASTA / f"novo.{f}" for f in ("cnf", "key", "csr", "crt"))

    def rodar(*args):
        r = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20, **SEM_JANELA)
        if r.returncode:
            raise ValueError(f"o openssl falhou: {(r.stderr.strip().splitlines() or ['sem motivo'])[-1][:200]}")
    try:
        _guardar(regras, texto.encode())
        _guardar(chave, b"")  # criada antes, já fechada para os outros usuários do PC
        comum = ["-config", str(regras), "-keyout", str(chave)]
        numero = f"0x{secrets.randbits(120) | 1 << 119:x}"
        if not ip:
            rodar(*base, *comum, "-x509", "-extensions", "x", "-days", "3650", "-set_serial", numero,
                  "-out", str(pronto))
            _guardar(CHAVE, chave.read_bytes())
            _guardar(AUTORIDADE, pronto.read_bytes())
        else:
            rodar(*base, *comum, "-out", str(pedido))
            rodar("openssl", "x509", "-req", "-sha256", "-in", str(pedido), "-CA", str(AUTORIDADE),
                  "-CAkey", str(CHAVE), "-set_serial", numero, "-days", str(DIAS), "-extfile", str(regras), "-extensions", "x",
                  "-out", str(pronto))
            _guardar(arq, chave.read_bytes() + pronto.read_bytes())
    finally:
        for a in (regras, chave, pedido, pronto):
            a.unlink(missing_ok=True)


def _com_cryptography(ip, arq):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    chave, agora = ec.generate_private_key(ec.SECP256R1()), datetime.now(timezone.utc)
    nome = lambda n: x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Deck"),
                                x509.NameAttribute(NameOID.COMMON_NAME, n)])
    uso = lambda autoridade: x509.KeyUsage(
        digital_signature=not autoridade, key_cert_sign=autoridade, crl_sign=autoridade, content_commitment=False,
        key_encipherment=False, data_encipherment=False, key_agreement=False, encipher_only=False,
        decipher_only=False)
    c = (x509.CertificateBuilder().public_key(chave.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(agora - timedelta(days=1))
         .not_valid_after(agora + timedelta(days=DIAS if ip else 3650))
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(chave.public_key()), critical=False)
         .add_extension(uso(not ip), critical=True)
         .add_extension(x509.BasicConstraints(ca=not ip, path_length=None if ip else 0), critical=True))
    segredo = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption())
    if not ip:
        permitidos = [x509.IPAddress(ipaddress.ip_network(r)) for r in REDES] + [x509.DNSName("deck.invalid")]
        c = (c.subject_name(nome("Deck deste PC")).issuer_name(nome("Deck deste PC"))
             .add_extension(x509.NameConstraints(permitidos, None), critical=True)).sign(chave, hashes.SHA256())
        _guardar(CHAVE, segredo)
        return _guardar(AUTORIDADE, c.public_bytes(serialization.Encoding.PEM))
    ca = x509.load_pem_x509_certificate(AUTORIDADE.read_bytes())
    ca_chave = serialization.load_pem_private_key(CHAVE.read_bytes(), None)
    c = (c.subject_name(nome("Deck no Wi-Fi")).issuer_name(ca.subject)
         .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_chave.public_key()), critical=False)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
         .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
         ).sign(ca_chave, hashes.SHA256())
    _guardar(arq, segredo + c.public_bytes(serialization.Encoding.PEM))
