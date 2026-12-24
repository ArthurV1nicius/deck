"""Uso do processador, da memória, da placa de vídeo, do disco e da rede no Windows."""
import ctypes
import os
import re
import time
import winreg
from ctypes import wintypes

import psutil

from comum_windows import SOLTAR, guid, metodo
from sistema_comum import antes as _antes
from sistema_comum import disco, ler, ler_nvidia, preparar, trava  # noqa: F401

FORMATO, MAIS_DADOS = 0x00000200, 0x800007D2  # PDH_FMT_DOUBLE, PDH_MORE_DATA
_nomes, _nvidia = {}, [0.0, None]


# --- contadores de desempenho, os mesmos do Gerenciador de Tarefas ---
class _Item(ctypes.Structure):
    class _Valor(ctypes.Structure):
        _fields_ = [("situacao", wintypes.DWORD), ("numero", ctypes.c_double)]
    _fields_ = [("nome", wintypes.LPWSTR), ("valor", _Valor)]


class Contadores:
    CAMINHOS = {"video": r"\GPU Engine(*)\Utilization Percentage",
                "vram": r"\GPU Adapter Memory(*)\Dedicated Usage",
                "temperatura": r"\Thermal Zone Information(*)\Temperature",
                "energia": r"\Energy Meter(*)\Power"}

    def __init__(self):
        self.pdh, self.consulta, self.itens = ctypes.WinDLL("pdh"), ctypes.c_void_p(), {}
        self.pdh.PdhAddEnglishCounterW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_size_t,
                                                   ctypes.POINTER(ctypes.c_void_p))
        self.pdh.PdhCollectQueryData.argtypes = (ctypes.c_void_p,)
        self.pdh.PdhGetFormattedCounterArrayW.argtypes = (
            ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
            ctypes.c_void_p)
        self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.consulta))
        for nome, caminho in self.CAMINHOS.items():
            c = ctypes.c_void_p()
            if self.pdh.PdhAddEnglishCounterW(self.consulta, caminho, 0, ctypes.byref(c)) == 0:
                self.itens[nome] = c  # cada PC tem só alguns deles

    def colher(self):
        self.pdh.PdhCollectQueryData(self.consulta)

    def valores(self, nome):
        """{parte do PC: valor} da última colheita."""
        if nome not in self.itens:
            return {}
        tamanho, n = wintypes.DWORD(0), wintypes.DWORD(0)
        pedir = lambda b: self.pdh.PdhGetFormattedCounterArrayW(
            self.itens[nome], FORMATO, ctypes.byref(tamanho), ctypes.byref(n), b) & 0xffffffff
        if pedir(None) != MAIS_DADOS:
            return {}
        b = ctypes.create_string_buffer(tamanho.value)
        if pedir(b) != 0:
            return {}
        soma = {}
        for i in ctypes.cast(b, ctypes.POINTER(_Item * n.value)).contents:
            if i.valor.situacao in (0, 1):  # válido, ou válido e novo
                soma[i.nome] = soma.get(i.nome, 0) + i.valor.numero
        return soma


_contadores = None


def _temperatura():
    """Sensor da placa-mãe, em Kelvin. O Windows não mostra o do processador sem um programa extra."""
    graus = [v - 273.15 for v in _contadores.valores("temperatura").values()]
    graus = [g for g in graus if 15 < g < 115]  # fora disso o sensor não é de verdade
    return round(max(graus)) if graus else None


def _watts():
    for nome, v in _contadores.valores("energia").items():
        if "package" in nome.lower() and v > 0:
            return round(v / 1000)
    return None


# --- placa de vídeo ---
class _Placa(ctypes.Structure):  # DXGI_ADAPTER_DESC1
    _fields_ = [("nome", wintypes.WCHAR * 128), ("fabricante", wintypes.UINT), ("modelo", wintypes.UINT),
                ("sub", wintypes.UINT), ("revisao", wintypes.UINT), ("vram", ctypes.c_size_t),
                ("reservada", ctypes.c_size_t), ("dividida", ctypes.c_size_t),
                ("luid_baixo", wintypes.DWORD), ("luid_alto", wintypes.LONG), ("opcoes", wintypes.UINT)]


def _placas():
    """{luid: dados} das placas de verdade, pelo DirectX."""
    iid = guid("770aae78-f26f-4dba-a829-253c83d1b387")  # IDXGIFactory1
    fabrica, achadas = ctypes.c_void_p(), {}
    if ctypes.WinDLL("dxgi").CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(fabrica)) != 0:
        return achadas
    for i in range(16):
        placa, d = ctypes.c_void_p(), _Placa()
        if metodo(fabrica, 12, wintypes.UINT, ctypes.c_void_p)(i, ctypes.byref(placa)) != 0:  # EnumAdapters1
            break
        metodo(placa, 10, ctypes.c_void_p)(ctypes.byref(d))  # GetDesc1
        if not d.opcoes & 2:  # 2: placa de mentira, feita pelo processador
            luid = f"0x{d.luid_alto & 0xffffffff:08x}_0x{d.luid_baixo:08x}"
            nome = re.sub(r"\((R|TM)\)|^NVIDIA |^AMD (?=Radeon)", "", d.nome)
            achadas[luid] = {"nome": " ".join(nome.split())[:40], "total": d.vram, "nvidia": d.fabricante == 0x10de}
        metodo(placa, SOLTAR)()
    metodo(fabrica, SOLTAR)()
    return achadas


def _luid(nome):
    m = re.search(r"luid_(0x[0-9a-f]+_0x[0-9a-f]+)", nome.lower())
    return m[1] if m else ""


def _video():
    if "placas" not in _nomes:
        try:
            _nomes["placas"] = _placas()
        except OSError:
            _nomes["placas"] = {}
    placas = _nomes["placas"]
    if not placas:
        return None
    # Cada programa usa um pedaço de cada motor da placa (3D, vídeo, cópia). Vale o motor mais ocupado.
    motores = {}
    for nome, v in _contadores.valores("video").items():
        motor = (_luid(nome), re.sub(r"^pid_\d+_", "", nome))
        motores[motor] = motores.get(motor, 0) + v
    uso = dict.fromkeys(placas, 0)
    for (luid, _), v in motores.items():
        if luid in uso:
            uso[luid] = max(uso[luid], v)
    # Com duas placas, mostra a que trabalha mais, sem ficar pulando entre as duas.
    melhor, atual = max(uso, key=lambda p: (uso[p], placas[p]["total"])), _nomes.get("atual")
    if atual not in uso or uso[melhor] > uso[atual] + 10:
        atual = _nomes["atual"] = melhor
    p = placas[atual]
    dados = {"uso": min(100, round(uso[atual])), "temperatura": None, "watts": None, "vram": None,
             "nome": p["nome"], "repouso": False}
    if p["total"] >= 2**29:  # menos que isso é só a reserva de um vídeo integrado
        usada = sum(v for n, v in _contadores.valores("vram").items() if _luid(n) == atual)
        dados["vram"] = [round(usada / 2**30, 1), round(p["total"] / 2**30, 1)]
    if p["nvidia"] and dados["uso"]:  # só com ela em uso: perguntar acordaria uma placa que está dormindo
        if time.monotonic() - _nvidia[0] > 1.8:
            _nvidia[:] = time.monotonic(), ler_nvidia()
        if n := _nvidia[1]:
            dados.update(temperatura=n["temperatura"], watts=n["watts"], vram=n["vram"] or dados["vram"])
    return dados


def tem_video():
    with trava:
        _preparar()
        return bool(_video())


def situacao_watts():
    return ""  # no Windows não há nada para liberar: ou o PC informa, ou não


# --- o resto ---
def _nome_cpu():
    if "cpu" not in _nomes:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                nome = winreg.QueryValueEx(k, "ProcessorNameString")[0]
        except OSError:
            nome = ""
        nome = re.sub(r"\((R|TM|tm|r)\)", "", nome)
        nome = re.sub(r" (with|w/) .*| @.*| CPU\b.*| \S+-Core Processor.*|^\d+th Gen ", "", nome)
        _nomes["cpu"] = " ".join(re.sub(r"\b(AMD|Intel|Core)\b", "", nome).split())[:40]
    return _nomes["cpu"]


def _memoria():
    m = psutil.virtual_memory()
    usada = m.total - m.available
    return {"uso": round(100 * usada / m.total), "usada": round(usada / 2**30, 1), "total": round(m.total / 2**30, 1)}


# Placas que não são de verdade: contar o tráfego delas somaria a mesma coisa duas vezes.
VIRTUAIS = re.compile(r"loopback|vethernet|virtual|vmware|wsl|vpn|tap|tun|bluetooth|teredo|isatap|\*", re.I)


def _rede():
    ligadas = [n for n, s in psutil.net_if_stats().items() if s.isup and not VIRTUAIS.search(n)]
    contadores = {n: (c.bytes_recv, c.bytes_sent) for n, c in psutil.net_io_counters(pernic=True).items()
                  if n in ligadas}
    agora, antes = time.monotonic(), _antes.get("rede")
    _antes["rede"] = (agora, contadores)
    velocidade = [None, None]  # a primeira leitura não tem com o que comparar
    if antes and agora > antes[0]:
        velocidade = [round(sum(max(0, v[i] - antes[1].get(n, v)[i]) for n, v in contadores.items())
                            / (agora - antes[0])) for i in (0, 1)]
    em_uso = max(contadores, key=lambda n: contadores[n][0], default=None)
    tipo = ("Sem rede" if em_uso is None else "Wi-Fi" if re.search(r"wi-?fi|wlan|sem fio|wireless", em_uso, re.I)
            else "Cabo")
    return {"baixa": velocidade[0], "sobe": velocidade[1], "tipo": tipo}


def _preparar():
    global _contadores
    if not _contadores:
        _contadores = Contadores()
        _contadores.colher()


def _medir():
    _preparar()
    primeira = not _antes.get("cpu")
    if primeira:  # a primeira leitura precisa de dois momentos
        _antes["cpu"] = True
        psutil.cpu_percent()
        _contadores.colher()
        time.sleep(0.2)
    _contadores.colher()
    return {"cpu": {"uso": round(psutil.cpu_percent()), "nucleos": os.cpu_count(), "nome": _nome_cpu(),
                    "watts": _watts()},
            "memoria": _memoria(), "temperatura": _temperatura(), "video": _video(),
            "disco": disco(), "rede": _rede(), "ligado": round(time.time() - psutil.boot_time())}


preparar(_medir)
