"""Ícones e a imitação da tela do celular, desenhados em Qt."""
import math
import re
from datetime import datetime
from functools import cache

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPalette, QPen, QPixmap, QPolygonF)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

import catalogo
import config
from documento import quadro_de
from grade import COLUNAS, LINHAS, medida

# Medidas de um quadro, na escala 1. O desenho inteiro aumenta e diminui junto.
LARGURA, ALTURA, BORDA, INTERVALO = 740.0, 358.0, 9.0, 9.0
_MX, _MY = BORDA + 23.7, BORDA + 11.8
PASSO_X = (LARGURA - 2 * _MX + INTERVALO) / COLUNAS
PASSO_Y = (ALTURA - 2 * _MY + INTERVALO) / LINHAS
AZUL, BRANCO, CINZA, ESCURO = "#4c8dff", "#eef1f6", "#a3acba", "#0c0d10"
CORES = {"cpu": "#2dd4bf", "video": "#84cc16", "memoria": "#a78bfa", "temperatura": "#fb7185",
         "disco": "#94a3b8", "rede": "#f59e0b", "sobe": "#60a5fa"}
_SOL = ('<circle cx="12" cy="12" r="4.6" fill="#fbbf24"/><path d="M12 2.5v2.4M12 19.1v2.4M2.5 12h2.4M19.1 12h2.4'
        'M5.3 5.3 7 7M17 17l1.7 1.7M5.3 18.7 7 17M17 7l1.7-1.7" stroke="#fbbf24" stroke-width="1.8" '
        'stroke-linecap="round"/>')
_NUVEM = ('<path d="M7 19h10a4 4 0 0 0 .6-7.95A5.8 5.8 0 0 0 6.5 11.6 3.75 3.75 0 0 0 7 19z" fill="#cbd5e1" '
          'transform="translate(0 1.5)"/>')
TEMPO = {"sol": _SOL, "parcial": f'<g transform="translate(6.5 -2.5) scale(.72)">{_SOL}</g>{_NUVEM}'}


def area(x, y, w, h):
    """Retângulo de uma peça dentro do quadro."""
    return QRectF(_MX + x * PASSO_X, _MY + y % LINHAS * PASSO_Y, w * PASSO_X - INTERVALO, h * PASSO_Y - INTERVALO)


def area_botao(x, y):
    r = area(x, y, 2, 2)
    largura, altura = min(104.0, r.width()), min(94.0, r.height())
    return QRectF(r.center().x() - largura / 2, r.center().y() - altura / 2, largura, altura)


def texto_sobre(cor):
    """Texto escuro sobre cores claras."""
    c = QColor(cor)
    return ESCURO if .299 * c.red() + .587 * c.green() + .114 * c.blue() > 165 else "#ffffff"


# --- ícones ---------------------------------------------------------------
@cache
def _svg(dentro):
    texto = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none">{dentro}</svg>'
    return QSvgRenderer(QByteArray(texto.encode()))


@cache
def _imagem(caminho):
    return QPixmap(caminho)


def icone(p, r, nome, cor=BRANCO, uma_cor=False):
    """Desenha um ícone do deck em r. uma_cor: o logo acompanha a cor do texto do botão."""
    nome = nome or ""
    lado = min(r.width(), r.height())
    r = QRectF(r.center().x() - lado / 2, r.center().y() - lado / 2, lado, lado)
    if nome.startswith("img:"):
        imagem = _imagem(str(config.ICONES / nome[4:])) if re.fullmatch(r"img:[0-9a-f]{16}\.png", nome) else QPixmap()
        if not imagem.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(r, imagem, QRectF(imagem.rect()))
        return
    if nome.startswith("logo:"):
        logo = catalogo.logos().get(nome[5:])
        partes = [(logo[1], cor if uma_cor else logo[2])] if logo else []
    else:
        partes = catalogo.logos_proprios().get(nome)
    if partes is not None:
        _svg("".join(f'<path d="{d}" fill="{c}"/>' for d, c in partes)).render(p, r)
    elif traco := catalogo.simbolos().get(nome):
        _svg(f'<path d="{traco}" stroke="{cor}" stroke-width="2" stroke-linecap="round" '
             'stroke-linejoin="round"/>').render(p, r)
    else:  # emoji ou letras
        escrever(p, r.adjusted(-lado, 0, lado, 0), nome, lado * .8, cor)


def _figura(lado, pintar):
    pix = QPixmap(lado * 3, lado * 3)
    pix.setDevicePixelRatio(3)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintar(p, QRectF(0, 0, lado, lado))
    p.end()
    return pix


def simbolo(nome, lado=22, cor=None):
    """Símbolo na cor do texto do sistema, para botões e listas."""
    cor = cor or QApplication.palette().color(QPalette.ColorRole.ButtonText).name()
    return QIcon(_figura(lado, lambda p, r: icone(p, r, nome, cor)))


def ladrilho(nome, cor="", lado=40):
    """Ícone sobre o fundo escuro do celular: assim qualquer logo aparece, com tema claro ou escuro."""
    def pintar(p, r):
        caixa(p, r, cor or "#26282d", 9)
        icone(p, r.adjusted(lado * .2, lado * .2, -lado * .2, -lado * .2), nome,
              texto_sobre(cor) if cor else "#ffffff", bool(cor))
    return QIcon(_figura(lado, pintar))


def imagem_png(origem):
    """Qualquer imagem vira um PNG de 128 pontos, que o celular carrega rápido."""
    from PySide6.QtCore import QBuffer, QIODevice
    pix = origem.pixmap(128, 128) if isinstance(origem, QIcon) else QPixmap(str(origem))
    if pix.isNull():
        raise config.Erro("Não consegui abrir esta imagem")
    final = QPixmap(128, 128)
    final.fill(Qt.GlobalColor.transparent)
    p = QPainter(final)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    tamanho = pix.deviceIndependentSize().scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio)
    p.drawPixmap(QRectF((128 - tamanho.width()) / 2, (128 - tamanho.height()) / 2, tamanho.width(), tamanho.height()),
                 pix, QRectF(pix.rect()))
    p.end()
    dados = QByteArray()
    buffer = QBuffer(dados)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    final.save(buffer, "PNG")
    return bytes(dados.data())


# --- peças ------------------------------------------------------------------
def caixa(p, r, fundo, raio=17, contorno=None, espessura=1.0, tracejado=False):
    p.setBrush(QColor(fundo) if fundo else Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(contorno), espessura, Qt.PenStyle.DashLine if tracejado else Qt.PenStyle.SolidLine)
             if contorno else Qt.PenStyle.NoPen)
    p.drawRoundedRect(r, raio, raio)


def escrever(p, r, texto, tamanho, cor=BRANCO, forte=False, onde=Qt.AlignmentFlag.AlignCenter):
    """Uma linha de texto que nunca passa de r: o que não couber vira reticências."""
    f = QFont(p.font())
    f.setPixelSize(max(1, round(tamanho)))
    f.setWeight(QFont.Weight.DemiBold if forte else QFont.Weight.Medium)
    p.save()
    p.setFont(f)
    p.setPen(QColor(cor))
    p.drawText(r, int(onde | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine),
               QFontMetricsF(f).elidedText(texto, Qt.TextElideMode.ElideRight, r.width()))
    p.restore()


def botao(p, r, b, nome=None):
    cor = b.get("cor")
    caixa(p, r, cor or "#26282d")
    texto = texto_sobre(cor) if cor else "#ffffff"
    icone(p, QRectF(r.x(), r.center().y() - 27, r.width(), 29), b.get("icone"), texto, bool(cor))
    escrever(p, QRectF(r.x() + 5, r.center().y() + 9, r.width() - 10, 18), b.get("nome", "") if nome is None else nome,
             11, texto)


def _barra(p, x, y, largura, valor, cor):
    caixa(p, QRectF(x, y - 2.5, largura, 5), "#33363d", 2.5)
    caixa(p, QRectF(x, y - 2.5, largura * valor, 5), cor, 2.5)


def _linhas(r, n, altura):
    """n linhas de mesma altura, centralizadas em r."""
    y = r.center().y() - n * altura / 2
    return [QRectF(r.x(), y + i * altura, r.width(), altura) for i in range(n)]


def _spotify(p, r, b, cat):
    if r.height() < 170 or r.width() / r.height() >= 1.9:
        lado = min(110.0, r.height() - 16)
        capa = QRectF(r.x() + 12, r.center().y() - lado / 2, lado, lado)
        t = QRectF(capa.right() + 12, r.y(), r.right() - capa.right() - 26, r.height())
        onde = Qt.AlignmentFlag.AlignLeft
    else:
        lado = min(112.0, r.height() - 110)
        capa = QRectF(r.center().x() - lado / 2, r.center().y() - (lado + 84) / 2, lado, lado)
        t = QRectF(r.center().x() - 85, capa.bottom() + 8, 170, 76) & r
        onde = Qt.AlignmentFlag.AlignHCenter
    caixa(p, capa, "#26282d", 10)
    icone(p, capa.adjusted(lado * .3, lado * .3, -lado * .3, -lado * .3), "nota", CINZA)
    alto = r.height() >= 115
    linhas = _linhas(t, 4 if alto else 3, 18)
    escrever(p, linhas[0], "Nome da música", 13, BRANCO, True, onde)
    escrever(p, linhas[1], "Artista", 11, CINZA, False, onde)
    _barra(p, t.x(), linhas[2].center().y(), t.width(), .4, "#1ed760")
    if alto:
        escrever(p, linhas[3], "Tempo e volume", 11, CINZA, False, onde)


def _obs(p, r, b, cat):
    linhas = _linhas(r, 3 if r.height() >= 115 else 2, 32)
    selo = QRectF(r.center().x() - 38, linhas[0].center().y() - 10, 76, 20)
    caixa(p, selo, "#26282d", 10)
    escrever(p, selo, "Fora do ar", 11, BRANCO, True)
    escrever(p, linhas[1], "00:00:00", 26, BRANCO, True)
    if len(linhas) > 2:
        escrever(p, linhas[2], "Cena, gravação e quadros", 11, CINZA)


def _faixas(p, r, faixas):
    for linha, (nome_icone, nome, valor) in zip(_linhas(r, len(faixas), 30), faixas):
        icone(p, QRectF(linha.x() + 14, linha.center().y() - 10, 20, 20), nome_icone, CINZA)
        meio = linha.x() + 42 + (linha.width() - 56) * .36
        escrever(p, QRectF(linha.x() + 42, linha.y(), meio - linha.x() - 50, 30), nome, 12, BRANCO, False,
                 Qt.AlignmentFlag.AlignLeft)
        _barra(p, meio, linha.center().y(), linha.right() - 14 - meio, valor, BRANCO)


def _volumes(p, r, b, cat):
    faixas = [("mais", "Volume geral", .45), ("nota", "Programa 1", .8), ("nota", "Programa 2", .6)]
    _faixas(p, r.adjusted(0, 0, 0, -20), faixas)
    escrever(p, QRectF(r.x() + 10, r.center().y() + 40, r.width() - 20, 18),
             "Mostra os programas que estão com som", 11, CINZA)


def _volume(p, r, b, cat):
    alvo = b.get("alvo")
    _faixas(p, r, [(catalogo.logo_de(b.get("nome")) or "nota" if alvo else "mais",
                    b.get("nome") or alvo if alvo else "Volume geral", .55)])


def _saidas(p, r, b, cat):
    saidas = (cat.saidas or [{"nome": "Caixa", "atual": True}, {"nome": "Fone"}])[:max(1, int((r.height() - 8) // 34))]
    for linha, s in zip(_linhas(r.adjusted(12, 0, -12, 0), len(saidas), 34), saidas):
        caixa(p, linha.adjusted(0, 3, 0, -3), "#1d5fbf" if s.get("atual") else "#26282d", 9)
        escrever(p, linha.adjusted(10, 0, -10, 0), s["nome"], 11, BRANCO, False, Qt.AlignmentFlag.AlignLeft)


def _relogio(p, r, b, cat):
    w, h = medida(b)
    agora, segundos = datetime.now(), b.get("segundos", True)
    ponteiro = b.get("estilo") == "ponteiro"
    data = b.get("data", True) and (h >= 4 if ponteiro else h >= 3 or w >= 4)
    dia = ("seg ter qua qui sex sáb dom".split()[agora.weekday()].capitalize() + f", {agora.day} de "
           + "jan fev mar abr mai jun jul ago set out nov dez".split()[agora.month - 1])
    if not ponteiro:
        texto = agora.strftime("%H:%M")
        tamanho = min(r.width() * (.245 if segundos else .31), r.height() * (.48 if data else .72))
        f = QFont(p.font())
        f.setPixelSize(max(1, round(tamanho)))
        f.setWeight(QFont.Weight.DemiBold)
        largura = QFontMetricsF(f).horizontalAdvance(texto)
        extra = tamanho * .75 if segundos else 0
        y = r.center().y() - (tamanho * .16 if data else 0)
        x = r.center().x() - (largura + extra) / 2
        escrever(p, QRectF(x - 2, y - tamanho, largura + 6, 2 * tamanho), texto, tamanho, "#ffffff", True,
                 Qt.AlignmentFlag.AlignLeft)
        if segundos:
            escrever(p, QRectF(x + largura + tamanho * .12, y - tamanho * .8, tamanho, 2 * tamanho),
                     agora.strftime("%S"), tamanho * .38, CINZA, False, Qt.AlignmentFlag.AlignLeft)
        if data:
            escrever(p, QRectF(r.x() + 4, y + tamanho * .55, r.width() - 8, 20), dia, 12, CINZA)
        return
    raio = min(r.width(), r.height() - (24 if data else 0)) / 2 - 7
    c = QPointF(r.center().x(), r.center().y() - (11 if data else 0))
    ponta = lambda angulo, dist: QPointF(c.x() + math.sin(math.radians(angulo)) * dist * raio,
                                         c.y() - math.cos(math.radians(angulo)) * dist * raio)

    def risco(angulo, de, ate, cor, espessura):
        p.setPen(QPen(QColor(cor), espessura, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(ponta(angulo, de), ponta(angulo, ate))
    p.setPen(QPen(QColor("#343840"), 1))
    p.setBrush(QColor("#1c1f25"))
    p.drawEllipse(c, raio, raio)
    for i in range(12):
        risco(i * 30, .8 if i % 3 == 0 else .84, .92, "#ffffff" if i % 3 == 0 else "#a7afbd", raio * .03)
    risco((agora.hour % 12 + agora.minute / 60) * 30, 0, .5, "#ffffff", raio * .08)
    risco(agora.minute * 6, 0, .75, "#ffffff", raio * .055)
    if segundos:
        risco(agora.second * 6, -.16, .8, "#f59e0b", raio * .025)
    if data:
        escrever(p, QRectF(r.x() + 4, r.bottom() - 24, r.width() - 8, 18), dia, 12, CINZA)


def _clima(p, r, b, cat):
    w, h = medida(b)
    r = r.adjusted(14, 8, -14, -8)
    if not b.get("cidade"):
        return escrever(p, r, "Escolha a cidade" if w >= 4 else "Sem cidade", 12, CINZA)
    esquerda, direita = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight
    blocos = [("agora", 52)] + ([("titulo", 20)] if h >= 3 else []) + ([("horas", 58)] if h >= 4 else []) \
        + ([("dias", 78)] if h == LINHAS and w >= 4 else [])
    blocos.sort(key=lambda x: ("titulo", "agora", "horas", "dias").index(x[0]))
    folga = max(0, (r.height() - sum(a for _, a in blocos)) / max(1, len(blocos) - 1)) if len(blocos) > 1 else 0
    y = r.y() if folga or len(blocos) > 1 else r.center().y() - 26
    for nome, altura in blocos:
        linha = QRectF(r.x(), y, r.width(), altura)
        y += altura + folga
        if nome == "titulo":
            escrever(p, linha, "Clima", 13, "#38bdf8", True, esquerda)
            escrever(p, linha.adjusted(50, 0, 0, 0), b["cidade"]["nome"].split(",")[0], 11, CINZA, False, direita)
        elif nome == "agora":
            lado = 44 if w >= 4 else 34
            x = linha.x() if w >= 4 else linha.center().x() - 40
            _svg(TEMPO["parcial"]).render(p, QRectF(x, linha.center().y() - lado / 2, lado, lado))
            escrever(p, QRectF(x + lado + 8, linha.y(), 62, altura), "28°", 34 if w >= 4 else 26, BRANCO, True, esquerda)
            if w >= 4:
                t = QRectF(x + lado + 74, linha.center().y() - 18, linha.right() - x - lado - 74, 18)
                escrever(p, t, "Exemplo", 13, BRANCO, False, esquerda)
                escrever(p, t.translated(0, 18), "30° / 22°", 12, CINZA, False, esquerda)
        elif nome == "horas":
            n = min(w, 6)
            for i in range(n):
                c = QRectF(linha.x() + linha.width() * i / n, linha.y(), linha.width() / n, altura)
                escrever(p, QRectF(c.x(), c.y(), c.width(), 16), f"{13 + i}h", 11, CINZA)
                _svg(TEMPO["sol" if i % 3 else "parcial"]).render(p, QRectF(c.center().x() - 10, c.y() + 17, 20, 20))
                escrever(p, QRectF(c.x(), c.y() + 39, c.width(), 18), f"{29 - i}°", 12)
        else:
            for i, (dia, minima, maxima) in enumerate((("Hoje", 22, 30), ("Amanhã", 21, 31), ("Depois", 22, 29))):
                c = QRectF(linha.x(), linha.y() + i * 26, linha.width(), 26)
                escrever(p, c, dia, 12, BRANCO, False, esquerda)
                _svg(TEMPO["sol" if i % 2 else "parcial"]).render(p, QRectF(c.x() + 66, c.y() + 4, 18, 18))
                escrever(p, c, f"{minima}°  {maxima}°", 12, CINZA, False, direita)


def _medidor(p, r, b, cat):
    k, (w, h) = b["painel"], medida(b)
    esquerda = Qt.AlignmentFlag.AlignLeft
    escrever(p, QRectF(r.x() + 13, r.y() + 8, r.width() - 26, 18), catalogo.PAINEIS[k][1].split(":")[0], 12, CORES[k],
             True, esquerda)
    if k == "memoria" and w >= 4 and h >= 3:
        for linha, (nome, valor, cor) in zip(_linhas(r.adjusted(13, 22, -13, 0), 3, 26),
                                             (("RAM", .58, k), ("VRAM", .45, "video"), ("Disco", .47, "disco"))):
            escrever(p, QRectF(linha.x(), linha.y(), 42, 26), nome, 11, CINZA, False, esquerda)
            _barra(p, linha.x() + 46, linha.center().y(), linha.width() - 46, valor, CORES[cor])
        return
    ondas = {"cpu": [(34, 12, CORES[k])], "memoria": [(58, 3, CORES[k])], "temperatura": [(52, 12, CORES[k])],
             "video": [(21, 12, CORES[k])], "disco": [(47, 0, CORES[k])],
             "rede": [(50, 34, CORES[k]), (12, 5, CORES["sobe"])]}[k]
    g = QRectF(r.x(), r.bottom() - r.height() * .46, r.width(), r.height() * .46)
    p.save()
    recorte = QPainterPath()
    recorte.addRoundedRect(r, 17, 17)
    p.setClipPath(recorte)
    for meio, amplitude, cor in ondas:
        pontos = [QPointF(g.x() + g.width() * i / 59, g.bottom() - g.height() * max(0, min(
            .97, (meio + amplitude * (math.sin(i / 7) + .4 * math.sin(i / 7 * 2.7))) / 100))) for i in range(60)]
        fundo = QLinearGradient(g.topLeft(), g.bottomLeft())
        forte, fraco = QColor(cor), QColor(cor)
        forte.setAlphaF(.5)
        fraco.setAlphaF(.04)
        fundo.setColorAt(0, forte)
        fundo.setColorAt(1, fraco)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(fundo))
        p.drawPolygon(QPolygonF([*pontos, g.bottomRight(), g.bottomLeft()]))
        p.setPen(QPen(QColor(cor), 2))
        p.drawPolyline(QPolygonF(pontos))
    p.restore()
    escrever(p, QRectF(r.x() + 13, r.y() + 25, r.width() - 26, 30), {
        "cpu": "34%", "memoria": "58%", "temperatura": "52 °C", "video": "21%", "disco": "47%",
        "rede": "↓ 5,7 MB/s"}[k], 24 if r.height() >= 115 else 19, BRANCO, True, esquerda)


_PAINEIS = {"spotify": _spotify, "obs": _obs, "volumes": _volumes, "volume": _volume, "saidas": _saidas,
            "relogio": _relogio, "clima": _clima}


def contorno(b):
    """Área que uma peça ocupa no quadro e o arredondamento dela."""
    if "painel" in b or b.get("obs") == "cenas":
        return area(b["x"], b["y"], *medida(b)), 17
    return area_botao(b["x"], b["y"]), 17


def peca(p, b, cat):
    if "painel" in b:
        r = contorno(b)[0]
        caixa(p, r, "#15171b", 17, "#2a2e36")
        p.save()
        p.setClipRect(r)
        _PAINEIS.get(b["painel"], _medidor)(p, r, b, cat)
        p.restore()
    elif b.get("obs") == "cenas":
        w, h = medida(b)
        for i in range(w // 2 * (h // 2)):  # nas mesmas colunas dos outros botões, como no celular
            r = area_botao(b["x"] + i % (w // 2) * 2, b["y"] + i // (w // 2) * 2)
            botao(p, r, {"icone": "cena"}, f"Cena {i + 1}")
    else:
        botao(p, contorno(b)[0], b)


def moldura(p):
    caixa(p, QRectF(BORDA / 2, BORDA / 2, LARGURA - BORDA, ALTURA - BORDA), ESCURO, 34, "#30353e", BORDA)


def miniatura(botoes, cat, largura=230):
    """Figura de uma tela inteira, para escolher um modelo."""
    escala = largura / LARGURA
    pix = QPixmap(round(largura * 2), round(ALTURA * escala * 2))
    pix.setDevicePixelRatio(2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(escala, escala)
    moldura(p)
    for b in botoes:
        if quadro_de(b) == 0:
            peca(p, b, cat)
    if not botoes:
        escrever(p, QRectF(0, 0, LARGURA, ALTURA), "+", 90, "#77808f")
    p.end()
    return pix
