"""Como o programa se liga ao Linux: serviço do usuário, início com o PC, bandeja e janela única."""
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from config import DADOS, PORTA_PROGRAMA, RAIZ, RECURSOS

INICIO = DADOS.parent / "autostart/deck-bandeja.desktop"
FALTAM_PACOTES = "Rode: sudo pacman -S --needed pyside6 qt6-svg"
VER_ERRO = "Para ver o erro, rode no terminal:\njournalctl --user -u deck -n 20"


def avisar_falta(aviso):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "Deck", aviso])


# --- servidor ---
def _tem_servico():
    try:
        return subprocess.run(["systemctl", "--user", "cat", "deck.service"], capture_output=True).returncode == 0
    except OSError:
        return False


def iniciar_servidor():
    if _tem_servico():
        subprocess.run(["systemctl", "--user", "restart", "deck.service"])
    else:
        subprocess.Popen([sys.executable, str(RAIZ / "deck.py"), "--usb"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def parar_servico():
    if _tem_servico():
        subprocess.run(["systemctl", "--user", "stop", "deck.service"])


def depois_de_parar():
    """Nada a fazer: só o Windows precisa."""


def preparar_programa(mostrar):
    """Nada a fazer: no Linux o serviço já cuida do servidor."""


# --- janela e bandeja ---
def endereco():
    """Por onde uma segunda abertura avisa a que já está rodando."""
    return str(Path(os.environ.get("XDG_RUNTIME_DIR") or DADOS) / f"deck-janela-{PORTA_PROGRAMA}.sock")


def avisar_aberta(mensagem):
    """Pede à janela que já existe para aparecer. False se não há nenhuma."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(2)
            s.connect(endereco())
            # O passe do KDE deixa a janela antiga vir para a frente.
            s.sendall(json.dumps([mensagem, os.environ.get("XDG_ACTIVATION_TOKEN", "")]).encode() + b"\n")
            return s.recv(2) == b"ok"
    except OSError:
        return False


def bandeja_existe():
    """A área de ícones do painel já carregou? No começo da sessão ela pode demorar.
    Pergunta sem usar o Qt, que guardaria a primeira resposta para sempre."""
    if not shutil.which("busctl"):
        return False
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and not os.environ.get("XDG_RUNTIME_DIR"):
        return False
    r = subprocess.run(["busctl", "--user", "get-property", "org.kde.StatusNotifierWatcher",
                        "/StatusNotifierWatcher", "org.kde.StatusNotifierWatcher",
                        "IsStatusNotifierHostRegistered"], capture_output=True, text=True, timeout=5)
    return r.stdout.strip() == "b true"


# --- início com o PC ---
def inicio_ligado():
    return INICIO.exists()


def mudar_inicio(ligar):
    if ligar:
        INICIO.parent.mkdir(parents=True, exist_ok=True)
        INICIO.write_text("[Desktop Entry]\nType=Application\nName=Deck na bandeja\n"
                          f'Exec=/usr/bin/python3 "{RAIZ / "deck.py"}" --bandeja\n'
                          f"Icon={RECURSOS / 'deck.svg'}\nX-KDE-autostart-after=panel\n", encoding="utf-8")
    else:
        INICIO.unlink(missing_ok=True)
