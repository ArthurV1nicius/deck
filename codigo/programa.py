"""Parte do Deck que a janela de configuração usa: servidor que só o próprio PC acessa.

Quem edita botões pode criar um que rode qualquer comando. Por isso ele usa outra
porta (que o cabo USB não leva ao celular), só em 127.0.0.1, e outra chave.
"""
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import clima
import conexao
import config
import foco
import grade
import sequencia
from acoes_comum import TECLAS, validar_acao
from config import RAIZ, RECURSOS, Erro
from config import PORTA_PROGRAMA as PORTA
from obs_ws import ErroOBS
from plataforma import acoes, sessao, sistema, som

LIMITE = 5_000_000
link_wifi = None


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
        if not self.autorizado():
            return
        try:
            if url.path == "/api/config":
                dados, versao = config.ler_com_versao()
                self.responder(200, {
                    "config": dados, "versao": versao, "teclas": list(TECLAS),
                    "apelidos": acoes.apelidos(),
                    "modelos": modelos(),
                    # Comando que falta rodar para mostrar os watts do processador, se faltar.
                    "liberar_watts": f"sh '{RAIZ / 'codigo/linux/liberar-watts.sh'}'"
                                     if sistema.situacao_watts() == "bloqueado" else "",
                    "paineis": {**grade.PAINEIS, "cenas": grade.CENAS}})
            elif url.path == "/api/apps":
                self.responder(200, acoes.listar_apps())
            elif url.path == "/api/saidas":
                self.responder(200, som.saidas())
            elif url.path == "/api/cidades":
                self.responder(200, clima.procurar(parse_qs(url.query).get("q", [""])[0]))
            elif url.path == "/api/fontes-obs":
                self.responder(200, acoes.obs.fontes())
            elif url.path == "/api/sons":
                self.responder(200, som.apps())
            elif n := re.fullmatch(r"/api/sequencia/(\d{1,9})", url.path):
                self.responder(200, sequencia.situacao(int(n[1])))
            elif url.path == "/api/janelas":
                self.responder(200, list(foco.recentes))
            elif url.path == "/api/celular":
                self.responder(200, conexao.situacao())
            elif url.path == "/api/situacao":
                link = link_wifi()
                instalar = link.split("#")[0] + "certificado" if link and link.startswith("https:") else None
                self.responder(200, {**acoes.diagnostico(), "link": link, "qr": qr_wifi(link),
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
        if not self.autorizado():
            return
        try:
            if self.path == "/api/config":
                validar(corpo.get("config"))
                versao = config.salvar(corpo["config"], corpo.get("versao"))
                if versao is None:
                    return self.responder(409, {"erro": "Os botões foram mudados fora do programa"})
                self.responder(200, {"versao": versao})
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
            elif self.path == "/api/resolver":
                acoes.resolver(corpo.get("qual"))
                self.responder(200, {"ok": True})
            elif self.path == "/api/encerrar":
                self.responder(200, {"ok": True})
                threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGTERM)).start()
            else:
                self.responder(404, {"erro": "Não encontrado"})
        except (Erro, ErroOBS, OSError, ValueError) as e:
            self.responder(400, {"erro": str(e)})

    def log_message(self, *a):
        pass


def iniciar(link):
    """Liga o servidor do programa junto com o deck."""
    global CHAVE, link_wifi
    CHAVE, link_wifi = config.segredo(".chave-programa"), link
    try:
        servidor = Servidor(("127.0.0.1", PORTA), Programa)
    except OSError as e:
        print(f"O programa de configuração não abriu: {e}", flush=True)
        return
    threading.Thread(target=servidor.serve_forever, daemon=True).start()


def pedir(url, corpo=None, espera=8):
    """Usado pela janela para falar com o Deck. Os erros já vêm com mensagem para a tela."""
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


def desligar_deck():
    """Para o servidor; o celular fica sem resposta até o Deck ser aberto de novo."""
    sessao.parar_servico()
    try:  # aberto sem o serviço, ou o serviço não parou
        pedir("/api/encerrar", {"x": 1})
        for _ in range(25):  # espera ele sair de verdade
            time.sleep(0.2)
            pedir("/api/celular", espera=1)
    except Erro:
        pass
    sessao.depois_de_parar()


def carregar():
    """Botões e regras para o editor, ligando o Deck antes se ele estiver parado."""
    for tentativa in range(20):
        try:
            return pedir("/api/config")
        except Erro as e:
            if hasattr(e, "codigo"):  # está ligado, mas com um erro para mostrar
                raise
            if tentativa == 0:
                ligar_deck()
            time.sleep(0.5)
    raise Erro(f"O Deck não respondeu. {sessao.VER_ERRO}")


def abrir(mostrar=True):
    """Abre o programa, ou só o ícone na bandeja."""
    try:
        import PySide6.QtSvgWidgets  # noqa: F401 - vem em outro pacote e só é usado ao abrir o editor

        import janela_qt
    except ImportError as e:
        aviso = f"Faltam pacotes do programa ({e.name}). {sessao.FALTAM_PACOTES}"
        if mostrar:
            sessao.avisar_falta(aviso)
        sys.exit(aviso)
    if not sessao.avisar_aberta("abrir" if mostrar else "nada"):
        sessao.preparar_programa(mostrar)
        janela_qt.main(mostrar)


def encerrar_tudo():
    """Fecha a janela, o ícone e o servidor. Usado pelo instalador do Windows antes de trocar os arquivos."""
    sessao.avisar_aberta("sair")
    desligar_deck()
