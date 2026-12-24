"""A página do celular em um navegador de verdade, com toque. Precisa do Node.js com o Playwright."""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import apoio
from apoio import botao


@unittest.skipUnless(apoio.tem_navegador(), "falta o Playwright")
class Celular(unittest.TestCase):
    def test_uso_completo(self):
        with tempfile.TemporaryDirectory(prefix="deck-celular-", ignore_cleanup_errors=True) as pasta:
            pasta = Path(pasta)
            escrever = lambda nome: f'echo x >> "{pasta / nome}"'
            faz = lambda x, y, nome, **mais: botao(x, y, comando=escrever(nome)) | {"nome": nome} | mais
            paginas = [
                {"nome": "Principal", "botoes": [
                    faz(0, 0, "toque"), faz(2, 0, "segura", segurar=True), faz(4, 0, "repete", repetir=True),
                    botao(6, 0, tela="p1") | {"nome": "Pasta"},
                    botao(8, 0, passos=[{"espera": 0.1}, {"comando": escrever("passo")}, {"espera": 30},
                                        {"comando": escrever("nunca")}]) | {"nome": "Várias"},
                    botao(0, 2, tela="p2", por_cima=True) | {"nome": "Mais"},
                    botao(2, 2, tela="som", por_cima=True) | {"nome": "Ver som"}]},
                {"nome": "Música", "programas": ["spotify"], "botoes": [
                    {"x": 0, "y": 0, "painel": "spotify", "w": 4, "h": 6}, botao(4, 0, spotify="tocar") | {"nome": "Play"}]},
                {"nome": "Som", "id": "som", "botoes": [{"x": 0, "y": 0, "painel": "volumes", "w": 6, "h": 6},
                                           {"x": 6, "y": 0, "painel": "saidas", "w": 4, "h": 6}]},
                {"nome": "PC", "botoes": [{"x": 0, "y": 0, "painel": "cpu", "w": 5, "h": 3},
                                          {"x": 5, "y": 0, "painel": "obs", "w": 5, "h": 6},
                                          {"x": 0, "y": 3, "painel": "relogio", "w": 3, "h": 3},
                                          botao(3, 3, abrir="nada") | {"nome": "Programa"}]},
                {"nome": "Jogos", "botoes": [{"x": 0, "y": 0, "painel": "jogos", "w": 10, "h": 6}]},
                {"nome": "Dentro", "id": "p1", "pasta": True, "botoes": [faz(0, 0, "dentro")]},
                {"nome": "Mais", "id": "p2", "pasta": True, "botoes": [
                    faz(4, 2, "perto"), botao(6, 2, abrir="nada") | {"nome": "Abre algo"}, faz(4, 4, "abaixo")]}]
            env = apoio.ambiente(pasta)
            dados = pasta / "dados/deck"
            dados.mkdir(parents=True)
            (dados / ".token").write_text("chave-antiga")  # a que todos os celulares usavam até a versão anterior
            if not apoio.WINDOWS:  # lá o link do cabo sempre aparece; aqui, só com o adb
                adb = pasta / "programas/adb"  # sem nenhum celular
                adb.write_text("#!/bin/sh\nexit 1\n")
                adb.chmod(0o700)
            (dados / "botoes.json").write_text(json.dumps({"novidades": 4, "paginas": paginas}), encoding="utf-8")
            url = f"http://localhost:{env['DECK_PORTA']}/"
            deck = subprocess.Popen([sys.executable, "-X", "utf8", str(apoio.RAIZ / "deck.py"), "--usb"], env=env,
                                    stdout=subprocess.PIPE, encoding="utf-8")
            try:
                for _ in range(100):
                    try:
                        urlopen(url, timeout=1).close()
                        break
                    except URLError:
                        time.sleep(0.05)
                link = next(linha.strip() for linha in deck.stdout if url in linha)
                editor = f"http://127.0.0.1:{env['DECK_PORTA_PROGRAMA']}"
                apoio.rodar_navegador("celular.js", url, pasta, link, editor)
            finally:
                deck.terminate()
                deck.wait(10)
                deck.stdout.close()


if __name__ == "__main__":
    unittest.main()
