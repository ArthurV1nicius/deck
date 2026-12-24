"""O programa em uso no PC e a imagem dos ícones no Windows, montada sem nenhum pacote."""
import struct
import unittest
import zlib
from unittest import mock

import apoio  # noqa: F401 - prepara as pastas
import foco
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


class Foco(unittest.TestCase):
    def test_programa_em_uso(self):
        agora = 100
        with mock.patch.multiple(foco, vez=0, nomes=frozenset(), vazio=None, recentes=[]), \
                mock.patch.object(foco.time, "monotonic", lambda: agora):
            self.assertEqual(foco.atual(), (0, frozenset()))
            foco.registrar("spotify", "com.spotify.Client.desktop")
            spotify = (1, {"spotify", "com.spotify.client"})
            self.assertEqual(foco.atual(), spotify)
            foco.registrar("")  # entre uma janela e outra
            foco.registrar("plasmashell")
            agora += 5
            self.assertEqual(foco.atual(), spotify, "só abriu o menu por cima")
            foco.registrar("")
            foco.registrar("spotify", "com.spotify.Client.desktop")
            agora += 5
            self.assertEqual(foco.atual(), spotify, "era só um instante")
            foco.registrar("")
            agora += 0.9
            foco.registrar("")  # onde o Deck pergunta de tempo em tempo, o aviso se repete
            agora += 0.2
            self.assertEqual(foco.atual(), (2, frozenset()), "fechou, e só sobrou a área de trabalho")
            agora += 5
            self.assertEqual(foco.atual(), (2, frozenset()))
            foco.registrar("spotify", "com.spotify.Client.desktop")
            self.assertEqual(foco.atual()[0], 3)
            self.assertEqual(foco.recentes, ["com.spotify.Client.desktop"])


class Png(unittest.TestCase):
    def test_cores_e_transparencia(self):
        # BGRA com a cor já multiplicada: vermelho cheio, azul pela metade e nada.
        bgra = bytes((0, 0, 255, 255)) + bytes((128, 0, 0, 128)) + bytes(4) + bytes((10, 20, 30, 255))
        self.assertEqual(pontos_de(para_png(bgra, 2, 2)), [(255, 0, 0, 255), (0, 0, 255, 128), (0, 0, 0, 0), (30, 20, 10, 255)])

    def test_icone_antigo_sem_transparencia_fica_visivel(self):
        self.assertEqual(pontos_de(para_png(bytes((1, 2, 3, 0)) * 2, 2, 1)), [(3, 2, 1, 255)] * 2)


if __name__ == "__main__":
    unittest.main()
