"""Descobre qual programa está em uso no Windows, para o celular trocar de tela sozinho.

Só o nome do programa é usado; o título da janela, que pode ter dados pessoais, não.
"""
import ctypes
import time
from pathlib import PureWindowsPath

from acoes_windows import SISTEMA
from comum_windows import (IDENTIDADE, PROPRIEDADES, SOLTAR, Valor, caminho_do_processo, janelas, kernel32, metodo, processo_da_janela,
                           texto, user32)
from foco import registrar


def _da_loja(pid):
    """Identificação de um aplicativo da Microsoft Store, ou ""."""
    h = kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    try:
        n, b = ctypes.c_uint32(200), ctypes.create_unicode_buffer(200)
        f = kernel32.GetApplicationUserModelId
        f.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p)
        return b.value if f(h, ctypes.byref(n), b) == 0 else ""
    except AttributeError:
        return ""
    finally:
        kernel32.CloseHandle(h)


def _da_janela(janela):
    """Identificação que a própria janela informa. É o que separa um site instalado como
    aplicativo do navegador que o abriu."""
    loja, v = ctypes.c_void_p(), Valor()
    abrir = ctypes.windll.shell32.SHGetPropertyStoreForWindow
    abrir.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    if abrir(janela, ctypes.byref(PROPRIEDADES), ctypes.byref(loja)) != 0 or not loja:
        return ""
    try:
        certo = metodo(loja, 5, ctypes.c_void_p, ctypes.c_void_p)(  # GetValue
            ctypes.byref(IDENTIDADE), ctypes.byref(v)) == 0 and v.tipo == 31  # 31: texto
        ident = v.texto or "" if certo else ""
        ctypes.windll.ole32.PropVariantClear(ctypes.byref(v))
        return ident
    finally:
        metodo(loja, SOLTAR)()


def programa_em_uso():
    """(identificação do aplicativo, nome do .exe) da janela da frente; ("", "") se não é um programa."""
    j = user32.GetForegroundWindow()
    if not j or texto(user32.GetClassNameW, j) in SISTEMA:
        return "", ""
    pid = processo_da_janela(j)
    exe = PureWindowsPath(caminho_do_processo(pid)).stem
    if exe.lower() == "applicationframehost":  # moldura dos aplicativos da Store: o programa está dentro
        pid = next((p for f in janelas(j) if (p := processo_da_janela(f)) != pid), 0)
        exe = PureWindowsPath(caminho_do_processo(pid)).stem
    return _da_janela(j) or _da_loja(pid), exe


def vigiar():
    ctypes.windll.ole32.CoInitializeEx(None, 0)
    while True:
        try:
            ident, exe = programa_em_uso()
            if exe or not ident:
                # Um site instalado como aplicativo não conta como o navegador que o abriu.
                registrar("" if "_crx_" in ident else exe, ident)
        except OSError:
            pass
        time.sleep(0.5)
