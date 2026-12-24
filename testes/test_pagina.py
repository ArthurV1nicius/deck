"""O editor usado como uma pessoa usaria, em um navegador de verdade. Precisa do Node.js com o Playwright."""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import apoio


@unittest.skipUnless(apoio.tem_navegador(), "falta o Playwright")
class Pagina(unittest.TestCase):
    def test_uso_completo(self):
        with tempfile.TemporaryDirectory(prefix="deck-pagina-", ignore_cleanup_errors=True) as pasta:
            pasta = Path(pasta)
            anotar = pasta / "navegador.py"  # no lugar do navegador: só anota o endereço que o Deck mandou abrir
            anotar.write_text("import pathlib, sys\npathlib.Path(__file__).with_name('link').write_text(sys.argv[1])\n")
            env = apoio.ambiente(pasta, BROWSER=f'"{Path(sys.executable).as_posix()}" "{anotar.as_posix()}" %s')
            deck = [sys.executable, str(apoio.RAIZ / "deck.py")]
            # O Deck está parado: abrir o editor precisa ligar o servidor.
            r = subprocess.run([*deck, "--programa"], env=env, capture_output=True, encoding="utf-8", errors="replace",
                               timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            try:
                fim = time.monotonic() + 5
                while not (pasta / "link").exists() and time.monotonic() < fim:
                    time.sleep(.05)
                self.assertEqual(apoio.rodar_navegador("pagina.js", (pasta / "link").read_text().strip(), pasta), "")
                paginas = json.loads((pasta / "dados/deck/botoes.json").read_text(encoding="utf-8"))["paginas"]
                self.assertEqual(paginas[0]["botoes"][0]["nome"], "Site")
            finally:
                subprocess.run([*deck, "--encerrar"], env=env, capture_output=True, timeout=30)


if __name__ == "__main__":
    unittest.main()
