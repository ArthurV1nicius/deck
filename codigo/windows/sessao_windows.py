"""Como o programa se liga ao Windows: servidor em segundo plano, início com o PC, bandeja e janela única."""
import ctypes
import getpass
import hashlib
import json
import os
import subprocess
import sys
import time
import winreg
from pathlib import Path

from comum import SEM_JANELA
from comum_windows import IDENTIDADE, PROPRIEDADES, SOLTAR, Valor, metodo
from config import DADOS, PORTA_PROGRAMA, RAIZ

IDENTIDADE_DECK = "Deck.Programa"
INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"
FALTAM_PACOTES = "Instale o Deck de novo."
REGISTRO = DADOS / "deck.log"
VER_ERRO = f"O motivo está no arquivo:\n{REGISTRO}"


def _programa():
    """O Python sem a janela preta do terminal."""
    sem_terminal = Path(sys.executable).with_name("pythonw.exe")
    return str(sem_terminal if sem_terminal.is_file() else sys.executable)


def _comando(*args):
    # -E e -s: outro Python instalado no PC não interfere no do Deck.
    return [_programa(), "-E", "-s", "-X", "utf8", str(RAIZ / "deck.py"), *args]


def avisar_falta(aviso):
    ctypes.windll.user32.MessageBoxW(None, aviso, "Deck", 0x30)


# --- servidor ---
def iniciar_servidor():
    DADOS.mkdir(parents=True, exist_ok=True)
    with open(REGISTRO, "wb") as registro:
        subprocess.Popen(_comando(), stdin=subprocess.DEVNULL, stdout=registro, stderr=registro, cwd=RAIZ,
                         **SEM_JANELA)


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


def _marcar_atalho():
    """Dá ao atalho do menu Iniciar a mesma identidade da janela, para "Fixar na barra de tarefas" funcionar."""
    atalho = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Deck.lnk"
    if not atalho.is_file():
        return
    ctypes.windll.ole32.CoInitializeEx(None, 2)
    loja, v = ctypes.c_void_p(), Valor(tipo=31, texto=IDENTIDADE_DECK)
    if ctypes.windll.shell32.SHGetPropertyStoreFromParsingName(
            ctypes.c_wchar_p(str(atalho)), None, 2, ctypes.byref(PROPRIEDADES), ctypes.byref(loja)) == 0 and loja:
        # SetValue e Commit
        if metodo(loja, 6, ctypes.c_void_p, ctypes.c_void_p)(ctypes.byref(IDENTIDADE), ctypes.byref(v)) == 0:
            metodo(loja, 7)()
        metodo(loja, SOLTAR)()


def preparar_programa(mostrar):
    # Sem isto a barra de tarefas mostraria o ícone do Python.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(IDENTIDADE_DECK))
    _marcar_atalho()
    if not mostrar:  # só o ícone: ninguém mais vai ligar o servidor. A janela liga sozinha se ele faltar.
        from programa import Erro, pedir
        try:
            pedir("/api/celular", espera=2)
        except Erro:
            iniciar_servidor()


# --- janela e bandeja ---
def endereco():
    """Por onde uma segunda abertura avisa a que já está rodando. Um por usuário do PC."""
    usuario = hashlib.sha256(getpass.getuser().encode()).hexdigest()[:12]
    return rf"\\.\pipe\deck-janela-{PORTA_PROGRAMA}-{usuario}"


def avisar_aberta(mensagem):
    """Pede à janela que já existe para aparecer. False se não há nenhuma."""
    ctypes.windll.user32.AllowSetForegroundWindow(-1)  # deixa a janela antiga vir para a frente
    for _ in range(10):
        try:
            with open(endereco(), "r+b", buffering=0) as s:
                s.write(json.dumps([mensagem, ""]).encode() + b"\n")
                return s.read(2) == b"ok"
        except FileNotFoundError:
            return False
        except OSError:  # ocupada com outra abertura neste instante
            time.sleep(0.1)
    return False


def bandeja_existe():
    return bool(ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None))


# --- início com o PC ---
def inicio_ligado():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, INICIO) as k:
            return bool(winreg.QueryValueEx(k, "Deck")[0])
    except OSError:
        return False


def mudar_inicio(ligar):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, INICIO, 0, winreg.KEY_SET_VALUE) as k:
        if ligar:
            winreg.SetValueEx(k, "Deck", 0, winreg.REG_SZ, subprocess.list2cmdline(_comando("--bandeja")))
        else:
            try:
                winreg.DeleteValue(k, "Deck")
            except FileNotFoundError:
                pass
