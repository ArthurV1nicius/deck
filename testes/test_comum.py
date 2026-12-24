"""Imagem dos ícones de aplicativos no Windows, montada sem nenhum pacote."""
import struct
import unittest
import zlib

import apoio  # noqa: F401 - prepara as pastas
from comum import para_png


def pontos_de(png):
    """[(r, g, b, a)] de um PNG simples, conferindo a soma de cada parte."""
    i, partes = 8, {}
    while i < len(png):
        n, tipo = struct.unpack("!I4s", png[i:i + 8])
        dados = png[i + 8:i + 8 + n]
        if zlib.crc32(tipo + dados) != struct.unpack("!I", png[i + 8 + n:i + 12 + n])[0]:
            raise AssertionError(f"soma errada em {tipo}")
        partes[tipo], i = dados, i + 12 + n
    largura, altura = struct.unpack("!II", partes[b"IHDR"][:8])
    linhas, passo = zlib.decompress(partes[b"IDAT"]), largura * 4 + 1
    return [tuple(linhas[y * passo + 1 + x * 4:y * passo + 5 + x * 4]) for y in range(altura) for x in range(largura)]


class Png(unittest.TestCase):
    def test_cores_e_transparencia(self):
        # BGRA com a cor já multiplicada: vermelho cheio, azul pela metade e nada.
        bgra = bytes((0, 0, 255, 255)) + bytes((128, 0, 0, 128)) + bytes(4) + bytes((10, 20, 30, 255))
        self.assertEqual(pontos_de(para_png(bgra, 2, 2)), [(255, 0, 0, 255), (0, 0, 255, 128), (0, 0, 0, 0), (30, 20, 10, 255)])

    def test_icone_antigo_sem_transparencia_fica_visivel(self):
        self.assertEqual(pontos_de(para_png(bytes((1, 2, 3, 0)) * 2, 2, 1)), [(3, 2, 1, 255)] * 2)


if __name__ == "__main__":
    unittest.main()
