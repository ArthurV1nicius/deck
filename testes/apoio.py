"""Prepara os testes: importe antes de qualquer módulo do Deck.

Usa uma pasta de usuário temporária e portas livres. Os seus botões e um Deck aberto não são tocados.
"""
import atexit
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"


def _porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return str(s.getsockname()[1])


_pasta = tempfile.mkdtemp(prefix="deck-testes-")
atexit.register(shutil.rmtree, _pasta, True)
os.environ["APPDATA" if WINDOWS else "XDG_CONFIG_HOME"] = _pasta
os.environ["DECK_PORTA"], os.environ["DECK_PORTA_PROGRAMA"] = _porta_livre(), _porta_livre()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
CODIGO = RAIZ / "codigo"
sys.path[:0] = [str(CODIGO), str(CODIGO / "editor"), str(CODIGO / ("windows" if WINDOWS else "linux"))]

import config  # noqa: E402 - precisa das pastas acima

config.preparar()


def botao(x=0, y=0, **acao):
    return {"nome": "Teste", "x": x, "y": y, **(acao or {"midia": "tocar"})}


def telas(*botoes, **campos):
    return {"paginas": [{"nome": "Principal", "botoes": list(botoes), **campos}]}
