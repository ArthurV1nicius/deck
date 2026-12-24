"""Funções usadas pelos módulos que falam com o sistema."""
import os
import subprocess


# No Windows, cada comando abriria uma janela preta por um instante.
SEM_JANELA = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def consultar(*args):
    """Saída de um comando curto, ou None se ele falhar ou não existir."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=2, errors="replace", **SEM_JANELA,
                           stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None
