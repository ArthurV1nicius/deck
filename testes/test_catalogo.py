"""Nomes, ícones e ações que o editor oferece."""
import importlib
import json
import sys
import unittest
from unittest import mock

import apoio  # noqa: F401 - prepara as pastas
import catalogo
import config
import grade
from acoes_comum import validar_acao, validar_passos


class Listas(unittest.TestCase):
    def test_toda_opcao_oferecida_e_valida(self):
        for opcoes in catalogo.LISTAS.values():
            for o in opcoes:
                with self.subTest(o["nome"]):
                    validar_acao(o["acao"])
        for opcoes in catalogo.EM_SEQUENCIA.values():
            for o in opcoes:
                with self.subTest(o["nome"], sequencia=True):
                    validar_passos([o["acao"]])

    def test_todo_painel_tem_nome_e_todo_icone_existe(self):
        self.assertEqual(set(catalogo.PAINEIS), set(grade.PAINEIS))
        icones = {o["icone"] for lista in catalogo.LISTAS.values() for o in lista}
        for arq in ("botoes-padrao.json", "modelos.json"):
            paginas = json.loads((config.RECURSOS / arq).read_text(encoding="utf-8"))["paginas"]
            icones |= {b["icone"] for p in paginas for b in p["botoes"] if "icone" in b}
        self.assertEqual(icones - set(catalogo.simbolos()) - set(catalogo.logos_proprios()), set())

    def test_bloquear_o_computador_no_windows(self):
        self.addCleanup(importlib.reload, catalogo)
        with mock.patch.object(config, "WINDOWS", True), mock.patch.object(
                config, "BLOQUEAR", "rundll32.exe user32.dll,LockWorkStation", create=True):
            importlib.reload(catalogo)
            comandos = [o["acao"]["comando"] for o in catalogo.LISTAS["janela"] if "comando" in o["acao"]]
        self.assertEqual(comandos, ["rundll32.exe user32.dll,LockWorkStation"])

    @unittest.skipIf(sys.platform == "win32", "comando do Linux")
    def test_bloquear_o_computador_no_linux(self):
        self.assertIn({"comando": "loginctl lock-session"}, [o["acao"] for o in catalogo.LISTAS["janela"]])


class Sugestoes(unittest.TestCase):
    def test_nomes_automaticos(self):
        cat = catalogo.Catalogo()
        for b, nome in (({"navegador": "https://www.youtube.com"}, "YouTube"), ({"teclas": "ctrl+c"}, "Ctrl + C"),
                        ({"abrir": "~/Documentos/"}, "Documentos"), ({"app": "vscode"}, "VS Code"),
                        ({"navegador": ""}, "Navegador"), ({"navegador": "http://["}, "")):
            with self.subTest(b):
                self.assertEqual(cat.sugestao(b)["nome"], nome)


if __name__ == "__main__":
    unittest.main()
