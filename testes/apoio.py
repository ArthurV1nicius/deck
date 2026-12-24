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
CODIGO = RAIZ / "codigo"
sys.path[:0] = [str(CODIGO), str(CODIGO / ("windows" if WINDOWS else "linux"))]

import config  # noqa: E402 - precisa das pastas acima

config.preparar()


def ambiente(pasta, **mais):
    """Para abrir o Deck em outro processo sem alcançar o serviço, o celular no cabo nem os programas de verdade."""
    programas = Path(pasta) / "programas"
    programas.mkdir()
    for nome in ("sh", "touch"):
        (programas / nome).symlink_to(shutil.which(nome))
    fora = ("DBUS_", "WAYLAND_", "HYPRLAND_", "XDG_", "DISPLAY", "PULSE_", "PIPEWIRE_")
    limpo = {k: v for k, v in os.environ.items() if not k.startswith(fora)}
    return {**limpo, "PATH": str(programas), "HOME": str(pasta), "XDG_RUNTIME_DIR": str(pasta),
            "XDG_CONFIG_HOME": str(Path(pasta) / "dados"), "DECK_PORTA": _porta_livre(),
            "DECK_PORTA_PROGRAMA": _porta_livre(), **mais}


def botao(x=0, y=0, **acao):
    return {"nome": "Teste", "x": x, "y": y, **(acao or {"midia": "tocar"})}


def telas(*botoes, **campos):
    return {"paginas": [{"nome": "Principal", "botoes": list(botoes), **campos}]}
