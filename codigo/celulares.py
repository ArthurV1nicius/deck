"""Celulares que podem acionar os botões. Cada um tem a própria chave, para dar para remover só um.

O link e o código QR levam um convite, que vale para um celular só. O celular o troca pela
chave dele e a guarda. Aqui fica apenas o resumo da chave, que não serve para entrar.
"""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

from config import DADOS, RAIZ

ARQUIVO = DADOS / "celulares.json"
MAXIMO = 40  # além disso sai o que não aparece há mais tempo
GRAVAR_CADA = 600  # segundos entre as gravações do último uso
# Até a versão anterior todos usavam a mesma chave, guardada em um destes arquivos.
ANTIGAS = (DADOS / ".token", RAIZ / ".token")
versao = 0  # muda quando um celular entra ou sai
_trava = threading.RLock()
_lista = None  # [{"id", "nome", "meio", "desde", "visto", "resumo"}]
_convites = {}  # {"usb" ou "wifi": convite}
_gravado = 0.0


def _resumo(chave):
    return hashlib.sha256(chave.encode()).hexdigest()


def _ler():
    global _lista
    if _lista is None:
        try:
            _lista = [c for c in json.loads(ARQUIVO.read_text(encoding="utf-8")) if c["id"] and c["resumo"]]
        except (OSError, ValueError, KeyError, TypeError):
            _lista = []  # primeira vez, ou arquivo estragado: os celulares leem o código de novo
    return _lista


def _gravar():
    global _gravado
    novo = ARQUIVO.with_suffix(".novo")
    with os.fdopen(os.open(novo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(_ler(), f, ensure_ascii=False, indent=1)
    novo.replace(ARQUIVO)
    _gravado = time.monotonic()


def chave_antiga():
    """A chave que todos usavam, ou "" se ela não vale mais."""
    for arq in ANTIGAS:
        try:
            if valor := arq.read_text(encoding="utf-8").strip():
                return valor
        except (OSError, ValueError):
            pass
    return ""


def e_antiga(chave):
    antiga = chave_antiga()
    return bool(antiga) and hmac.compare_digest(chave.encode(), antiga.encode())


def convite(meio):
    """O convite que está valendo para o link do cabo ou do Wi-Fi."""
    with _trava:
        return _convites.setdefault(meio, secrets.token_urlsafe(18))


def conectar(chave, nome, meio):
    """Troca um convite, ou a chave antiga, pela chave de um celular novo. None se não valer.

    Quem já tem chave própria continua com ela.
    """
    global versao
    with _trava:
        if quem(chave):
            return chave
        usado = next((m for m, c in _convites.items() if hmac.compare_digest(chave.encode(), c.encode())), None)
        if not usado and not e_antiga(chave):
            return None
        nova, agora = secrets.token_urlsafe(18), int(time.time())
        lista = _ler()
        lista.append({"id": secrets.token_hex(4), "nome": nome, "meio": meio, "desde": agora, "visto": agora,
                      "resumo": _resumo(nova)})
        while len(lista) > MAXIMO:
            lista.remove(min(lista, key=lambda c: c.get("visto", 0)))
        try:
            _gravar()
        except OSError:
            lista.pop()  # sem guardar, a chave se perderia ao reiniciar o Deck: o celular tenta de novo
            raise
        _convites.pop(usado, None)
        versao += 1
        return nova


def quem(chave):
    """O celular dono da chave, ou None."""
    resumo = _resumo(chave)
    with _trava:
        c = next((c for c in _ler() if hmac.compare_digest(c["resumo"], resumo)), None)
        if c:
            c["visto"] = int(time.time())
            if time.monotonic() - _gravado > GRAVAR_CADA:
                try:
                    _gravar()
                except OSError:
                    pass  # disco cheio: só o último uso deixa de ser guardado
        return c


def listar():
    """Para a aba Conexão, do usado há menos tempo para o mais antigo."""
    with _trava:
        campos = ("id", "nome", "meio", "desde", "visto")
        return sorted(({k: c.get(k) for k in campos} for c in _ler()), key=lambda c: -(c["visto"] or 0))


def remover(ident):
    """O celular para de funcionar na hora. A chave antiga, que ele pode ter guardado, também deixa de valer."""
    global versao
    with _trava:
        _ler()[:] = [c for c in _ler() if c["id"] != ident]
        _gravar()
        for arq in ANTIGAS:
            arq.unlink(missing_ok=True)
        _convites.clear()
        versao += 1
