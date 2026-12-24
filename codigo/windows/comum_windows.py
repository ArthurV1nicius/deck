"""Peças do Windows usadas por vários módulos: chamadas ao sistema e uma linha de execução para som e mídia."""
import ctypes
import functools
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Demorou
from ctypes import wintypes

from config import Erro

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_versao = ctypes.WinDLL("version")
JANELAS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# Sem declarar os tipos, endereços de 64 bits seriam cortados ao meio.
for _nome, _volta, _args in (
        ("GetForegroundWindow", wintypes.HWND, ()),
        ("GetWindowThreadProcessId", wintypes.DWORD, (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))),
        ("GetClassNameW", ctypes.c_int, (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)),
        ("GetWindowTextW", ctypes.c_int, (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)),
        ("EnumWindows", wintypes.BOOL, (JANELAS, wintypes.LPARAM)),
        ("EnumChildWindows", wintypes.BOOL, (wintypes.HWND, JANELAS, wintypes.LPARAM)),
        ("IsWindowVisible", wintypes.BOOL, (wintypes.HWND,)),
        ("IsIconic", wintypes.BOOL, (wintypes.HWND,)),
        ("IsZoomed", wintypes.BOOL, (wintypes.HWND,)),
        ("ShowWindowAsync", wintypes.BOOL, (wintypes.HWND, ctypes.c_int)),
        ("SetForegroundWindow", wintypes.BOOL, (wintypes.HWND,)),
        ("PostMessageW", wintypes.BOOL, (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)),
        ("SendInput", wintypes.UINT, (wintypes.UINT, ctypes.c_void_p, ctypes.c_int))):
    _f = getattr(user32, _nome)
    _f.restype, _f.argtypes = _volta, _args
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD))


def no_fio(nome, espera=8, modo=0):
    """Roda a função sempre na mesma linha de execução, como o som e a mídia do Windows exigem.

    modo: como o COM trata a linha; 0 para som e mídia, 2 para as partes do menu Iniciar.
    Assim nem a janela do programa nem cada pedido do celular precisam preparar o COM.
    """
    fio = _fios.setdefault(nome, ThreadPoolExecutor(1, thread_name_prefix=nome, initializer=_preparar, initargs=(modo,)))

    def marcar(funcao):
        @functools.wraps(funcao)
        def chamar(*args):
            if threading.current_thread().name.startswith(nome):
                return funcao(*args)
            tarefa = fio.submit(funcao, *args)
            try:
                return tarefa.result(espera)
            except Demorou:
                tarefa.cancel()  # se ainda não começou, não pode valer depois do aviso de erro
                raise Erro("O Windows demorou para responder") from None
            except ImportError as e:
                raise Erro(f"Falta uma parte do Deck ({e.name}). Instale de novo") from None
            except OSError as e:
                raise Erro(f"O Windows não aceitou: {_motivo(e)}") from None
            except Exception as e:
                if type(e).__name__ == "COMError":
                    raise Erro(f"O Windows não aceitou: {e.args[1] or hex(e.args[0] & 0xffffffff)}") from None
                raise
        return chamar
    return marcar


_fios, _trava = {}, threading.Lock()


def _motivo(e):
    return (e.strerror or "").strip() or (f"código {e.winerror & 0xffffffff:#x}" if e.winerror else str(e))


def _preparar(modo):
    with _trava:
        # O comtypes prepara a linha que o carrega primeiro, do jeito que este valor disser.
        sys.coinit_flags = modo
        import comtypes  # noqa: F401
    ctypes.windll.ole32.CoInitializeEx(None, modo)


def guid(escrito):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(escrito).bytes_le)


def metodo(objeto, numero, *tipos):
    """Função de um objeto do Windows, pela posição dela na documentação."""
    tabela = ctypes.cast(objeto, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    f = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *tipos)(tabela[numero])
    return lambda *args: f(objeto, *args)


SOLTAR = 2  # todo objeto do Windows tem Release nesta posição


class _Chave(ctypes.Structure):
    _fields_ = [("grupo", ctypes.c_byte * 16), ("numero", ctypes.c_uint32)]


class Valor(ctypes.Structure):  # PROPVARIANT
    _fields_ = [("tipo", ctypes.c_ushort), ("resto", ctypes.c_ushort * 3), ("texto", ctypes.c_wchar_p),
                ("sobra", ctypes.c_void_p)]


PROPRIEDADES = guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")  # IPropertyStore
IDENTIDADE = _Chave(guid("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), 5)  # System.AppUserModel.ID


def texto(funcao, janela):
    b = ctypes.create_unicode_buffer(512)
    funcao(janela, b, 512)
    return b.value


def processo_da_janela(janela):
    n = wintypes.DWORD()
    user32.GetWindowThreadProcessId(janela, ctypes.byref(n))
    return n.value


def janelas(filhas_de=None):
    achadas = []

    @JANELAS
    def anotar(j, _):
        achadas.append(j)
        return True
    user32.EnumChildWindows(filhas_de, anotar, 0) if filhas_de else user32.EnumWindows(anotar, 0)
    return achadas


class _Processo(ctypes.Structure):  # PROCESSENTRY32W
    _fields_ = [("tamanho", wintypes.DWORD), ("uso", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("pilha", ctypes.c_size_t), ("modulo", wintypes.DWORD), ("fios", wintypes.DWORD),
                ("pai", wintypes.DWORD), ("prioridade", wintypes.LONG), ("opcoes", wintypes.DWORD),
                ("exe", wintypes.WCHAR * 260)]


def processos():
    """Nomes, em minúsculas, dos .exe que estão rodando."""
    foto = kernel32.CreateToolhelp32Snapshot(2, 0)
    p, nomes = _Processo(tamanho=ctypes.sizeof(_Processo)), set()
    ha = kernel32.Process32FirstW(foto, ctypes.byref(p))
    while ha:
        nomes.add(p.exe.lower())
        ha = kernel32.Process32NextW(foto, ctypes.byref(p))
    kernel32.CloseHandle(foto)
    return nomes


def caminho_do_processo(pid):
    """Arquivo .exe de um processo, ou ""."""
    h = kernel32.OpenProcess(0x1000, False, pid)  # só consulta básica
    if not h:
        return ""
    try:
        b, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return b.value if kernel32.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)) else ""
    finally:
        kernel32.CloseHandle(h)


@functools.lru_cache(maxsize=200)
def descricao(exe):
    """Nome que o próprio programa se dá, como "Google Chrome" para chrome.exe. "" se não houver."""
    n = _versao.GetFileVersionInfoSizeW(exe, None)
    if not n:
        return ""
    dados, p, tam = ctypes.create_string_buffer(n), ctypes.c_void_p(), wintypes.UINT()
    if not _versao.GetFileVersionInfoW(exe, 0, n, dados):
        return ""
    if not _versao.VerQueryValueW(dados, "\\VarFileInfo\\Translation", ctypes.byref(p), ctypes.byref(tam)) or not tam:
        return ""
    lingua = ctypes.cast(p, ctypes.POINTER(wintypes.WORD * 2)).contents
    chave = f"\\StringFileInfo\\{lingua[0]:04x}{lingua[1]:04x}\\FileDescription"
    if not _versao.VerQueryValueW(dados, chave, ctypes.byref(p), ctypes.byref(tam)) or not tam:
        return ""
    return ctypes.wstring_at(p).strip()[:60]
