"""Os módulos do Windows, com o Windows de verdade. São pulados no Linux."""
import ctypes
import os
import time
import unittest

import apoio
from config import Erro


@unittest.skipUnless(apoio.WINDOWS, "só no Windows")
class Windows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import acoes_windows
        import comum_windows
        import janela_windows
        import midia_windows
        import programa
        import sistema_windows
        import som_windows
        cls.a, cls.c, cls.janela, cls.midia = acoes_windows, comum_windows, janela_windows, midia_windows
        cls.programa, cls.sistema, cls.som = programa, sistema_windows, som_windows

    def test_diagnostico(self):
        itens = {i["nome"]: i for i in self.a.diagnostico()["itens"]}
        print("\n", *(f"{i['nome']}: {i['ok']}, {i['detalhe']}\n" for i in itens.values()))
        self.assertTrue(itens["Aplicativos"]["ok"], itens["Aplicativos"])
        self.assertTrue(all(i["detalhe"] for i in itens.values()))

    def test_aplicativos_e_icones(self):
        apps = self.a.listar_apps()
        self.assertGreater(len(apps), 3)
        self.assertTrue(all(a["id"] and a["nome"] for a in apps))
        icones = [arq for a in apps[:15] if (arq := self.a.achar_icone(a["id"]))]
        self.assertTrue(icones, "nenhum ícone")
        self.assertTrue(all(arq.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for arq in icones))
        self.assertIsNone(self.a.achar_icone("nao-existe"))
        self.assertIsNone(self.a.achar_app("nao-existe"))

    def test_processos_e_janelas(self):
        eu = self.c.caminho_do_processo(os.getpid())
        self.assertIn(os.path.basename(eu).lower(), self.c.processos())
        self.assertTrue(self.c.descricao(os.path.join(os.environ["SystemRoot"], "explorer.exe")))
        self.assertIsInstance(self.c.janelas(), list)
        self.assertEqual(len(self.janela.programa_em_uso()), 2)

    def test_medidores(self):
        self.sistema.ler()
        time.sleep(1.1)  # o uso é medido entre duas leituras
        d = self.sistema.ler()
        print("\n", d)
        self.assertTrue(0 <= d["cpu"]["uso"] <= 100)
        self.assertTrue(d["cpu"]["nome"])
        self.assertTrue(0 < d["memoria"]["usada"] < d["memoria"]["total"])

    def test_som_e_musica(self):
        """Um PC sem placa de som não pode derrubar nada: ou responde, ou explica."""
        for ler in (self.som.ler, self.som.estado, self.som.volume_geral, self.midia.players, self.midia.ler_spotify,
                    self.a.ler_estado, self.a.ler_spotify):
            with self.subTest(ler.__name__):
                try:
                    print("\n", ler.__name__, ler())
                except Erro as e:
                    self.assertNotIn("Falta uma parte", str(e))
                    print("\n", ler.__name__, "Erro:", e)

    def test_comandos(self):
        self.a.executar({"comando": "exit 0"})
        with self.assertRaisesRegex(Erro, "^motivo com acentuação$"):
            self.a.executar({"comando": "echo motivo com acentuação& exit 3"})
        with self.assertRaisesRegex(Erro, "código 3"):
            self.a.executar({"comando": "exit 3"})
        for ruim in ({"abrir": r"C:\nao\existe.txt"}, {"app": "nao-existe"}, {"teclas": "ctrl+nada"}):
            with self.subTest(ruim), self.assertRaises(Erro):
                self.a.executar(ruim)

    def test_teclas(self):
        self.assertEqual(ctypes.sizeof(self.a._Entrada), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
        if not os.environ.get("CI"):
            self.skipTest("apertaria uma tecla no seu PC")
        self.a.executar({"teclas": "ctrl+f24"})

    def test_codigo_qr(self):
        self.assertIn("<svg", self.programa.qr_wifi("https://192.168.0.2:8765/#teste"))


if __name__ == "__main__":
    unittest.main()
