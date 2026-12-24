"""Posição e tamanho das peças na tela do celular: 10 colunas por 6 linhas.

Cada peça guarda x, y e, se não for um botão comum, w e h. Botões ocupam 2 por 2
espaços, então cabem 15 por tela. Uma tela pode ter mais de um quadro: o segundo
começa na linha 6, o terceiro na 12, e assim por diante.
"""
from config import Erro

COLUNAS, LINHAS = 10, 6
# Menor tamanho e tamanho inicial de cada painel: (w mínimo, h mínimo, w, h)
PAINEIS = {
    "spotify": (4, 2, 4, 6), "obs": (4, 2, 4, 6),
    "volumes": (4, 3, 6, 6), "volume": (4, 1, 5, 1), "saidas": (3, 2, 4, 6),
    "cpu": (2, 2, 5, 3), "memoria": (2, 2, 5, 3), "temperatura": (2, 2, 5, 3),
    "video": (2, 2, 5, 3), "disco": (2, 2, 5, 3), "rede": (3, 2, 5, 3),
    "relogio": (2, 2, 4, 4), "clima": (2, 2, 6, 4), "jogos": (2, 3, 10, 6),
}
CENAS = (2, 2, 6, 2)  # a lista de cenas mostra um botão a cada 2 por 2 espaços


def regra(b):
    """Tamanhos permitidos da peça, ou None para um botão comum."""
    return PAINEIS.get(b["painel"]) if "painel" in b else CENAS if b.get("obs") == "cenas" else None


def medida(b):
    return (b.get("w", 2), b.get("h", 2)) if regra(b) else (2, 2)


def _espacos(b):
    largura, altura = medida(b)
    return {(b["x"] + i, b["y"] + j) for i in range(largura) for j in range(altura)}


def conferir(botoes):
    """Recusa peças que saem da tela ou ficam em cima de outras."""
    ocupados = set()
    for b in botoes:
        numeros = [b.get("x"), b.get("y"), *medida(b)]
        if not all(type(n) is int and 0 <= n < 200 for n in numeros):
            raise Erro("há uma peça sem posição")
        x, y, largura, altura = numeros
        minimo = regra(b) or (2, 2)
        if (x + largura > COLUNAS or y % LINHAS + altura > LINHAS
                or largura < minimo[0] or altura < minimo[1]):
            raise Erro("uma peça não cabe na posição em que está")
        if _espacos(b) & ocupados:
            raise Erro("há peças uma em cima da outra")
        ocupados |= _espacos(b)


def converter(config, tem_video=lambda: True):
    """Passa telas de versões anteriores para a grade atual. Diz se mudou algo."""
    mudou = False
    for p in config["paginas"]:
        botoes, tipo = p["botoes"], p.pop("tipo", None)
        novos = [b for b in botoes if b and "x" in b]
        if tipo == "som":
            botoes = [_painel("volumes", 0, 0), _painel("saidas", 6, 0)]
        elif tipo == "sistema":
            botoes = tela_pc(tem_video())
        elif tipo in ("spotify", "obs"):
            botoes = _dos_espacos(_soltar_painel(tipo, botoes))
        elif novos and len(novos) < len(botoes):  # botões escritos à mão, sem posição
            for b in botoes:
                if b and "x" not in b:
                    novos.append(_primeiro_livre(novos, b))
            botoes = novos
        elif not novos and botoes:
            botoes = _dos_espacos(botoes)
        elif tipo is None:
            continue
        p["botoes"], mudou = botoes, True
    return mudou


def _painel(nome, x, y):
    return {"painel": nome, "x": x, "y": y, "w": PAINEIS[nome][2], "h": PAINEIS[nome][3]}


def tela_pc(com_video):
    return [_painel("cpu", 0, 0), _painel("video" if com_video else "temperatura", 5, 0),
            _painel("memoria", 0, 3), _painel("rede", 5, 3)]


def atualizar_tela_pc(config, com_video):
    """A tela PC que veio com o Deck ganha os gráficos; se foi mudada pelo usuário, fica como está."""
    originais = [[_painel("cpu", 0, 0), _painel("memoria", 5, 0), _painel("temperatura", 0, 3),
                  _painel(quarto, 5, 3)] for quarto in ("video", "disco")]
    mudou = False
    for p in config["paginas"]:
        if p["botoes"] in originais:
            p["botoes"], mudou = tela_pc(com_video), True
    return mudou


def _primeiro_livre(botoes, b):
    _, _, largura, altura = regra(b) or (2, 2, 2, 2)
    ocupados = set().union(*(_espacos(o) for o in botoes))
    for y in range(0, 1000):
        for x in range(0, COLUNAS - largura + 1, 2):
            nova = {**b, "x": x, "y": y, **({"w": largura, "h": altura} if regra(b) else {})}
            if y % 2 == 0 and y % LINHAS + altura <= LINHAS and not _espacos(nova) & ocupados:
                return nova


def _dos_espacos(lista):
    """Formato anterior: 15 espaços por quadro, 5 por linha, na ordem da lista."""
    tamanhos = {"g": 6, "m": 4, "p": 2}
    novos = []
    for i, b in enumerate(lista):
        if not b:
            continue
        b = {"x": i % 5 * 2, "y": i // 5 * 2, **b}
        if "painel" in b:
            b.update(w=4, h=tamanhos.get(b.pop("tamanho", "g"), 6))
        elif b.get("obs") == "cenas":
            b.update(w=6, h=2)
        novos.append(b)
    return novos


def _soltar_painel(painel, botoes):
    """Formato mais antigo: painel preso à esquerda e só os botões da direita na lista."""
    a_direita, nova = (2, 3, 4, 7, 8, 9, 12, 13, 14), []
    passo = 7 if any(b and b.get("obs") == "cenas" for b in botoes) else 9
    for inicio in range(0, max(1, len(botoes)), passo):
        quadro = [None] * 15
        quadro[0] = {"painel": painel}
        livres, grupo = list(a_direita), botoes[inicio:inicio + passo]
        for n, b in enumerate(grupo):
            if b and b.get("obs") == "cenas":  # ocupa uma linha inteira ao lado do painel
                linha = min(n // 3, 2) * 3
                quadro[a_direita[linha]] = b
                livres = [e for e in livres if e not in a_direita[linha:linha + 3]]
                grupo = grupo[:n] + grupo[n + 1:]
                break
        for espaco, b in zip(livres, grupo):
            quadro[espaco] = b
        nova += quadro
    return nova
