"""Funções usadas pelos módulos que falam com o sistema."""
import os
import struct
import subprocess
import zlib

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


def para_png(pontos, largura, altura):
    """PNG de uma imagem em BGRA com as cores já multiplicadas pela transparência, como o Windows entrega."""
    # Ícones antigos não têm transparência: todos os pontos viriam invisíveis.
    opaca, linhas = not any(pontos[3::4]), bytearray()
    for y in range(altura):
        linhas.append(0)  # sem filtro
        for i in range(y * largura * 4, (y + 1) * largura * 4, 4):
            b, g, r, a = pontos[i:i + 4]
            if opaca:
                a = 255
            elif 0 < a < 255:
                b, g, r = (min(255, (c * 255 + a // 2) // a) for c in (b, g, r))
            linhas += bytes((r, g, b, a))
    parte = lambda tipo, dados: struct.pack("!I", len(dados)) + tipo + dados + struct.pack("!I", zlib.crc32(tipo + dados))
    return (b"\x89PNG\r\n\x1a\n" + parte(b"IHDR", struct.pack("!IIBBBBB", largura, altura, 8, 6, 0, 0, 0))
            + parte(b"IDAT", zlib.compress(bytes(linhas))) + parte(b"IEND", b""))
