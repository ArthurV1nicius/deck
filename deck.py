#!/usr/bin/env python3
"""Deck: transforma um celular em stream deck. Este arquivo só abre o programa; o código está em codigo/.

deck.py              celular pelo cabo USB e pelo Wi-Fi
deck.py --usb        só pelo cabo
deck.py --programa   abre o editor dos botões no navegador
deck.py --iniciar    liga o servidor em segundo plano, se estiver parado
deck.py --encerrar   desliga o servidor
"""
import sys
from pathlib import Path

CODIGO = Path(__file__).resolve().parent / "codigo"
sistema = "windows" if sys.platform == "win32" else "linux"
# No lugar da pasta principal: arquivos soltos de uma versão antiga não são usados por engano.
sys.path[:1] = [str(CODIGO), str(CODIGO / sistema)]

import servidor  # noqa: E402 - precisa das pastas acima

if __name__ == "__main__":
    servidor.main()
