"""Atualização pelo editor: vê no GitHub se há versão nova, baixa, experimenta e troca os arquivos do Deck.

Só vale a versão da main que passou nos testes. A troca é feita por outro processo, que continua vivo enquanto o Deck
reinicia: se a versão nova não abrir, ele põe a anterior de volta. As telas do usuário ficam em outra pasta.
"""
import functools
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import PurePosixPath
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import config
from comum import SEM_JANELA
from config import RAIZ, Erro
from plataforma import sessao

REPOSITORIO = "ArthurV1nicius/deck"
API = f"https://api.github.com/repos/{REPOSITORIO}/"
ZIP = f"https://codeload.github.com/{REPOSITORIO}/zip/"
GIT = f"https://github.com/{REPOSITORIO}"
PASTA = RAIZ / ".atualizacao"  # no mesmo disco do Deck: trocar é só mudar as pastas de nome
NOVA, ANTERIOR, PEDIDO = PASTA / "nova", PASTA / "anterior", PASTA / "pedido.json"
VALIDADE = 6 * 3600  # segundos até perguntar de novo ao GitHub sem ninguém pedir
LIMITE = 100_000_000
_achada = {"quando": None, "nova": None, "teste": False}
_trava = threading.Lock()


# --- a versão instalada ---
@functools.lru_cache(maxsize=None)  # a que está rodando, mesmo que copiem outros arquivos por cima
def instalada():
    """Código e data da versão, ou (None, None). O GitHub os escreve no versao.txt ao criar o ZIP."""
    try:
        partes = (RAIZ / "codigo/versao.txt").read_text(encoding="utf-8").split()
        if len(partes) == 2 and re.fullmatch(r"[0-9a-f]{40}", partes[0]):
            return partes[0], partes[1]
        return tuple(_git("log", "-1", "--format=%H %cI").split()) if (RAIZ / ".git").exists() else (None, None)
    except (OSError, ValueError, Erro):
        return None, None


def _clone():
    """Se a pasta é um clone do git, e não os arquivos do ZIP."""
    return (RAIZ / ".git").exists() and "Format" in (RAIZ / "codigo/versao.txt").read_text(encoding="utf-8")


def _git(*args):
    try:
        r = subprocess.run(["git", "-C", str(RAIZ), *args], capture_output=True, encoding="utf-8", errors="replace",
                           timeout=60, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                           **SEM_JANELA)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Erro(f"O git não respondeu: {e}") from None
    if r.returncode:
        raise Erro("O git não aceitou: " + (r.stderr.strip().splitlines() or ["erro sem explicação"])[-1])
    return r.stdout.strip()


# --- o que fica anotado entre uma vez e outra ---
def _anotacoes():
    try:
        dados = json.loads((config.DADOS / "atualizacao.json").read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _anotar(**campos):
    novo = config.DADOS / "atualizacao.json.novo"
    novo.write_text(json.dumps({**_anotacoes(), **campos}, ensure_ascii=False), encoding="utf-8")
    novo.replace(config.DADOS / "atualizacao.json")


def mudar_aviso(ligar):
    _anotar(avisar=bool(ligar))


# --- a versão do GitHub ---
def _pedir(url, limite=5_000_000):
    try:
        with urlopen(Request(url, headers={"User-Agent": "Deck"}), timeout=15) as r:
            dados = r.read(limite + 1)
    except HTTPError as e:
        e.close()
        erro = Erro("O GitHub pediu para esperar. Tente de novo daqui a uma hora" if e.code in (403, 429)
                    else f"O GitHub não atendeu ao pedido (erro {e.code})")
        erro.codigo = e.code
        raise erro from None
    except OSError:
        raise Erro("Não consegui falar com o GitHub. Confira a internet") from None
    if len(dados) > limite:
        raise Erro("O GitHub mandou um arquivo maior que o esperado")
    return dados


def _consultar(caminho):
    """Resposta da API, ou None se ela não conhece o que foi pedido."""
    try:
        return json.loads(_pedir(API + caminho))
    except Erro as e:
        if getattr(e, "codigo", 0) in (404, 422):
            return None
        raise


def _ultima():
    """A versão mais nova da main que passou nos testes."""
    r = _consultar("actions/workflows/testes.yml/runs?branch=main&event=push&status=success&per_page=1")
    testes = (r or {}).get("workflow_runs")
    achada = testes[0]["head_sha"] if testes else (_consultar("commits/main") or {}).get("sha")
    if not re.fullmatch(r"[0-9a-f]{40}", str(achada)):
        raise Erro("O GitHub não disse qual é a versão mais nova")
    return achada


def _comparar(de, para):
    """O que há de novo, ou None se não há. O segundo valor diz se a instalada é uma versão de teste, fora da main."""
    if de == para:
        return None, False
    c = de and _consultar(f"compare/{de}...{para}")
    if not c:  # não dá para saber qual versão é esta: oferece a da main, sem a lista
        return {"para": para, "data": None, "mudancas": []}, False
    if c["status"] in ("behind", "identical"):
        return None, c["status"] == "behind"
    mudancas = [m["commit"]["message"].splitlines()[0] for m in reversed(c["commits"]) if len(m["parents"]) < 2]
    data = c["commits"][-1]["commit"]["committer"]["date"] if c["commits"] else None
    return {"para": para, "data": data, "mudancas": mudancas}, c["status"] == "diverged"


def procurar(agora=False):
    """Pergunta ao GitHub. Sem alguém pedir, só se o aviso estiver ligado e a última resposta já for antiga."""
    vista = _achada["quando"]
    if agora or _anotacoes().get("avisar", True) and (vista is None or time.monotonic() - vista > VALIDADE):
        nova, teste = _comparar(instalada()[0], _ultima())
        _achada.update(quando=time.monotonic(), nova=nova, teste=teste)
    return situacao()


def situacao():
    """O que já se sabe, sem usar a internet."""
    versao, data = instalada()
    notas = _anotacoes()
    return {"versao": versao, "data": data, "avisar": notas.get("avisar", True), "falhou": notas.get("falhou"),
            "motivo": notas.get("motivo", ""), "vista": _achada["quando"] is not None, "nova": _achada["nova"],
            "teste": _achada["teste"]}


# --- baixar e experimentar ---
def _extrair(dados, para):
    """Põe a versão baixada em NOVA. O GitHub guarda tudo dentro de uma pasta, que fica de fora."""
    try:
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            if z.comment.decode("ascii", "replace") != para:
                raise Erro("O GitHub mandou outra versão. Tente de novo")
            if sum(i.file_size for i in z.infolist()) > LIMITE:
                raise Erro("A versão nova é maior que o esperado")
            for i in z.infolist():
                partes = PurePosixPath(i.filename).parts
                if i.filename.startswith("/") or any(p == ".." or "\\" in p or ":" in p for p in partes):
                    raise Erro("O arquivo baixado tem um nome inválido")
                if i.is_dir() or len(partes) < 2:
                    continue
                destino = NOVA.joinpath(*partes[1:])
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(z.read(i))  # confere se o conteúdo chegou inteiro
                destino.chmod(0o755 if i.external_attr >> 16 & 0o100 else 0o644)
    except (zipfile.BadZipFile, EOFError, ValueError):
        raise Erro("O arquivo baixado chegou com defeito. Tente de novo") from None
    if not (NOVA / "deck.py").is_file() or not (NOVA / "codigo/servidor.py").is_file():
        raise Erro("O arquivo baixado não parece ser o Deck")


def _experimentar():
    """Carrega a versão nova neste PC, sem ligá-la: falta de pacote ou Python antigo aparece antes da troca."""
    try:
        r = subprocess.run([*sessao.PYTHON, "-B", "-c", "import sys; sys.path.insert(0, ''); import deck"], cwd=NOVA,
                           capture_output=True, encoding="utf-8", errors="replace", timeout=60,
                           stdin=subprocess.DEVNULL, **SEM_JANELA)
    except subprocess.TimeoutExpired:
        raise Erro("A versão nova não abriu neste PC, e nada foi mudado") from None
    if r.returncode:
        motivo = (r.stderr.strip().splitlines() or ["sem explicação"])[-1]
        if "ModuleNotFoundError" in motivo and config.WINDOWS:
            raise Erro("A versão nova usa um pacote que falta neste PC. Rode no terminal e tente de novo:\n"
                       f'python -m pip install -r "{NOVA / "requisitos-windows.txt"}"')
        raise Erro(f"A versão nova não funciona neste PC, e nada foi mudado: {motivo}")


def _preparar_git(para):
    if (ramo := _git("rev-parse", "--abbrev-ref", "HEAD")) != "main":
        raise Erro(f"Esta pasta está no branch {ramo} do git. Para atualizar, volte antes: git switch main")
    if _git("status", "--porcelain", "--untracked-files=no"):
        raise Erro("Há arquivos do Deck mudados nesta pasta. Guarde as mudanças no git antes de atualizar")
    _git("fetch", "-q", GIT, "main")
    try:
        _git("merge-base", "--is-ancestor", "HEAD", para)
    except Erro:
        raise Erro("Esta pasta tem versões próprias no git, que não estão na main do GitHub. Junte as duas pelo git") \
            from None


def atualizar(para):
    """Deixa tudo pronto e chama o processo que faz a troca. Até ele começar, nada mudou no Deck."""
    if not _trava.acquire(blocking=False):
        raise Erro("A atualização já está em andamento")
    try:
        if not _achada["nova"] or para != _achada["nova"]["para"]:
            raise Erro("Procure a versão nova outra vez antes de atualizar")
        if not os.access(RAIZ, os.W_OK):
            raise Erro(f"O seu usuário não pode mudar os arquivos em {RAIZ}")
        if clone := _clone():
            _preparar_git(para)
        shutil.rmtree(NOVA, ignore_errors=True)
        NOVA.mkdir(parents=True)
        _extrair(_pedir(ZIP + para, LIMITE), para)
        _experimentar()
        PEDIDO.write_text(json.dumps({
            "de": instalada()[0], "para": para, "clone": clone, "servico": sessao.e_o_servico(),
            "opcoes": [a for a in sys.argv[1:] if a == "--usb"]}), encoding="utf-8")
        with open(PASTA / "registro.txt", "wb") as registro:
            subprocess.Popen([*sessao.PYTHON, str(RAIZ / "deck.py"), "--trocar-versao"], cwd=RAIZ,
                             stdin=subprocess.DEVNULL, stdout=registro, stderr=registro, start_new_session=True,
                             **SEM_JANELA)
    except BaseException as e:
        _trava.release()
        if isinstance(e, OSError):
            raise Erro(f"Não consegui preparar a atualização: {e}") from None
        raise
    # Daqui em diante a trava fica fechada: o outro processo reinicia o Deck, dando certo ou não.


# --- trocar, no outro processo ---
def _mover(origem, destino):
    for tentativa in range(20):
        try:
            return os.rename(origem, destino)
        except PermissionError:  # no Windows, o antivírus pode estar lendo a pasta neste instante
            if tentativa == 19:
                raise
            time.sleep(0.1)


def _trocar_pastas():
    """Põe cada item da versão nova no lugar do atual, que vai para ANTERIOR. Devolve como desfazer."""
    shutil.rmtree(ANTERIOR, ignore_errors=True)
    ANTERIOR.mkdir()
    feitos = []

    def mover(origem, destino):
        _mover(origem, destino)
        feitos.append((origem, destino))

    def desfazer():
        while feitos:
            origem, destino = feitos.pop()
            _mover(destino, origem)
    try:
        for nome in sorted(p.name for p in NOVA.iterdir()):
            if (RAIZ / nome).exists():
                mover(RAIZ / nome, ANTERIOR / nome)
            mover(NOVA / nome, RAIZ / nome)
    except OSError:
        desfazer()
        raise
    return desfazer


def _trocar_git(pedido):
    _git("merge", "-q", "--ff-only", pedido["para"])
    return lambda: _git("reset", "-q", "--keep", pedido["de"])


def _abriu(para, espera=30):
    from programa import pedir  # aqui dentro porque ele também usa este módulo
    fim = time.monotonic() + espera
    while time.monotonic() < fim:
        try:
            if pedir("/api/versao", espera=2).get("versao") == para:
                return True
        except Erro as e:
            if getattr(e, "codigo", 0) == 404:  # versão de antes de existir a atualização
                return True
        time.sleep(0.3)
    return False


def trocar_versao():
    """O processo que troca os arquivos e reinicia o Deck."""
    from programa import reiniciar
    pedido = json.loads(PEDIDO.read_text(encoding="utf-8"))
    PEDIDO.unlink()  # vale uma vez só
    time.sleep(0.5)  # a resposta precisa chegar ao editor antes de o Deck parar
    motivo = ""
    try:
        desfazer = _trocar_git(pedido) if pedido["clone"] else _trocar_pastas()
        reiniciar(pedido["servico"], pedido["opcoes"])
        if _abriu(pedido["para"]):
            _anotar(falhou=None, motivo="")
            return shutil.rmtree(NOVA, ignore_errors=True)
        motivo = "Ela não abriu neste PC"
        desfazer()
    except (OSError, Erro) as e:
        motivo = motivo or str(e)
        print(e, flush=True)
    _anotar(falhou=pedido["para"], motivo=motivo)
    reiniciar(pedido["servico"], pedido["opcoes"])
