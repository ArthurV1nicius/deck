"""O que está sendo editado: telas, peças, seleção e o histórico do Desfazer. Sem nada de Qt."""
import copy
import secrets

from catalogo import Catalogo, chave_acao, mesma, PAINEIS
from config import Erro
from grade import COLUNAS, LINHAS, medida, regra


def quadro_de(b):
    return b["y"] // LINHAS


def quadros(botoes):
    return max((quadro_de(b) + 1 for b in botoes), default=1)


def eh_botao(b):
    return regra(b) is None


def passo(b):
    """De quantos em quantos espaços a peça anda. Só os painéis ficam entre dois botões."""
    return 1 if "painel" in b else 2


def cabe(b):
    largura, altura = medida(b)
    return b["x"] >= 0 and b["y"] >= 0 and b["x"] + largura <= COLUNAS and b["y"] % LINHAS + altura <= LINHAS


def batem(a, b):
    (la, aa), (lb, ab) = medida(a), medida(b)
    return a["x"] < b["x"] + lb and b["x"] < a["x"] + la and a["y"] < b["y"] + ab and b["y"] < a["y"] + aa


def livre(botoes, p):
    return cabe(p) and not any(batem(o, p) for o in botoes)


def lugares(quadro, p):
    return [{**p, "x": x, "y": y + quadro * LINHAS}
            for y in range(0, LINHAS, passo(p)) for x in range(0, COLUNAS, passo(p))]


def tamanhos(b, largura=None, altura=None):
    """A peça em todos os tamanhos possíveis, do pedido até o menor."""
    r = regra(b)
    if not r:
        return [b]
    lista = [{**b, "w": w, "h": h} for h in range(altura or r[3], r[1] - 1, -passo(b))
             for w in range(largura or r[2], r[0] - 1, -passo(b))]
    return sorted(lista, key=lambda t: -t["w"] * t["h"])


def primeiro_livre(botoes, b):
    for q in range(quadros(botoes)):
        for p in lugares(q, b):
            if livre(botoes, p):
                return p
    return None


def encaixar(botoes, b, nova):
    """Troca a peça b (None, se for nova) por nova; o que estiver embaixo sai da frente.
    Devolve a lista nova, ou None se não couber."""
    if not cabe(nova):
        return None
    lista = [nova if o is b else o for o in botoes] if b else [*botoes, nova]
    outros = [o for o in botoes if o is not b]
    saem = [o for o in outros if batem(o, nova)]
    if not saem:
        return lista
    trocas = {}  # id da peça: peça na posição nova
    final = lambda: [trocas.get(id(o), o) for o in lista]
    # Painel andando para o lado: os botões das mesmas linhas deslizam e mantêm a ordem.
    if (b and not eh_botao(nova) and all(map(eh_botao, saem)) and b["y"] == nova["y"]
            and medida(b)[1] == medida(nova)[1]):
        fixos, deu = [o for o in outros if not eh_botao(o)], True
        for y in range(nova["y"] - nova["y"] % 2, nova["y"] + medida(nova)[1], 2):
            vagas = lambda p: [x for x in range(0, COLUNAS, 2)
                               if not any(batem(o, {"x": x, "y": y}) for o in (p, *fixos))]
            novas = vagas(nova)
            linha = [next((o for o in outros if eh_botao(o) and (o["x"], o["y"]) == (x, y)), None) for x in vagas(b)]
            if len(linha) > len(novas):
                linha = [o for o in linha if o]
            if len(linha) > len(novas):
                deu = False
                break
            trocas.update({id(o): {**o, "x": x} for o, x in zip(linha, novas) if o})
        r = final()
        if deu and not any(batem(o, p) for i, o in enumerate(r) for p in r[i + 1:]):
            return r
        trocas.clear()
    # Nos outros casos vai para os espaços livres, primeiro os que a própria peça deixou.
    postos = [o for o in lista if not any(o is s for s in saem)]
    for o in sorted(saem, key=lambda o: -medida(o)[0] * medida(o)[1]):
        opcoes = [p for p in lugares(quadro_de(nova), o) if livre(postos, p)]
        if not opcoes:
            return None
        p = next((p for p in opcoes if b and batem(p, b)), opcoes[0])
        trocas[id(o)] = p
        postos.append(p)
    return final()


def nome_peca(b):
    return PAINEIS[b["painel"]][2] if "painel" in b else "A lista de cenas" if regra(b) else "O botão"


def repetida(botoes, b):
    """Cada tela tem no máximo um painel de cada tipo."""
    return bool(regra(b)) and any(regra(o) and mesma(o, b) for o in botoes)


def sem_espaco(b, tela):
    if eh_botao(b):
        return Erro(f"A tela {tela} está cheia")
    return Erro(f"{nome_peca(b)} precisa de mais espaço livre na tela {tela}. Tire ou diminua alguma peça")


class Documento:
    """avisar(completo): chamada depois de cada mudança; completo=False enquanto se escreve num campo."""

    def __init__(self):
        self.cfg, self.versao = {"paginas": [{"nome": "", "botoes": []}]}, None
        self.salvo = self.cfg
        self.tela, self.sel, self.historico, self.grupo = 0, None, [], ""
        self.catalogo, self.mudando = Catalogo(), False
        self.avisar = lambda completo=True: None

    def abrir(self, cfg, versao):
        self.cfg = cfg
        self.marcar_salvo(versao)
        self.historico, self.sel, self.grupo = [], None, ""
        self.tela = min(self.tela, len(cfg["paginas"]) - 1)
        self.catalogo.paginas = cfg["paginas"]

    def marcar_salvo(self, versao):
        self.versao, self.salvo, self.grupo = versao, copy.deepcopy(self.cfg), ""

    @property
    def pagina(self):
        return self.cfg["paginas"][self.tela]

    @property
    def botao(self):
        return None if self.sel is None else self.pagina["botoes"][self.sel]

    @property
    def sujo(self):
        return self.cfg != self.salvo

    def mudar(self, fazer, grupo=""):
        """Faz uma mudança que o Desfazer volta de uma vez. Se falhar no meio, nada muda.
        grupo: mudanças seguidas no mesmo campo viram um passo só."""
        if self.mudando:  # parte de uma mudança maior, que já cuida do resto
            return fazer()
        antes, tela, sel = copy.deepcopy(self.cfg), self.tela, self.sel
        self.mudando = True
        try:
            fazer()
        except Exception:
            self._voltar(antes, tela, sel)
            raise
        finally:
            self.mudando = False
        if self.cfg != antes:
            if not grupo or grupo != self.grupo:
                self.historico = [*self.historico[-199:], (antes, tela, sel)]
            self.grupo = grupo
        self.avisar(not grupo)

    def _voltar(self, cfg, tela, sel):
        self.cfg = cfg
        self.catalogo.paginas = cfg["paginas"]
        self.tela = min(tela, len(cfg["paginas"]) - 1)
        self.sel = sel if sel is not None and sel < len(self.pagina["botoes"]) else None

    def desfazer(self):
        if self.historico:
            self._voltar(*self.historico.pop())
            self.grupo = ""
            self.avisar()

    def selecionar(self, tela, sel=None):
        self.tela, self.sel, self.grupo = tela, sel, ""
        self.avisar()

    # --- peças ---
    def trocar(self, i, nova):
        """Muda a posição ou o tamanho de uma peça."""
        botoes = self.pagina["botoes"]
        lista = encaixar(botoes, botoes[i], nova)
        if not lista:
            raise Erro("Não há espaço para esta mudança. Libere um pouco da tela")

        def fazer():
            self.pagina["botoes"], self.sel = lista, i
        self.mudar(fazer)

    def por_nova(self, b, onde, tirar=None):
        """Põe uma peça no espaço clicado sem tirar nada do lugar, no maior tamanho que couber ali."""
        botoes = [o for o in self.pagina["botoes"] if o is not tirar]
        todos, lugar = tamanhos(b), {"x": onde["x"], "y": onde["y"]}
        nova = None
        for t in todos:
            opcoes = [{**t, **lugar}] + [p for p in lugares(quadro_de(onde), t) if batem(p, lugar)]
            if nova := next((p for p in opcoes if livre(botoes, p)), None):
                break
        nova = nova or next(filter(None, (primeiro_livre(botoes, t) for t in todos)), None)
        if not nova:
            raise sem_espaco(b, self.pagina["nome"])

        def fazer():
            self.pagina["botoes"], self.sel = [*botoes, nova], len(botoes)
        self.mudar(fazer)

    def levar(self, i, tela):
        """Passa uma peça para outra tela, no maior tamanho que couber lá."""
        b, destino = self.pagina["botoes"][i], self.cfg["paginas"][tela]
        if tela == self.tela:
            return
        if repetida(destino["botoes"], b):
            raise Erro(f"{nome_peca(b)} já está na tela {destino['nome']}")
        nova = next(filter(None, (primeiro_livre(destino["botoes"], t) for t in tamanhos(b, *medida(b)))), None)
        if not nova:
            raise sem_espaco(b, destino["nome"])

        def fazer():
            self.pagina["botoes"].pop(i)
            destino["botoes"].append(nova)
            self.tela, self.sel = tela, len(destino["botoes"]) - 1
        self.mudar(fazer)

    def remover(self):
        def fazer():
            self.pagina["botoes"].pop(self.sel)
            self.sel = None
        self.mudar(fazer)

    def com_acao(self, b, acao, imagem_do_app=lambda ident: ""):
        """Botão b com outra ação. Nome, ícone e cor acompanham, se não foram escolhidos à mão."""
        if "painel" in acao:
            return self.com_cidade(dict(acao))
        if acao.get("obs") == "cenas":
            return {"nome": "Cenas", **acao}
        antes = self.catalogo.sugestao(b) if chave_acao(b) else {"nome": "", "icone": "", "cor": ""}
        k = chave_acao(b)
        nova = {c: v for c, v in b.items() if c not in (k, "modo", "programa", "fonte", "repetir", "segurar")}
        nova.update(acao)
        s = self.catalogo.sugestao(nova)
        if s["nome"] and nova.get("nome", "") in ("", antes["nome"]):
            nova["nome"] = s["nome"]
        icone = nova.get("icone", "")
        if icone in ("", antes["icone"]) or (antes.get("app") and icone.startswith("img:")):
            nova["icone"] = s["icone"] or (s.get("app") and imagem_do_app(s["app"]["id"])) or "abrir"
        if nova.get("cor", "") == antes["cor"]:
            nova.pop("cor", None)
            if s["cor"]:
                nova["cor"] = s["cor"]
        return nova

    def com_cidade(self, b):
        """Um painel de clima novo já vem com a cidade escolhida em outro."""
        if b.get("painel") == "clima" and "cidade" not in b:
            for o in (o for p in self.cfg["paginas"] for o in p["botoes"]):
                if "cidade" in o:
                    return {**b, "cidade": dict(o["cidade"])}
        return b

    # --- telas ---
    def nome_livre(self, base):
        nomes, n = {p["nome"] for p in self.cfg["paginas"]}, 1
        while (nome := base if n == 1 else f"{base} {n}") in nomes:
            n += 1
        return nome

    def nova_tela(self, modelo):
        p = {k: copy.deepcopy(v) for k, v in modelo.items() if k not in ("texto", "titulo")}
        p["nome"] = self.nome_livre(modelo["nome"])
        # Cada programa abre uma tela só: se outra já é dele, continua sendo.
        usados = {x for q in self.cfg["paginas"] for x in q.get("programas", [])}
        p["programas"] = [x for x in p.get("programas", []) if x not in usados]
        if not p["programas"]:
            del p["programas"]
        p["botoes"] = [self.com_cidade(b) for b in p["botoes"]]

        def fazer():
            self.cfg["paginas"].append(p)
            self.tela, self.sel = len(self.cfg["paginas"]) - 1, None
        self.mudar(fazer)

    def mover_tela(self, de, para):
        def fazer():
            paginas, atual = self.cfg["paginas"], self.pagina
            paginas.insert(para, paginas.pop(de))
            self.tela = next(i for i, p in enumerate(paginas) if p is atual)
        self.mudar(fazer)

    def renomear_tela(self, nome):
        def fazer():
            p = self.pagina
            for b in (b for q in self.cfg["paginas"] for b in q["botoes"]):
                if p.get("id") and b.get("tela") == p["id"] and b.get("nome") == p["nome"]:
                    b["nome"] = nome  # o botão que abre a tela tinha o nome dela
            p["nome"] = nome
        self.mudar(fazer, f"tela{self.tela}")

    def abrem(self, ident):
        """Quantos botões de outras telas abrem esta."""
        return ident and sum(
            b.get("tela") == ident or any(x.get("tela") == ident for x in b.get("passos", []))
            for p in self.cfg["paginas"] if p.get("id") != ident for b in p["botoes"]) or 0

    def pode_sair(self, p):
        """Sempre precisa sobrar uma tela que apareça ao deslizar."""
        return bool(p.get("pasta")) or sum(not q.get("pasta") for q in self.cfg["paginas"]) > 1

    def apagar_tela(self):
        ident = self.pagina.get("id")

        def fazer():
            for q in self.cfg["paginas"] if ident else []:
                fica = []
                for b in q["botoes"]:
                    if "passos" in b:
                        passos = [x for x in b["passos"] if x.get("tela") != ident]
                        if not passos and b["passos"]:
                            continue
                        b = {**b, "passos": passos}
                    if b.get("tela") != ident:
                        fica.append(b)
                q["botoes"] = fica
            self.cfg["paginas"].pop(self.tela)
            self.tela, self.sel = max(0, self.tela - 1), None
        self.mudar(fazer)

    def tela_para_abrir(self, p):
        """Identificação da tela p, criada na hora se faltar; p=None cria uma pasta. Use dentro de mudar()."""
        if p is None:
            p = {"nome": self.nome_livre("Pasta"), "pasta": True, "botoes": []}
            self.cfg["paginas"].append(p)
        return p.setdefault("id", secrets.token_hex(4))
