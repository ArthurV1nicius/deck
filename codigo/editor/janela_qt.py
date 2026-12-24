"""Janela do programa e ícone na bandeja, em Qt (PySide6).

Roda separado do Deck: se a janela fechar ou travar, os botões do celular continuam.
O editor, em editor_qt.py, só é carregado quando a janela abre pela primeira vez.
"""
import json
import os
import signal
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QObject, QPointF, QSettings, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (QApplication, QLabel, QMainWindow, QMenu, QMessageBox, QPushButton,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

import config
import programa
from config import DADOS, RECURSOS
from plataforma import sessao

TITULO = "Deck"
FUNDO = "#15171b"


def icone(cor=None, apagado=False):
    """Ícone do Deck, com uma bolinha de situação no canto."""
    base, pronto = QIcon(str(RECURSOS / "deck.svg")), QIcon()
    for lado in (22, 32, 44, 64):
        imagem = QPixmap(lado, lado)
        imagem.fill(Qt.GlobalColor.transparent)
        p = QPainter(imagem)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(0.55 if apagado else 1)
        base.paint(p, 0, 0, lado, lado)
        if cor:
            p.setOpacity(1)
            raio = lado * 0.2
            centro = QPointF(lado - raio - 0.5, lado - raio - 0.5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(FUNDO))
            p.drawEllipse(centro, raio, raio)
            p.setBrush(QColor(cor))
            p.drawEllipse(centro, raio * 0.72, raio * 0.72)
        p.end()
        pronto.addPixmap(imagem)
    return pronto


class Janela(QMainWindow):
    carregou = Signal(object, str)

    def __init__(self, ajustes):
        super().__init__()
        self.ajustes, self.editor, self.buscando = ajustes, None, False
        self.fica_na_bandeja = lambda: False
        self.ao_sair = lambda: None
        self.situacao = ("#8a93a1", "Procurando o celular")
        self.setWindowTitle(TITULO)
        self.setMinimumSize(QSize(900, 560))
        self.resize(1280, 800)
        if g := ajustes.value("janela"):
            self.restoreGeometry(g)
        self.texto, self.repetir = QLabel(), QPushButton("Tentar de novo")
        self.texto.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.repetir.clicked.connect(self.carregar)
        aviso, coluna = QWidget(), QVBoxLayout()
        coluna.addStretch()
        coluna.addWidget(self.texto)
        coluna.addSpacing(14)
        coluna.addWidget(self.repetir, alignment=Qt.AlignmentFlag.AlignCenter)
        coluna.addStretch()
        aviso.setLayout(coluna)
        self.pilha = QStackedWidget()
        self.pilha.addWidget(aviso)
        self.setCentralWidget(self.pilha)
        self.carregou.connect(self._carregou)

    @property
    def sujo(self):
        return bool(self.editor) and self.editor.doc.sujo

    def carregar(self):
        """Lê os botões, ligando o Deck se ele estiver parado."""
        if self.buscando:
            return
        self.buscando = True
        self.texto.setText("Abrindo o Deck…")
        self.repetir.hide()

        def ler():
            try:
                self.carregou.emit(programa.carregar(), "")
            except config.Erro as e:
                self.carregou.emit(None, str(e))
        threading.Thread(target=ler, daemon=True).start()

    def _carregou(self, dados, erro):
        self.buscando = False
        if erro:
            if self.pilha.currentIndex() == 0:
                self.texto.setText(erro)
                self.repetir.show()
            return
        if not self.editor:
            from editor_qt import Editor  # só agora: o ícone sozinho não precisa do editor
            self.editor = Editor()
            self.pilha.addWidget(self.editor)
            self.mostrar_situacao(*self.situacao)
        if not self.sujo and dados["versao"] != self.editor.doc.versao:
            self.editor.abrir(dados)
        self.pilha.setCurrentWidget(self.editor)

    def mostrar_situacao(self, cor, texto):
        self.situacao = (cor, texto)
        if self.editor:
            self.editor.mostrar_estado(cor, texto)

    # --- mostrar, esconder e sair ---
    def mostrar(self):
        if not self.isVisible():
            self.carregar()  # os botões podem ter mudado enquanto a janela estava escondida
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def esconder(self):
        self.guardar_tamanho()
        self.hide()

    def guardar_tamanho(self):
        if self.isVisible():
            self.ajustes.setValue("janela", self.saveGeometry())

    def alternar(self):
        if self.isVisible() and not self.isMinimized():
            self.esconder()  # as mudanças continuam na memória
        else:
            self.mostrar()

    def closeEvent(self, e):
        e.ignore()
        self.fechar(self.esconder if self.fica_na_bandeja() else self.ao_sair)

    def fechar(self, depois):
        """Chama depois() quando não houver nada por salvar, perguntando se for preciso."""
        if QApplication.activeModalWidget():  # já há uma pergunta ou escolha aberta
            return self.mostrar()
        if not self.sujo:
            return depois()
        self.mostrar()
        p = QMessageBox(QMessageBox.Icon.Question, TITULO, "Salvar as mudanças?", parent=self)
        p.setInformativeText("Se não salvar, o celular continua com os botões de antes.")
        salvar = p.addButton("Salvar", QMessageBox.ButtonRole.AcceptRole)
        descartar = p.addButton("Não salvar", QMessageBox.ButtonRole.DestructiveRole)
        p.setDefaultButton(salvar)
        p.setEscapeButton(p.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole))
        p.exec()
        if p.clickedButton() is descartar:
            doc = self.editor.doc
            doc.abrir(doc.salvo, doc.versao)
            doc.avisar()
            depois()
        elif p.clickedButton() is salvar and self.editor.salvar():
            depois()


class Aplicativo(QObject):
    situacao = Signal(object)
    parou = Signal()

    def __init__(self, app):
        super().__init__()
        self.app, self.bandeja, self.ultima = app, None, None
        self.ajustes = QSettings(str(DADOS / "janela.ini"), QSettings.Format.IniFormat)
        self.janela = Janela(self.ajustes)
        self.janela.fica_na_bandeja = lambda: self.bandeja is not None
        self.janela.ao_sair = self.encerrar
        QLocalServer.removeServer(sessao.endereco())
        self.servidor = QLocalServer(self)
        self.servidor.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.servidor.newConnection.connect(self._receber)
        self.servidor.listen(sessao.endereco())
        self.situacao.connect(self._pintar)
        self.parou.connect(app.quit)
        threading.Thread(target=self._vigiar, daemon=True).start()

    def _receber(self):
        while c := self.servidor.nextPendingConnection():
            def ler(c=c):
                if not c.canReadLine():
                    return
                try:
                    mensagem, passe = json.loads(bytes(c.readLine().data()))
                except (ValueError, TypeError):
                    return c.close()
                c.write(b"ok")
                c.disconnectFromServer()
                if mensagem == "abrir":
                    if passe:
                        os.environ["XDG_ACTIVATION_TOKEN"] = str(passe)
                    self.janela.mostrar()
                elif mensagem == "sair":  # atualização: o programa vai ser trocado
                    self.janela.fechar(self.fechar_tudo)
            c.readyRead.connect(ler)
            c.disconnected.connect(c.deleteLater)
            ler()

    # --- bandeja ---
    def procurar_bandeja(self, tentativas=45):
        """Cria o ícone quando o painel estiver pronto; sem painel, fechar a janela encerra."""
        def procurar():
            existe = False
            for _ in range(tentativas):
                try:
                    existe = sessao.bandeja_existe()
                except (OSError, subprocess.TimeoutExpired):
                    break
                if existe:
                    break
                time.sleep(1)
            self.situacao.emit("bandeja" if existe else "sem bandeja")
        threading.Thread(target=procurar, daemon=True).start()

    def _criar_bandeja(self):
        self.icones = {"ok": icone("#34c768"), "sem": icone(apagado=True), "parado": icone("#f0525f")}
        menu = QMenu()
        self.linha = menu.addAction("Procurando o celular…")
        self.linha.setEnabled(False)
        menu.addSeparator()
        menu.addAction("Abrir o Deck", self.janela.mostrar)
        menu.addAction("Reiniciar o Deck", self.reiniciar)
        self.inicio = QAction("Mostrar este ícone ao ligar o PC", menu, checkable=True)
        self.inicio.setChecked(sessao.inicio_ligado())
        self.inicio.toggled.connect(self.iniciar_com_pc)
        menu.addAction(self.inicio)
        menu.addSeparator()
        menu.addAction("Sair", lambda: self.janela.fechar(self.fechar_tudo))
        self.menu = menu
        self.bandeja = QSystemTrayIcon(self.icones["sem"], self)
        self.bandeja.setContextMenu(menu)
        self.bandeja.setToolTip(TITULO)
        self.bandeja.activated.connect(lambda motivo: motivo in (
            QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.MiddleClick)
            and self.janela.alternar())
        if self.ultima:
            self._pintar_bandeja()
        self.bandeja.show()
        if not self.ajustes.value("inicio_definido"):  # só na primeira vez; depois vale a escolha do menu
            self.inicio.setChecked(True)
            self.iniciar_com_pc(True)
        elif sessao.inicio_ligado():  # refaz o atalho, caso a pasta do Deck tenha mudado de lugar
            self.iniciar_com_pc(True)

    def iniciar_com_pc(self, ligar):
        try:
            sessao.mudar_inicio(ligar)
            self.ajustes.setValue("inicio_definido", True)
        except OSError as e:
            self.bandeja.showMessage(TITULO, f"Não consegui mudar isso: {e}")

    def _vigiar(self):
        """Pergunta ao Deck, de tempos em tempos, se o celular está conectado."""
        while True:
            try:
                dados = programa.pedir("/api/celular", espera=3)
            except config.Erro:
                dados = {}
            try:
                self.situacao.emit(dados)
            except RuntimeError:
                return  # o programa está encerrando
            time.sleep(4)

    def _pintar(self, dados):
        if dados == "bandeja":
            return self._criar_bandeja()
        if dados == "sem bandeja":
            if not self.janela.isVisible():  # nada na tela e nenhum lugar para o ícone
                self.encerrar()
            return
        modo = dados.get("modo")
        if modo is None:
            estado, texto = "parado", "O Deck está parado"
        elif modo in ("usb", "wifi"):
            estado = "ok" if dados.get("aberto") else "sem"
            meio = "pelo cabo" if modo == "usb" else "por Wi-Fi"
            texto = (f"{dados.get('modelo') or 'Celular'} conectado {meio}" if estado == "ok"
                     else f"{dados.get('modelo') or 'Celular'} {meio}, com a página fechada")
        elif modo == "autorizar":
            estado, texto = "sem", "Autorize o PC na tela do celular"
        else:
            estado, texto = "sem", "Nenhum celular conectado"
        if (estado, texto) != self.ultima:
            self.ultima = (estado, texto)
            if self.bandeja:
                self._pintar_bandeja()
            self.janela.mostrar_situacao({"ok": "#2e9e5b", "sem": "#8a93a1", "parado": "#d64550"}[estado], texto)

    def _pintar_bandeja(self):
        estado, texto = self.ultima
        self.bandeja.setIcon(self.icones[estado])
        self.bandeja.setToolTip(f"{TITULO}\n{texto}")
        self.linha.setText(texto)

    def reiniciar(self):
        threading.Thread(target=programa.ligar_deck, daemon=True).start()

    def fechar_tudo(self):
        """Para também o servidor. Abrir o Deck de novo, ou reiniciar o PC, liga tudo outra vez."""
        self._sumir()
        threading.Thread(target=lambda: (programa.desligar_deck(), self.parou.emit()), daemon=True).start()

    def _sumir(self):
        self.janela.guardar_tamanho()
        self.janela.hide()
        self.servidor.close()
        if self.bandeja:
            self.bandeja.hide()

    def encerrar(self):
        self._sumir()
        QTimer.singleShot(0, self.app.quit)


def main(mostrar=True):
    app = QApplication(["deck"])
    app.setApplicationName("deck")
    app.setApplicationDisplayName(TITULO)
    app.setDesktopFileName("deck-programa")  # liga a janela ao atalho do menu, com nome e ícone
    app.setWindowIcon(QIcon(str(RECURSOS / "deck.svg")))
    app.setQuitOnLastWindowClosed(False)
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, signal.SIG_DFL)
    deck = Aplicativo(app)
    if mostrar:
        deck.janela.mostrar()
    deck.procurar_bandeja()
    codigo = app.exec()
    if sys.stdout:  # no Windows não há terminal
        sys.stdout.flush()
    os._exit(codigo)  # as tarefas de fundo não têm nada a terminar
