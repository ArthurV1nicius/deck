"""Em qual navegador, e em qual perfil dele, os sites abrem.

Cada sistema diz quais estão instalados: {"id", "nome", "comando", "pasta"}, com a pasta dos perfis ou None.
"por_dentro" é a mesma pasta como o navegador a vê, quando ele roda isolado (Flatpak).
Há duas famílias. Os baseados no Chromium (Chrome, Edge, Brave, Vivaldi, Helium…) têm o arquivo Local State;
os baseados no Firefox (Zen, LibreWolf, Floorp, Waterfox…), o profiles.ini.
"""
import configparser
import json
import re
import time
from contextlib import closing
from functools import lru_cache

from config import Erro, ler_config

CHROMIUM, FIREFOX = "Local State", "profiles.ini"
# Ícone de cada navegador nos botões. O Chromium e o Waterfox não têm logo no Deck.
LOGOS = {"Brave": "brave", "Brave Origin": "logo:braveorigin", "Google Chrome": "logo:googlechrome", "Chromium": "globo",
         "Microsoft Edge": "logo:microsoftedge", "Firefox": "logo:firefoxbrowser", "Vivaldi": "logo:vivaldi",
         "Helium": "logo:heliumbrowser", "Zen": "logo:zenbrowser", "LibreWolf": "logo:librewolf",
         "Floorp": "logo:floorp", "Waterfox": "globo", "Opera": "logo:opera", "Opera GX": "logo:operagx"}
NEUTRO = {"nome": "Navegador", "icone": "globo"}


# --- perfis -----------------------------------------------------------------
def achar_pasta(candidatas):
    """A primeira pasta que tem perfis, ou None: o navegador nunca foi aberto ou não é de nenhuma das famílias."""
    return next((p for p in candidatas if (p / CHROMIUM).is_file() or (p / FIREFOX).is_file()), None)


def _do_chromium(pasta):
    dados = json.loads((pasta / CHROMIUM).read_text(encoding="utf-8"))
    return {k: v.get("name") or k for k, v in dados["profile"]["info_cache"].items()}


def _do_grupo(arq):
    """Perfis criados pelo menu do Firefox novo, que ficam em um banco de dados em vez do profiles.ini."""
    import sqlite3  # aqui dentro: algumas distribuições o separam do Python
    try:
        with closing(sqlite3.connect(f"{arq.as_uri()}?mode=ro", uri=True, timeout=1)) as banco:
            return dict(banco.execute("SELECT path, name FROM Profiles"))
    except sqlite3.Error:
        return {}


def _do_firefox(pasta):
    ini = configparser.RawConfigParser(strict=False)
    ini.read(pasta / FIREFOX, encoding="utf-8")
    achados, grupos = {}, {}
    for s in ini.sections():
        caminho = ini.get(s, "Path", fallback="")
        # O Firefox já vem com um perfil a mais, que ninguém usa: sem prefs.js ele nunca foi aberto.
        if s.startswith("Profile") and caminho and (pasta / caminho / "prefs.js").is_file():
            achados[caminho] = ini.get(s, "Name", fallback=caminho)
        if grupo := ini.get(s, "StoreID", fallback=""):
            grupos |= _do_grupo(pasta / "Profile Groups" / f"{grupo}.sqlite")
    return achados | {c: n for c, n in grupos.items() if (pasta / c).is_dir()}


def ler_perfis(navegador):
    """{identificação: nome} dos perfis de um navegador. Vazio se ele não tem ou não dá para saber."""
    pasta = navegador["pasta"]
    if not pasta:
        return {}
    try:
        return _do_chromium(pasta) if (pasta / CHROMIUM).is_file() else _do_firefox(pasta)
    except (OSError, ValueError, KeyError, AttributeError, TypeError, ImportError, configparser.Error):
        return {}


def argumentos(navegador, perfil):
    """O que vai no comando para abrir em um perfil, dado pela identificação ou pelo nome que aparece no navegador."""
    if not perfil:
        return []
    perfis = ler_perfis(navegador)
    ident = perfil if perfil in perfis else next(
        (i for i, nome in perfis.items() if nome.casefold() == perfil.casefold()), None)
    if ident is None:  # abrir em outro perfil poderia mostrar a conta errada
        raise Erro(f'Sem perfil "{perfil}" no {navegador["nome"]}. Existem: {", ".join(perfis.values()) or "nenhum"}')
    if (navegador["pasta"] / CHROMIUM).is_file():
        return [f"--profile-directory={ident}"]
    return ["--profile", str((navegador.get("por_dentro") or navegador["pasta"]) / ident)]


# --- escolha ----------------------------------------------------------------
def validar(e):
    """Confere a escolha feita em um botão ("em") ou para todos ("navegador")."""
    if (not isinstance(e, dict) or not isinstance(e.get("id"), str) or not 0 < len(e["id"]) <= 200
            or not isinstance(e.get("perfil", ""), str) or len(e.get("perfil", "")) > 200):
        raise Erro("navegador inválido")


def escolher(instalados, do_botao=None):
    """(navegador, perfil) de um botão. O navegador é None quando vale o padrão do sistema.

    instalados: função que procura os navegadores; só é usada quando há uma escolha feita.
    """
    config = ler_config()
    escolhas = [e for e in (do_botao, config.get("navegador")) if isinstance(e, dict) and e.get("id")]
    # Até a versão anterior os sites abriam no Brave, se ele estivesse instalado, e só dava para escolher o perfil dele.
    # Quem vem de lá continua assim até escolher.
    antigo = "perfil_brave" in config and not config.get("navegador")
    if not escolhas and not antigo:
        return None, ""
    achados = instalados()
    for e in escolhas:  # o que foi escolhido em outro PC pode não existir neste
        if n := next((n for n in achados if n["id"] == e["id"]), None):
            return n, e.get("perfil", "")
    braves = [n for n in achados if n["pasta"] and "BraveSoftware" in n["pasta"].parts] if antigo else []
    if braves:
        return min(braves, key=lambda n: "Brave-Origin" not in str(n["pasta"])), config["perfil_brave"]
    return None, ""


def comando(instalados, padrao, url, do_botao=None):
    """O comando que abre o site, ou None para deixar com o sistema. Sem url, abre só o navegador."""
    n, perfil = escolher(instalados, do_botao)
    n = n or (None if url else padrao())
    return n and [*n["comando"], *argumentos(n, perfil), *([url] if url else [])]


# --- nome e logo nos botões -------------------------------------------------
def no_botao(navegador):
    """O nome e o ícone que um navegador tem em um botão."""
    if not navegador:
        return NEUTRO
    nome = re.sub(r"^Mozilla | (Web )?Browser$", "", navegador["nome"], flags=re.I)[:60]
    achados = [n for n in LOGOS if re.search(rf"\b{n}\b", nome, re.I)]  # "Firefox ESR" também usa o do Firefox
    return {"nome": nome, "icone": LOGOS[max(achados, key=len)] if achados else "globo"}


def automaticos(achados):
    """Os nomes e ícones que o Deck pode trocar em um botão. Qualquer outro foi escolhido à mão."""
    return {"nomes": sorted({NEUTRO["nome"], *LOGOS, *(no_botao(n)["nome"] for n in achados)}),
            "icones": sorted({NEUTRO["icone"], "logo:brave", "logo:firefox", *LOGOS.values()})}


@lru_cache(maxsize=4)
def _em_uso(instalados, padrao, escolha, minuto):
    """O que vai nos botões. O celular pergunta a toda hora, e procurar os navegadores demora: vale por um minuto."""
    achados = instalados()
    return no_botao(escolher(lambda: achados)[0] or padrao()), automaticos(achados)


def rotular(config, instalados, padrao):
    """Põe o nome e o logo do navegador em uso nos botões que só o abrem, menos no que foi escolhido à mão."""
    botoes = [b for p in config["paginas"] for b in p.get("botoes", []) if b.get("navegador") == "" and not b.get("em")]
    if not botoes:
        return
    escolha = json.dumps([config.get("navegador"), config.get("perfil_brave")])
    novo, trocaveis = _em_uso(instalados, padrao, escolha, time.monotonic() // 60)
    for b in botoes:
        for campo in ("nome", "icone"):
            if b.get(campo) in trocaveis[campo + "s"]:
                b[campo] = novo[campo]


# --- editor -----------------------------------------------------------------
def para_o_editor(instalados, padrao):
    """Os navegadores e perfis deste PC, o padrão do sistema e o que está valendo para todos os botões."""
    achados, atual = instalados(), {"id": ""}
    try:
        n, perfil = escolher(lambda: achados)
        atual = {"id": n["id"], "perfil": perfil} if n else atual
    except Erro:
        pass  # arquivo de botões com erro: o editor já mostra
    do_sistema = padrao()
    return {"lista": [{"id": n["id"], "nome": n["nome"], "botao": no_botao(n),
                       "perfis": [{"id": i, "nome": nome} for i, nome in ler_perfis(n).items()]} for n in achados],
            "padrao": {"nome": do_sistema["nome"] if do_sistema else "", "botao": no_botao(do_sistema)},
            "atual": atual, "automaticos": automaticos(achados)}


def situacao(instalados):
    """(ok, detalhe) para a aba Conexão."""
    try:
        n, perfil = escolher(instalados)
        if not n and ler_config().get("navegador"):
            return False, "O navegador escolhido não está neste PC. Os sites abrem no padrão do sistema"
        if n:
            argumentos(n, perfil)
    except Erro as e:
        return False, str(e)
    return True, "Onde abrem os botões de site que não escolhem outro"
