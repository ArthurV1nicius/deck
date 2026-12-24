"""Janelas de escolha do programa: ação, fonte do OBS, ícone, programa e modelo de tela."""
import threading

import shiboken6
from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QToolButton, QVBoxLayout, QWidget)

import catalogo
import desenho
import programa
from acoes_comum import TECLAS
from config import Erro
from documento import repetida
from plataforma import WINDOWS, acoes

VALOR = Qt.ItemDataRole.UserRole


class _Tarefa(QObject):
    pronta = Signal(object, object)
    vivas = set()

    def __init__(self, dono, fazer, certo, errado):
        super().__init__()
        self.dono, self.certo, self.errado = dono, certo, errado
        self.vivas.add(self)
        self.pronta.connect(self._entregar)
        threading.Thread(target=self._rodar, args=(fazer,), daemon=True).start()

    def _rodar(self, fazer):
        try:
            resultado = fazer(), None
        except (Erro, OSError, ValueError, KeyError) as e:
            resultado = None, e
        try:
            self.pronta.emit(*resultado)
        except RuntimeError:
            pass  # o programa fechou enquanto isso

    def _entregar(self, valor, erro):
        self.vivas.discard(self)
        if shiboken6.isValid(self.dono):
            if erro is None:
                self.certo(valor)
            elif self.errado:
                self.errado(str(erro))


def em_segundo_plano(dono, fazer, certo, errado=None):
    """Roda fazer() sem travar a janela e entrega o resultado, se dono ainda existir."""
    _Tarefa(dono, fazer, certo, errado)


class IconesApps(QObject):
    """Ícones dos aplicativos instalados, procurados aos poucos."""
    chegou = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.prontos, self.pedidos = {}, set()
        self.chegou.connect(lambda i, arq: self.prontos.__setitem__(i, QIcon(arq)))

    def buscar(self, idents):
        novos = [i for i in idents if i not in self.pedidos]
        self.pedidos.update(novos)

        def procurar():
            for i in novos:
                arq = acoes.achar_icone(i)
                try:
                    self.chegou.emit(i, str(arq or ""))
                except RuntimeError:
                    return
        if novos:
            threading.Thread(target=procurar, daemon=True).start()


def nota(texto, alerta=False):
    r = QLabel(texto)
    r.setWordWrap(True)
    r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    f = r.font()
    f.setPointSizeF(f.pointSizeF() * .92)
    r.setFont(f)
    if alerta:
        r.setStyleSheet("color:#c98500")
    else:
        r.setForegroundRole(r.palette().ColorRole.PlaceholderText)
    return r


class Lista(QListWidget):
    """Lista de escolha: guarda um valor em cada linha e pode ter títulos de grupo."""

    def __init__(self, ao_escolher, ao_confirmar, icones=24):
        super().__init__()
        self.setIconSize(QSize(icones, icones))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.currentItemChanged.connect(lambda i, _: i and ao_escolher(i.data(VALOR)))
        self.itemActivated.connect(lambda i: ao_confirmar())

    def titulo(self, texto):
        i = QListWidgetItem(texto)
        i.setFlags(Qt.ItemFlag.NoItemFlags)
        f = i.font()
        f.setBold(True)
        i.setFont(f)
        self.addItem(i)

    def linha(self, texto, valor, icone=None, detalhe="", marcada=False):
        i = QListWidgetItem(f"{texto}\n{detalhe}" if detalhe else texto)
        i.setData(VALOR, valor)
        i.setToolTip(detalhe)
        if icone:
            i.setIcon(icone)
        self.addItem(i)
        if marcada:
            self.setCurrentItem(i)
        return i

    def aviso(self, texto):
        i = QListWidgetItem(texto)
        i.setFlags(Qt.ItemFlag.NoItemFlags)
        self.setWordWrap(True)
        self.addItem(i)


class Escolha(QDialog):
    """Categorias à esquerda, opções à direita. exec() devolve verdadeiro, e a escolha fica em valor."""

    def __init__(self, dono, titulo, categorias, atual):
        super().__init__(dono)
        self.setWindowTitle(titulo)
        self.resize(760, 560)
        self.dono, self.valor, self.rodada = dono, None, 0
        self.categorias = QListWidget()
        self.categorias.setFixedWidth(210)
        self.categorias.setIconSize(QSize(20, 20))
        for chave, nome, icone in categorias:
            i = QListWidgetItem(desenho.simbolo(icone), nome)
            i.setData(VALOR, chave)
            self.categorias.addItem(i)
        self.lado = QVBoxLayout()
        botoes = QDialogButtonBox()
        self.usar = botoes.addButton("Usar", QDialogButtonBox.ButtonRole.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botoes.accepted.connect(self.confirmar)
        botoes.rejected.connect(self.reject)
        meio, tudo = QHBoxLayout(), QVBoxLayout(self)
        meio.addWidget(self.categorias)
        meio.addLayout(self.lado, 1)
        tudo.addLayout(meio, 1)
        tudo.addWidget(botoes)
        self.categorias.currentItemChanged.connect(lambda i, _: self._trocar(i.data(VALOR)))
        self.categorias.setCurrentRow(next((n for n, c in enumerate(categorias) if c[0] == atual), 0))

    def _trocar(self, chave):
        self.rodada += 1  # respostas atrasadas da categoria anterior são ignoradas
        self.escolher(None)
        while self.lado.count():
            self.lado.takeAt(0).widget().deleteLater()
        self.mostrar(chave)

    def mostrar(self, chave):
        raise NotImplementedError

    def escolher(self, valor):
        self.valor = valor
        self.usar.setEnabled(valor is not None)

    def por(self, *widgets, sobra=True):
        for w in widgets:
            self.lado.addWidget(w, 1 if isinstance(w, (QListWidget, QScrollArea)) else 0)
        if sobra and not any(isinstance(w, QListWidget) for w in widgets):
            self.lado.addWidget(QWidget(), 1)

    def lista(self, icones=24):
        return Lista(self.escolher, self.confirmar, icones)

    def buscar(self, fazer, certo, lista):
        """Preenche a lista com o resultado de fazer(), se a pessoa não mudou de categoria."""
        rodada = self.rodada

        def se_for_a_vez(entregar):
            return lambda x: rodada == self.rodada and entregar(x)
        em_segundo_plano(self, fazer, se_for_a_vez(certo), se_for_a_vez(lista.aviso))

    def confirmar(self):
        if self.valor is not None:
            self.accept()

    def lista_de_apps(self, valor, atual=None, so_com_icone=False):
        """Busca e lista dos aplicativos instalados. valor(app) é o que fica escolhido."""
        cat, busca, lista = self.dono.cat, QLineEdit(), self.lista(28)
        busca.setPlaceholderText("Buscar nos aplicativos instalados")
        busca.setClearButtonEnabled(True)
        icones, por_id, vazio = self.dono.icones_apps, {}, desenho.simbolo("janelas")

        def ver():
            q = catalogo.norma(busca.text())
            lista.clear()
            por_id.clear()
            self.escolher(None)
            for a in cat.apps:
                if q in catalogo.norma(a["nome"] + a["detalhe"]) and (a["icone"] or not so_com_icone):
                    por_id[a["id"]] = lista.linha(a["nome"], valor(a), icones.prontos.get(a["id"]) or vazio, a["detalhe"],
                                                  bool(atual) and a["id"] == atual)
            if not por_id:
                lista.aviso("Nenhum aplicativo com esse nome." if cat.apps else "Procurando aplicativos…")

        def chegou(ident, _):
            if shiboken6.isValid(lista) and ident in por_id:
                if not icones.prontos[ident].isNull():
                    por_id[ident].setIcon(icones.prontos[ident])
        icones.chegou.connect(chegou)

        def prontos(apps):
            cat.apps = apps
            ver()
            icones.buscar([a["id"] for a in apps if a["icone"]])
        busca.textChanged.connect(ver)
        self.por(busca, lista)
        prontos(cat.apps) if cat.apps else (ver(), self.buscar(acoes.listar_apps, prontos, lista))
        QTimer.singleShot(0, busca, busca.setFocus)


class EscolherAcao(Escolha):
    """b: botão atual ({} se for novo). em_sequencia: para dentro de "Várias ações"."""

    def __init__(self, dono, b, em_sequencia=False):
        self.b, self.em_sequencia, self.nome = b, em_sequencia, None
        self.k = catalogo.chave_acao(b)
        atual = catalogo.da_lista(b)[0] or ("som" if self.k in ("saida", "som_app") else self.k)
        categorias = [c for c in catalogo.CATEGORIAS if not em_sequencia or c[0] not in ("painel", "passos")]
        super().__init__(dono, "Escolher ação", categorias,
                         atual if atual in [c[0] for c in categorias] else "app")

    def mostrar(self, c):
        if c in catalogo.LISTAS:
            return self._prontas(c)
        getattr(self, f"_{c}")()

    def _prontas(self, c):
        lista, cat, grupo = self.lista(), self.dono.cat, ""
        botoes = self.dono.doc.pagina["botoes"]
        pode = lambda a: self.em_sequencia or catalogo.mesma(self.b, a) or not repetida(botoes, a)
        opcoes = [o for o in (catalogo.EM_SEQUENCIA if self.em_sequencia else catalogo.LISTAS)[c] if pode(o["acao"])]
        for o in opcoes:
            if o["grupo"] != grupo:
                grupo = o["grupo"]
                lista.titulo(grupo)
            lista.linha(o["nome"], o["acao"], desenho.simbolo(o["icone"]), marcada=catalogo.mesma(self.b, o["acao"]))
        self.por(lista)
        if c == "painel":
            if not opcoes:
                lista.aviso("Todos os painéis já estão nesta tela.")

            def volumes(sons):
                cat.sons = sons
                acoes_som = [(s, {"painel": "volume", "alvo": s["id"], "nome": s["nome"]}) for s in sons]
                if acoes_som := [x for x in acoes_som if pode(x[1])]:
                    lista.titulo("Volume de um programa que está com som agora")
                for s, a in acoes_som:
                    lista.linha(s["nome"], a, desenho.ladrilho(catalogo.logo_de(s["nome"]) or "nota"))
            self.buscar(lambda: programa.pedir("/api/sons"), volumes, lista)
        elif c == "som":
            def mais(dados):
                cat.sons, cat.saidas = dados
                if cat.sons:
                    lista.titulo("Programas que estão com som agora")
                for s in cat.sons:
                    for modo in ("desligar", "ligar") if self.em_sequencia else (None,):
                        a = {"som_app": s["id"], "programa": s["nome"], **({"modo": modo} if modo else {})}
                        lista.linha(cat.descrever(a)[0], a, desenho.ladrilho(catalogo.logo_de(s["nome"]) or "nota"),
                                    marcada=catalogo.mesma(self.b, a))
                if cat.saidas:
                    lista.titulo("Saídas de som")
                for s in cat.saidas:
                    lista.linha(f"Usar saída: {s['nome']}", {"saida": s["id"]}, desenho.simbolo("saida"),
                                s.get("detalhe", ""), self.b.get("saida") == s["id"])
            self.buscar(lambda: (programa.pedir("/api/sons"), programa.pedir("/api/saidas")), mais, lista)

    def _tela(self):
        lista, doc = self.lista(), self.dono.doc
        for p in doc.cfg["paginas"]:
            if p is not doc.pagina:
                pasta = p.get("pasta")
                lista.linha(p["nome"], {"tela": p}, desenho.simbolo("pasta" if pasta else "cena"),
                            "Pasta" if pasta else "Tela", bool(p.get("id")) and self.b.get("tela") == p["id"])
        lista.linha("Criar uma pasta nova", {"tela": None}, desenho.simbolo("pasta"),
                    "Uma tela escondida, que só abre por este botão")
        self.por(lista)

    def _passos(self):
        self.por(nota("Um botão que faz várias coisas em ordem, com esperas entre elas. Exemplo: abrir o OBS, esperar "
                      "3 segundos, silenciar o Discord e ir para a tela Live. Depois de escolher, monte a lista na "
                      "lateral."))
        primeiro = []
        if self.k == "passos":
            primeiro = self.b["passos"]
        elif self.k and "painel" not in self.b and "obs" not in self.b and self.b.get("volume") not in (
                "mudo", "microfone"):  # a ação que o botão já tinha vira a primeira da lista
            a = {k: self.b[k] for k in (self.k, "modo", "programa") if k in self.b}
            primeiro = [{**a, "nome": self.dono.cat.descrever(a)[0]}]
        self.escolher({"passos": primeiro})

    def _app(self):
        self.lista_de_apps(lambda a: {"app": a["id"]},
                           (self.dono.cat.app(self.b["app"]) or {}).get("id") if self.k == "app" else None)

    def _campo(self, chave, titulo, exemplo, texto, extra=None):
        campo = QLineEdit(self.b[chave] if self.k == chave else "")
        campo.setPlaceholderText(exemplo)

        def mudou():
            v = campo.text().strip()
            if chave == "navegador" and v and ":" not in v.split("/")[0]:
                v = f"https://{v}"
            self.escolher({chave: v} if v or chave == "navegador" else None)
        campo.textChanged.connect(mudou)
        self.por(QLabel(titulo), campo, *([extra(campo)] if extra else []), nota(texto))
        mudou()
        QTimer.singleShot(0, campo, campo.setFocus)

    def _navegador(self):
        self._campo("navegador", "Endereço do site", "https://www.exemplo.com",
                    "Abre no Brave, no perfil escolhido em Conexão. Deixe vazio para abrir só o navegador.")

    def _comando(self):
        self._campo("comando", "Comando", catalogo.EXEMPLO_COMANDO, "Roda no computador como se você digitasse no terminal. "
                    "Só use comandos que você conhece.")

    def _abrir(self):
        def procurar(campo):
            linha, caixa = QWidget(), QHBoxLayout()
            caixa.setContentsMargins(0, 0, 0, 0)
            for nome, escolher in (("Escolher arquivo…", lambda: QFileDialog.getOpenFileName(self)[0]),
                                   ("Escolher pasta…", lambda: QFileDialog.getExistingDirectory(self))):
                b = QPushButton(nome)
                b.clicked.connect(lambda _=0, e=escolher: (v := e()) and campo.setText(v))
                caixa.addWidget(b)
            caixa.addStretch()
            linha.setLayout(caixa)
            return linha
        self._campo("abrir", "Arquivo ou pasta", "~/Documentos", "Use ~ para a sua pasta pessoal.", procurar)

    def _teclas(self):
        self.por(Gravador(self.b.get("teclas", ""), lambda v: self.escolher({"teclas": v} if v else None)))
        self.escolher({"teclas": self.b["teclas"]} if self.k == "teclas" else None)

    def confirmar(self):
        if self.valor is None:
            return
        tipo = self.valor.get("obs")
        if tipo in catalogo.FONTES:
            igual = catalogo.mesma(self.b, self.valor)
            d = EscolherFonte(self, tipo, self.b.get("fonte", "") if igual else "",
                              None if self.em_sequencia else self.b.get("nome", "") if igual else "")
            if not d.exec():
                return
            self.valor, self.nome = {**self.valor, **d.fonte}, d.nome
        self.accept()


class EscolherFonte(QDialog):
    """Qual microfone, som ou câmera do OBS o botão controla. nome=None: não pergunta o nome do botão."""

    def __init__(self, dono, tipo, atual="", nome=""):
        super().__init__(dono)
        pergunta, _, simbolo, self.plural = catalogo.FONTES[tipo]
        self.tipo, self.atual, self.fonte, self.nome = tipo, atual, {}, nome or ""
        self.padrao = next(o for o in catalogo.LISTAS["obs"] if o["acao"].get("obs") == tipo)["sugestao"]
        self.setWindowTitle(pergunta)
        self.resize(460, 420)
        self.simbolo = desenho.simbolo(simbolo)
        self.lista = Lista(self._escolher, self.accept)
        self.aviso = nota("", True)
        self.tentar = QPushButton("Tentar de novo")
        self.tentar.clicked.connect(self.buscar)
        # O nome acompanha a fonte enquanto a pessoa não escrever um.
        self.proprio = bool(nome) and nome not in (self.padrao, atual)
        self.campo = QLineEdit(nome or self._sugerir(atual))
        self.campo.setMaxLength(60)
        self.campo.textEdited.connect(lambda t: setattr(self, "proprio", bool(t.strip())))
        botoes = QDialogButtonBox()
        self.usar = botoes.addButton("Usar", QDialogButtonBox.ButtonRole.AcceptRole)
        botoes.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        tudo = QVBoxLayout(self)
        for w in (self.aviso, self.tentar, self.lista):
            tudo.addWidget(w)
        if nome is not None:
            tudo.addWidget(QLabel("Nome no botão"))
            tudo.addWidget(self.campo)
        tudo.addWidget(botoes)
        self.buscar()

    def _sugerir(self, fonte):
        return catalogo.nome_da_fonte({"fonte": fonte}) or self.padrao

    def _escolher(self, fonte):
        self.fonte = {"fonte": fonte} if fonte else {}
        if not self.proprio:
            self.campo.setText(self._sugerir(fonte))

    def buscar(self):
        self.aviso.setText("Procurando no OBS…")
        self.tentar.hide()
        self.lista.clear()
        em_segundo_plano(self, lambda: programa.pedir("/api/fontes-obs")[self.tipo], self._mostrar,
                         lambda erro: self._mostrar(None, erro))

    def _mostrar(self, fontes, erro=""):
        nomes = [f["nome"] for f in fontes or []]
        if fontes is None:
            texto = f"{erro}. As fontes aparecem aqui com o OBS aberto."
        elif not fontes:
            texto = f"O OBS não tem nenhuma fonte deste tipo. Adicione {self.plural} no OBS primeiro."
        elif self.atual and self.atual not in nomes:
            texto = f'"{self.atual}" não está entre {self.plural} do OBS. Escolha outra fonte.'
        else:
            texto = ""
        self.aviso.setText(texto)
        self.aviso.setVisible(bool(texto))
        self.tentar.setVisible(fontes is None)
        for f in fontes or []:
            self.lista.linha(f["nome"], f["nome"], self.simbolo, f["detalhe"], f["nome"] == self.atual)
        if self.atual and self.atual not in nomes:
            self.lista.linha(self.atual, self.atual, self.simbolo, "Escolhida antes", True)
        self.lista.linha("Automático", "", self.simbolo, "Todas as câmeras da cena" if self.tipo == "camera" else
                         "A primeira que o Deck encontrar", not self.atual)

    def accept(self):
        self.nome = self.campo.text().strip()
        super().accept()


class EscolherIcone(Escolha):
    """valor: função que devolve o nome do ícone."""

    def __init__(self, dono, b):
        self.b = b
        super().__init__(dono, "Escolher ícone", (
            ("logos", "Logos de aplicativos", "abrir"), ("apps", "Instalados no PC", "cena"),
            ("simbolos", "Símbolos", "coracao"), ("emojis", "Emojis", "nota"), ("imagem", "Imagem do PC", "pasta")),
            "logos")
        self.usar.setText("Usar ícone")

    def _galeria(self, largura=92):
        g = self.lista(40)
        g.setViewMode(QListView.ViewMode.IconMode)
        g.setResizeMode(QListView.ResizeMode.Adjust)
        g.setMovement(QListView.Movement.Static)
        g.setGridSize(QSize(largura, 78 if largura > 60 else 56))
        return g

    def _por(self, galeria, nome, texto):
        i = galeria.linha(texto, lambda: nome, desenho.ladrilho(nome), marcada=self.b.get("icone") == nome)
        i.setToolTip(texto)

    def mostrar(self, c):
        if c == "apps":
            def imagem(a):
                def fazer():
                    icone = self.dono.icones_apps.prontos.get(a["id"])
                    if not icone or icone.isNull():
                        raise Erro("Não encontrei o ícone deste aplicativo")
                    return programa.guardar_icone(desenho.imagem_png(icone))
                return fazer
            return self.lista_de_apps(imagem, so_com_icone=True)
        if c == "imagem":
            return self._imagem()
        g = self._galeria(56 if c == "emojis" else 92)
        if c == "logos":
            busca, fim, logos = QLineEdit(), nota(""), catalogo.logos()
            busca.setPlaceholderText(f"Buscar entre {len(logos)} logos")
            busca.setClearButtonEnabled(True)

            def ver():
                q = catalogo.norma(busca.text())
                if q:
                    nomes = {k: catalogo.norma(v[0]) for k, v in logos.items()}
                    ks = sorted((k for k, n in nomes.items() if q in n or q in k),
                                key=lambda k: (not nomes[k].startswith(q), len(nomes[k])))
                    fixos = [k for k in catalogo.logos_proprios()
                             if q in catalogo.norma(catalogo.nome_icone(k)) and k not in ks]
                else:
                    ks, fixos = [k for k in catalogo.POPULARES if k in logos], ["vscode"]
                g.clear()
                self.escolher(None)
                for k in fixos:
                    self._por(g, k, catalogo.nome_icone(k))
                for k in ks[:120]:
                    self._por(g, f"logo:{k}", logos[k][0])
                fim.setText(f"Mostrando 120 de {len(ks)}. Escreva mais do nome para filtrar." if len(ks) > 120 else
                            "Nenhum logo com esse nome. Veja em Instalados no PC ou use uma imagem."
                            if not ks and not fixos else "" if q else
                            "Estes são os mais comuns. Use a busca para ver os outros.")
            busca.textChanged.connect(ver)
            self.por(busca, g, fim)
            ver()
            QTimer.singleShot(0, busca, busca.setFocus)
        elif c == "simbolos":
            for k in catalogo.simbolos():
                self._por(g, k, catalogo.SIMBOLOS.get(k, k))
            self.por(g)
        else:
            campo = QLineEdit()
            campo.setPlaceholderText("Ou escreva um emoji ou até 3 letras")
            campo.setMaxLength(12)

            def mudou(t):
                t = t.strip()
                self.escolher((lambda: t) if t and not t.startswith(("img:", "logo:")) else None)
            campo.textEdited.connect(mudou)
            for e in catalogo.EMOJIS:
                i = g.linha("", lambda e=e: e, desenho.ladrilho(e), marcada=self.b.get("icone") == e)
                i.setToolTip(e)
            self.por(campo, g)

    def _imagem(self):
        abrir, ver = QPushButton("Escolher imagem…"), QLabel()

        def escolher():
            arq = QFileDialog.getOpenFileName(self, "Escolher imagem", "",
                                              "Imagens (*.png *.jpg *.jpeg *.webp *.svg *.gif *.bmp)")[0]
            if not arq:
                return
            pix = QPixmap(arq)
            if pix.isNull():
                self.escolher(None)
                return ver.setText("Não consegui abrir esta imagem.")
            ver.setPixmap(pix.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
            self.escolher(lambda: programa.guardar_icone(desenho.imagem_png(arq)))
        abrir.clicked.connect(escolher)
        self.por(abrir, nota("Imagens quadradas e com fundo transparente ficam melhores."), ver)


class EscolherPrograma(Escolha):
    """Programa que faz o celular abrir uma tela."""

    def __init__(self, dono):
        super().__init__(dono, "Escolher programa", (("usados", "Usados há pouco", "janelas"),
                                                     ("app", "Todos os instalados", "abrir")), "usados")

    def mostrar(self, c):
        if c == "app":
            return self.lista_de_apps(lambda a: a["id"])
        lista, cat, icones = self.lista(28), self.dono.cat, self.dono.icones_apps

        def ver(idents):
            for i in idents:
                a = cat.app(i)
                lista.linha(a["nome"] if a else i, i, (a and icones.prontos.get(a["id"])) or desenho.simbolo("janelas"),
                            i if a else "")
            if not idents:
                lista.aviso("Nenhum ainda. Clique na janela do programa que você quer, volte aqui e abra esta lista "
                            "de novo." + ("" if WINDOWS else " Funciona no KDE e no Hyprland."))
        self.por(lista)
        self.buscar(lambda: programa.pedir("/api/janelas"), ver, lista)


class NovaTela(QDialog):
    def __init__(self, dono, modelos):
        super().__init__(dono)
        self.setWindowTitle("Nova tela")
        self.resize(860, 540)
        self.modelo, grade, dentro, rolagem = None, QGridLayout(), QWidget(), QScrollArea()
        opcoes = [{"nome": "Nova tela", "titulo": "Vazia", "texto": "Comece do zero", "botoes": []}, *modelos]
        for n, m in enumerate(opcoes):
            b = QToolButton()
            b.setAutoRaise(True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setIcon(QIcon(desenho.miniatura(m["botoes"], dono.cat)))
            b.setIconSize(QSize(225, 109))
            b.setText(f"{m.get('titulo') or m['nome']}\n{m['texto']}")
            b.clicked.connect(lambda _=0, m=m: (setattr(self, "modelo", m), self.accept()))
            grade.addWidget(b, n // 3, n % 3)
        grade.setRowStretch(len(opcoes) // 3 + 1, 1)
        dentro.setLayout(grade)
        rolagem.setWidget(dentro)
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.Shape.NoFrame)
        botoes = QDialogButtonBox()
        botoes.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botoes.rejected.connect(self.reject)
        fim, tudo = QHBoxLayout(), QVBoxLayout(self)
        fim.addWidget(nota("Depois você pode mudar tudo."), 1)
        fim.addWidget(botoes)
        tudo.addWidget(rolagem)
        tudo.addLayout(fim)


class _BotaoGravar(QPushButton):
    """Clique e pressione as teclas. Usa a posição física, igual ao que o Deck aciona."""
    gravou = Signal(list)
    gravando = False

    def mousePressEvent(self, e):
        self.gravando = True
        self.setText("Pressione as teclas…")
        self.setFocus()

    def focusOutEvent(self, e):
        self.gravando = False
        self.gravou.emit([])
        super().focusOutEvent(e)

    def event(self, e):
        if self.gravando and e.type() == e.Type.ShortcutOverride:
            e.accept()
            return True
        if self.gravando and e.type() == e.Type.KeyPress:
            t = acoes.tecla_do_codigo(e.nativeScanCode())
            M, m = Qt.KeyboardModifier, e.modifiers()
            if t and t not in catalogo.MODIFICADORES:
                self.gravando = False
                self.gravou.emit([n for n, q in (("ctrl", M.ControlModifier), ("shift", M.ShiftModifier),
                                                 ("alt", M.AltModifier), ("super", M.MetaModifier)) if m & q] + [t])
            return True
        return super().event(e)


class Gravador(QWidget):
    """Atalho de teclado: gravado ao vivo ou montado à mão."""

    def __init__(self, valor, mudou):
        super().__init__()
        self.mudou = mudou
        self.teclas = [t.strip().lower() for t in valor.split("+") if t.strip()]
        self.gravar = _BotaoGravar()
        self.gravar.gravou.connect(lambda t: self._usar(t) if t else self._ver())
        self.mods, linha = {}, QHBoxLayout()
        for m in catalogo.MODIFICADORES:
            b = self.mods[m] = QPushButton(catalogo.nome_tecla(m))
            b.setCheckable(True)
            b.clicked.connect(self._montar)
            linha.addWidget(b)
        self.tecla = QComboBox()
        self.tecla.addItem("Só modificadores", "")
        for t in TECLAS:
            if t not in catalogo.MODIFICADORES:
                self.tecla.addItem(catalogo.nome_tecla(t), t)
        self.tecla.activated.connect(self._montar)
        tudo = QVBoxLayout(self)
        tudo.setContentsMargins(0, 0, 0, 0)
        tudo.addWidget(self.gravar)
        tudo.addWidget(nota("Se o sistema capturar o atalho antes, monte aqui:"))
        tudo.addLayout(linha)
        tudo.addWidget(self.tecla)
        self._ver()

    def _ver(self):
        self.gravar.setText(catalogo.ver_teclas("+".join(self.teclas)) if self.teclas
                            else "Clique e pressione as teclas")
        for m, b in self.mods.items():
            b.setChecked(m in self.teclas)
        resto = [t for t in self.teclas if t not in self.mods]
        self.tecla.setCurrentIndex(max(0, self.tecla.findData(resto[0]) if resto else 0))

    def _montar(self):
        t = self.tecla.currentData()
        self._usar([m for m, b in self.mods.items() if b.isChecked()] + ([t] if t else []))

    def _usar(self, teclas):
        self.teclas = teclas
        self._ver()
        self.mudou("+".join(teclas))


def copiar(texto):
    QApplication.clipboard().setText(texto)
