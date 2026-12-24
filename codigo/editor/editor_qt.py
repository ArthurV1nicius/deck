"""Editor dos botões: lista de telas, imitação do celular, opções da peça e aba Conexão."""
import copy
import threading
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QFrame,
                               QGridLayout,
                               QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QSplitter, QTabBar,
                               QTabWidget,
                               QToolButton, QToolTip, QVBoxLayout, QWidget)

import catalogo
import desenho
import programa
from config import Erro
from desenho import ALTURA, LARGURA, PASSO_X, PASSO_Y
from dialogos_qt import (EscolherAcao, EscolherFonte, EscolherIcone, EscolherPrograma, Gravador, IconesApps, NovaTela,
                         copiar, em_segundo_plano, nota)
from documento import (Documento, cabe, encaixar, livre, medida, passo, quadro_de, quadros, regra)
from grade import COLUNAS, LINHAS
from plataforma import WINDOWS, acoes

ESPACO = 18  # entre um quadro e outro da mesma tela


class Celular(QWidget):
    """A tela do celular, onde as peças são escolhidas, arrastadas e redimensionadas."""

    def __init__(self, janela):
        super().__init__()
        self.janela, self.doc = janela, janela.doc
        self.sobre = self.pego = self.arrasto = None
        politica = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        politica.setHeightForWidth(True)
        self.setSizePolicy(politica)
        self.setMinimumWidth(360)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Tela do celular")
        self.relogio = QTimer(self, interval=1000)
        self.relogio.timeout.connect(lambda: any(b.get("painel") == "relogio" for b in self.botoes) and self.update())
        self.relogio.start()

    @property
    def botoes(self):
        return self.doc.pagina["botoes"]

    def _escala(self, largura):
        return min(largura, 900) / LARGURA

    def heightForWidth(self, largura):
        n = quadros(self.botoes)
        return round(n * ALTURA * self._escala(largura) + (n - 1) * ESPACO)

    def sizeHint(self):
        return QSize(740, self.heightForWidth(740))

    def _origem(self, q):
        """Canto do quadro q dentro do widget."""
        e = self._escala(self.width())
        sobra = max(0, self.height() - self.heightForWidth(self.width())) / 2
        return QPointF((self.width() - LARGURA * e) / 2, sobra + q * (ALTURA * e + ESPACO))

    def _no_quadro(self, pos):
        """(quadro, ponto na escala do desenho)."""
        e = self._escala(self.width())
        for q in range(quadros(self.botoes)):
            o = self._origem(q)
            if pos.y() < o.y() + ALTURA * e + ESPACO / 2 or q == quadros(self.botoes) - 1:
                return q, QPointF((pos.x() - o.x()) / e, (pos.y() - o.y()) / e)

    def _vagos(self, q):
        return [(x, y) for y in range(q * LINHAS, (q + 1) * LINHAS, 2) for x in range(0, COLUNAS, 2)
                if livre(self.botoes, {"x": x, "y": y})]

    @staticmethod
    def _canto(b):
        r = desenho.contorno(b)[0]
        return QRectF(r.right() - 17, r.bottom() - 17, 26, 26)

    def _em(self, pos):
        """O que está sob o mouse: ("canto", i), ("peca", i), ("vago", (x, y)) ou None."""
        q, p = self._no_quadro(pos)
        nesta = [i for i, b in enumerate(self.botoes) if quadro_de(b) == q]
        for i in nesta:
            if regra(self.botoes[i]) and self._canto(self.botoes[i]).contains(p):
                return "canto", i
        for i in nesta:
            if desenho.contorno(self.botoes[i])[0].contains(p):
                return "peca", i
        return next((("vago", v) for v in self._vagos(q) if desenho.area_botao(*v).contains(p)), None)

    # --- desenho ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        e = self._escala(self.width())
        for q in range(quadros(self.botoes)):
            p.save()
            p.translate(self._origem(q))
            p.scale(e, e)
            desenho.moldura(p)
            for v in self._vagos(q):
                r, aceso = desenho.area_botao(*v), self.sobre == ("vago", v)
                desenho.caixa(p, r, None, 17, "#77808f" if aceso else "#343a44", 1.5, True)
                desenho.escrever(p, r, "+", 20, desenho.BRANCO if aceso else "#77808f")
            for i, b in enumerate(self.botoes):
                if quadro_de(b) == q:
                    self._peca(p, i, b)
            if self.arrasto and self.arrasto.get("nova") and quadro_de(self.arrasto["nova"]) == q:
                r = desenho.contorno(self.arrasto["nova"])[0]
                cor = desenho.AZUL if self.arrasto["cabe"] else "#f0525f"
                fundo = QColor(cor)
                fundo.setAlpha(50)
                desenho.caixa(p, r, fundo, 17, cor, 2)
            p.restore()

    def _peca(self, p, i, b):
        levando = self.arrasto and self.arrasto["i"] == i
        p.setOpacity(.35 if levando and self.pego[0] == "peca" else 1)
        desenho.peca(p, b, self.janela.cat)
        r, raio = desenho.contorno(b)
        aceso = self.sobre in (("peca", i), ("canto", i)) and not self.arrasto
        if aceso:
            desenho.caixa(p, r, QColor(255, 255, 255, 18), raio)
        p.setOpacity(1)
        if i == self.doc.sel:
            desenho.caixa(p, r.adjusted(-4, -4, 4, 4), None, raio + 4, desenho.AZUL, 3)
        if regra(b) and (aceso or i == self.doc.sel):
            c = self._canto(b)
            desenho.caixa(p, c.adjusted(2, 2, -2, -2), desenho.AZUL, 11, desenho.ESCURO, 3)
            p.setPen(QPen(QColor("#06142e"), 2))
            p.drawPolyline([QPointF(c.right() - 9, c.y() + 10), QPointF(c.right() - 9, c.bottom() - 9),
                            QPointF(c.x() + 10, c.bottom() - 9)])

    # --- mouse ---
    def event(self, e):
        if e.type() == QEvent.Type.ToolTip:
            achado = self._em(QPointF(e.pos()))
            if achado and achado[0] == "vago":
                QToolTip.showText(e.globalPos(), "Adicionar aqui", self)
            elif achado:
                QToolTip.showText(e.globalPos(), "Puxe para mudar o tamanho" if achado[0] == "canto" else
                                  self.janela.cat.descrever(self.botoes[achado[1]])[0], self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)

    def leaveEvent(self, _):
        self.sobre = None
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self.pego = self._em(e.position())
            self.inicio, self.arrasto = e.position(), None

    def mouseMoveEvent(self, e):
        if not e.buttons() & Qt.MouseButton.LeftButton or not self.pego or self.pego[0] == "vago":
            sobre = self._em(e.position())
            if sobre != self.sobre:
                self.sobre = sobre
                self.setCursor(Qt.CursorShape.ArrowCursor if not sobre else Qt.CursorShape.SizeFDiagCursor
                               if sobre[0] == "canto" else Qt.CursorShape.PointingHandCursor)
                self.update()
            return
        tipo, i = self.pego
        b = self.botoes[i]
        if not self.arrasto:
            if (e.position() - self.inicio).manhattanLength() < QApplication.startDragDistance():
                return
            r = desenho.contorno(b)[0]
            self.arrasto = {"i": i, "folga": self._no_quadro(self.inicio)[1] - r.topLeft()}
            if tipo == "peca":
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
        nova = self._esticar(b, e.position()) if tipo == "canto" else self._mover(b, e.position())
        tela = self.janela.telas.alvo(e.globalPosition().toPoint()) if tipo == "peca" else None
        self.janela.telas.acender(tela)
        self.arrasto.update(tela=tela, nova=None if tela is not None else nova,
                            cabe=bool(nova) and encaixar(self.botoes, b, nova) is not None)
        self.janela.rolagem.ensureVisible(round(e.position().x()), round(e.position().y()), 0, 30)
        self.update()

    def _mover(self, b, pos):
        q, p = self._no_quadro(pos)
        if not QRectF(-30, -30, LARGURA + 60, ALTURA + 60).contains(p):
            return None
        d, (w, h) = passo(b), medida(b)
        base = desenho.contorno({**b, "x": 0, "y": 0})[0].topLeft()
        p = p - self.arrasto["folga"] - base
        perto = lambda n, limite: max(0, min(limite, round(n / d) * d))
        return {**b, "x": perto(p.x() / PASSO_X, COLUNAS - w), "y": q * LINHAS + perto(p.y() / PASSO_Y, LINHAS - h)}

    def _esticar(self, b, pos):
        d, (w, h), minimo, e = passo(b), medida(b), regra(b), self._escala(self.width())
        anda = (pos - self.inicio) / e
        return {**b, "w": max(minimo[0], min(COLUNAS - b["x"], w + round(anda.x() / PASSO_X / d) * d)),
                "h": max(minimo[1], min(LINHAS - b["y"] % LINHAS, h + round(anda.y() / PASSO_Y / d) * d))}

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self.pego:
            return
        (tipo, i), a = self.pego, self.arrasto
        self._largar()
        if not a:
            if self._em(e.position()) != (tipo, i):
                return
            if tipo == "vago":
                self.janela.adicionar({"x": i[0], "y": i[1]})
            else:
                self.doc.selecionar(self.doc.tela, i)
        elif a.get("tela") is not None:
            self.janela.tentar(lambda: self.doc.levar(i, a["tela"]))
        elif a.get("nova") and a["nova"] != self.botoes[i]:
            self.janela.tentar(lambda: self.doc.trocar(i, a["nova"]))

    def _largar(self):
        self.pego = self.arrasto = self.sobre = None
        self.janela.telas.acender(None)
        self.unsetCursor()
        self.update()

    def keyPressEvent(self, e):
        b, K = self.doc.botao, Qt.Key
        direcoes = {K.Key_Left: (-1, 0), K.Key_Right: (1, 0), K.Key_Up: (0, -1), K.Key_Down: (0, 1)}
        if e.key() == K.Key_Escape and self.pego:
            self._largar()
        elif e.key() in (K.Key_Delete, K.Key_Backspace) and b:
            self.doc.remover()
        elif e.key() in direcoes:
            dx, dy = direcoes[e.key()]
            if e.modifiers() & Qt.KeyboardModifier.AltModifier:
                if b:
                    nova = {**b, "x": b["x"] + dx * passo(b), "y": b["y"] + dy * passo(b)}
                    if cabe(nova) and quadro_de(nova) == quadro_de(b):
                        self.janela.tentar(lambda: self.doc.trocar(self.doc.sel, nova))
            else:
                self._andar(dx, dy)
        else:
            super().keyPressEvent(e)

    def _andar(self, dx, dy):
        """Seleciona a peça mais próxima na direção da seta."""
        b = self.doc.botao
        if not b:
            return self.botoes and self.doc.selecionar(self.doc.tela, 0)
        meio = lambda o: (o["x"] + medida(o)[0] / 2, o["y"] + medida(o)[1] / 2)
        x, y = meio(b)
        opcoes = []
        for i, o in enumerate(self.botoes):
            ox, oy = meio(o)
            frente, lado = (ox - x) * dx + (oy - y) * dy, abs((ox - x) * dy) + abs((oy - y) * dx)
            if frente > .4 and o is not b:
                opcoes.append((frente + 3 * lado, i))
        if opcoes:
            self.doc.selecionar(self.doc.tela, min(opcoes)[1])


class Telas(QListWidget):
    """Lista das telas. Arrastar muda a ordem; soltar uma peça aqui leva a peça."""

    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAccessibleName("Telas")
        self.montando, self.mostradas = False, None
        self.currentRowChanged.connect(self._escolher)
        # A lista é refeita depois que o Qt termina de mover a linha.
        self.model().rowsMoved.connect(lambda _a, de, _b, _c, para: QTimer.singleShot(
            0, self, lambda: self._mover(de, para - (para > de))))

    def _mover(self, de, para):
        self.mostradas = None
        self.janela.doc.mover_tela(de, para)

    def _escolher(self, i):
        doc = self.janela.doc
        if not self.montando and i >= 0 and i != doc.tela and self.count() == len(doc.cfg["paginas"]):
            doc.selecionar(i)

    def mostrar(self):
        doc = self.janela.doc
        novas = [(p["nome"], bool(p.get("pasta")), len(p["botoes"])) for p in doc.cfg["paginas"]]
        self.montando = True
        if novas == self.mostradas:
            self.setCurrentRow(doc.tela)  # sem refazer: pode haver uma linha sendo arrastada
            self.montando = False
            return
        self.mostradas = novas
        self.clear()
        for p in doc.cfg["paginas"]:
            n = len(p["botoes"])
            i = QListWidgetItem(desenho.simbolo("pasta" if p.get("pasta") else "cena", 18), p["nome"])
            i.setToolTip(("Pasta: só abre por um botão. " if p.get("pasta") else "")
                         + (f"{n} peças" if n != 1 else "1 peça"))
            i.setFlags(i.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            self.addItem(i)
        self.setCurrentRow(doc.tela)
        self.montando = False

    def alvo(self, no_monitor):
        """Tela sob o mouse enquanto uma peça é arrastada."""
        pos = self.viewport().mapFromGlobal(no_monitor)
        i = self.indexAt(pos)
        return i.row() if self.viewport().rect().contains(pos) and i.isValid() and i.row() != self.janela.doc.tela else None

    def acender(self, linha):
        for n in range(self.count()):
            self.item(n).setBackground(QColor(76, 141, 255, 90) if n == linha else QColor(0, 0, 0, 0))


class Opcoes(QScrollArea):
    """Coluna da direita: o que dá para mudar na peça selecionada ou na tela."""

    def __init__(self, janela):
        super().__init__()
        self.janela, self.doc, self.cat = janela, janela.doc, janela.cat
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumWidth(290)

    def mostrar(self):
        rolagem, foco = self.verticalScrollBar().value(), self.focusWidget()
        foco = foco.objectName() if foco and self.isAncestorOf(foco) and foco.hasFocus() else ""
        dentro = QWidget()
        self.coluna = QVBoxLayout(dentro)
        self.coluna.setContentsMargins(14, 12, 14, 12)
        b = self.doc.botao
        self._tela() if b is None else self._painel(b) if regra(b) else self._botao(b)
        velho = self.takeWidget()
        self.setWidget(dentro)
        if velho:
            velho.deleteLater()  # pode ser o próprio campo que pediu a mudança
        if foco and (campo := dentro.findChild(QWidget, foco)):
            campo.setFocus()
        self.verticalScrollBar().setValue(rolagem)

    # --- montagem ---
    def _titulo(self, texto):
        t = QLabel(texto)
        f = t.font()
        f.setBold(True)
        f.setPointSizeF(f.pointSizeF() * 1.1)
        t.setFont(f)
        self.coluna.addWidget(t)

    def _por(self, rotulo, *widgets):
        if rotulo:
            r = QLabel(rotulo)
            r.setContentsMargins(0, 8, 0, 0)
            self.coluna.addWidget(r)
        for w in widgets:
            self.coluna.addWidget(w)

    def _linha(self, *widgets, estica=None):
        w, caixa = QWidget(), QHBoxLayout()
        caixa.setContentsMargins(0, 0, 0, 0)
        for x in widgets:
            caixa.addWidget(x, 1 if x is estica else 0)
        if estica is None:
            caixa.addStretch()
        w.setLayout(caixa)
        return w

    def _texto(self, nome, valor, exemplo, mudar, maximo=2000):
        campo = QLineEdit(valor)
        campo.setObjectName(nome)
        campo.setPlaceholderText(exemplo)
        campo.setMaxLength(maximo)
        campo.textEdited.connect(mudar)
        return campo

    def _campo_do_botao(self, chave, exemplo, maximo=2000):
        def mudar(v):
            v = v.strip() if chave == "navegador" else v
            self.doc.mudar(lambda: self.doc.botao.__setitem__(chave, v), f"{chave}{self.doc.tela}/{self.doc.sel}")
        return self._texto(chave, self.doc.botao.get(chave, ""), exemplo, mudar, maximo)

    def _escolher(self, nome, texto, icone, ao_clicar):
        """Botão largo que mostra a escolha atual."""
        b = QPushButton(texto if len(texto) < 34 else texto[:32] + "…")
        b.setObjectName(nome)
        b.setToolTip(texto)
        b.setStyleSheet("text-align:left;padding:7px 10px")
        b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        if icone:
            b.setIcon(icone)
            b.setIconSize(QSize(22, 22))
        b.clicked.connect(lambda: ao_clicar())
        return b

    def _chave(self, nome, texto, explicacao, ligada, mudar):
        c = QCheckBox(texto)
        c.setObjectName(nome)
        c.setChecked(ligada)
        c.toggled.connect(lambda v: self.doc.mudar(lambda: mudar(v)))
        self.coluna.addSpacing(6)
        self.coluna.addWidget(c)
        if explicacao:
            self.coluna.addWidget(nota(explicacao))
        return c

    def _fim(self, *botoes):
        self.coluna.addStretch(1)
        self.coluna.addSpacing(10)
        self.coluna.addWidget(self._linha(*botoes, estica=botoes[0]))

    def _remover(self):
        b = QPushButton(desenho.simbolo("fechar", 18), "Remover")
        b.setObjectName("remover")
        b.clicked.connect(self.doc.remover)
        return b

    # --- tela ---
    def _tela(self):
        doc, p = self.doc, self.doc.pagina
        self._titulo("Tela")
        self._por("Nome", self._texto("nomeTela", p["nome"], "Nome da tela", doc.renomear_tela, 40))

        def pasta(v):
            doc.pagina.update(pasta=True) if v else doc.pagina.pop("pasta", None)
        c = self._chave("pasta", "Usar como pasta", "Sai do deslizar e só abre por um botão.", bool(p.get("pasta")), pasta)
        c.setEnabled(doc.pode_sair(p))
        if p.get("pasta") and not doc.abrem(p.get("id")) and not p.get("programas"):
            self.coluna.addWidget(nota("Nenhum botão abre esta pasta ainda. Em outra tela, clique em + e escolha "
                                       "Abrir tela ou pasta.", True))
        self._por("Abrir esta tela quando eu usar")
        for x in p.get("programas", []):
            tirar = QToolButton(text="×", toolTip=f"Remover {self.cat.nome_programa(x)}", autoRaise=True)
            tirar.clicked.connect(lambda _=0, x=x: self._programas([y for y in p["programas"] if y != x]))
            nome = QLabel(self.cat.nome_programa(x))
            self.coluna.addWidget(self._linha(nome, tirar, estica=nome))
        mais = QPushButton("Adicionar programa…", objectName="addPrograma")
        mais.clicked.connect(self._add_programa)
        self._por("", mais, nota("O celular troca para esta tela sozinho quando a janela do programa vem para a frente."))
        self.coluna.addSpacing(8)
        self.coluna.addWidget(nota("Arraste as telas na lista para mudar a ordem em que aparecem no celular."))
        apagar = QPushButton(desenho.simbolo("fechar", 18), "Apagar tela", objectName="apagarTela")
        apagar.setEnabled(len(doc.cfg["paginas"]) > 1 and doc.pode_sair(p))
        apagar.clicked.connect(self._apagar_tela)
        self._fim(apagar)

    def _programas(self, lista):
        p = self.doc.pagina
        self.doc.mudar(lambda: p.update(programas=lista) if lista else p.pop("programas", None))

    def _add_programa(self):
        d = EscolherPrograma(self.janela)
        if d.exec():
            atuais = self.doc.pagina.get("programas", [])
            self._programas(atuais if d.valor in atuais else [*atuais, d.valor])

    def _apagar_tela(self):
        p = self.doc.pagina
        extra = ", e o que abre esta tela nas outras sai junto" if self.doc.abrem(p.get("id")) else ""
        if self.janela.perguntar(f"Apagar a tela {p['nome']}?", f"Os botões dela também serão apagados{extra}. "
                                 "Você pode usar Desfazer.", "Apagar tela"):
            self.doc.apagar_tela()

    # --- painéis ---
    def _painel(self, b):
        k, minimo = b.get("painel"), regra(b)
        nome = catalogo.PAINEIS[k][2].split(" ", 1)[1] if k else "Lista de cenas"
        self._titulo(nome[0].upper() + nome[1:])
        doc = self.doc

        def sem_repetir(nova, nome):
            if any(o is not b and regra(o) and catalogo.mesma(o, nova) for o in doc.pagina["botoes"]):
                self.janela.avisar(f"Esta tela já tem {nome} assim", True)
                return self.mostrar()
            doc.mudar(lambda: doc.pagina["botoes"].__setitem__(doc.sel, nova))
        if k == "volume":
            escolha, sons = QComboBox(objectName="alvo"), list(self.cat.sons)
            if b.get("alvo") and b["alvo"] not in [s["id"] for s in sons]:
                sons.append({"id": b["alvo"], "nome": b.get("nome") or b["alvo"]})
            escolha.addItem("Volume geral", "")
            for s in sons:
                escolha.addItem(s["nome"], s["id"])
            escolha.setCurrentIndex(max(0, escolha.findData(b.get("alvo", ""))))

            def trocar():
                alvo = escolha.currentData()
                nova = {x: v for x, v in b.items() if x != "nome"} | {"alvo": alvo}
                sem_repetir(nova | ({"nome": escolha.currentText()} if alvo else {}), "um volume")
            escolha.activated.connect(trocar)
            self._por("Controlar", escolha)
        elif k == "relogio":
            estilo = QComboBox(objectName="estilo")
            estilo.addItem("Digital", "digital")
            estilo.addItem("Ponteiro", "ponteiro")
            estilo.setCurrentIndex(b.get("estilo") == "ponteiro")
            estilo.activated.connect(lambda: sem_repetir({**b, "estilo": estilo.currentData()}, "um relógio"))
            self._por("Estilo", estilo)

            def opcao(chave):
                return lambda v: doc.botao.pop(chave, None) if v else doc.botao.update({chave: False})
            self._chave("segundos", "Mostrar os segundos", "", b.get("segundos", True), opcao("segundos"))
            self._chave("data", "Mostrar a data", "Aparece quando há altura para ela.", b.get("data", True), opcao("data"))
        elif k == "clima":
            self._cidade(b)
        elif k == "cpu" and self.janela.liberar_watts:
            comando = QLineEdit(self.janela.liberar_watts, readOnly=True)
            botao = QPushButton("Copiar comando")
            botao.clicked.connect(lambda: self.janela.copiar(self.janela.liberar_watts))
            self._por("", nota("Para mostrar também o consumo em watts, rode este comando no terminal. Ele pede sua "
                               "senha uma vez:"), comando, botao)
        for rotulo, c, limite, menor in (("Largura", "w", COLUNAS - b["x"], minimo[0]),
                                         ("Altura", "h", LINHAS - b["y"] % LINHAS, minimo[1])):
            n = QSpinBox(objectName=c, minimum=menor, maximum=limite, singleStep=passo(b), value=b[c],
                         suffix=f" de {COLUNAS if c == 'w' else LINHAS}")
            n.setKeyboardTracking(False)

            def mudar(v, c=c):
                v -= (v - minimo["wh".index(c)]) % passo(b)
                if not self.janela.tentar(lambda: doc.trocar(doc.sel, {**b, c: v})):
                    self.mostrar()
            n.valueChanged.connect(mudar)
            self._por(rotulo, n)
        if texto := catalogo.NOTAS.get(k or "cenas"):
            self.coluna.addSpacing(6)
            self.coluna.addWidget(nota(texto))
        self._fim(self._remover())

    def _cidade(self, b):
        busca, lista = QLineEdit(objectName="cidade", placeholderText="Nome da cidade"), QListWidget()
        lista.setMaximumHeight(170)
        lista.hide()
        aviso = nota("")
        aviso.hide()

        def mostrar(cidades):
            lista.clear()
            for c in cidades:
                i = QListWidgetItem(c["nome"])
                i.setData(Qt.ItemDataRole.UserRole, c)
                lista.addItem(i)
            lista.setVisible(bool(cidades))
            aviso.setVisible(not cidades)
            aviso.setText("Nenhuma cidade com esse nome.")

        def procurar():
            q = busca.text().strip()
            if len(q) >= 2:
                aviso.setText("Procurando…")
                aviso.show()
                from urllib.parse import quote
                em_segundo_plano(busca, lambda: programa.pedir(f"/api/cidades?q={quote(q)}", espera=20), mostrar,
                                 lambda e: (aviso.setText(e), aviso.show()))
        botao = QPushButton("Trocar cidade" if b.get("cidade") else "Buscar", objectName="buscarCidade")
        botao.clicked.connect(procurar)
        busca.returnPressed.connect(procurar)
        lista.itemClicked.connect(lambda i: self.doc.mudar(
            lambda: self.doc.botao.update(cidade=i.data(Qt.ItemDataRole.UserRole))))
        self._por("Cidade", QLabel(b["cidade"]["nome"], wordWrap=True) if b.get("cidade") else
                  nota("Escolha a cidade para o clima aparecer.", True), busca, botao, aviso, lista,
                  nota("Previsão do Open-Meteo.com. O serviço recebe a localização da cidade escolhida, não a do seu "
                       "celular."))

    # --- botões ---
    def _botao(self, b):
        doc, k, janela = self.doc, catalogo.chave_acao(b), self.janela
        texto, simbolo = self.cat.descrever(b)
        self._titulo("Botão")
        self._por("Nome", self._campo_do_botao("nome", "Sem nome", 60))
        self._por("Ícone", self._escolher("trocarIcone", catalogo.nome_icone(b["icone"]) if b.get("icone") else
                                          "Sem ícone", desenho.ladrilho(b["icone"]) if b.get("icone") else None,
                                          janela.escolher_icone))
        self._por("Cor", self._cores(b))
        self._por("Ação", self._escolher("trocarAcao", texto, simbolo and desenho.simbolo(simbolo), janela.trocar_acao))
        if b.get("obs") in catalogo.FONTES:
            _, curto, icone, _ = catalogo.FONTES[b["obs"]]
            self._por(f"{curto} no OBS", self._escolher("trocarFonte", b.get("fonte") or "Automático",
                                                        desenho.simbolo(icone), self._fonte))
            if not b.get("fonte"):
                self.coluna.addWidget(nota("Mostra e esconde todas as câmeras da cena. Clique para escolher uma."
                                           if b["obs"] == "camera" else
                                           "Usa a primeira que o Deck encontrar no OBS. Clique para escolher."))
        pronta = catalogo.da_lista(b)[1]
        if not pronta and k in ("navegador", "abrir", "comando"):
            rotulo, exemplo = {"navegador": ("Endereço do site", "https://"), "abrir": ("Arquivo ou pasta", "~/Documentos"),
                               "comando": ("Comando", catalogo.EXEMPLO_COMANDO)}[k]
            self._por(rotulo, self._campo_do_botao(k, exemplo))
            if k == "navegador":
                self.coluna.addWidget(nota("Vazio abre só o navegador."))
        if not pronta and k == "teclas":
            self._por("Atalho", Gravador(b["teclas"], lambda v: v and doc.mudar(lambda: doc.botao.update(teclas=v))))
        if k == "passos":
            self._passos(b)

        def chave(nome):
            def mudar(v):
                x = doc.botao
                x.pop("segurar", None)
                x.pop("repetir", None)
                if v:
                    x[nome] = True
            return mudar
        passos = b.get("passos", [])
        live = any(x.get("obs") == "live" for x in passos)
        c = self._chave("segurar", "Segurar para acionar", "Sempre ligado quando mexe na live." if live else
                        "Exige 1 segundo, evita toque sem querer.", bool(b.get("segurar")) or live, chave("segurar"))
        c.setEnabled(not live)
        if k in ("volume", "spotify", "teclas"):
            self._chave("repetir", "Repetir enquanto segura", "Bom para volume e setas.", bool(b.get("repetir")),
                        chave("repetir"))
        so_celular = k == "tela" or any(x.get("obs") in ("live", "gravar") for x in (b, *passos))
        testar = QPushButton(desenho.simbolo("tocar", 18), "Testar", objectName="testar")
        testar.setEnabled(not so_celular and passos != [] or k != "passos" and not so_celular)
        testar.setToolTip("Só pelo celular" + ("" if k == "tela" else ", para não transmitir nem gravar sem querer")
                          if so_celular else "")
        testar.clicked.connect(janela.testar)
        self._fim(testar, self._remover())

    def _cores(self, b):
        atual, linha = b.get("cor", ""), []

        def usar(cor):
            self.doc.mudar(lambda: self.doc.botao.update(cor=cor) if cor else self.doc.botao.pop("cor", None))

        def amostra(cor, nome, marcada, ao_clicar, texto=""):
            c = QPushButton(texto, toolTip=nome, accessibleName=nome)
            c.setFixedSize(28, 28)
            c.setStyleSheet(f"background:{cor};color:{desenho.texto_sobre(cor)};border-radius:7px;"
                            f"border:{'3px solid palette(highlight)' if marcada else '1px solid palette(mid)'}")
            c.clicked.connect(lambda: ao_clicar())
            linha.append(c)
        for cor, nome in catalogo.CORES:
            amostra(cor or "#26282d", nome, atual == cor, lambda cor=cor: usar(cor))

        def outra():
            c = QColorDialog.getColor(QColor(atual or "#26282d"), self.janela, "Cor do botão")
            if c.isValid():
                usar(c.name())
        propria = atual and atual not in [c for c, _ in catalogo.CORES]
        amostra(atual if propria else "#3b414c", "Outra cor…", propria, outra, "" if propria else "…")
        return self._linha(*linha)

    def _fonte(self):
        b = self.doc.botao
        d = EscolherFonte(self.janela, b["obs"], b.get("fonte", ""), b.get("nome", ""))
        if d.exec():
            def fazer():
                x = self.doc.botao
                x.pop("fonte", None)
                x.update(d.fonte)
                if d.nome:
                    x["nome"] = d.nome
            self.doc.mudar(fazer)

    def _passos(self, b):
        """Lista de ações de um botão, na ordem em que o PC faz."""
        passos, doc = b["passos"], self.doc
        lista = QListWidget(objectName="passos", wordWrap=True)
        lista.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for x in passos:
            texto, icone = (f"Esperar {x['espera']:g} s".replace(".", ","), "espera") if "espera" in x \
                else self.cat.descrever(x)
            i = QListWidgetItem(desenho.simbolo(icone, 18) if icone else desenho.simbolo("raio", 18), texto)
            i.setFlags(i.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            lista.addItem(i)
        lista.setFixedHeight(min(260, max(64, 34 * len(passos) + 8)))

        def mudar(fazer, escolher=None):
            def tudo():
                x = doc.botao
                x["passos"] = nova = copy.deepcopy(passos)
                fazer(nova)
                if any(a.get("obs") == "live" for a in nova):
                    x["segurar"] = True
                    x.pop("repetir", None)
            self.passo_atual = escolher
            doc.mudar(tudo)
        mover = lambda de, para: 0 <= para < len(passos) and mudar(lambda n: n.insert(para, n.pop(de)), para)
        lista.model().rowsMoved.connect(lambda _a, de, _b, _c, para: QTimer.singleShot(
            0, lista, lambda: mover(de, para - (para > de))))

        def adicionar():
            d = EscolherAcao(self.janela, {}, True)
            if d.exec():
                def por(n):
                    a = {k: v for k, v in d.valor.items() if k not in ("repetir", "segurar")}
                    if "tela" in a:
                        a["tela"] = doc.tela_para_abrir(a["tela"])
                    n.append({**a, "nome": self.cat.descrever(a)[0]})
                mudar(por, len(passos))

        def editar(i):
            x = passos[i]
            if "espera" in x:
                v, certo = QInputDialog.getDouble(self.janela, "Espera", "Segundos:", x["espera"], .1, 60, 1)
                if certo:
                    mudar(lambda n: n.__setitem__(i, {"espera": v}), i)
            elif x.get("obs") in catalogo.FONTES:
                d = EscolherFonte(self.janela, x["obs"], x.get("fonte", ""), None)
                if d.exec():
                    novo = {k: v for k, v in x.items() if k not in ("fonte", "nome")} | d.fonte
                    mudar(lambda n: n.__setitem__(i, {**novo, "nome": self.cat.descrever(novo)[0]}), i)
        botoes = {}
        for nome, texto, dica, fazer in (
                ("subir", "↑", "Subir", lambda i: mover(i, i - 1)), ("descer", "↓", "Descer", lambda i: mover(i, i + 1)),
                ("editar", "Editar", "Mudar a espera ou a fonte do OBS", editar),
                ("tirar", "Remover", "Remover esta ação", lambda i: mudar(lambda n: n.pop(i)))):
            botoes[nome] = q = QToolButton(text=texto, toolTip=dica, objectName=nome)
            q.clicked.connect(lambda _=0, f=fazer: f(lista.currentRow()))

        def escolhida(i):
            x = passos[i] if 0 <= i < len(passos) else {}
            for nome, vale in (("subir", i > 0), ("descer", 0 <= i < len(passos) - 1), ("tirar", bool(x)),
                               ("editar", "espera" in x or x.get("obs") in catalogo.FONTES)):
                botoes[nome].setEnabled(vale)
        lista.currentRowChanged.connect(escolhida)
        lista.itemDoubleClicked.connect(lambda i: editar(lista.row(i)))
        atual, self.passo_atual = getattr(self, "passo_atual", None), None
        lista.setCurrentRow(-1 if atual is None else atual)
        escolhida(lista.currentRow())
        acao, espera = QPushButton("+ Ação", objectName="addPasso"), QPushButton("+ Espera", objectName="addEspera")
        acao.clicked.connect(adicionar)
        espera.clicked.connect(lambda: mudar(lambda n: n.append({"espera": 2}), len(passos)))
        for q in (acao, espera):
            q.setEnabled(len(passos) < 20)
        self._por("Ações, na ordem", lista, self._linha(*botoes.values()), self._linha(acao, espera), nota(
            "Se uma ação falhar, as próximas não são feitas. Ações do OBS esperam ele terminar de abrir." if passos
            else "Adicione pelo menos uma ação."))


class Conexao(QScrollArea):
    """Aba com o cabo, o Wi-Fi e o que o deck usa no PC."""

    def __init__(self, janela):
        super().__init__()
        self.janela = janela
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

    def buscar(self):
        if not self.widget():
            self.setWidget(QLabel("Verificando…", alignment=Qt.AlignmentFlag.AlignCenter))
        em_segundo_plano(self, lambda: (programa.pedir("/api/situacao", espera=20), programa.pedir("/api/celular")),
                         lambda d: self.mostrar(*d), lambda e: self.setWidget(
                             QLabel(e, alignment=Qt.AlignmentFlag.AlignCenter)))

    def mostrar(self, d, cel):
        dentro = QWidget()
        grade = QGridLayout(dentro)
        grade.setContentsMargins(18, 18, 18, 18)
        grade.setSpacing(14)
        usb, wifi, itens = QGroupBox("Cabo USB"), QGroupBox("Wi-Fi"), QGroupBox("O que o deck usa")
        titulo, texto = {
            "usb": (f"{cel['modelo']} conectado", "O deck está aberto no celular." if cel["aberto"] else
                    "O deck não está aberto no celular."),
            "autorizar": ("Falta autorizar", "Desbloqueie o celular e toque em Permitir depuração USB."),
        }.get(cel["modo"], ("Nenhum celular no cabo", "Ligue a Depuração USB no celular e use um cabo que transfira "
                                                      "arquivos."))
        caixa = QVBoxLayout(usb)
        caixa.addWidget(QLabel(f"<b>{titulo}</b>" if cel["modo"] != "usb" else titulo))
        caixa.addWidget(nota(texto))
        caixa.addWidget(nota("É a conexão mais estável, e a tela do celular fica acesa."))
        caixa.addStretch()
        lado, caixa = QVBoxLayout(), QHBoxLayout(wifi)
        caixa.addLayout(lado, 1)
        if d["link"]:
            lado.addWidget(nota("Leia o código com a câmera do celular. Os dois precisam estar na mesma rede."))
            lado.addWidget(nota("Não compartilhe este código: ele dá acesso aos botões."))
            if WINDOWS:
                lado.addWidget(nota("Se a página não abrir no celular, permita o Python no Firewall do Windows."))
            cert = d.get("certificado")
            lado.addWidget(nota(
                "Se o celular avisar que a conexão não é particular, toque em Avançado e em Ir para o site. É normal: "
                "o certificado foi criado por este PC." if cert else
                "Sem https a conexão não é criptografada e a tela do celular pode apagar. Instale o openssl no PC e "
                "reinicie o Deck."))
            b = QPushButton("Copiar endereço")
            b.clicked.connect(lambda: self.janela.copiar(d["link"]))
            botoes = QHBoxLayout()
            botoes.addWidget(b)
            if cert:
                tirar = QPushButton("Tirar o aviso…", objectName="certificado")
                tirar.clicked.connect(lambda: DialogoCertificado(self, cert).exec())
                botoes.addWidget(tirar)
            botoes.addStretch()
            lado.addLayout(botoes)
            if d["qr"]:
                qr = QSvgWidget()
                qr.load(d["qr"].encode())
                qr.setFixedSize(160, 160)
                caixa.addWidget(qr)
            else:
                lado.addWidget(nota("Para ver o código aqui, instale o qrencode."))
        else:
            lado.addWidget(nota("Desligado: o Deck está no modo só cabo USB. Para ligar, rode o instalar.sh sem a opção "
                                "--usb."))
        lado.addStretch()
        self._itens(QGridLayout(itens), d)
        grade.addWidget(usb, 0, 0)
        grade.addWidget(wifi, 0, 1)
        grade.addWidget(itens, 1, 0, 1, 2)
        grade.setRowStretch(2, 1)
        grade.setColumnStretch(0, 1)
        grade.setColumnStretch(1, 1)
        self.setWidget(dentro)

    def _itens(self, grade, d):
        grade.setColumnStretch(0, 1)
        grade.setVerticalSpacing(12)
        for n, i in enumerate(d["itens"]):
            texto = QVBoxLayout()
            texto.setSpacing(0)
            texto.addWidget(QLabel(i["nome"]))
            texto.addWidget(nota(i["detalhe"] + (f": {i['comando']}" if i.get("comando") else "")))
            grade.addLayout(texto, n, 0)
            cor, estado = {True: ("#2e9e5b", "Pronto"), None: ("#8a93a1", "Opcional")}.get(
                i["ok"], ("#c98500", "Precisa de atenção"))
            grade.addWidget(QLabel(f'<span style="color:{cor}">●</span> {estado}'), n, 1)
            extra = None
            if i.get("comando"):
                extra = QPushButton("Copiar comando")
                extra.clicked.connect(lambda _=0, c=i["comando"]: self.janela.copiar(c))
            elif i.get("resolver"):
                extra = QPushButton(i.get("botao", "Ligar serviço"))
                extra.clicked.connect(lambda _=0, b=extra, q=i["resolver"]: self._resolver(b, q))
            elif i["nome"] == "Brave" and d["perfis"]:
                extra = QComboBox(accessibleName="Perfil do Brave")
                atual = self.janela.doc.cfg.get("perfil_brave", "")
                extra.addItem("Último perfil usado", "")
                for p in dict.fromkeys([*d["perfis"], *([atual] if atual else [])]):
                    if extra.findText(p, Qt.MatchFlag.MatchFixedString) < 0:
                        extra.addItem(p, p)
                extra.setCurrentIndex(max(0, extra.findText(atual, Qt.MatchFlag.MatchFixedString)) if atual else 0)
                extra.activated.connect(lambda _, e=extra: self._perfil(e.currentData()))
            if extra:
                grade.addWidget(extra, n, 2)
        de_novo = QPushButton("Verificar de novo", objectName="verificar")
        de_novo.clicked.connect(lambda: (de_novo.setEnabled(False), de_novo.setText("Verificando…"), self.buscar()))
        grade.addWidget(de_novo, len(d["itens"]), 0, alignment=Qt.AlignmentFlag.AlignLeft)

    def _perfil(self, nome):
        self.janela.doc.mudar(lambda: self.janela.doc.cfg.update(perfil_brave=nome))
        self.janela.avisar("Clique em Salvar para usar este perfil")

    def _resolver(self, botao, qual):
        botao.setEnabled(False)
        botao.setText("Aguarde…")
        em_segundo_plano(self, lambda: programa.pedir("/api/resolver", {"qual": qual}, 180),
                         lambda _: (self.janela.avisar("Pronto"), self.buscar()),
                         lambda e: (self.janela.avisar(e, True), self.buscar()))


class DialogoCertificado(QDialog):
    """Leva o celular à página que ensina a instalar o certificado."""

    def __init__(self, pai, cert):
        super().__init__(pai, windowTitle="Tirar o aviso do navegador")
        tudo = QVBoxLayout(self)
        tudo.addWidget(nota("Leia este código com a câmera do celular. A página que abre tem o certificado deste PC e "
                            "os passos para instalar. É só uma vez em cada celular."))
        if cert["qr"]:
            qr = QSvgWidget()
            qr.load(cert["qr"].encode())
            qr.setFixedSize(220, 220)
            tudo.addWidget(qr, alignment=Qt.AlignmentFlag.AlignCenter)
        else:
            endereco = QLabel(cert["link"], textInteractionFlags=Qt.TextInteractionFlag.TextSelectableByMouse)
            tudo.addWidget(endereco)
        tudo.addWidget(nota("Se aparecer o aviso, toque em Avançado e em Ir para o site. O certificado só vale para "
                            "endereços da sua rede local. Instale apenas em celulares seus."))
        fechar = QPushButton("Fechar")
        fechar.clicked.connect(self.accept)
        tudo.addWidget(fechar, alignment=Qt.AlignmentFlag.AlignRight)
        self.setFixedWidth(420)


class _BarraAlta(QTabBar):
    """No Windows as abas são baixas e espremeriam os botões que ficam ao lado delas."""

    def tabSizeHint(self, n):
        return super().tabSizeHint(n).expandedTo(QSize(0, 40))


class Editor(QWidget):
    """O programa inteiro, para ser posto dentro da janela."""
    andamento = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.doc = Documento()
        self.doc.avisar = self._mudou
        self.cat, self.icones_apps = self.doc.catalogo, IconesApps()
        self.modelos, self.liberar_watts, self.testando, self.pendente = [], "", False, False
        self.telas, self.opcoes = Telas(self), Opcoes(self)
        self.celular_ = Celular(self)
        self.rolagem = QScrollArea(widgetResizable=True, frameShape=QFrame.Shape.NoFrame)
        self.rolagem.setWidget(self.celular_)
        nova = QPushButton("Nova tela…", objectName="novaTela")
        nova.clicked.connect(self.nova_tela)
        esquerda, meio = QWidget(), QWidget()
        for lado, partes in ((esquerda, (QLabel("Telas"), self.telas, nova)), (meio, (self.rolagem, nota(
                "Clique em uma peça para editar ou arraste para mudar de lugar. Nos painéis, puxe o canto para mudar o "
                "tamanho. Para levar a outra tela, arraste até o nome dela.")))):
            c = QVBoxLayout(lado)
            for w in partes:
                c.addWidget(w, 1 if w in (self.telas, self.rolagem) else 0)
        c.itemAt(1).widget().setAlignment(Qt.AlignmentFlag.AlignCenter)
        divisao = QSplitter(childrenCollapsible=False)
        for w, estica in ((esquerda, 0), (meio, 1), (self.opcoes, 0)):
            divisao.addWidget(w)
            divisao.setStretchFactor(divisao.count() - 1, estica)
        divisao.setSizes([190, 780, 310])
        self.conexao = Conexao(self)
        self.abas = QTabWidget()
        if WINDOWS:
            self.abas.setTabBar(_BarraAlta())
        self.abas.setDocumentMode(True)
        self.abas.addTab(divisao, "Botões")
        self.abas.addTab(self.conexao, "Conexão")
        self.abas.currentChanged.connect(lambda i: i and self.conexao.buscar())
        canto, linha = QWidget(), QHBoxLayout()
        linha.setContentsMargins(6, 4, 8, 4)
        self.estado = QLabel()
        self.desfazer = QPushButton(desenho.simbolo("desfazer", 18), "Desfazer", objectName="desfazer")
        self.salvar_ = QPushButton("Salvo", objectName="salvar")
        self.desfazer.clicked.connect(self.doc.desfazer)
        self.salvar_.clicked.connect(lambda: self.salvar())
        for w in (self.estado, self.desfazer, self.salvar_):
            linha.addWidget(w)
        canto.setLayout(linha)
        self.abas.setCornerWidget(canto)
        self.faixa = QLabel(self, objectName="aviso", wordWrap=True, alignment=Qt.AlignmentFlag.AlignCenter)
        self.faixa.hide()
        self.some = QTimer(self, singleShot=True)
        self.some.timeout.connect(self.faixa.hide)
        tudo = QVBoxLayout(self)
        tudo.setContentsMargins(0, 0, 0, 0)
        tudo.addWidget(self.abas)
        QShortcut(QKeySequence.StandardKey.Save, self, lambda: self.salvar())
        QShortcut(QKeySequence.StandardKey.Undo, self, self.doc.desfazer)
        self.andamento.connect(self._andamento)

    # --- dados ---
    def abrir(self, dados):
        """Recebe a resposta de /api/config."""
        self.modelos, self.liberar_watts = dados["modelos"], dados["liberar_watts"]
        self.cat.apelidos = dados["apelidos"]
        self.doc.abrir(dados["config"], dados["versao"])
        self._refazer()
        if not self.cat.apps:
            em_segundo_plano(self, acoes.listar_apps, lambda a: (setattr(self.cat, "apps", a), self._refazer()))
        self.buscar_sons()

    def buscar_sons(self):
        def pronto(d):
            if d != (self.cat.saidas, self.cat.sons):
                self.cat.saidas, self.cat.sons = d
                self._mudou()
        em_segundo_plano(self, lambda: (programa.pedir("/api/saidas"), programa.pedir("/api/sons")), pronto)

    def _mudou(self, completo=True):
        """Atualiza o desenho já, e a lateral logo depois, fora do clique que causou a mudança."""
        self.celular_.updateGeometry()
        self.celular_.update()
        self._topo()
        if completo and not self.pendente:
            self.pendente = True
            QTimer.singleShot(0, self, lambda: self.pendente and self._refazer())
        elif not completo and self.doc.sel is None and self.telas.count() == len(self.doc.cfg["paginas"]):
            self.telas.item(self.doc.tela).setText(self.doc.pagina["nome"])
            self.telas.mostradas = None

    def _refazer(self):
        self.pendente = False
        self.telas.mostrar()
        self.opcoes.mostrar()
        self.celular_.updateGeometry()
        self.celular_.update()
        self._topo()
        b = self.doc.botao
        if b and b.get("painel") == "volume" and b is not getattr(self, "volume_visto", None):
            self.volume_visto = b
            self.buscar_sons()

    def _topo(self):
        sujo = self.doc.sujo
        self.salvar_.setEnabled(sujo)
        self.salvar_.setText("Salvar" if sujo else "Salvo")
        self.salvar_.setDefault(sujo)
        self.desfazer.setEnabled(bool(self.doc.historico))

    def salvar(self, forcar=False):
        """Verdadeiro se ficou salvo."""
        if not self.doc.sujo and not forcar:
            return True
        try:
            r = programa.pedir("/api/config", {"config": self.doc.cfg, "versao": None if forcar else self.doc.versao})
        except Erro as e:
            if getattr(e, "codigo", 0) != 409:
                self.avisar(str(e), True)
                return False
            return self._conflito()
        self.doc.marcar_salvo(r["versao"])
        self._topo()
        self.avisar("Salvo. O celular atualiza em alguns segundos")
        return True

    def _conflito(self):
        p = QMessageBox(QMessageBox.Icon.Question, "Deck", "Os botões foram mudados fora do programa", parent=self)
        p.setInformativeText("Outra pessoa ou outra janela editou o arquivo depois que você abriu este programa.")
        minhas = p.addButton("Usar as minhas mudanças", QMessageBox.ButtonRole.AcceptRole)
        arquivo = p.addButton("Carregar o que está no arquivo", QMessageBox.ButtonRole.DestructiveRole)
        p.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        p.exec()
        if p.clickedButton() is minhas:
            return self.salvar(True)
        if p.clickedButton() is arquivo:
            return self.tentar(lambda: self.abrir(programa.pedir("/api/config")))
        return False

    # --- ações ---
    def tentar(self, fazer):
        try:
            fazer()
            return True
        except Erro as e:
            self.avisar(str(e), True)
            return False

    def _por_acao(self, d, b, por):
        """Usa a ação escolhida no diálogo d; por(botão novo) coloca o botão na tela."""
        def fazer():
            a = dict(d.valor)
            if "tela" in a:
                a["tela"] = self.doc.tela_para_abrir(a["tela"])
            nova = self.doc.com_acao(b, a, self._imagem_do_app)
            if d.nome:
                nova["nome"] = d.nome
            por(nova)
        self.tentar(lambda: self.doc.mudar(fazer))

    def _imagem_do_app(self, ident):
        icone = self.icones_apps.prontos.get(ident)
        try:
            return programa.guardar_icone(desenho.imagem_png(icone)) if icone and not icone.isNull() else ""
        except (Erro, OSError):
            return ""

    def adicionar(self, onde):
        d = EscolherAcao(self, {})
        if d.exec():
            self._por_acao(d, {}, lambda nova: self.doc.por_nova(nova, onde))

    def trocar_acao(self):
        b = self.doc.botao
        d = EscolherAcao(self, b)
        if d.exec():
            self._por_acao(d, b, lambda nova: self.doc.por_nova(nova, b, b))

    def escolher_icone(self):
        d = EscolherIcone(self, self.doc.botao)
        if d.exec():
            self.tentar(lambda: self.doc.mudar(lambda: self.doc.botao.update(icone=d.valor())))

    def nova_tela(self):
        d = NovaTela(self, self.modelos)
        if d.exec():
            self.doc.nova_tela(d.modelo)
            self._refazer()
            campo = self.opcoes.findChild(QLineEdit, "nomeTela")
            campo.setFocus()
            campo.selectAll()

    def testar(self):
        b = copy.deepcopy(self.doc.botao)
        if self.testando:
            return
        self.testando = True
        passos = [b, *b.get("passos", [])]

        def rodar():
            try:
                # Atalhos e janelas agem na janela em foco: dá tempo de clicar na certa.
                if any("teclas" in x or "janela" in x for x in passos):
                    for s in range(4, 0, -1):
                        self.andamento.emit("texto", f"Clique na janela: {s}")
                        time.sleep(1)
                numero = programa.pedir("/api/testar", {"botao": b}, 20).get("sequencia")
                while numero:
                    s = programa.pedir(f"/api/sequencia/{numero}")
                    if s.get("erro"):
                        raise Erro(s["erro"])
                    if s["fim"]:
                        break
                    self.andamento.emit("texto", f"{s['passo']} de {s['total']}")
                    time.sleep(.3)
                self.andamento.emit("fim", "")
            except Erro as e:
                self.andamento.emit("fim", str(e))
            except RuntimeError:
                pass  # o programa fechou durante o teste
        threading.Thread(target=rodar, daemon=True).start()

    def _andamento(self, tipo, texto):
        botao = self.opcoes.findChild(QPushButton, "testar")
        if tipo == "texto":
            if botao:
                botao.setText(texto)
            return
        self.testando = False
        if botao:
            botao.setText("Testar")
        self.avisar(texto or "Botão acionado", bool(texto))

    # --- avisos ---
    def perguntar(self, titulo, texto, sim):
        p = QMessageBox(QMessageBox.Icon.Question, "Deck", titulo, parent=self)
        p.setInformativeText(texto)
        b = p.addButton(sim, QMessageBox.ButtonRole.AcceptRole)
        p.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        p.exec()
        return p.clickedButton() is b

    def copiar(self, texto):
        copiar(texto)
        self.avisar("Copiado")

    def avisar(self, texto, erro=False):
        self.faixa.setText(texto)
        self.faixa.setStyleSheet(f"background:{'#8f1d28' if erro else '#2f6b45'};color:#fff;border-radius:8px;"
                                 "padding:10px 16px;font-weight:500")
        self._por_faixa()
        self.faixa.show()
        self.faixa.raise_()
        self.some.start(6000 if erro else 2500)

    def _por_faixa(self):
        largura = min(self.width() - 40, self.faixa.fontMetrics().horizontalAdvance(self.faixa.text()) + 60)
        altura = self.faixa.heightForWidth(largura)
        self.faixa.setGeometry((self.width() - largura) // 2, self.height() - altura - 20, largura, altura)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.PaletteChange and hasattr(self, "faixa"):  # tema claro ou escuro
            self.desfazer.setIcon(desenho.simbolo("desfazer", 18))
            self.telas.mostradas = None
            self._mudou()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.faixa.isVisible():
            self._por_faixa()

    def mostrar_estado(self, cor, texto):
        self.estado.setText(f'<span style="color:{cor}">●</span> {texto}')
