"""O editor dos botões, que abre em uma aba do navegador: servidor que só o próprio PC acessa.

Quem edita botões pode criar um que rode qualquer comando. Por isso ele usa outra
porta (que o cabo USB não leva ao celular), só em 127.0.0.1, e outra chave.
"""
import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import atualizar
import celulares
import clima
import conexao
import config
import foco
import grade
import jogos
import navegadores
import sequencia
from acoes_comum import TECLAS, validar_acao
from config import BLOQUEAR, RAIZ, RECURSOS, WINDOWS, Erro
from config import PORTA_PROGRAMA as PORTA
from obs_ws import ErroOBS
from plataforma import acoes, sessao, sistema, som

LIMITE = 5_000_000
link_wifi = None
EDITOR = RECURSOS / "editor"
# Arquivos da página, que não têm nada do usuário. Tudo o mais pede a chave.
PAGINA = {"/": (EDITOR / "index.html", "text/html"), "/estilo.css": (EDITOR / "estilo.css", "text/css"),
          **{f"/{n}.js": (EDITOR / f"{n}.js", "text/javascript") for n in
             ("catalogo", "documento", "desenho", "dialogos", "arquivo", "editor")},
          "/icones.js": (RECURSOS / "icones.js", "text/javascript"),
          "/logos.json": (RECURSOS / "logos.json", "application/json"),
          "/deck.svg": (RECURSOS / "deck.svg", "image/svg+xml")}
# O navegador só roda o que vem daqui, e nenhum site consegue pôr o editor dentro dele.
PROTECAO = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
IMAGENS = {".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg"}
VALE = 60  # segundos para o navegador usar o código de entrada
_codigos = {}  # {código: até quando vale}
_trava = threading.Lock()


def novo_codigo():
    """Código que o navegador troca pela chave, uma vez só. O endereço aberto aparece para os outros
    usuários do PC na lista de processos; a chave, não."""
    codigo, agora = secrets.token_urlsafe(18), time.monotonic()
    with _trava:
        for velho in [c for c, fim in _codigos.items() if fim < agora]:
            del _codigos[velho]
        _codigos[codigo] = agora + VALE
    return codigo


def usar_codigo(codigo):
    with _trava:
        return time.monotonic() < _codigos.pop(str(codigo), 0)


def responder(h, codigo, corpo, tipo="application/json", **cabecalhos):
    if not isinstance(corpo, bytes):
        corpo = json.dumps(corpo, ensure_ascii=False).encode()
    h.send_response(codigo)
    h.send_header("Content-Type", tipo if tipo.startswith(("image/", "application/x-x")) else tipo + "; charset=utf-8")
    h.send_header("Content-Length", str(len(corpo)))
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Content-Type-Options", "nosniff")
    for k, v in cabecalhos.items():
        h.send_header(k.replace("_", "-"), v)
    h.end_headers()
    h.wfile.write(corpo)


def validar(c):
    """Confere tudo antes de gravar. A mensagem diz qual botão corrigir."""
    if not isinstance(c, dict) or not isinstance(c.get("paginas"), list) or not c["paginas"]:
        raise Erro("O deck precisa de pelo menos uma tela")
    try:
        json.dumps(c, ensure_ascii=False).encode()
    except UnicodeEncodeError:  # metade de um emoji, por exemplo: não dá para gravar
        raise Erro("Há um caractere inválido em um dos textos") from None
    if not isinstance(c.get("perfil_brave", ""), str):
        raise Erro("Perfil do Brave inválido")
    if "navegador" in c:
        navegadores.validar(c["navegador"])
    for p in c["paginas"]:
        if not isinstance(p, dict) or not isinstance(p.get("botoes"), list):
            raise Erro("Tela inválida")
        nome = p.get("nome")
        if not isinstance(nome, str) or not nome.strip() or len(nome) > 40:
            raise Erro("Toda tela precisa de um nome de até 40 letras")
        if p.get("tipo", "") not in ("", "spotify", "obs", "som", "sistema") or len(p["botoes"]) > 150:
            raise Erro(f"Tela {nome}: inválida")
        if type(p.get("pasta", False)) is not bool or not re.fullmatch(r"[a-z0-9]{0,20}", str(p.get("id", ""))):
            raise Erro(f"Tela {nome}: inválida")
        programas = p.get("programas", [])
        if (not isinstance(programas, list) or len(programas) > 30
                or not all(isinstance(x, str) and 0 < len(x) < 200 for x in programas)):
            raise Erro(f"Tela {nome}: lista de programas inválida")
        for b in p["botoes"]:
            if b is None:
                continue
            if not isinstance(b, dict):
                raise Erro(f"Tela {nome}: botão inválido")
            try:
                if not isinstance(b.get("nome", ""), str) or len(b.get("nome", "")) > 60:
                    raise Erro("nome inválido")
                if not isinstance(b.get("icone", ""), str) or len(b.get("icone", "")) > 80:
                    raise Erro("ícone inválido")
                if "cor" in b and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(b["cor"])):
                    raise Erro("cor inválida")
                validar_acao(b)
            except Erro as e:
                raise Erro(f'Botão "{b.get("nome") or "sem nome"}" da tela {nome}: {e}')
    grade.converter(c)  # janela aberta desde antes da atualização, ou espaços vazios
    if all(p.get("pasta") for p in c["paginas"]):
        raise Erro("Pelo menos uma tela não pode ser pasta")
    telas = {p.get("id") for p in c["paginas"]}
    for p in c["paginas"]:
        for b in p["botoes"]:
            for a in (b, *b.get("passos", [])):
                if "tela" in a and a["tela"] not in telas:
                    raise Erro(f'Botão "{b.get("nome") or "sem nome"}" da tela {p["nome"]}: a tela que ele abre não existe')
        try:
            grade.conferir(p["botoes"])
        except Erro as e:
            raise Erro(f"Tela {p['nome']}: {e}")


def modelos():
    """Telas prontas para "Nova tela". Sem placa de vídeo que dê para ler, usam o de temperatura."""
    paginas = json.loads((RECURSOS / "modelos.json").read_text(encoding="utf-8"))["paginas"]
    if not sistema.tem_video():
        for b in (b for p in paginas for b in p["botoes"] if b.get("painel") == "video"):
            b["painel"] = "temperatura"
    return paginas


def guardar_icone(dados):
    """Guarda uma imagem PNG pequena e devolve o nome para usar em "icone"."""
    if not dados.startswith(b"\x89PNG\r\n\x1a\n") or len(dados) > 400_000:
        raise Erro("Imagem inválida")
    nome = hashlib.sha256(dados).hexdigest()[:16] + ".png"
    (config.ICONES / nome).write_bytes(dados)
    return f"img:{nome}"


def icone_app(app):
    """(imagem, tipo) do ícone de um aplicativo instalado."""
    arq = acoes.achar_icone(app)
    if not arq or Path(arq).suffix not in IMAGENS:
        raise Erro("Não encontrei o ícone deste aplicativo")
    return Path(arq).read_bytes(), IMAGENS[Path(arq).suffix]


def ver_pasta(caminho):
    """O que há em uma pasta, para escolher um arquivo. O navegador não informa onde os arquivos ficam."""
    pasta = Path(os.path.expanduser(caminho or "~"))
    while not pasta.is_dir() and pasta != pasta.parent:
        pasta = pasta.parent
    pasta = pasta.resolve()
    try:
        itens = sorted((i for i in pasta.iterdir() if not i.name.startswith(".")), key=lambda i: i.name.casefold())
    except OSError:
        raise Erro("Não consegui abrir esta pasta") from None
    lista = lambda pastas: [{"nome": i.name, "caminho": str(i)} for i in itens if i.is_dir() == pastas][:2000]
    return {"caminho": str(pasta), "acima": str(pasta.parent) if pasta != pasta.parent else None,
            "discos": [f"{d}:\\" for d in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{d}:\\")] if WINDOWS else [],
            "pastas": lista(True), "arquivos": lista(False)}


def qr_wifi(link):
    if not link:
        return None
    if not shutil.which("qrencode"):
        try:
            import segno  # vem no instalador do Windows
        except ImportError:
            return None
        saida = io.BytesIO()
        segno.make(link, micro=False).save(saida, kind="svg", border=2, scale=4, light="#ffffff")
        return saida.getvalue().decode()
    r = subprocess.run(["qrencode", "-t", "SVG", "-m", "2", "-o", "-", link],
                       capture_output=True, text=True, timeout=5)
    return r.stdout if r.returncode == 0 else None


class Servidor(ThreadingHTTPServer):
    # No Windows, reaproveitar o endereço deixaria dois Decks abertos na mesma porta.
    allow_reuse_address = sys.platform != "win32"
    # As páginas pedem vários arquivos de uma vez. Com a fila padrão, de 5, o Windows recusava alguns, e a página
    # abria pela metade.
    request_queue_size = 128


class Programa(BaseHTTPRequestHandler):
    timeout = 30

    def responder(self, codigo, corpo, tipo="application/json", **k):
        responder(self, codigo, corpo, tipo, **k)

    def local(self):
        """Barra sites que tentem chegar aqui usando outro nome de endereço."""
        if self.headers.get("Host") in (f"127.0.0.1:{PORTA}", f"localhost:{PORTA}"):
            return True
        self.responder(403, {"erro": "Endereço não permitido"})
        return False

    def autorizado(self):
        if hmac.compare_digest(self.headers.get("X-Token", "").encode(), CHAVE.encode()):
            return True
        self.responder(401, {"erro": "Chave inválida"})
        return False

    def do_GET(self):
        if not self.local():
            return
        url = urlsplit(self.path)
        if url.path in PAGINA:
            arq, tipo = PAGINA[url.path]
            return self.responder(200, arq.read_bytes(), tipo, Content_Security_Policy=PROTECAO)
        if not self.autorizado():
            return
        campo = lambda nome: parse_qs(url.query).get(nome, [""])[0]
        try:
            if url.path == "/api/config":
                dados, versao = config.ler_com_versao()
                navegadores.rotular(dados, acoes.instalados, acoes.navegador_padrao)
                self.responder(200, {
                    "config": dados, "versao": versao, "teclas": list(TECLAS),
                    "apelidos": acoes.apelidos(),
                    "modelos": modelos(), "windows": WINDOWS, "bloquear": BLOQUEAR,
                    # Comando que falta rodar para mostrar os watts do processador, se faltar.
                    "liberar_watts": f"sh '{RAIZ / 'codigo/linux/liberar-watts.sh'}'"
                                     if sistema.situacao_watts() == "bloqueado" else "",
                    "paineis": {**grade.PAINEIS, "cenas": grade.CENAS}})
            elif url.path == "/api/apps":
                self.responder(200, acoes.listar_apps())
            elif url.path == "/api/jogos":
                self.responder(200, jogos.listar())
            elif url.path == "/api/capa-jogo":
                self.responder(200, *jogos.ler_capa(campo("id")))
            elif url.path == "/api/navegadores":
                self.responder(200, navegadores.para_o_editor(acoes.instalados, acoes.navegador_padrao))
            elif url.path == "/api/saidas":
                self.responder(200, som.saidas())
            elif url.path == "/api/cidades":
                self.responder(200, clima.procurar(campo("q")))
            elif url.path == "/api/fontes-obs":
                self.responder(200, acoes.obs.fontes())
            elif url.path == "/api/sons":
                self.responder(200, som.apps())
            elif n := re.fullmatch(r"/api/sequencia/(\d{1,9})", url.path):
                self.responder(200, sequencia.situacao(int(n[1])))
            elif url.path == "/api/icone-app":
                self.responder(200, *icone_app(campo("id")))
            elif re.fullmatch(r"/icone/[0-9a-f]{16}\.png", url.path):
                self.responder(200, (config.ICONES / url.path[7:]).read_bytes(), "image/png")
            elif url.path == "/api/pasta":
                self.responder(200, ver_pasta(campo("caminho")))
            elif url.path == "/api/janelas":
                self.responder(200, list(foco.recentes))
            elif url.path == "/api/versao":
                self.responder(200, atualizar.situacao())
            elif url.path == "/api/celular":
                self.responder(200, {**conexao.situacao(), "celulares": celulares.versao})
            elif url.path == "/api/situacao":
                link = link_wifi()
                instalar = link.split("#")[0] + "certificado" if link and link.startswith("https:") else None
                self.responder(200, {**acoes.diagnostico(), "link": link, "qr": qr_wifi(link),
                                     "inicio": sessao.inicio_ligado(), "celulares": celulares.listar(),
                                     "certificado": instalar and {"link": instalar, "qr": qr_wifi(instalar)}})
            else:
                self.responder(404, {"erro": "Não encontrado"})
        except (Erro, ErroOBS, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e:
            self.responder(500, {"erro": str(e)})

    def do_POST(self):
        if not self.local():
            return
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= LIMITE:
                raise ValueError
            corpo = json.loads(self.rfile.read(tamanho))
            if not isinstance(corpo, dict):
                raise ValueError
        except ValueError:
            return self.responder(400, {"erro": "Pedido inválido"})
        if self.path == "/api/entrar" and "codigo" in corpo:
            if usar_codigo(corpo["codigo"]):
                return self.responder(200, {"chave": CHAVE})
            return self.responder(401, {"erro": "Este endereço já foi usado. Abra o Deck pelo menu de aplicativos"})
        if not self.autorizado():
            return
        try:
            if self.path == "/api/entrar":
                self.responder(200, {"codigo": novo_codigo()})
            elif self.path == "/api/config":
                validar(corpo.get("config"))
                versao = config.salvar(corpo["config"], corpo.get("versao"))
                if versao is None:
                    return self.responder(409, {"erro": "Os botões foram mudados fora desta aba"})
                self.responder(200, {"versao": versao})
            elif self.path == "/api/conferir":  # telas de um arquivo, que só entram quando a pessoa salvar
                validar(corpo.get("config"))
                self.responder(200, {"config": corpo["config"]})
            elif self.path == "/api/testar":
                b = corpo.get("botao")
                if not isinstance(b, dict):
                    raise Erro("Botão inválido")
                validar_acao(b)
                passos = b.get("passos", [])
                if (b.get("obs") in ("live", "gravar", "cenas") or "painel" in b or "tela" in b
                        or any(p.get("obs") in ("live", "gravar") for p in passos)):
                    raise Erro("Este botão só pode ser usado pelo celular")
                if passos:
                    return self.responder(200, {"sequencia": sequencia.iniciar(b, "teste")})
                self.responder(200, acoes.apertar(b))
            elif self.path == "/api/icone":
                self.responder(200, {"icone": guardar_icone(base64.b64decode(str(corpo.get("png", ""))))})
            elif self.path == "/api/inicio":
                sessao.mudar_inicio(bool(corpo.get("ligar")))
                self.responder(200, {"ligado": sessao.inicio_ligado()})
            elif self.path == "/api/remover-celular":
                celulares.remover(str(corpo.get("id", "")))
                self.responder(200, {"ok": True})
            elif self.path == "/api/resolver":
                acoes.resolver(corpo.get("qual"))
                self.responder(200, {"ok": True})
            elif self.path == "/api/procurar-versao":
                self.responder(200, atualizar.procurar(corpo.get("agora") is True))
            elif self.path == "/api/avisar-versao":
                atualizar.mudar_aviso(corpo.get("ligar"))
                self.responder(200, atualizar.situacao())
            elif self.path == "/api/atualizar":
                atualizar.atualizar(corpo.get("para"))
                self.responder(200, {"ok": True})
            elif self.path == "/api/encerrar":
                self.responder(200, {"ok": True})
                threading.Timer(0.2, _sair).start()
            else:
                self.responder(404, {"erro": "Não encontrado"})
        except (Erro, ErroOBS, OSError, ValueError) as e:
            self.responder(400, {"erro": str(e)})

    def log_message(self, *a):
        pass


def _sair():
    sessao.depois_de_parar()
    os.kill(os.getpid(), signal.SIGTERM)


def iniciar(link):
    """Liga o servidor do programa junto com o deck."""
    global CHAVE, link_wifi
    CHAVE, link_wifi = config.segredo(".chave-programa"), link
    atualizar.instalada()  # lê agora: depois, os arquivos da pasta podem ser de outra versão
    try:
        servidor = Servidor(("127.0.0.1", PORTA), Programa)
    except OSError as e:
        print(f"O editor dos botões não abriu: {e}", flush=True)
        return
    threading.Thread(target=servidor.serve_forever, daemon=True).start()


def pedir(url, corpo=None, espera=8):
    """Usado por outro processo para falar com o Deck aberto. Os erros já vêm com mensagem para a tela."""
    pedido = Request(f"http://127.0.0.1:{PORTA}{url}", data=None if corpo is None else json.dumps(corpo).encode(),
                     headers={"X-Token": config.segredo(".chave-programa")})
    try:
        with urlopen(pedido, timeout=espera) as r:
            return json.load(r)
    except HTTPError as e:
        try:
            erro = Erro(json.load(e)["erro"])
        except (ValueError, KeyError):
            erro = Erro("O Deck não entendeu o pedido")
        erro.codigo = e.code
        raise erro from None
    except (OSError, ValueError, HTTPException):
        raise Erro("O Deck está parado. Ele precisa estar ligado para continuar") from None


def ligar_deck():
    desligar_deck()  # se estiver aberto, a porta precisa ficar livre
    sessao.iniciar_servidor()


def reiniciar(servico, opcoes):
    """Liga de novo depois de uma atualização, do mesmo jeito que estava ligado."""
    if servico:
        return sessao.reinstalar(*opcoes)
    desligar_deck()
    sessao.iniciar_avulso(*opcoes)


def desligar_deck():
    """Para o servidor; o celular fica sem resposta até o Deck ser aberto de novo."""
    sessao.parar_servico()
    if not (config.DADOS / ".chave-programa").exists():
        return sessao.depois_de_parar()  # nunca foi usado: não há o que desligar nem pasta para a chave
    try:  # aberto sem o serviço, ou o serviço não parou
        pedir("/api/encerrar", {"x": 1})
        for _ in range(25):  # espera ele sair de verdade
            time.sleep(0.2)
            pedir("/api/celular", espera=1)
    except Erro:
        pass
    sessao.depois_de_parar()


def ligar_se_parado():
    """Usado pelo Windows ao ligar o PC."""
    try:
        pedir("/api/celular", espera=2)
    except Erro as e:
        if not hasattr(e, "codigo"):
            sessao.iniciar_servidor()


def endereco():
    """Endereço do editor, que vale para uma entrada só. Liga o Deck antes se ele estiver parado."""
    for tentativa in range(20):
        try:
            return f"http://127.0.0.1:{PORTA}/#{pedir('/api/entrar', {})['codigo']}"
        except Erro as e:
            # 401 e 404: aberto desde antes de a chave mudar ou de o Deck ser atualizado.
            if getattr(e, "codigo", 0) not in (0, 401, 404):
                raise
            if tentativa == 0:
                ligar_deck()
            time.sleep(0.5)
    raise Erro(f"O Deck não respondeu. {sessao.VER_ERRO}")


def abrir():
    """Abre o editor em uma aba do navegador."""
    try:
        link = endereco()
    except Erro as e:
        sessao.avisar(str(e))
        sys.exit(str(e))
    sessao.preparar_inicio()
    if not webbrowser.open(link):
        sessao.avisar(f"Não consegui abrir o navegador. Abra este endereço nele: {link}")
