"""Em qual navegador, e em qual perfil dele, os sites abrem.

Cada sistema diz quais estão instalados: {"id", "nome", "comando", "pasta"}, com a pasta dos perfis ou None.
"por_dentro" é a mesma pasta como o navegador a vê, quando ele roda isolado (Flatpak).
Há duas famílias. Os baseados no Chromium (Chrome, Edge, Brave, Vivaldi, Helium…) têm o arquivo Local State;
os baseados no Firefox (Zen, LibreWolf, Floorp, Waterfox…), o profiles.ini.
"""
import configparser
import json
from contextlib import closing

from config import Erro, ler_config

CHROMIUM, FIREFOX = "Local State", "profiles.ini"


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


# --- editor -----------------------------------------------------------------
def para_o_editor(instalados, padrao):
    """Os navegadores e perfis deste PC, o padrão do sistema e o que está valendo para todos os botões."""
    achados, atual = instalados(), {"id": ""}
    try:
        n, perfil = escolher(lambda: achados)
        atual = {"id": n["id"], "perfil": perfil} if n else atual
    except Erro:
        pass  # arquivo de botões com erro: o editor já mostra
    return {"lista": [{"id": n["id"], "nome": n["nome"],
                       "perfis": [{"id": i, "nome": nome} for i, nome in ler_perfis(n).items()]} for n in achados],
            "padrao": (padrao() or {}).get("nome", ""), "atual": atual}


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
