"""O que vale para os botões em qualquer sistema: nomes aceitos, conferência e escolha do player."""
import contextlib
import re
import threading
import time

import clima
import grade
import navegadores
from config import Erro
from obs_ws import COM_FONTE, OBS

obs = OBS()

MIDIA = ("tocar", "proxima", "anterior")
VOLUME = ("aumentar", "diminuir", "mudo", "microfone")
JANELA = ("maximizar", "minimizar", "minimizar_tudo", "fechar")
SPOTIFY = ("tocar", "proxima", "anterior", "aleatorio", "aumentar", "diminuir", "repetir", "abrir")
# Posição física de cada tecla, com os códigos do Linux (linux/input-event-codes.h)
TECLAS = {
    "esc": 1, "backspace": 14, "tab": 15, "enter": 28, "ctrl": 29, "shift": 42,
    "alt": 56, "espaco": 57, "super": 125, "print": 99, "home": 102, "cima": 103,
    "pageup": 104, "esquerda": 105, "direita": 106, "end": 107, "baixo": 108,
    "pagedown": 109, "insert": 110, "delete": 111, "f11": 87, "f12": 88,
}
TECLAS.update({c: 2 + i for i, c in enumerate("1234567890")})
TECLAS.update({c: 16 + i for i, c in enumerate("qwertyuiop")})
TECLAS.update({c: 30 + i for i, c in enumerate("asdfghjkl")})
TECLAS.update({c: 44 + i for i, c in enumerate("zxcvbnm")})
TECLAS.update({f"f{n}": 58 + n for n in range(1, 11)})
TECLAS.update({f"f{n}": 170 + n for n in range(13, 25)})
TECLAS.update({"menos": 12, "igual": 13, "abrecolchete": 26, "fechacolchete": 27,
               "pontoevirgula": 39, "apostrofo": 40, "crase": 41, "contrabarra": 43,
               "virgula": 51, "ponto": 52, "barra": 53, "intl1": 89, "intl2": 86,
               "numvezes": 55, "nummenos": 74, "nummais": 78, "numponto": 83,
               "numenter": 96, "numdividir": 98})
TECLAS.update({f"num{n}": c for n, c in enumerate((82, 79, 80, 81, 75, 76, 77, 71, 72, 73))})
OBS_ACOES = ("live", "gravar", "mic", "som", "camera", "cenas")
# Todo botão tem exatamente uma destas chaves, que diz o que ele faz.
ACOES = ("app", "navegador", "abrir", "comando", "teclas", "midia", "volume", "janela",
         "captura", "spotify", "obs", "saida", "som_app", "tela", "passos", "painel")


class Escolha:
    """Qual player os botões de mídia controlam, quando há mais de um aberto."""

    def __init__(self):
        self.ultimo = ""
        self.pausado = ""  # player que o deck pausou e que o próximo Play deve retomar
        self.outros = set()  # quem já constava como tocando quando ele foi pausado
        self.quando = -9  # momento do último comando
        self.trava = threading.Lock()  # um comando por vez, mesmo com dois celulares

    def atual(self, players):
        """players: {nome: está tocando}. Devolve (nome, está tocando, todos os que tocam), ou None se não há."""
        if not players:
            return None
        # Depois de pausar, o Play retoma o mesmo player, a menos que outro tenha
        # começado a tocar de lá para cá (abas às vezes ficam presas em "tocando").
        tocando = {n for n, toca in players.items() if toca}
        self.outros &= tocando
        # Logo depois de um comando, o player pode ainda mostrar o estado antigo ou parecer parado enquanto
        # troca de música. Toques seguidos continuam nele, em vez de ir parar em outro.
        if self.ultimo in players and time.monotonic() - self.quando < 2:
            return self.ultimo, players[self.ultimo], tocando
        if not players.get(self.pausado, True) and tocando <= self.outros:
            return self.pausado, False, tocando
        # Quem está tocando; no empate, o último controlado (para o Play retomar
        # o que foi pausado) e depois o Spotify.
        nome = max(players, key=lambda n: (players[n], n == self.ultimo, n.lower().startswith("spotify")))
        return nome, players[nome], tocando

    def apertou(self, acao, atual):
        self.ultimo, toca, tocando = atual
        self.quando = time.monotonic()
        if acao == "tocar":
            self.pausado = self.ultimo if toca else ""
            self.outros = tocando - {self.pausado} if self.pausado else set()


escolha = Escolha()


def criar_apertar(som, executar, ler_volume):
    """Monta a função que aciona um botão, com as partes de cada sistema."""
    def apertar(b, ativo=None):
        """Aciona um botão. ativo: "1"/"0", como o celular mostrava os botões do OBS."""
        if "saida" in b:
            return {"ok": True, "texto": f"Som em: {som.trocar_saida(b['saida'])}"}
        if "som_app" in b:
            mudo = som.silenciar(b["som_app"], b.get("modo"))
            return {"ok": True, "texto": f"{b.get('programa') or b['som_app']}: {'mudo' if mudo else 'com som'}"}
        resposta = {"ok": True}
        if "obs" in b:
            obs.executar(b["obs"], ativo, b.get("modo"), b.get("fonte"))
        else:
            with escolha.trava if "midia" in b else contextlib.nullcontext():
                if executar(b):
                    resposta["aberto"] = True
        if b.get("volume") in ("aumentar", "diminuir"):
            resposta["volume"] = ler_volume()
        return resposta
    return apertar


def validar_acao(b):
    """Confere a ação de um botão sem executá-la."""
    chaves = [k for k in ACOES if k in b]
    if len(chaves) != 1:
        raise Erro("escolha uma ação" if not chaves else "tem mais de uma ação")
    k, v = chaves[0], b[chaves[0]]
    if "por_cima" in b and (k != "tela" or type(b["por_cima"]) is not bool):
        raise Erro("só um botão que abre uma tela pode abrir por cima")
    if k == "passos":
        return validar_passos(v)
    if "modo" in b and (b["modo"] not in ("ligar", "desligar") or not (
            k in ("obs", "som_app") or (k == "volume" and v in ("mudo", "microfone")))):
        raise Erro("modo inválido")
    if "fonte" in b and (b.get("obs") not in COM_FONTE or not isinstance(b["fonte"], str)
                         or not 0 < len(b["fonte"]) <= 200):
        raise Erro("fonte do OBS inválida")
    if not isinstance(b.get("programa", ""), str) or len(b.get("programa", "")) > 200:
        raise Erro("programa inválido")
    if not isinstance(v, str) or len(v) > 2000:
        raise Erro("ação inválida")
    if not v.strip() and k != "navegador":
        raise Erro("preencha a ação")
    opcoes = {"midia": MIDIA, "volume": VOLUME, "janela": JANELA, "captura": ("tela",),
              "spotify": SPOTIFY, "obs": OBS_ACOES,
              "painel": tuple(grade.PAINEIS)}
    if k in opcoes and v not in opcoes[k]:
        raise Erro(f"ação desconhecida: {v}")
    if k == "painel" and (not isinstance(b.get("alvo", ""), str) or len(b.get("alvo", "")) > 200):
        raise Erro("aplicativo inválido")
    if k == "painel":
        if b.get("estilo", "digital") not in ("digital", "ponteiro"):
            raise Erro("estilo de relógio inválido")
        if any(type(b.get(c, True)) is not bool for c in ("segundos", "data")):
            raise Erro("opção de relógio inválida")
        if "cidade" in b:
            clima.validar_cidade(b["cidade"])
    if k == "teclas" and any(t.strip().lower() not in TECLAS for t in v.split("+")):
        raise Erro(f"atalho desconhecido: {v}")
    if k == "navegador" and v and not re.match(r"https?://[^\s]+$", v):
        raise Erro("o site precisa começar com http:// ou https://")
    if "em" in b:
        if k != "navegador":
            raise Erro("navegador inválido")
        navegadores.validar(b["em"])


def validar_passos(passos):
    if not isinstance(passos, list) or not passos:
        raise Erro("adicione pelo menos uma ação")
    if len(passos) > 20:
        raise Erro("o máximo é 20 ações")
    for n, p in enumerate(passos, 1):
        if not isinstance(p, dict):
            raise Erro(f"ação {n} inválida")
        if "espera" in p:
            if type(p["espera"]) not in (int, float) or not 0.1 <= p["espera"] <= 60:
                raise Erro(f"ação {n}: a espera vai de 0,1 a 60 segundos")
            if any(k in p for k in ACOES):
                raise Erro(f"ação {n} inválida")
            continue
        if not isinstance(p.get("nome", ""), str) or len(p.get("nome", "")) > 300:
            raise Erro(f"ação {n}: nome inválido")
        # Em sequência, a live precisa dizer se é para ligar ou desligar: inverter poderia encerrá-la.
        if "painel" in p or "passos" in p or p.get("obs") == "cenas" or (
                p.get("obs") in ("live", "gravar") and "modo" not in p):
            raise Erro(f"ação {n}: não funciona dentro de uma sequência")
        try:
            validar_acao(p)
        except Erro as e:
            raise Erro(f"ação {n}: {e}")
