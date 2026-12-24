"""Servidor que o celular acessa e ponto de partida do Deck. Usa só a biblioteca padrão."""
import functools
import hashlib
import json
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote

import atualizar
import celulares
import certificado
import clima
import conexao
import config
import foco
import jogos
import navegadores
import programa
import sequencia
from conexao import PORTA
from config import RECURSOS, Erro
from obs_ws import ErroOBS
from plataforma import WINDOWS, acoes, janela, sistema, som


CELULAR = RECURSOS / "celular"
# Arquivos da página do celular, que não têm nada do usuário. Tudo o mais pede a chave.
PAGINA = {"/": (CELULAR / "index.html", "text/html"), "/estilo.css": (CELULAR / "estilo.css", "text/css"),
          "/icones.js": (RECURSOS / "icones.js", "text/javascript"),
          **{f"/{n}.js": (CELULAR / f"{n}.js", "text/javascript") for n in
             ("base", "botoes", "telas", "obs", "som", "pc", "clima", "jogos", "spotify", "principal")}}


@functools.lru_cache(maxsize=None)
def logos():
    """Logos de aplicativos: {nome curto: [título, desenho, cor]}."""
    return json.loads((RECURSOS / "logos.json").read_text(encoding="utf-8"))


def com_logo(app):
    """Acrescenta o logo de um programa que está tocando som, se houver um com o nome dele."""
    for texto in (app["nome"], app["id"]):
        partes = re.findall(r"[a-z0-9]+", texto.lower())
        for nome in ("".join(partes), partes[0] if partes else ""):
            if nome in logos():
                return {**app, "logo": nome, "svg": logos()[nome][1:]}
    return app


def tela_do_programa(paginas, nomes):
    """Número da tela ligada ao programa em uso no PC, ou None."""
    for i, p in enumerate(paginas):
        if any(nomes & acoes.nomes_janela(x) for x in p.get("programas", [])):
            return i
    return None


def mostra_jogos():
    """O celular só vê e abre os jogos se alguma tela tiver o painel deles."""
    return any(b.get("painel") == "jogos" for p in config.ler_config()["paginas"] for b in p["botoes"])


def versao_pagina():
    """Muda quando a página do celular é atualizada, para ela se recarregar sozinha."""
    dados = b"".join(arq.read_bytes() for arq, _ in PAGINA.values())
    return hashlib.sha256(dados).hexdigest()[:12]


def numero_da_tela(paginas, ident):
    return next((i for i, p in enumerate(paginas) if ident and p.get("id") == ident), None)


_toques, _trava_toques = {}, threading.Lock()


def uma_vez(toque, fazer):
    """Aciona o botão e devolve a resposta. Quando a rede falha, o celular manda o mesmo toque
    de novo sem saber se ele chegou: na segunda vez, só recebe a resposta da primeira."""
    if not toque:  # página aberta desde antes desta versão
        return fazer()
    with _trava_toques:
        novo = toque not in _toques
        resposta = _toques.setdefault(toque, Future())
        if len(_toques) > 200:
            del _toques[next(iter(_toques))]
    if novo:
        try:
            resposta.set_result(fazer())
        except Exception as e:
            resposta.set_exception(e)
    return resposta.result()


# Vários toques seguidos valem todos, um por vez, com os outros do mesmo assunto. O que não está aqui
# abre alguma coisa, e um toque enquanto ela abre não conta.
FILAS = {"midia": "musica", "spotify": "musica", "volume": "som", "som_app": "som", "saida": "som",
         "teclas": "teclas", "janela": "teclas", "comando": "sozinha"}


def fila(b):
    if b.get("spotify") == "abrir" or b.get("obs") in ("live", "gravar"):
        return None
    return "obs" if "obs" in b else next((f for k, f in FILAS.items() if k in b), None)


def aparencia(b, paginas):
    """O que o celular pode ver de um botão; os comandos ficam no PC."""
    v = {k: b[k] for k in ("nome", "icone", "cor", "repetir", "segurar", "obs", "spotify", "painel",
                           "alvo", "estilo", "segundos", "data", "x", "y", "w", "h") if k in b}
    if "cidade" in b:
        v["cidade"] = b["cidade"]["nome"]  # o lugar exato fica só no PC
    if b.get("alvo"):  # volume de um programa: o logo aparece mesmo com ele parado
        v |= com_logo({"nome": b.get("nome", ""), "id": b["alvo"]})
    if "tela" in b:
        v["abre"] = numero_da_tela(paginas, b["tela"])
        if b.get("por_cima"):
            v["por_cima"] = True
    if "passos" in b:
        v["passos"] = len(b["passos"])
        if any(p.get("obs") == "live" for p in b["passos"]):
            v["segurar"] = True  # transmitir sem querer seria grave
    if f := fila(b):
        v["fila"] = f
    estado = b.get("volume") or b.get("midia")
    if estado in ("microfone", "mudo", "tocar"):
        v["estado"] = estado
    if "spotify" in b:
        v["estado"] = f"sp_{b['spotify']}"
    if "obs" in b:
        v["estado"] = f"obs_{b['obs']}" + (f":{b['fonte']}" if "fonte" in b else "")
    if str(b.get("icone", "")).startswith("logo:"):
        v["svg"] = logos().get(b["icone"][5:], [None, None, None])[1:]
    return v


def nome_do_aparelho(cabecalhos, meio):
    """Como o celular aparece na aba Conexão. A página informa o modelo quando o navegador deixa."""
    navegador = cabecalhos.get("User-Agent", "")
    android = re.search(r"Android [\d.]+; ([^;)]+)", navegador)
    nomes = [unquote(cabecalhos.get("X-Aparelho", "")), conexao.modelo_no_cabo() if meio == "usb" else "",
             android[1] if android and android[1] != "K" else "",  # K: o navegador escondeu o modelo
             *(n for n in ("iPhone", "iPad") if n in navegador), "Celular" if "Mobile" in navegador else "Navegador"]
    limpos = (re.sub(r"[^\w .()+-]", "", n).strip()[:40] for n in nomes)
    return next(n for n in limpos if n)


# Página que leva do endereço antigo, em http, para o novo. A chave guardada vai junto, sem passar pela rede.
IR_PARA_HTTPS = b"""<!doctype html><meta charset="utf-8"><title>Deck</title><script>
let c=location.hash.slice(1);try{c=c||localStorage.chave||''}catch{}
location.replace('https://'+location.host+location.pathname+(c?'#'+c:''))</script>"""


class ServidorCelular(programa.Servidor):
    """Atende https e http na mesma porta: o cabo usa http, e o Wi-Fi, https."""

    def finish_request(self, pedido, endereco):
        pedido.settimeout(10)
        try:
            if pedido.recv(1, socket.MSG_PEEK) != b"\x16":  # é assim que toda conversa em https começa
                return Celular(pedido, endereco, self)
            seguro = certificado.contexto(pedido.getsockname()[0]).wrap_socket(pedido, server_side=True)
        except (OSError, ValueError, subprocess.SubprocessError):
            return  # desistiu, ou o celular ainda não aceitou o certificado
        try:
            CelularSeguro(seguro, endereco, self)
        except ssl.SSLError:
            pass
        finally:
            self.shutdown_request(seguro)


class Celular(BaseHTTPRequestHandler):
    """Servidor que o celular acessa. Só mostra e aciona botões; não edita nada."""
    timeout = 10
    seguro = False

    def tratar_http(self):
        """Pelo Wi-Fi só vale https. Devolve True se já respondeu a um pedido em http."""
        if self.seguro or not HTTPS or self.client_address[0] == "127.0.0.1":
            return False
        if self.path == "/api/botoes":  # página antiga ainda aberta: a "atualização" faz ela se recarregar
            self.responder(200, {"versao": "", "pagina": "https", "foco": False, "paginas": []})
        elif self.command == "GET" and self.path in ("/", "/certificado"):
            self.responder(200, IR_PARA_HTTPS, "text/html")
        else:
            self.responder(403, {"erro": "Recarregue a página do Deck"})
        return True

    def responder(self, codigo, corpo, tipo="application/json"):
        programa.responder(self, codigo, corpo, tipo)

    def meio(self):
        return "usb" if self.client_address[0] == "127.0.0.1" else "wifi"

    def autorizado(self):
        chave = self.headers.get("X-Token", "")
        if celular := celulares.quem(chave):
            conexao.registrar_acesso(self.client_address[0], celular["nome"])
            return True
        if self.path == "/api/botoes" and celulares.e_antiga(chave):
            # Página aberta desde antes da atualização: ela se recarrega e troca a chave antiga por uma só dela.
            self.responder(200, {"versao": "", "pagina": "chave", "foco": False, "paginas": []})
        else:
            self.responder(401, {"erro": "Este celular não está conectado. No PC, abra o Deck e leia o código da aba Conexão"})
        return False

    def conectar(self):
        try:
            chave = celulares.conectar(self.headers.get("X-Token", ""), nome_do_aparelho(self.headers, self.meio()),
                                       self.meio())
        except OSError as e:
            return self.responder(500, {"erro": f"O PC não conseguiu guardar a chave deste celular: {e}"})
        if chave:
            return self.responder(200, {"chave": chave})
        self.responder(401, {"erro": "Este código já foi usado"})

    def do_GET(self):
        if self.tratar_http():
            return
        if HTTPS and self.path == "/certificado":
            return self.responder(200, (RECURSOS / "certificado.html").read_bytes(), "text/html")
        if HTTPS and self.path == "/deck.crt":
            return programa.responder(self, 200, certificado.para_instalar(), "application/x-x509-ca-cert",
                                      Content_Disposition='attachment; filename="deck.crt"')
        if self.path in PAGINA:
            arq, tipo = PAGINA[self.path]
            return programa.responder(self, 200, arq.read_bytes(), tipo, Content_Security_Policy=programa.PROTECAO)
        if not self.autorizado():
            return
        try:
            if self.path == "/api/estado":
                self.responder(200, acoes.ler_estado())
            elif self.path == "/api/spotify":
                self.responder(200, acoes.ler_spotify())
            elif self.path == "/api/obs":
                try:
                    escolhidas = {(b["obs"], b["fonte"]) for p in config.ler_config()["paginas"]
                                  for b in p["botoes"] if "obs" in b and "fonte" in b}
                    self.responder(200, acoes.obs.estado(sorted(escolhidas)))
                except ErroOBS as e:
                    self.responder(200, {"conectado": False, "motivo": str(e)})
            elif self.path == "/api/som":
                dados = som.ler()
                self.responder(200, {**dados, "apps": [com_logo(a) for a in dados["apps"]]})
            elif self.path == "/api/sistema":
                self.responder(200, sistema.ler())
            elif self.path.startswith("/api/clima/"):
                # Só cidades escolhidas no programa: o celular não manda consultar outros lugares.
                nome = unquote(self.path[11:])
                cidade = next((b["cidade"] for p in config.ler_config()["paginas"] for b in p["botoes"]
                               if b.get("painel") == "clima" and b.get("cidade", {}).get("nome") == nome), None)
                self.responder(200, clima.ler(cidade) if cidade else {"erro": "Escolha a cidade no editor do Deck"})
            elif self.path == "/api/jogos" and mostra_jogos():
                self.responder(200, jogos.listar())
            elif (n := re.fullmatch(r"/capa-jogo/(\d{1,10})-[0-9a-f]+", self.path)) and mostra_jogos():
                self.responder(200, *jogos.ler_capa(n[1]))
            elif self.path == "/api/foco":
                dados, versao = config.ler_com_versao()
                vez, nomes = foco.atual()
                self.responder(200, {"vez": vez, "versao": versao,
                                     "tela": tela_do_programa(dados["paginas"], nomes)})
            elif n := re.fullmatch(r"/api/sequencia/(\d{1,9})", self.path):
                s = sequencia.situacao(int(n[1]))
                if s.get("tela"):
                    s["tela"] = numero_da_tela(config.ler_config()["paginas"], s["tela"])
                self.responder(200, s)
            elif self.path == "/api/capa":
                self.responder(200, *acoes.ler_capa())
            elif re.fullmatch(r"/icone/[0-9a-f]{16}\.png", self.path):
                self.responder(200, (config.ICONES / self.path[7:]).read_bytes(), "image/png")
            elif self.path == "/api/botoes":
                dados, versao = config.ler_com_versao()
                navegadores.rotular(dados, acoes.instalados, acoes.navegador_padrao)
                self.responder(200, {
                    "versao": versao, "pagina": versao_pagina(),
                    "foco": any(p.get("programas") for p in dados["paginas"]),
                    "paginas": [{"nome": p.get("nome", ""), "id": p.get("id") or p.get("nome", ""),
                                 "pasta": bool(p.get("pasta")),
                                 "botoes": [aparencia(b, dados["paginas"]) for b in p["botoes"]]}
                                for p in dados["paginas"]]})
            else:
                self.responder(404, {"erro": "Não encontrado"})
        except (Erro, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.responder(500, {"erro": str(e)})

    def do_POST(self):
        if self.headers.get("Content-Length", "0") != "0":
            self.close_connection = True  # nenhum pedido do celular tem corpo; o resto não seria lido
        if self.tratar_http():
            return
        if self.path == "/conectar":
            return self.conectar()
        if not self.autorizado():
            return
        try:
            toque = self.headers.get("X-Toque")
            if self.path.startswith("/cena/"):
                uma_vez(toque, lambda: acoes.obs.trocar_cena(unquote(self.path[6:])))
                return self.responder(200, {"ok": True})
            if mudanca := re.fullmatch(r"/som/(volume|mudo)/([^/]*)/(\d{1,3})", self.path):
                som.mudar(unquote(mudanca[2]), mudanca[1], mudanca[3])
                return self.responder(200, {"ok": True})
            if self.path.startswith("/som/saida/"):
                som.trocar_saida(unquote(self.path[11:]))
                return self.responder(200, {"ok": True})
            if (n := re.fullmatch(r"/jogo/(\d{1,10})", self.path)) and mostra_jogos():
                return self.responder(200, uma_vez(toque, lambda: jogos.abrir(n[1])))
            if n := re.fullmatch(r"/sequencia/parar/(\d{1,9})", self.path):
                sequencia.parar(int(n[1]))
                return self.responder(200, {"ok": True})
            dados, versao = config.ler_com_versao()
            alvo = re.fullmatch(r"/apertar/(\d+)/(\d+)", self.path)
            # Os botões mudaram no PC e o celular ainda mostra os antigos:
            # recusar evita acionar o botão errado.
            if self.headers.get("X-Versao") != versao:
                return self.responder(409, {"erro": "Os botões mudaram. Toque de novo"})
            try:
                b = dados["paginas"][int(alvo[1])]["botoes"][int(alvo[2])]
            except (IndexError, KeyError, TypeError):
                b = None
            if not b:
                return self.responder(404, {"erro": "Botão não existe mais"})
            if "tela" in b:
                return self.responder(200, {"ok": True})  # quem troca de tela é o celular
            if "passos" in b:
                return self.responder(200, {"ok": True, "sequencia": uma_vez(
                    toque, lambda: sequencia.iniciar(b, self.path))})
            self.responder(200, uma_vez(toque, lambda: acoes.apertar(b, self.headers.get("X-Ativo"))))
        except (Erro, ErroOBS, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.responder(500, {"erro": str(e)})

    def log_message(self, *a):
        pass


class CelularSeguro(Celular):
    """Pelo https a conexão fica aberta entre os pedidos: abrir uma nova a cada toque seria lento."""
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    seguro = True


def main():
    global HTTPS
    if "--encerrar" in sys.argv[1:]:
        return programa.desligar_deck()
    config.preparar()
    if "--trocar-versao" in sys.argv[1:]:
        return atualizar.trocar_versao()
    if "--programa" in sys.argv[1:]:
        return programa.abrir()
    # --bandeja: como as versões com ícone ao lado do relógio se registravam no Windows.
    if "--iniciar" in sys.argv[1:] or "--bandeja" in sys.argv[1:]:
        return programa.ligar_se_parado()
    so_usb = "--usb" in sys.argv[1:]
    # Com --usb o servidor só escuta no próprio PC: nada fica exposto na rede.
    servidor = ServidorCelular(("127.0.0.1" if so_usb else "0.0.0.0", PORTA), Celular)
    link_usb = lambda: f"http://localhost:{PORTA}/#{celulares.convite('usb')}"
    HTTPS = not so_usb and certificado.preparar()
    link_wifi = lambda: None if so_usb else (f"http{'s' if HTTPS else ''}://{conexao.ip_local()}:{PORTA}/"
                                             f"#{celulares.convite('wifi')}")
    if conexao.achar_adb() or WINDOWS:  # no Windows o adb pode ser baixado depois, pela aba Conexão
        print(f"\nPelo cabo USB (abre sozinho no celular):\n\n  {link_usb()}\n", flush=True)
        threading.Thread(target=conexao.vigiar_usb, args=(link_usb,), daemon=True).start()
    elif so_usb:
        from pacotes import como_instalar  # módulo do Linux: no Windows não se chega aqui
        print("Para usar o cabo:", ". ".join(filter(None, como_instalar("adb"))), flush=True)
    if link := link_wifi():
        print(f"\nPelo Wi-Fi:\n\n  {link}\n", flush=True)
        if shutil.which("qrencode"):
            subprocess.run(["qrencode", "-t", "ANSIUTF8", link])
    programa.iniciar(link_wifi)
    threading.Thread(target=janela.vigiar, daemon=True).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")
