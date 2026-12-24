"""Uma chave por celular: convites, remoção e a passagem de quem usava a chave antiga."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apoio
import celulares
import conexao
import servidor


class Celulares(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = Path(pasta.name)
        self.antiga = self.pasta / ".token"
        for nome, valor in {"ARQUIVO": self.pasta / "celulares.json", "ANTIGAS": (self.antiga, self.pasta / "sem"),
                            "_lista": None, "_convites": {}}.items():
            p = mock.patch.object(celulares, nome, valor)
            p.start()
            self.addCleanup(p.stop)

    def reiniciar(self):
        """Como se o Deck fosse desligado e ligado."""
        celulares._lista, celulares._convites = None, {}

    def entrar(self, nome="A", meio="wifi"):
        return celulares.conectar(celulares.convite(meio), nome, meio)

    def test_convite_vale_para_um_celular(self):
        convite = celulares.convite("wifi")
        self.assertEqual(celulares.convite("wifi"), convite, "o código na tela não muda sozinho")
        usb = celulares.convite("usb")
        a = celulares.conectar(convite, "A", "wifi")
        self.assertNotEqual(a, convite)
        self.assertIsNone(celulares.conectar(convite, "B", "wifi"))
        self.assertNotEqual(celulares.convite("wifi"), convite)
        self.assertEqual(celulares.convite("usb"), usb, "o do cabo continua valendo")
        self.assertEqual(celulares.conectar(a, "A", "wifi"), a, "quem já entrou não vira outro celular")
        self.assertEqual(len(celulares.listar()), 1)

    def test_sem_convite_ninguem_entra(self):
        for chave in ("", " ", "x", "ç"):
            self.assertIsNone(celulares.conectar(chave, "A", "wifi"))
            self.assertIsNone(celulares.quem(chave))
        self.antiga.write_text("\n")  # arquivo vazio por disco cheio não pode liberar quem não tem chave
        self.assertIsNone(celulares.conectar("", "A", "wifi"))

    def test_remover_tira_so_um(self):
        a, b, convite = self.entrar("A"), self.entrar("B"), celulares.convite("wifi")
        celulares.remover(celulares.quem(a)["id"])
        for _ in range(2):
            self.assertIsNone(celulares.quem(a))
            self.assertIsNone(celulares.conectar(a, "A", "wifi"))
            self.assertEqual(celulares.quem(b)["nome"], "B")
            self.reiniciar()
        self.assertIsNone(celulares.conectar(convite, "A", "wifi"), "um código que ele tenha visto não vale mais")

    def test_chave_antiga(self):
        self.antiga.write_text("todos-usavam\n")
        a, b = (celulares.conectar("todos-usavam", n, "wifi") for n in "AB")
        self.assertNotEqual(a, b)
        self.assertIsNone(celulares.quem("todos-usavam"), "só serve para ser trocada")
        celulares.remover(celulares.quem(a)["id"])
        self.assertIsNone(celulares.conectar("todos-usavam", "A", "wifi"), "o removido não volta com ela")
        self.assertFalse(self.antiga.exists())
        self.assertTrue(celulares.quem(b))

    def test_o_arquivo_nao_tem_as_chaves(self):
        a = self.entrar()
        texto = celulares.ARQUIVO.read_text(encoding="utf-8")
        self.assertNotIn(a, texto)
        self.assertNotIn("resumo", json.dumps(celulares.listar()))
        if not apoio.WINDOWS:
            self.assertEqual(celulares.ARQUIVO.stat().st_mode & 0o777, 0o600)

    def test_arquivo_estragado(self):
        for texto in ("", "{", "[1]", '[{"id": "x"}]', "null"):
            celulares.ARQUIVO.write_text(texto)
            self.reiniciar()
            self.assertEqual(celulares.listar(), [], texto)
            self.assertTrue(celulares.quem(self.entrar()))

    def test_se_nao_der_para_gravar_o_convite_continua_valendo(self):
        convite = celulares.convite("wifi")
        with mock.patch.object(celulares, "_gravar", side_effect=OSError("disco cheio")):
            with self.assertRaises(OSError):
                celulares.conectar(convite, "A", "wifi")
        self.assertEqual(celulares.listar(), [])
        self.assertTrue(celulares.conectar(convite, "A", "wifi"))

    def test_limite(self):
        with mock.patch.object(celulares, "MAXIMO", 3), mock.patch.object(celulares.time, "time") as hora:
            for n in range(5):
                hora.return_value = 1000 + n
                self.entrar(str(n))
            self.assertEqual([c["nome"] for c in celulares.listar()], ["4", "3", "2"])

    def test_nomes(self):
        chrome = "Mozilla/5.0 (Linux; Android {}) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36"
        casos = (({"X-Aparelho": "Galaxy%20S23"}, "Galaxy S23"), ({"User-Agent": chrome.format("14; SM-S911B")}, "SM-S911B"),
                 ({"User-Agent": chrome.format("10; K")}, "Celular"), ({"User-Agent": "Mozilla/5.0 (X11; Linux)"}, "Navegador"),
                 ({"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17)"}, "iPhone"), ({}, "Navegador"),
                 ({"X-Aparelho": "<b>%0a" + "x" * 90}, "b" + "x" * 39))
        for cabecalhos, nome in casos:
            with self.subTest(nome):
                self.assertEqual(servidor.nome_do_aparelho(cabecalhos, "wifi"), nome)
        with mock.patch.object(conexao, "aparelhos", {"1": "device"}), mock.patch.object(conexao, "modelos", {"1": "Moto G"}):
            self.assertEqual(servidor.nome_do_aparelho({"User-Agent": chrome.format("10; K")}, "usb"), "Moto G")
            self.assertEqual(servidor.nome_do_aparelho({"User-Agent": chrome.format("10; K")}, "wifi"), "Celular")


if __name__ == "__main__":
    unittest.main()
