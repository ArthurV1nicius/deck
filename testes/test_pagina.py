"""O editor usado como uma pessoa usaria, em um navegador de verdade. Precisa do Node.js com o Playwright."""
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import apoio

NODE, AQUI = shutil.which("node"), Path(__file__).resolve().parent
TEM = bool(NODE) and subprocess.run([NODE, "-e", "require('playwright')"], cwd=AQUI, capture_output=True).returncode == 0


@unittest.skipUnless(TEM and not apoio.WINDOWS, "falta o Playwright")
class Pagina(unittest.TestCase):
    def test_uso_completo(self):
        with tempfile.TemporaryDirectory(prefix="deck-pagina-") as pasta:
            pasta = Path(pasta)
            anotar = pasta / "navegador"  # no lugar do navegador: só anota o endereço que o Deck mandou abrir
            anotar.write_text(f'#!/bin/sh\necho "$1" > "{pasta}/link"\n')
            anotar.chmod(0o700)
            env = apoio.ambiente(pasta, BROWSER=f"{anotar} %s")
            deck = [sys.executable, str(apoio.RAIZ / "deck.py")]
            # O Deck está parado: abrir o editor precisa ligar o servidor.
            r = subprocess.run([*deck, "--programa"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            try:
                fim = time.monotonic() + 5
                while not (pasta / "link").exists() and time.monotonic() < fim:
                    time.sleep(.05)
                r = subprocess.run([NODE, str(AQUI / "pagina.js"), (pasta / "link").read_text().strip(), str(pasta)],
                                   capture_output=True, text=True, timeout=120)
                self.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr[-3000:])
                paginas = json.loads((pasta / "dados/deck/botoes.json").read_text(encoding="utf-8"))["paginas"]
                self.assertEqual(paginas[0]["botoes"][0]["nome"], "Site")
            finally:
                subprocess.run([*deck, "--encerrar"], env=env, capture_output=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
