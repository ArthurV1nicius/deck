"""Programa em uso no PC. Quem descobre é janela_linux.py ou janela_windows.py."""
import threading

IGNORAR = {"", "plasmashell", "krunner", "org.kde.plasmashell", "org.kde.krunner", "ksmserver",
           "org.kde.spectacle", "spectacle", "xdg-desktop-portal-kde",
           # Windows: menu Iniciar, busca, avisos e troca de janelas
           "searchhost", "searchapp", "startmenuexperiencehost", "shellexperiencehost", "textinputhost",
           "lockapp", "screenclippinghost", "snippingtool", "applicationframehost"}

trava = threading.Lock()
vez = 0  # aumenta a cada troca de programa
nomes = frozenset()  # nomes do programa em uso, em minúsculas
recentes = []  # últimos programas usados, para escolher no programa de configuração


def registrar(classe, desktop=""):
    global vez, nomes
    principal = desktop or classe
    novos = frozenset(n.casefold().removesuffix(".desktop") for n in (classe, desktop) if n)
    # O painel do sistema e avisos passageiros não contam como troca de programa.
    if not novos or novos & IGNORAR:
        return
    with trava:
        if novos == nomes:
            return
        nomes = novos
        vez += 1
        if principal in recentes:
            recentes.remove(principal)
        recentes.insert(0, principal)
        del recentes[12:]
