"""Escolhe os módulos que falam com o sistema: um conjunto para o Linux, outro para o Windows."""
import sys

WINDOWS = sys.platform == "win32"
if WINDOWS:
    import acoes_windows as acoes
    import janela_windows as janela
    import sessao_windows as sessao
    import sistema_windows as sistema
    import som_windows as som
else:
    import acoes_linux as acoes
    import janela_linux as janela
    import sessao_linux as sessao
    import sistema_linux as sistema
    import som_linux as som

__all__ = ["WINDOWS", "acoes", "janela", "sessao", "sistema", "som"]
