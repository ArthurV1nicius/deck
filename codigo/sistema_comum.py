"""Leituras do PC guardadas para os gráficos. Quem mede é sistema_linux.py ou sistema_windows.py."""
import re
import shutil
import threading
import time
from collections import deque
from pathlib import Path

from comum import consultar

PONTOS = 60  # um por segundo
SEM_PEDIDOS = 90  # segundos sem nenhum celular pedindo até parar de medir
trava = threading.Lock()
antes = {}  # contadores da leitura anterior, para calcular uso, watts e velocidade
_historia = deque(maxlen=PONTOS)
_ultimo = None  # última leitura
_pedido = 0.0  # quando um celular pediu pela última vez
_medindo = False
_medir = None


def preparar(medir):
    """medir: função do sistema que devolve todas as leituras de agora."""
    global _medir
    _medir = medir


def _real(texto):
    try:
        return float(texto)
    except ValueError:
        return None  # a placa não informa ("[N/A]")


def ler_nvidia():
    saida = consultar("nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,power.draw,"
                      "memory.used,memory.total,name", "--format=csv,noheader,nounits") or ""
    campos = [c.strip() for c in saida.partition("\n")[0].split(",")]
    if len(campos) < 6 or _real(campos[0]) is None:
        return None
    uso, temp, watts, usada, total = (_real(c) for c in campos[:5])
    return {"uso": round(uso), "temperatura": temp and round(temp),
            "watts": None if watts is None else round(watts),
            "vram": [round(usada / 1024, 1), round(total / 1024, 1)] if usada is not None and total else None,
            "nome": re.sub(r"^NVIDIA ", "", campos[5])[:40]}


def disco():
    d = shutil.disk_usage(Path.home())
    return {"uso": round(100 * d.used / (d.used + d.free)), "livre": round(d.free / 2**30),
            "usado": round(d.used / 2**30), "total": round((d.used + d.free) / 2**30)}


def _guardar():
    global _ultimo
    dados = _medir()
    video, rede = dados["video"], dados["rede"]
    _historia.append((dados["cpu"]["uso"], dados["memoria"]["uso"], dados["temperatura"],
                      video and video["uso"], rede["baixa"], rede["sobe"]))
    _ultimo = dados


def _continuar():
    """Mede uma vez por segundo enquanto algum celular estiver olhando."""
    global _medindo
    while True:
        time.sleep(1)
        with trava:
            if time.monotonic() - _pedido > SEM_PEDIDOS:
                _medindo = False
                return
            try:
                _guardar()
            except (OSError, ValueError, KeyError, IndexError):
                pass  # uma leitura que falhou não para o gráfico


def ler():
    """Leitura atual e o último minuto. Vários celulares dividem as mesmas medidas."""
    global _pedido, _medindo
    with trava:
        _pedido = time.monotonic()
        if not _medindo:
            _historia.clear()
            antes.clear()
            _guardar()
            _medindo = True
            threading.Thread(target=_continuar, daemon=True).start()
        nomes = ("cpu", "memoria", "temperatura", "video", "baixa", "sobe")
        colunas = [list(c) for c in zip(*_historia)]
        return {**_ultimo, "historia": dict(zip(nomes, colunas))}
