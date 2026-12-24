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


@unittest.skipUnless(apoio.tem_navegador() and not apoio.WINDOWS, "falta o Playwright")
class Celular(unittest.TestCase):
    def test_uso_completo(self):
        with tempfile.TemporaryDirectory(prefix="deck-celular-") as pasta:
            pasta = Path(pasta)
            faz = lambda x, y, nome, **mais: botao(x, y, comando=f"echo x >> '{pasta}/{nome}'") | {"nome": nome} | mais
            paginas = [
                {"nome": "Principal", "botoes": [
                    faz(0, 0, "toque"), faz(2, 0, "segura", segurar=True), faz(4, 0, "repete", repetir=True),
                    botao(6, 0, tela="p1") | {"nome": "Pasta"},
                    botao(8, 0, passos=[{"espera": 0.1}, {"comando": f"echo x >> '{pasta}/passo'"}, {"espera": 30},
                                        {"comando": f"echo x >> '{pasta}/nunca'"}]) | {"nome": "Várias"}]},
                {"nome": "Música", "programas": ["spotify"], "botoes": [
                    {"x": 0, "y": 0, "painel": "spotify", "w": 4, "h": 6}, botao(4, 0, spotify="tocar") | {"nome": "Play"}]},
                {"nome": "Som", "botoes": [{"x": 0, "y": 0, "painel": "volumes", "w": 6, "h": 6},
                                           {"x": 6, "y": 0, "painel": "saidas", "w": 4, "h": 6}]},
                {"nome": "PC", "botoes": [{"x": 0, "y": 0, "painel": "cpu", "w": 5, "h": 3},
                                          {"x": 5, "y": 0, "painel": "obs", "w": 5, "h": 6},
                                          {"x": 0, "y": 3, "painel": "relogio", "w": 5, "h": 3}]},
                {"nome": "Dentro", "id": "p1", "pasta": True, "botoes": [faz(0, 0, "dentro")]}]
            env = apoio.ambiente(pasta)
            dados = Path(env["XDG_CONFIG_HOME"]) / "deck"
            dados.mkdir(parents=True)
            (dados / ".token").write_text("chave-de-teste")
            (dados / "botoes.json").write_text(json.dumps({"novidades": 4, "paginas": paginas}), encoding="utf-8")
            url = f"http://localhost:{env['DECK_PORTA']}/"
            deck = subprocess.Popen([sys.executable, str(apoio.RAIZ / "deck.py"), "--usb"], env=env,
                                    stdout=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    try:
                        urlopen(url, timeout=1).close()
                        break
                    except URLError:
                        time.sleep(0.05)
                self.assertEqual(apoio.rodar_navegador("celular.js", url, pasta), "")
            finally:
                deck.terminate()
                deck.wait(10)


if __name__ == "__main__":
    unittest.main()
