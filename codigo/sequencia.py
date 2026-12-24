"""Botões com várias ações: rodam no PC, uma depois da outra, e o celular acompanha."""
import itertools
import threading
import time

from config import Erro
from obs_ws import ErroOBS
from plataforma import acoes

ESPERA_OBS = 20  # segundos que uma ação do OBS espera ele terminar de abrir
trava = threading.Lock()
numeros = itertools.count(1)
andamento = {}  # {número: situação}; guarda só as últimas


def iniciar(b, chave):
    """Começa a sequência e devolve o número dela. chave: qual botão, para não rodar duas vezes."""
    with trava:
        if any(s["chave"] == chave and not s["fim"] for s in andamento.values()):
            raise Erro("Este botão ainda está em andamento")
        n = next(numeros)
        andamento[n] = {"chave": chave, "passo": 1, "total": len(b["passos"]), "tela": None,
                        "vez": 0, "fim": False, "erro": None, "parar": threading.Event()}
        for velho in [k for k in andamento if k < n - 20 and andamento[k]["fim"]]:
            del andamento[velho]
    threading.Thread(target=_rodar, args=(andamento[n], b["passos"]), daemon=True).start()
    return n


def situacao(n):
    s = andamento.get(n)
    if not s:  # o Deck foi reiniciado no meio
        return {"fim": True, "erro": "As ações foram interrompidas"}
    return {k: s[k] for k in ("passo", "total", "tela", "vez", "fim", "erro")}


def parar(n):
    if s := andamento.get(n):
        s["parar"].set()


def _rodar(s, passos):
    try:
        for i, p in enumerate(passos, 1):
            s["passo"] = i
            if "espera" in p:
                s["parar"].wait(p["espera"])
            if s["parar"].is_set():
                s["erro"] = f"Parado na ação {i} de {len(passos)}"
                return
            if "tela" in p:
                s["tela"], s["vez"] = p["tela"], s["vez"] + 1
            elif "espera" not in p:
                _fazer(p, s["parar"])
    except (Erro, ErroOBS, OSError) as e:
        s["erro"] = f"Parou na ação {i} ({passos[i - 1].get('nome') or 'sem nome'}): {e}"
    except Exception as e:  # nunca deixa o celular esperando por uma sequência que morreu
        s["erro"] = f"Parou na ação {i}: {type(e).__name__}"
    finally:
        s["fim"] = True


def _fazer(p, parar):
    abre_obs = acoes.eh_obs(p.get("app"))
    if abre_obs and acoes.obs_rodando():
        try:
            acoes.mostrar_obs()
        except Erro:
            pass  # já está aberto, só escondido: as próximas ações funcionam do mesmo jeito
        return
    limite = time.monotonic() + ESPERA_OBS
    while True:
        try:
            if "obs" in p:
                acoes.obs.estado()  # espera o OBS responder antes de agir, para nunca agir duas vezes
            break
        except ErroOBS:
            if not acoes.obs_rodando() or time.monotonic() > limite or parar.wait(1):
                raise
    acoes.apertar(p)
    # O programa leva um instante para existir; sem isso a próxima ação diria que o OBS está fechado.
    while abre_obs and not acoes.obs_rodando() and time.monotonic() < limite - 10:
        if parar.wait(0.3):
            break
