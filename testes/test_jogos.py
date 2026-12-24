"""Os jogos da Steam, lidos de uma pasta igual à dela."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import apoio  # noqa: F401 - prepara a pasta temporária
import jogos
from config import Erro

JPG, PNG = b"\xff\xd8\xff capa", b"\x89PNG\r\n\x1a\n capa"


def manifesto(ident, nome, ultimo=0, flags=4):
    return (f'"AppState"\n{{\n\t"appid"\t\t"{ident}"\n\t"Universe"\t\t"1"\n\t"name"\t\t"{nome}"\n\t"StateFlags"\t\t"{flags}"\n'
            f'\t"installdir"\t\t"Pasta {ident}"\n\t"LastPlayed"\t\t"{ultimo}"\n\t"InstalledDepots"\n\t{{\n\t\t"{ident}1"\n'
            f'\t\t{{\n\t\t\t"manifest"\t\t"32618"\n\t\t}}\n\t}}\n}}\n')


class Jogos(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(prefix="deck-steam-")
        self.addCleanup(pasta.cleanup)
        self.steam, self.disco = Path(pasta.name) / "Steam", Path(pasta.name) / "Outro disco"
        self.capas = self.steam / "appcache/librarycache"
        caminho = str(self.disco).replace("\\", "\\\\")  # como a Steam escreve no Windows
        self.escrever(self.steam / "steamapps/libraryfolders.vdf",
                      f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{self.steam.as_posix()}"\n\t\t"apps"\n\t\t{{\n'
                      f'\t\t\t"10"\t\t"5"\n\t\t}}\n\t}}\n\t"1"\n\t{{\n\t\t"path"\t\t"{caminho}"\n\t}}\n}}\n')
        self.pastas = mock.patch.object(jogos.acoes, "pastas_steam", return_value=[self.steam, self.steam / "../Steam",
                                                                                   Path(pasta.name) / "nada"])
        self.pastas.start()
        self.addCleanup(self.pastas.stop)
        jogos._manifestos.clear()

    def escrever(self, arq, conteudo=JPG):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_bytes(conteudo.encode() if isinstance(conteudo, str) else conteudo)
        return arq

    def instalar(self, ident, nome, *resto, onde=None, pasta=True):
        onde = (onde or self.steam) / "steamapps"
        if pasta:
            (onde / f"common/Pasta {ident}").mkdir(parents=True)
        return self.escrever(onde / f"appmanifest_{ident}.acf", manifesto(ident, nome, *resto))

    def listar(self):
        jogos._lido["quando"] = None
        return jogos.listar()

    def nomes(self):
        return [j["nome"] for j in self.listar()["jogos"]]

    def test_os_ultimos_jogados_primeiro_de_todos_os_discos(self):
        self.instalar(1, "zebra")
        self.instalar(2, "Ártico: a volta", 0)
        self.instalar(3, "Antigo", 100)
        self.instalar(4, "Recente", 200, 6, onde=self.disco)  # 6: instalado, com atualização por fazer
        self.instalar(5, "Banana", onde=self.disco)
        self.assertEqual(self.nomes(), ["Recente", "Antigo", "Ártico: a volta", "Banana", "zebra"])

    def test_so_entra_o_que_da_para_jogar(self):
        self.instalar(1, "Portal")
        self.instalar(228980, "Steamworks Common Redistributables")
        self.instalar(2, "Proton 9.0 (Beta)")
        self.instalar(3, "Proton Experimental")
        self.instalar(4, "Proton BattlEye Runtime")
        self.instalar(5, "Steam Linux Runtime 3.0 (sniper)")
        self.instalar(6, "Ferramenta que ainda não existe")
        self.escrever(self.steam / "steamapps/common/Pasta 6/toolmanifest.vdf")
        self.instalar(7, "Baixando", 0, 1026)
        self.instalar(8, "Trilha sonora", pasta=False)
        self.assertEqual(self.nomes(), ["Portal"])

    def test_arquivo_pela_metade_nao_tira_o_jogo_da_lista(self):
        arq = self.instalar(1, "Portal")
        self.escrever(self.steam / "steamapps/appmanifest_2.acf", '"AppState"\n{\n\t"appid"\t\t"2"\n\t"na')
        self.assertEqual(self.nomes(), ["Portal"])
        arq.write_text(manifesto(1, "Portal novo")[:90], encoding="utf-8")
        self.assertEqual(self.nomes(), ["Portal"])
        arq.write_text(manifesto(1, "Portal novo"), encoding="utf-8")
        self.assertEqual(self.nomes(), ["Portal novo"])
        arq.unlink()
        self.assertEqual(self.nomes(), [])

    def test_sem_jogos_ou_sem_steam_diz_o_motivo(self):
        self.assertIn("Nenhum jogo", self.listar()["aviso"])
        jogos.acoes.pastas_steam.return_value = [self.disco]
        self.assertIn("Não encontrei a Steam", self.listar()["aviso"])

    def test_formato_antigo_da_lista_de_discos(self):
        caminho = str(self.disco).replace("\\", "\\\\")
        self.escrever(self.steam / "steamapps/libraryfolders.vdf",
                      f'"LibraryFolders"\n{{\n\t"TimeNextStatsReport"\t\t"1"\n\t"1"\t\t"{caminho}"\n}}\n')
        self.instalar(1, "Portal", onde=self.disco)
        self.assertEqual(self.nomes(), ["Portal"])

    def test_capas_em_todos_os_lugares(self):
        for n in range(1, 6):
            self.instalar(n, f"Jogo {n}")
        self.escrever(self.capas / "1/library_600x900.jpg", JPG + b"1")
        self.escrever(self.capas / f"2/{'a' * 40}/library_capsule.jpg", JPG + b"2")
        self.escrever(self.capas / "3_library_600x900.jpg", JPG + b"3")
        self.escrever(self.capas / "4/library_600x900.jpg", JPG + b"4")
        self.escrever(self.steam / "userdata/9/config/grid/4p.jpg", PNG)  # a que a pessoa pôs, com a extensão errada
        self.escrever(self.capas / "5/header.jpg")
        com = {j["id"] for j in self.listar()["jogos"] if "capa" in j}
        self.assertEqual(com, {"1", "2", "3", "4"})
        for n in "123":
            self.assertEqual(jogos.ler_capa(n), (JPG + n.encode(), "image/jpeg"))
        self.assertEqual(jogos.ler_capa("4"), (PNG, "image/png"))
        for sem in ("5", "99"):
            self.assertRaises(Erro, jogos.ler_capa, sem)

    def test_vale_a_capa_mais_nova(self):
        self.instalar(1, "Portal")
        velha = self.escrever(self.capas / "1/aaaa/library_600x900.jpg", JPG + b"velha")
        os.utime(velha, (1, 1))
        antes = self.listar()["jogos"][0]["capa"]
        self.escrever(self.capas / "1/bbbb/library_600x900.jpg", JPG + b"nova")
        self.assertNotEqual(self.listar()["jogos"][0]["capa"], antes, "o celular precisa saber que ela mudou")
        self.assertEqual(jogos.ler_capa("1")[0], JPG + b"nova")

    def test_abre_so_o_que_esta_instalado(self):
        self.instalar(570, "Dota 2")
        self.listar()
        with mock.patch.object(jogos.acoes, "apertar", return_value={"ok": True}) as acionar:
            self.assertEqual(jogos.abrir("570"), {"ok": True})
            acionar.assert_called_once_with({"abrir": "steam://rungameid/570"})
            self.assertRaises(Erro, jogos.abrir, "571")
            acionar.assert_called_once()

    def test_biblioteca_grande_nao_demora(self):
        for n in range(1, 301):
            self.instalar(n, f"Jogo {n}", n)
            self.escrever(self.capas / f"{n}/{'a' * 40}/library_600x900.jpg")
        self.listar()
        inicio = time.monotonic()
        self.assertEqual(len(self.listar()["jogos"]), 300)
        self.assertLess(time.monotonic() - inicio, 2)


if __name__ == "__main__":
    unittest.main()
