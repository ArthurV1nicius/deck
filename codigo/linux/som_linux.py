"""Volume de cada aplicativo e escolha da saída de som, pelo pactl (PipeWire ou PulseAudio)."""
import json
import re
import shutil

from comum import consultar
from config import Erro
from pacotes import como_instalar

# Nomes técnicos que alguns programas dão ao próprio som; o nome do programa diz mais.
GENERICOS = re.compile(r"WEBRTC|ALSA plug-in|audio-src|Chromium|^playback", re.I)


def _texto(s):
    """O pactl escreve cada byte de um acento como um caractere separado; junta de volta."""
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def _pactl(*args):
    saida = consultar("pactl", "-f", "json", *args)
    if saida is None:
        raise Erro("Sem resposta do servidor de som" if shutil.which("pactl")
                   else ": ".join(filter(None, como_instalar("pactl"))))
    try:
        dados = json.loads(saida, strict=False)
    except ValueError:
        raise Erro("Não entendi a resposta do servidor de som")
    if "(null)" in saida and args[0] == "list":
        _recuperar_nomes(dados, consultar("pactl", *args) or "")
    return dados


def _recuperar_nomes(dados, texto):
    """Algumas versões do pactl trocam nomes com acento por "(null)" no JSON; no texto eles saem certos."""
    blocos = {}
    for bloco in re.split(r"\n(?=\S)", texto):
        if n := re.match(r"[^#\n]*#(\d+)", bloco):
            blocos[int(n[1])] = bloco
    for item in dados:
        bloco = blocos.get(item["index"], "")

        def achar(padrao, atual):
            achado = re.search(padrao, bloco, re.M) if atual == "(null)" else None
            return achado[1] if achado else "" if atual == "(null)" else atual
        item["description"] = achar(r"^\tDescription: (.*)$", item.get("description"))
        for porta in item.get("ports") or []:
            porta["description"] = achar(rf"^\t\t{re.escape(porta['name'])}: (.*?) \(type: ",
                                         porta["description"]) or porta["name"]
        propriedades = item.get("properties", {})
        for k, v in propriedades.items():
            propriedades[k] = achar(rf'^\t\t{re.escape(k)} = "(.*)"$', v)


def _mandar(*args):
    if consultar("pactl", *args) is None:
        raise Erro("O PC não aceitou a mudança de som")


def _volume(item):
    canais = [int(c["value_percent"].rstrip("% ")) for c in item.get("volume", {}).values()]
    return max(canais, default=0)


def _saidas(sinks, padrao):
    """Uma entrada por saída. Fone e caixa às vezes são conectores ("ports") da mesma placa."""
    lista = []
    for s in sinks:
        atual = s["name"] == padrao
        todos = s.get("ports") or []
        ports = [p for p in todos if p.get("availability") != "not available"
                 or (atual and p["name"] == s.get("active_port"))]
        nome = _texto(s.get("description") or s["name"])
        if len(ports) > 1:
            lista += [{"id": f"{s['name']}|{p['name']}", "nome": _texto(p["description"]),
                       "detalhe": nome, "atual": atual and p["name"] == s.get("active_port")}
                      for p in ports]
        elif ports or not todos or atual:  # sem nada ligado (HDMI solto), não mostra
            lista.append({"id": s["name"], "nome": nome, "detalhe": "", "atual": atual})
    return lista


def _apps():
    """Agrupa os sons por programa: um navegador abre um por aba."""
    grupos = {}
    for i in _pactl("list", "sink-inputs"):
        p = i.get("properties", {})
        if p.get("media.role") == "event":
            continue  # sons curtos de aviso
        nome = _texto(p.get("application.name") or p.get("media.name") or "")
        binario = _texto(p.get("application.process.binary") or "").rsplit("/", 1)[-1]
        if binario and (not nome or GENERICOS.search(nome)):
            nome = binario[:1].upper() + binario[1:]
        chave = binario or nome or "Programa"
        g = grupos.setdefault(chave, {"id": chave, "nome": nome or "Programa",
                                      "volume": 0, "mudo": True, "indices": []})
        g["volume"] = max(g["volume"], _volume(i))
        g["mudo"] = g["mudo"] and bool(i.get("mute"))
        g["indices"].append(str(i["index"]))
    return sorted(grupos.values(), key=lambda g: g["nome"].casefold())


def saidas():
    return _saidas(_pactl("list", "sinks"), _pactl("info").get("default_sink_name"))


def apps():
    return [{k: v for k, v in g.items() if k != "indices"} for g in _apps()]


def ler():
    sinks, padrao = _pactl("list", "sinks"), _pactl("info").get("default_sink_name")
    geral = next((s for s in sinks if s["name"] == padrao), None)
    return {"geral": geral and {"volume": _volume(geral), "mudo": bool(geral.get("mute"))},
            "apps": apps(), "saidas": _saidas(sinks, padrao)}


def mudar(alvo, acao, valor):
    """alvo: "" para o volume geral ou o id de um programa. acao: volume ou mudo."""
    if not valor.isdecimal():
        raise Erro("Valor inválido")
    n = min(int(valor), 100)
    argumento, tipo = (f"{n}%", "volume") if acao == "volume" else (str(min(n, 1)), "mute")
    if not alvo:
        return _mandar(f"set-sink-{tipo}", "@DEFAULT_SINK@", argumento)
    grupo = next((g for g in _apps() if g["id"] == alvo), None)
    if not grupo:
        raise Erro("Este programa parou de tocar")
    for indice in grupo["indices"]:
        _mandar(f"set-sink-input-{tipo}", indice, argumento)


def silenciar(alvo, modo=None):
    """Muda só o som de um programa. Devolve True se ele ficou mudo, ou None se não está tocando."""
    grupo = next((g for g in _apps() if g["id"] == alvo), None)
    if not grupo:
        if modo:  # em uma sequência, um programa calado não impede as próximas ações
            return None
        raise Erro("Este programa não está com som agora")
    mudo = modo == "desligar" if modo else not grupo["mudo"]
    mudar(alvo, "mudo", str(int(mudo)))
    return mudo


def trocar_saida(qual):
    """Usa a saída pedida, ou a seguinte da lista ("proxima"). Devolve o nome dela."""
    lista = saidas()
    if not lista:
        raise Erro("Nenhuma saída de som no PC")
    if qual == "proxima":
        atual = next((n for n, s in enumerate(lista) if s["atual"]), -1)
        nova = lista[(atual + 1) % len(lista)]
    else:
        nova = next((s for s in lista if s["id"] == qual), None)
    if not nova:
        raise Erro("Esta saída de som não está ligada")
    sink, _, port = nova["id"].partition("|")
    if port:
        _mandar("set-sink-port", sink, port)
    _mandar("set-default-sink", sink)
    return nova["nome"]
