"""Descobre qual programa está em uso, para o celular trocar de tela sozinho.

No KDE só o próprio KWin sabe qual janela está na frente. O deck entrega a ele um
script pequeno, que avisa o deck pelo D-Bus a cada troca. Só o nome do programa é
enviado; o título da janela, que pode ter dados pessoais, não.
"""
import json
import os
import shutil
import socket
import struct
import time

from comum import consultar
from config import DADOS
from foco import registrar

NOME = "deck-janela-ativa"
KWIN = ("busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
SCRIPT = """// Avisa o Deck qual programa está em uso, ou nenhum se só sobrou a área de trabalho.
// Os dois nomes são do Plasma 6 e do 5.
function avisar(j) {
    if (!j || j.desktopWindow) j = {};
    callDBus("%s", "/deck", "local.deck", "Janela",
             String(j.resourceClass || ""), String(j.desktopFileName || ""));
}
(workspace.windowActivated || workspace.clientActivated).connect(avisar);
avisar(workspace.activeWindow !== undefined ? workspace.activeWindow : workspace.activeClient);
"""


class Barramento:
    """Cliente mínimo de D-Bus: entra no barramento do usuário e recebe chamadas de texto."""

    def __init__(self):
        endereco = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or f"unix:path=/run/user/{os.getuid()}/bus"
        campos = dict(c.split("=", 1) for c in endereco.split(";")[0].removeprefix("unix:").split(",")
                      if "=" in c)
        caminho = campos.get("path") or "\0" + campos.get("abstract", "")
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.settimeout(10)
        self.s.connect(caminho)
        self.s.sendall(b"\0AUTH EXTERNAL " + str(os.getuid()).encode().hex().encode() + b"\r\n")
        resposta = b""
        while not resposta.endswith(b"\r\n"):
            parte = self.s.recv(1)
            if not parte:
                raise OSError("O D-Bus recusou a conexão")
            resposta += parte
        if not resposta.startswith(b"OK"):
            raise OSError("O D-Bus recusou a conexão")
        self.s.sendall(b"BEGIN\r\n")
        self.serie = 0
        bus = "org.freedesktop.DBus"
        self._enviar(1, {1: ("o", "/org/freedesktop/DBus"), 2: ("s", bus), 3: ("s", "Hello"), 6: ("s", bus)})
        while True:
            tipo, campos, textos = self.receber()
            if tipo == 2 and textos:
                self.nome = textos[0]
                return

    def _enviar(self, tipo, campos):
        self.serie += 1
        dados = b""
        for codigo, (assinatura, valor) in campos.items():
            dados += b"\0" * (-len(dados) % 8) + bytes((codigo, 1)) + assinatura.encode() + b"\0"
            if assinatura == "u":
                dados += struct.pack("<I", valor)
            else:
                texto = valor.encode()
                dados += struct.pack("<I", len(texto)) + texto + b"\0"
        # O bit 1 pede para não receber resposta (só faz sentido em respostas nossas).
        cabeca = struct.pack("<cBBBIII", b"l", tipo, 0 if tipo == 1 else 1, 1, 0, self.serie, len(dados))
        self.s.sendall(cabeca + dados + b"\0" * (-len(dados) % 8))

    def _ler(self, n):
        dados = b""
        while len(dados) < n:
            parte = self.s.recv(n - len(dados))
            if not parte:
                raise OSError("O D-Bus encerrou a conexão")
            dados += parte
        return dados

    def receber(self):
        """Próxima mensagem: (tipo, campos do cabeçalho, textos do corpo)."""
        inicio = self._ler(16)
        # Daqui em diante a mensagem já começou: esperar o resto dela.
        self.s.settimeout(10)
        o = "<" if inicio[:1] == b"l" else ">"
        tipo, opcoes = inicio[1], inicio[2]
        corpo_n, serie, campos_n = struct.unpack(o + "III", inicio[4:])
        if corpo_n > 1_000_000 or campos_n > 100_000:
            raise OSError("Mensagem grande demais no D-Bus")
        dados = self._ler(campos_n + -campos_n % 8)
        corpo = self._ler(corpo_n)

        def texto(b, p):
            p += -p % 4
            n = struct.unpack_from(o + "I", b, p)[0]
            return b[p + 4:p + 4 + n].decode("utf-8", "replace"), p + 5 + n
        campos, p = {"serie": serie, "sem_resposta": bool(opcoes & 1)}, 0
        while p < campos_n:
            p += -p % 8
            codigo, n = dados[p], dados[p + 1]
            assinatura = dados[p + 2:p + 2 + n].decode()
            p += 3 + n
            if assinatura in ("s", "o"):
                campos[codigo], p = texto(dados, p)
            elif assinatura == "g":
                campos[codigo] = dados[p + 1:p + 1 + dados[p]].decode()
                p += 2 + dados[p]
            elif assinatura in ("u", "h"):
                p += -p % 4 + 4
            else:
                break
        textos, p = [], 0
        if set(campos.get(8, "x")) == {"s"}:
            for _ in campos[8]:
                t, p = texto(corpo, p)
                textos.append(t)
        return tipo, campos, textos

    def responder(self, campos):
        if not campos["sem_resposta"] and 7 in campos:
            self._enviar(2, {5: ("u", campos["serie"]), 6: ("s", campos[7])})


def _carregar_script(nome):
    arq = DADOS / "janela-ativa.js"
    arq.write_text(SCRIPT % nome, encoding="utf-8")
    consultar(*KWIN, "unloadScript", "s", NOME)
    if consultar(*KWIN, "loadScript", "ss", str(arq), NOME) is None:
        raise OSError("O KWin não respondeu")
    consultar(*KWIN, "start")


def _vigiar_kwin():
    barramento = Barramento()
    _carregar_script(barramento.nome)
    conferido = time.monotonic()
    while True:
        # Se o KWin reiniciar, o script some e precisa ser entregue de novo.
        if time.monotonic() - conferido > 30:
            if "true" not in (consultar(*KWIN, "isScriptLoaded", "s", NOME) or ""):
                _carregar_script(barramento.nome)
            conferido = time.monotonic()
        barramento.s.settimeout(30)
        try:
            tipo, campos, textos = barramento.receber()
        except TimeoutError:
            continue
        if tipo == 1:
            barramento.responder(campos)
            if campos.get(3) == "Janela" and len(textos) == 2:
                registrar(*textos)


def _vigiar_hyprland():
    while True:
        try:
            # Sem janela na área de trabalho, a resposta é {}.
            registrar(json.loads(consultar("hyprctl", "activewindow", "-j") or "").get("class", ""))
        except (ValueError, AttributeError):
            pass
        time.sleep(1)


def vigiar():
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        _vigiar_hyprland()
    if not shutil.which("busctl"):
        return
    while True:  # o KWin pode ainda estar abrindo quando o deck inicia
        try:
            _vigiar_kwin()
        except (OSError, struct.error, IndexError, UnicodeDecodeError):
            time.sleep(10)
