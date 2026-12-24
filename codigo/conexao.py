"""Ligação com o celular: túnel pelo cabo USB (adb) e endereço no Wi-Fi."""
import os
import shutil
import socket
import subprocess
import time

from comum import SEM_JANELA
from config import DADOS, WINDOWS

ADB_BAIXADO = DADOS / "platform-tools/adb.exe"
PORTA = int(os.environ.get("DECK_PORTA", "8765"))


def ip_local():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # UDP: não envia nada
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


ultimo_acesso_usb = 0.0  # último pedido vindo de localhost (o túnel USB chega assim)
ultimo_acesso_wifi = 0.0
nome_wifi = ""  # do último celular visto no Wi-Fi
aparelhos = {}  # {serial: estado}, como o adb informa
modelos = {}  # {serial: modelo}
_iniciado = None  # adb que já foi iniciado


def modelo_no_cabo():
    """Modelo do celular ligado pelo cabo, ou "" se não houver um só."""
    ligados = [modelos.get(serial, "") for serial, estado in aparelhos.items() if estado == "device"]
    return ligados[0] if len(ligados) == 1 else ""


def registrar_acesso(ip, nome=""):
    global ultimo_acesso_usb, ultimo_acesso_wifi, nome_wifi
    if ip == "127.0.0.1":
        ultimo_acesso_usb = time.monotonic()
    else:
        ultimo_acesso_wifi, nome_wifi = time.monotonic(), nome


def situacao():
    """Como o celular está ligado agora."""
    agora = time.monotonic()
    recente = lambda t: t > 0 and agora - t < 12
    for serial, estado in aparelhos.items():
        if estado == "device":
            return {"modo": "usb", "modelo": modelos.get(serial) or "Celular",
                    "aberto": recente(ultimo_acesso_usb)}
    if recente(ultimo_acesso_wifi):
        return {"modo": "wifi", "modelo": nome_wifi or "Celular", "aberto": True}
    if any(e == "unauthorized" for e in aparelhos.values()):
        return {"modo": "autorizar", "modelo": "", "aberto": False}
    return {"modo": "", "modelo": "", "aberto": False}


def achar_adb():
    """Programa que fala com o celular pelo cabo: instalado no PC ou, no Windows, baixado pelo Deck."""
    return shutil.which("adb") or (str(ADB_BAIXADO) if ADB_BAIXADO.is_file() else None)


def adb(*args):
    global _iniciado
    programa = achar_adb()
    if not programa:
        raise FileNotFoundError("Falta o adb")
    if WINDOWS and programa != _iniciado:
        # O adb deixa um processo próprio rodando. Aberto sem saída, ele não segura a resposta dos comandos.
        subprocess.run([programa, "start-server"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=15, **SEM_JANELA)
        _iniciado = programa
    return subprocess.run([programa, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=15, **SEM_JANELA)


def ligar_usb(serial, link):
    """Cria o túnel USB, se ainda não existir, e abre a página no celular. link(): o endereço com um convite."""
    porta = f"tcp:{PORTA}"
    if porta in adb("-s", serial, "reverse", "--list").stdout.split():
        return
    inicio = time.monotonic()
    r = adb("-s", serial, "reverse", porta, porta)
    if r.returncode:
        print(f"USB: {r.stderr.strip()}", flush=True)
        return
    print("USB: celular conectado.", flush=True)
    # Se a página já estava aberta ela reconecta sozinha; evita abrir outra aba.
    time.sleep(6)
    if ultimo_acesso_usb < inicio:
        adb("-s", serial, "shell",
            f"am start -a android.intent.action.VIEW -d '{link()}'")


def vigiar_usb(link):
    global aparelhos
    avisos = {
        "unauthorized": "USB: desbloqueie o celular e toque em Permitir depuração USB.",
        "no permissions": "USB: o sistema não deu permissão de acesso ao celular.",
    }
    anteriores = {}
    while True:
        try:
            estados = dict(linha.split("\t", 1) for linha in
                           adb("devices").stdout.splitlines() if "\t" in linha)
            for serial, estado in estados.items():
                if estado == "device" and serial not in modelos:
                    modelos[serial] = adb("-s", serial, "shell", "getprop",
                                          "ro.product.model").stdout.strip()
            aparelhos = estados
            for serial, estado in estados.items():
                if estado == "device":
                    ligar_usb(serial, link)
                elif anteriores.get(serial) != estado:
                    for inicio, aviso in avisos.items():
                        if estado.startswith(inicio):
                            print(aviso, flush=True)
            anteriores = estados
        except FileNotFoundError:
            aparelhos = {}  # sem adb: pode ser instalado com o Deck aberto
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"USB: {e}", flush=True)
        time.sleep(3)
