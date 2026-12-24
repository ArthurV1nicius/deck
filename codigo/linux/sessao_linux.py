"""Como o Deck se liga ao Linux: serviço do usuário, que também cuida do início com o PC."""
import shutil
import subprocess
import sys

from config import RAIZ

VER_ERRO = "Para ver o erro, rode no terminal:\njournalctl --user -u deck -n 20"


def avisar(texto):
    print(texto, flush=True)
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "Deck", texto])


def _systemctl(*args):
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True).returncode == 0
    except OSError:
        return False


def _tem_servico():
    return _systemctl("cat", "deck.service")


# --- servidor ---
def iniciar_servidor():
    if _tem_servico():
        _systemctl("restart", "deck.service")
    else:
        subprocess.Popen([sys.executable, str(RAIZ / "deck.py"), "--usb"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def parar_servico():
    if _tem_servico():
        _systemctl("stop", "deck.service")


def depois_de_parar():
    """Nada a fazer: só o Windows precisa."""


# --- início com o PC ---
def preparar_inicio():
    """Nada a fazer: quem liga o início com o PC é o instalar.sh."""


def inicio_ligado():
    """None se o Deck não foi instalado: sem o serviço, não há o que ligar com o PC."""
    return _systemctl("is-enabled", "deck.service") if _tem_servico() else None


def mudar_inicio(ligar):
    if not _systemctl("enable" if ligar else "disable", "deck.service"):
        raise OSError("O sistema não aceitou a mudança")
