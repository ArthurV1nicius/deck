"""Como o programa se liga ao Windows: servidor em segundo plano e início com o PC."""
import ctypes
import subprocess
import sys
import winreg
from pathlib import Path

from comum import SEM_JANELA
from config import DADOS, RAIZ

INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"
REGISTRO = DADOS / "deck.log"
VER_ERRO = f"O motivo está no arquivo:\n{REGISTRO}"


def _programa():
    """O Python sem a janela preta do terminal."""
    sem_terminal = Path(sys.executable).with_name("pythonw.exe")
    return str(sem_terminal if sem_terminal.is_file() else sys.executable)


# -E e -s: outro Python instalado no PC não interfere no do Deck.
PYTHON = [_programa(), "-E", "-s", "-X", "utf8"]


def _comando(*args):
    return [*PYTHON, str(RAIZ / "deck.py"), *args]


def avisar(texto):
    ctypes.windll.user32.MessageBoxW(None, texto, "Deck", 0x30)


# --- servidor ---
def iniciar_servidor(*opcoes):
    DADOS.mkdir(parents=True, exist_ok=True)
    with open(REGISTRO, "wb") as registro:
        subprocess.Popen(_comando(*opcoes), stdin=subprocess.DEVNULL, stdout=registro, stderr=registro, cwd=RAIZ,
                         **SEM_JANELA)


iniciar_avulso = iniciar_servidor


def e_o_servico():
    return False


def parar_servico():
    """No Windows não há serviço: o servidor para com o pedido que o programa faz a ele."""


def depois_de_parar():
    """O adb deixa um processo próprio rodando; fecha se for o que o Deck baixou."""
    from conexao import ADB_BAIXADO, achar_adb
    if achar_adb() == str(ADB_BAIXADO):
        try:
            subprocess.run([str(ADB_BAIXADO), "kill-server"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5, **SEM_JANELA)
        except (OSError, subprocess.TimeoutExpired):
            pass


# --- início com o PC ---
def _registrado():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INICIO) as k:
            return str(winreg.QueryValueEx(k, "Deck")[0])
    except OSError:
        return ""


def preparar_inicio():
    """Liga o início com o PC na primeira vez; depois vale a escolha feita no editor."""
    marca = DADOS / ".inicio-definido"
    # janela.ini: a versão com janela própria já tinha perguntado.
    primeira = not marca.exists() and not (DADOS / "janela.ini").exists()
    try:
        if primeira or _registrado():  # refaz o registro, caso a pasta do Deck tenha mudado de lugar
            mudar_inicio(True)
        marca.touch()
    except OSError:
        pass  # ainda dá para ligar pela aba Conexão


def inicio_ligado():
    return bool(_registrado())


def mudar_inicio(ligar):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, INICIO, 0, winreg.KEY_SET_VALUE) as k:
        if ligar:
            winreg.SetValueEx(k, "Deck", 0, winreg.REG_SZ, subprocess.list2cmdline(_comando("--iniciar")))
        else:
            try:
                winreg.DeleteValue(k, "Deck")
            except FileNotFoundError:
                pass
