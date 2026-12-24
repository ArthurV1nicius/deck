"""Programa em uso no PC. Quem descobre é janela_linux.py ou janela_windows.py."""
import threading
import time

IGNORAR = {"", "plasmashell", "krunner", "org.kde.plasmashell", "org.kde.krunner", "ksmserver",
           "org.kde.spectacle", "spectacle", "xdg-desktop-portal-kde",
           # Windows: menu Iniciar, busca, avisos e troca de janelas
           "searchhost", "searchapp", "startmenuexperiencehost", "shellexperiencehost", "textinputhost",
           "lockapp", "screenclippinghost", "snippingtool", "applicationframehost"}

trava = threading.Lock()
vez = 0  # aumenta a cada troca de programa
nomes = frozenset()  # nomes do programa em uso, em minúsculas
vazio = None  # desde quando não há janela em uso, só a área de trabalho
recentes = []  # últimos programas usados, para escolher no programa de configuração


def registrar(classe, desktop=""):
    """Sem nenhum nome: não há janela em uso, só a área de trabalho."""
    global vez, nomes, vazio
    principal = desktop or classe
    novos = frozenset(n.casefold().removesuffix(".desktop") for n in (classe, desktop) if n)
    with trava:
        # O painel do sistema e avisos passageiros não contam como troca de programa.
        if novos & IGNORAR:
            vazio = None
            return
        if not novos:
            vazio = vazio or time.monotonic()
            return
        vazio = None
        if novos == nomes:
            return
        nomes = novos
        vez += 1
        if principal in recentes:
            recentes.remove(principal)
        recentes.insert(0, principal)
        del recentes[12:]


def atual():
    """(vez, nomes do programa em uso). Entre uma janela e outra o sistema fica um instante sem nenhuma:
    só depois de um segundo isso quer dizer que o programa foi fechado ou minimizado."""
    global vez, nomes
    with trava:
        if nomes and vazio and time.monotonic() - vazio > 1:
            nomes = frozenset()
            vez += 1
        return vez, nomes
