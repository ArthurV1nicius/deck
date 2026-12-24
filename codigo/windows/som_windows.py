"""Volume de cada aplicativo e escolha da saída de som, pelo misturador de volume do Windows."""
import re
from pathlib import PureWindowsPath

from comum_windows import caminho_do_processo, descricao, no_fio
from config import Erro

com = no_fio("deck-som")
LIGADOS = 1  # aparelhos conectados e ativos


def _util():
    from pycaw.utils import AudioUtilities  # só aqui: precisa ser carregado na linha de execução do som
    return AudioUtilities


def _nome(aparelho):
    return aparelho.FriendlyName or "Saída de som"


def _padrao():
    """Aparelho que está tocando, ou None se o PC não tem nenhum."""
    import comtypes
    try:
        return _util().GetSpeakers()
    except comtypes.COMError:
        return None


def _saidas():
    padrao = _padrao()
    lista = []
    for a in _util().GetAllDevices(0, LIGADOS):
        partes = re.fullmatch(r"(.+?) \((.+)\)", _nome(a))  # "Fones (Realtek Audio)"
        lista.append({"id": a.id, "nome": partes[1] if partes else _nome(a), "detalhe": partes[2] if partes else "",
                      "atual": bool(padrao) and a.id == padrao.id})
    # Dois "Alto-falantes": o nome da placa é o que diferencia.
    nomes = [s["nome"] for s in lista]
    for s in lista:
        if nomes.count(s["nome"]) > 1 and s["detalhe"]:
            s["nome"], s["detalhe"] = s["detalhe"], s["nome"]
    return lista


def _sessoes():
    """(processo, controle de volume) de cada som aberto, em todas as saídas."""
    import comtypes
    from pycaw.api.audiopolicy import IAudioSessionControl2
    from pycaw.utils import AudioSession
    for a in _util().GetAllDevices(0, LIGADOS):
        try:
            lista = a.AudioSessionManager.GetSessionEnumerator()
            sessoes = [AudioSession(lista.GetSession(i).QueryInterface(IAudioSessionControl2))
                       for i in range(lista.GetCount())]
        except comtypes.COMError:
            continue  # a saída foi desligada neste instante
        for s in sessoes:
            try:
                if s.State != 2 and s.ProcessId:  # 2: já terminou; processo 0: sons do próprio Windows
                    yield s.ProcessId, s.SimpleAudioVolume
            except comtypes.COMError:
                continue  # o programa fechou neste instante


def _apps():
    """Agrupa os sons por programa: um navegador abre vários."""
    grupos = {}
    for pid, v in _sessoes():
        exe = caminho_do_processo(pid)
        chave = PureWindowsPath(exe).stem.lower() or "programa"
        g = grupos.setdefault(chave, {"id": chave, "nome": descricao(exe) or chave[:1].upper() + chave[1:],
                                      "volume": 0, "mudo": True, "controles": []})
        g["volume"] = max(g["volume"], round(v.GetMasterVolume() * 100))
        g["mudo"] = g["mudo"] and bool(v.GetMute())
        g["controles"].append(v)
    return sorted(grupos.values(), key=lambda g: g["nome"].casefold())


@com
def saidas():
    return _saidas()


@com
def apps():
    return [{k: v for k, v in g.items() if k != "controles"} for g in _apps()]


@com
def ler():
    p = _padrao()
    v = p and p.EndpointVolume
    return {"geral": v and {"volume": round(v.GetMasterVolumeLevelScalar() * 100), "mudo": bool(v.GetMute())},
            "apps": apps(), "saidas": _saidas()}


@com
def mudar(alvo, acao, valor):
    """alvo: "" para o volume geral ou o id de um programa. acao: volume ou mudo."""
    if not valor.isdecimal():
        raise Erro("Valor inválido")
    n = min(int(valor), 100)
    if not alvo:
        p = _padrao()
        if not p:
            raise Erro("Nenhuma saída de som no PC")
        if acao == "volume":
            p.EndpointVolume.SetMasterVolumeLevelScalar(n / 100, None)
        else:
            p.EndpointVolume.SetMute(min(n, 1), None)
        return
    grupo = next((g for g in _apps() if g["id"] == alvo), None)
    if not grupo:
        raise Erro("Este programa parou de tocar")
    for v in grupo["controles"]:
        v.SetMasterVolume(n / 100, None) if acao == "volume" else v.SetMute(min(n, 1), None)


@com
def silenciar(alvo, modo=None):
    """Muda só o som de um programa. Devolve True se ele ficou mudo, ou None se não está tocando."""
    grupo = next((g for g in _apps() if g["id"] == alvo), None)
    if not grupo:
        if modo:  # em uma sequência, um programa calado não impede as próximas ações
            return None
        raise Erro("Este programa não está com som agora")
    mudo = modo == "desligar" if modo else not grupo["mudo"]
    for v in grupo["controles"]:
        v.SetMute(int(mudo), None)
    return mudo


@com
def trocar_saida(qual):
    """Usa a saída pedida, ou a seguinte da lista ("proxima"). Devolve o nome dela."""
    lista = _saidas()
    if not lista:
        raise Erro("Nenhuma saída de som no PC")
    if qual == "proxima":
        atual = next((n for n, s in enumerate(lista) if s["atual"]), -1)
        nova = lista[(atual + 1) % len(lista)]
    else:
        nova = next((s for s in lista if s["id"] == qual), None)
    if not nova:
        raise Erro("Esta saída de som não está ligada")
    from pycaw.constants import ERole
    _util().SetDefaultDevice(nova["id"], [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
    return nova["nome"]


def _microfone():
    """Controle do microfone padrão, ou None se não há microfone."""
    import comtypes
    from pycaw.api.endpointvolume import IAudioEndpointVolume
    try:
        m = _util().GetMicrophone()
    except comtypes.COMError:
        return None
    return m.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)


@com
def estado():
    """(microfone mudo, som mudo); None quando não há aparelho."""
    m, p = _microfone(), _padrao()
    return m and bool(m.GetMute()), p and bool(p.EndpointVolume.GetMute())


@com
def botao(acao, modo=None):
    """Botões de volume. modo: "ligar" ou "desligar", para mudo e microfone. Devolve o volume geral."""
    p = _padrao()
    alvo = _microfone() if acao == "microfone" else p and p.EndpointVolume
    if not alvo:
        raise Erro("Nenhum microfone no PC" if acao == "microfone" else "Nenhuma saída de som no PC")
    if acao in ("mudo", "microfone"):
        alvo.SetMute(int(modo == "desligar" if modo else not alvo.GetMute()), None)
    else:
        v = round(alvo.GetMasterVolumeLevelScalar() * 100) + (2 if acao == "aumentar" else -2)
        alvo.SetMasterVolumeLevelScalar(max(0, min(100, v)) / 100, None)


@com
def volume_geral():
    p = _padrao()
    return p and round(p.EndpointVolume.GetMasterVolumeLevelScalar() * 100)
