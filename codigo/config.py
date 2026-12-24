"""Onde ficam os botões e as chaves do usuário, separados dos arquivos do programa."""
import hashlib
import json
import os
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent  # onde fica o deck.py
RECURSOS = RAIZ / "recursos"
WINDOWS = sys.platform == "win32"
DADOS = Path(os.environ.get("APPDATA" if WINDOWS else "XDG_CONFIG_HOME") or Path.home() / ".config") / "deck"
BLOQUEAR = "rundll32.exe user32.dll,LockWorkStation" if WINDOWS else "loginctl lock-session"
PORTA_PROGRAMA = int(os.environ.get("DECK_PORTA_PROGRAMA", "8766"))
BOTOES = DADOS / "botoes.json"
ICONES = DADOS / "icones"
trava = threading.Lock()


class Erro(Exception):
    """Erro com mensagem que pode aparecer na tela."""


def preparar():
    """Cria a pasta do usuário, trazendo os botões e a chave de versões antigas."""
    ICONES.mkdir(parents=True, exist_ok=True)
    DADOS.chmod(0o700)
    if not BOTOES.exists():
        antigo = RAIZ / "botoes.json"
        if antigo.exists():
            shutil.copyfile(antigo, BOTOES)
        else:
            texto = (RECURSOS / "botoes-padrao.json").read_text(encoding="utf-8")
            if WINDOWS:
                texto = texto.replace("loginctl lock-session", BLOQUEAR)
            BOTOES.write_text(texto, encoding="utf-8")
    acrescentar_novidades()


def acrescentar_novidades():
    """Atualiza os botões de quem já usava uma versão anterior."""
    from grade import atualizar_tela_pc, converter  # aqui dentro porque estes módulos também usam este
    from plataforma import sistema
    tem_video = sistema.tem_video
    try:
        config, versao = ler_com_versao()
        novidades = config.get("novidades", 0)
        if novidades < 1:  # telas Som e PC; se forem apagadas, não voltam
            tipos = {p.get("tipo") for p in config["paginas"]}
            config["paginas"] += [{"nome": nome, "tipo": tipo, "botoes": []}
                                  for nome, tipo in (("Som", "som"), ("PC", "sistema"))
                                  if tipo not in tipos]
            for p in config["paginas"]:
                if p.get("tipo") in ("spotify", "obs"):
                    p.setdefault("programas", [p["tipo"]])
        mudou = converter(config, tem_video)
        if novidades < 4:
            copia = DADOS / "botoes.antes-dos-graficos.json"
            if atualizar_tela_pc(config, tem_video()) and not copia.exists():
                shutil.copyfile(BOTOES, copia)
        if mudou or novidades < 4:
            # A versão anterior do Deck não entende a grade nova: guarda uma cópia para ela.
            copia = DADOS / "botoes.antes-da-grade.json"
            if novidades < 3 and not copia.exists():
                shutil.copyfile(BOTOES, copia)
            config["novidades"] = 4
            salvar(config, versao)
    except (Erro, AttributeError, TypeError, KeyError):
        pass  # arquivo com erro: o programa mostra a mensagem, e nada é mudado


def segredo(nome, antigo=None):
    """Lê uma chave guardada, criando-a na primeira vez.

    Nunca devolve uma chave vazia: com ela, qualquer pedido sem chave seria aceito.
    """
    arq = DADOS / nome
    with trava:
        if arq.exists():
            if valor := arq.read_text().strip():
                return valor
            arq.unlink(missing_ok=True)  # ficou vazio por disco cheio ou queda de energia
        valor = antigo.read_text().strip() if antigo and antigo.exists() else ""
        # O arquivo aparece pronto e só se ainda não existir: a janela e o servidor podem criá-lo juntos.
        novo = DADOS / f"{nome}.{secrets.token_hex(4)}"
        try:
            with os.fdopen(os.open(novo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(valor or secrets.token_urlsafe(18))
            try:
                os.link(novo, arq)
            except FileExistsError:
                pass  # o outro criou primeiro: vale a dele
            except OSError:  # disco que não aceita dois nomes para um arquivo
                novo.replace(arq)
        finally:
            novo.unlink(missing_ok=True)
        return arq.read_text().strip()


def ler_com_versao():
    try:
        dados = BOTOES.read_bytes()
        config = json.loads(dados)
        config["paginas"]
        return config, hashlib.sha256(dados).hexdigest()[:16]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Erro(f"Erro no botoes.json: {e}")


def ler_config():
    return ler_com_versao()[0]


def _formatar(config):
    """JSON com um botão por linha, fácil de ler e editar à mão."""
    j = lambda v: json.dumps(v, ensure_ascii=False)
    paginas = []
    for p in config["paginas"]:
        campos = [f"      {j(k)}: {j(v)}" for k, v in p.items() if k != "botoes"]
        botoes = ",\n".join("        " + j(b) for b in p["botoes"])
        campos.append(f'      "botoes": [\n{botoes}\n      ]' if botoes else '      "botoes": []')
        paginas.append("    {\n" + ",\n".join(campos) + "\n    }")
    topo = [f"  {j(k)}: {j(v)}" for k, v in config.items() if k != "paginas"]
    topo.append('  "paginas": [\n' + ",\n".join(paginas) + "\n  ]")
    return "{\n" + ",\n".join(topo) + "\n}\n"


def salvar(config, versao):
    """Grava sem risco de arquivo pela metade. Devolve a nova versão, ou None
    se o arquivo mudou desde que foi lido (versao=None grava de qualquer jeito)."""
    with trava:
        if versao is not None:
            try:
                if ler_com_versao()[1] != versao:
                    return None
            except Erro:
                pass  # o arquivo atual está quebrado: gravar é justamente a correção
        if BOTOES.exists():
            shutil.copyfile(BOTOES, DADOS / "botoes.anterior.json")
        temporario = DADOS / "botoes.json.novo"
        temporario.write_text(_formatar(config), encoding="utf-8")
        for tentativa in range(20):
            try:
                temporario.replace(BOTOES)
                break
            except PermissionError:  # no Windows, alguém lendo o arquivo neste instante impede a troca
                if tentativa == 19:
                    raise
                time.sleep(0.05)
        return ler_com_versao()[1]
