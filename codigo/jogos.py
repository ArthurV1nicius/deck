"""Jogos instalados pela Steam, lidos dos arquivos que ela guarda no PC. Não usa conta nem internet."""
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

from config import Erro
from plataforma import acoes

INSTALADO = 4  # em StateFlags; sem ele, o jogo ainda está sendo baixado
# Vêm como os jogos, mas são peças da própria Steam. As outras têm um toolmanifest.vdf na pasta.
FERRAMENTAS = re.compile(r"Proton (\d|Experimental|Hotfix|Next|.*Runtime)|Steam Linux Runtime|Steamworks Common")
CAPAS = ("library_600x900", "library_capsule")  # os nomes que a Steam já usou para a capa em pé
MAIOR_CAPA = 8_000_000
VALIDADE = 4  # segundos; vários celulares aproveitam a mesma leitura

trava = threading.Lock()
_manifestos = {}  # {arquivo: (data, tamanho, jogo ou None)}: só relê os que mudaram
_lido = {"quando": None, "achou": False, "jogos": [], "capas": {}}


def ler_vdf(texto):
    """Formato da Steam: "chave" "valor" ou "chave" { … }. As chaves voltam em minúsculas, porque ela varia."""
    raiz = atual = {}
    acima, chave = [], None
    for valor, sinal in re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', texto):
        if sinal == "{" and chave is not None:
            acima.append(atual)
            atual[chave] = {}
            atual, chave = atual[chave], None
        elif sinal == "}" and acima and chave is None:
            atual = acima.pop()
        elif sinal:
            raise ValueError("arquivo da Steam com erro")
        elif chave is None:
            chave = valor.lower()
        else:
            atual[chave], chave = re.sub(r"\\(.)", r"\1", valor), None
    if acima or chave is not None:
        raise ValueError("arquivo da Steam pela metade")
    return raiz


def _ler(arq):
    return ler_vdf(arq.read_text(encoding="utf-8", errors="replace"))


def _sem_repetir(pastas):
    """~/.steam/steam costuma ser um atalho para outra pasta da lista."""
    vistas = {}
    for p in pastas:
        vistas.setdefault(os.path.normcase(os.path.realpath(p)), p)
    return list(vistas.values())


def _bibliotecas(raiz):
    """As pastas de jogos de uma Steam, inclusive em outros discos."""
    pastas = [raiz]
    for arq in (raiz / "steamapps/libraryfolders.vdf", raiz / "config/libraryfolders.vdf"):
        try:
            for chave, v in _ler(arq)["libraryfolders"].items():
                caminho = v.get("path") if isinstance(v, dict) else v  # as versões antigas põem o caminho direto
                if chave.isdecimal() and caminho:
                    pastas.append(Path(caminho))
            break
        except (OSError, ValueError, KeyError, AttributeError):
            continue
    return pastas


def _jogo(arq):
    """{id, nome, ultimo} de um appmanifest, ou None se não for um jogo pronto para abrir."""
    a = _ler(arq)["appstate"]
    ident, nome, pasta = a["appid"], a["name"].strip(), arq.parent / "common" / a["installdir"]
    if (not re.fullmatch(r"[0-9]{1,10}", ident) or not nome or FERRAMENTAS.match(nome)
            or not int(a.get("stateflags", 0)) & INSTALADO
            or not pasta.is_dir() or (pasta / "toolmanifest.vdf").exists()):
        return None
    return {"id": ident, "nome": nome, "ultimo": int(a.get("lastplayed") or 0)}


def _ordem(j):
    """O jogado por último primeiro; os nunca jogados, em ordem alfabética, sem contar os acentos."""
    letras = unicodedata.normalize("NFKD", j["nome"].casefold())
    return -j["ultimo"], "".join(c for c in letras if not unicodedata.combining(c))


def _procurar_jogos(raizes):
    jogos, vistos = {}, {}
    for pasta in _sem_repetir([b for r in raizes for b in _bibliotecas(r)]):
        for arq in pasta.glob("steamapps/appmanifest_*.acf"):
            antes = _manifestos.get(arq)
            try:
                s = arq.stat()
                if not antes or antes[:2] != (s.st_mtime_ns, s.st_size):
                    antes = (s.st_mtime_ns, s.st_size, _jogo(arq))
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                if not antes:  # se a Steam está gravando o arquivo agora, vale o que ele dizia antes
                    continue
            vistos[arq] = antes
            if j := antes[2]:
                jogos.setdefault(j["id"], j)
    _manifestos.clear()
    _manifestos.update(vistos)
    return sorted(jogos.values(), key=_ordem)


def _procurar_capas(raizes, idents):
    """{id: (arquivo, data)}. A Steam já guardou as capas de três jeitos, e um PC pode ter os três."""
    capas = {}
    for raiz in raizes:
        cache, da_pessoa = raiz / "appcache/librarycache", {}
        for arq in raiz.glob("userdata/*/config/grid/*p.*"):  # capa trocada pela pessoa na própria Steam
            da_pessoa.setdefault(arq.stem[:-1], []).append(arq)
        for ident in idents - capas.keys():
            for lista in (lambda: da_pessoa.get(ident, []),
                          lambda: [a for n in CAPAS for meio in ("", "*/") for a in cache.glob(f"{ident}/{meio}{n}*")],
                          lambda: cache.glob(f"{ident}_{CAPAS[0]}*")):
                if achadas := [(s.st_mtime_ns, a) for a in lista() if (s := _medir(a))]:
                    data, arq = max(achadas)
                    capas[ident] = (arq, data)
                    break
    return capas


def _medir(arq):
    try:
        s = arq.stat()
    except OSError:
        return None
    return s if arq.suffix in (".jpg", ".png", ".webp") and 0 < s.st_size <= MAIOR_CAPA else None


def _atualizar():
    with trava:
        if _lido["quando"] is None or time.monotonic() - _lido["quando"] > VALIDADE:
            raizes = _sem_repetir([p for p in acoes.pastas_steam() if (p / "steamapps").is_dir()])
            jogos = _procurar_jogos(raizes)
            _lido.update(achou=bool(raizes), jogos=jogos, capas=_procurar_capas(raizes, {j["id"] for j in jogos}),
                         quando=time.monotonic())
        return dict(_lido)


def listar():
    """{"jogos": [{id, nome, capa}]}, na ordem em que aparecem, ou também um "aviso" se não houver nenhum.
    capa muda quando a imagem muda, para o celular saber que precisa buscar de novo."""
    d = _atualizar()
    if not d["jogos"]:
        return {"jogos": [], "aviso": "Nenhum jogo da Steam instalado neste PC" if d["achou"]
                else "Não encontrei a Steam neste PC"}
    return {"jogos": [{"id": j["id"], "nome": j["nome"],
                       **({"capa": f"{d['capas'][j['id']][1]:x}"} if j["id"] in d["capas"] else {})} for j in d["jogos"]]}


def ler_capa(ident):
    """(imagem, tipo) da capa de um jogo."""
    if ident not in (capas := _atualizar()["capas"]):
        raise Erro("Sem capa")
    dados = capas[ident][0].read_bytes()
    # A capa escolhida pela pessoa pode ter a extensão de um formato e ser de outro.
    for tipo, comeco in (("jpeg", b"\xff\xd8"), ("png", b"\x89PNG"), ("webp", b"RIFF")):
        if dados.startswith(comeco):
            return dados, f"image/{tipo}"
    raise Erro("Sem capa")


def abrir(ident):
    if not any(j["id"] == ident for j in _atualizar()["jogos"]):
        raise Erro("Este jogo não está mais instalado")
    return acoes.apertar({"abrir": f"steam://rungameid/{ident}"})
