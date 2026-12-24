"""O que os botões fazem no Windows. O módulo igual a este, para o Linux, é acoes_linux.py."""
import ctypes
import hashlib
import io
import os
import re
import struct
import subprocess
import tempfile
import threading
import time
import winreg
import zipfile
from ctypes import wintypes
from pathlib import Path, PureWindowsPath
from urllib.request import urlopen

import midia_windows as midia
import navegadores
import som_windows as som
from acoes_comum import TECLAS, VOLUME, criar_apertar, escolha, obs
from comum import SEM_JANELA, para_png
from comum_windows import (SOLTAR, caminho_do_processo, guid, janelas, metodo, no_fio, processo_da_janela,
                           processos, texto, user32)
from conexao import ADB_BAIXADO, achar_adb
from config import DADOS, Erro
from obs_ws import ErroOBS

ADB_SITE = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
# Nomes curtos aceitos em "app": como o programa aparece no menu Iniciar e, se não
# estiver instalado, o site equivalente.
APPS = {
    "spotify": (("spotify",), "https://open.spotify.com"),
    "discord": (("discord", "vesktop"), "https://discord.com/app"),
    "whatsapp": (("whatsapp",), "https://web.whatsapp.com"),
    "vscode": (("visual studio code", "vscodium", "code - oss"), None),
    "steam": (("steam",), None),
    "obs": (("obs studio",), None),
}
# Área de trabalho, barra de tarefas e afins: não são programas.
SISTEMA = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
           "XamlExplorerHostIslandWindow", "ForegroundStaging", "MultitaskingViewFrame", "TaskSwitcherWnd", "#32769"}


# --- teclado ----------------------------------------------------------------
class _Mouse(ctypes.Structure):  # só define o tamanho que o Windows espera
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("dados", wintypes.DWORD),
                ("opcoes", wintypes.DWORD), ("hora", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _Tecla(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("opcoes", wintypes.DWORD),
                ("hora", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _Entrada(ctypes.Structure):
    class _Uma(ctypes.Union):
        _fields_ = [("mouse", _Mouse), ("tecla", _Tecla)]
    _fields_ = [("tipo", wintypes.DWORD), ("e", _Uma)]


# Até 88, os códigos do Linux são os mesmos que o teclado manda ao Windows. Os outros:
CODIGOS = {89: 0x73, 96: 0x11c, 98: 0x135, 99: 0x137, 102: 0x147, 103: 0x148, 104: 0x149, 105: 0x14b,
           106: 0x14d, 107: 0x14f, 108: 0x150, 109: 0x151, 110: 0x152, 111: 0x153, 125: 0x15b,
           **{183 + n: 0x64 + n for n in range(11)}, 194: 0x76}  # F13 a F24


def apertar_teclas(nomes):
    codigos = [CODIGOS.get(TECLAS[n], TECLAS[n]) for n in nomes]

    def mandar(lista, soltar):
        entradas = (_Entrada * len(lista))()
        for e, c in zip(entradas, lista):
            e.tipo = 1
            e.e.tecla = _Tecla(0, c & 0xff, 8 | (1 if c & 0x100 else 0) | (2 if soltar else 0), 0, None)
        return user32.SendInput(len(lista), entradas, ctypes.sizeof(_Entrada)) == len(lista)
    certo = mandar(codigos, False)
    time.sleep(0.02)  # alguns jogos não percebem uma tecla solta no mesmo instante
    if not (mandar(codigos[::-1], True) and certo):
        raise Erro("O Windows bloqueou o atalho nesta tela")


# --- aplicativos instalados -------------------------------------------------
_catalogo = {}  # {identificação: (nome, arquivo .exe ou "")}
_lido = None  # quando o catálogo foi lido
_trava = threading.Lock()


@no_fio("deck-apps", 40, 2)
def _ler_catalogo():
    import comtypes.client

    def ler(funcao):
        try:
            return funcao() or ""
        except (comtypes.COMError, OSError):  # um atalho com defeito não pode esconder os outros
            return ""
    achados = {}
    pasta = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder")
    if pasta:  # a mesma lista do menu Iniciar, com os aplicativos da Microsoft Store
        itens = pasta.Items()
        for n in range(itens.Count):
            i = itens.Item(n)
            achados[i.Path] = (i.Name, ler(lambda i=i: i.ExtendedProperty("System.Link.TargetParsingPath")))
        return achados
    atalho = comtypes.client.CreateObject("WScript.Shell", dynamic=True)
    for base in ("APPDATA", "PROGRAMDATA"):
        menu = Path(os.environ.get(base, "")) / "Microsoft/Windows/Start Menu/Programs"
        for arq in menu.rglob("*.lnk"):
            achados[str(arq)] = (arq.stem, ler(lambda arq=arq: atalho.CreateShortcut(str(arq)).TargetPath))
    return achados


def catalogo(novo=False):
    """Aplicativos do menu Iniciar. Ler leva um instante, por isso a lista fica guardada."""
    global _catalogo, _lido
    with _trava:
        if _lido is None or novo and time.monotonic() - _lido > 5:
            _catalogo = {i: v for i, v in _ler_catalogo().items()
                         if not re.match(r"https?:", i) and not re.match(r"(desinstalar|uninstall)\b", v[0], re.I)
                         and not re.search(r"\.(txt|html?|pdf|url|chm|rtf)$", v[1], re.I)}
            _lido = time.monotonic()
        return _catalogo


def achar_app(nome):
    """Identificação de um aplicativo pelo nome curto ou por ela mesma, ou None."""
    def procurar(apps):
        if nome in apps:
            return nome
        for procurado in APPS.get(nome.lower(), ((nome.casefold(),), None))[0]:
            achados = [(v[0].casefold(), i) for i, v in apps.items()]
            certo = [i for n, i in achados if n == procurado] or [
                i for n, i in sorted(achados) if re.match(re.escape(procurado) + r"\b", n)]
            if certo:
                return certo[0]
        return None
    # Se não está na lista guardada, pode ter sido instalado agora.
    return procurar(catalogo()) or (procurar(catalogo(True)) if time.monotonic() - _lido > 60 else None)


def listar_apps():
    apps = [{"id": i, "nome": nome, "icone": True, "detalhe": ""} for i, (nome, _) in catalogo(True).items()]
    return sorted(apps, key=lambda a: a["nome"].casefold())


def apelidos():
    """Nomes curtos e os aplicativos que cada um pode ser."""
    try:
        achados = {k: achar_app(k) for k in APPS}
    except Erro:
        achados = {}
    return {k: [achados[k]] if achados.get(k) else [k] for k in APPS}


def eh_obs(app):
    return bool(app) and (app == "obs" or catalogo().get(app, ("",))[0].casefold().startswith("obs studio"))


def nomes_janela(app):
    """Nomes, em minúsculas, que a janela de um aplicativo pode ter."""
    try:
        ident = achar_app(app)
    except Erro:
        ident = None
    exe = catalogo()[ident][1] if ident else ""
    nomes = {app, ident or ""}
    # Num site instalado como aplicativo o programa é o navegador, e não identifica nada.
    if exe and "_crx_" not in ident and "proxy" not in exe.lower():
        nomes.add(PureWindowsPath(exe).stem)
    if PureWindowsPath(exe).stem.lower() == "update":  # o Discord e outros são abertos por um atualizador
        nomes = (nomes - {PureWindowsPath(exe).stem}) | {catalogo()[ident][0]}
    return {n.casefold() for n in nomes if n}


def pastas_steam():
    """Onde a Steam pode estar: a pasta que ela anota ao ser instalada, ou a de costume."""
    pastas = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            pastas.append(Path(winreg.QueryValueEx(k, "SteamPath")[0]))
    except OSError:
        pass
    return pastas + [Path(os.environ[v]) / "Steam" for v in ("ProgramFiles(x86)", "ProgramFiles") if v in os.environ]


def achar_icone(app):
    """Imagem do ícone de um aplicativo instalado, ou None."""
    pasta = DADOS / "icones-apps"
    arq = pasta / (hashlib.sha256(app.encode()).hexdigest()[:20] + ".png")
    if not arq.is_file():
        try:
            dados = _icone(app if Path(app).is_file() else f"shell:AppsFolder\\{app}")
        except (Erro, OSError):
            return None
        if not dados:
            return None
        pasta.mkdir(parents=True, exist_ok=True)
        arq.write_bytes(dados)
    return arq


@no_fio("deck-apps", 40, 2)
def _icone(caminho, lado=96):
    item, imagem = ctypes.c_void_p(), wintypes.HBITMAP()
    criar = ctypes.windll.shell32.SHCreateItemFromParsingName
    criar.argtypes = (wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    iid = guid("bcc18b79-ba16-442f-80c4-8a59c30c463b")  # IShellItemImageFactory
    if criar(caminho, None, ctypes.byref(iid), ctypes.byref(item)) != 0 or not item:
        return None
    # GetImage, só o ícone, nunca uma miniatura do arquivo.
    certo = metodo(item, 3, wintypes.SIZE, ctypes.c_int, ctypes.c_void_p)(
        wintypes.SIZE(lado, lado), 4, ctypes.byref(imagem)) == 0
    metodo(item, SOLTAR)()
    if not certo or not imagem:
        return None
    return _para_png(imagem)


def _para_png(imagem):
    gdi = ctypes.WinDLL("gdi32")
    gdi.GetDIBits.argtypes = (wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                              ctypes.c_void_p, wintypes.UINT)
    gdi.CreateCompatibleDC.restype, gdi.CreateCompatibleDC.argtypes = wintypes.HDC, (wintypes.HDC,)
    gdi.DeleteDC.argtypes, gdi.DeleteObject.argtypes = (wintypes.HDC,), (wintypes.HBITMAP,)
    medida = (wintypes.LONG * 8)()  # BITMAP: tipo, largura, altura…
    gdi.GetObjectW.argtypes = (wintypes.HBITMAP, ctypes.c_int, ctypes.c_void_p)
    gdi.GetObjectW(imagem, ctypes.sizeof(medida), medida)
    largura, altura = medida[1], abs(medida[2])  # pode vir menor que o pedido
    # Largura, altura de cima para baixo, 1 plano, 32 bits por ponto.
    formato = struct.pack("<IiiHHIIiiII", 40, largura, -altura, 1, 32, 0, 0, 0, 0, 0, 0) + bytes(12)
    pontos, tela = ctypes.create_string_buffer(largura * altura * 4), gdi.CreateCompatibleDC(None)
    linhas = gdi.GetDIBits(tela, imagem, 0, altura, pontos, ctypes.create_string_buffer(formato), 0)
    gdi.DeleteDC(tela)
    gdi.DeleteObject(imagem)
    if altura < 16 or linhas != altura:
        return None
    return para_png(pontos.raw[:largura * altura * 4], largura, altura)


# --- abrir coisas -----------------------------------------------------------
def abrir(alvo):
    """Abre como um duplo clique. Espera pouco: um programa lento para abrir não é uma falha."""
    falha = []

    def fazer():
        ctypes.windll.ole32.CoInitializeEx(None, 2)
        try:
            os.startfile(alvo)
        except OSError as e:
            falha.append(e)
    fio = threading.Thread(target=fazer, daemon=True)
    fio.start()
    fio.join(1.5)
    if falha:
        raise Erro(f"Não consegui abrir: {falha[0].strerror or falha[0]}")


def rodar(args, **opcoes):
    """Roda um comando sem janela preta. Se ele falhar logo, mostra o motivo."""
    with tempfile.TemporaryFile() as saida:
        try:
            p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=saida, stderr=saida, cwd=Path.home(),
                                 **SEM_JANELA, **opcoes)
            codigo = p.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            return True  # continua aberto: é um programa, não uma falha
        except OSError as e:
            raise Erro(f"Não consegui abrir: {e.strerror}") from None
        if codigo:
            saida.seek(0)
            linhas = saida.read(2000).decode("oem", errors="replace").strip().splitlines()
            raise Erro(linhas[-1][:120] if linhas else f"Falhou (código {codigo})")


def _pasta_dos_perfis(exe):
    """Onde um navegador guarda os perfis, pelo lugar em que ele está instalado."""
    local, dados = Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("APPDATA", ""))
    nome = "Mozilla/Firefox" if exe.stem.lower() == "firefox" else exe.stem  # Zen, LibreWolf, Floorp, Waterfox
    candidatas = [dados / nome, dados / nome / exe.stem]
    if len(exe.parts) > 4:
        # Google/Chrome/Application/chrome.exe guarda em Google/Chrome/User Data. O Vivaldi tem um nível a menos.
        candidatas += [local / exe.parts[-4] / exe.parts[-3] / "User Data", local / exe.parts[-3] / "User Data"]
    if exe.stem.lower() == "brave":  # instalado em outra pasta
        candidatas.append(local / "BraveSoftware/Brave-Browser/User Data")
    return navegadores.achar_pasta(candidatas)


def instalados():
    """Os navegadores do PC, registrados no Windows como tais."""
    achados = {}
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(raiz, r"SOFTWARE\Clients\StartMenuInternet") as k:
                nomes = [winreg.EnumKey(k, n) for n in range(winreg.QueryInfoKey(k)[0])]
                for ident in nomes:
                    try:
                        nome = winreg.QueryValue(k, ident)
                        abrir = os.path.expandvars(winreg.QueryValue(k, rf"{ident}\shell\open\command"))
                    except OSError:
                        continue
                    exe = Path((re.match(r'"([^"]+)"|(.+?\.exe)', abrir, re.I) or ["", ""])[0].strip('"'))
                    # O Internet Explorer ainda aparece no registro, mas só abre o Edge.
                    if exe.is_file() and exe.stem.lower() != "iexplore":
                        achados.setdefault(str(exe).casefold(), {
                            "id": ident, "nome": nome or exe.stem, "comando": [str(exe)], "pasta": _pasta_dos_perfis(exe)})
        except OSError:
            continue
    return sorted(achados.values(), key=lambda n: n["nome"].casefold())


def navegador_padrao():
    tamanho = wintypes.DWORD(1024)
    exe = ctypes.create_unicode_buffer(tamanho.value)
    # 0x1000: o que vem a seguir é um protocolo, e não um tipo de arquivo. 2: o programa que o abre.
    if ctypes.windll.shlwapi.AssocQueryStringW(0x1000, 2, "https", "open", exe, ctypes.byref(tamanho)) != 0:
        return None
    return next((n for n in instalados() if n["comando"][0].casefold() == exe.value.casefold()), None)


def abrir_navegador(url="", em=None):
    if args := navegadores.comando(instalados, navegador_padrao, url, em):
        return rodar(args)
    abrir(url or "https://duckduckgo.com")


def abrir_app(nome):
    if ident := achar_app(nome):
        return abrir(ident if Path(ident).is_file() else f"shell:AppsFolder\\{ident}")
    if Path(nome).is_file():
        return abrir(nome)
    if site := APPS.get(nome.lower(), ("", None))[1]:
        return abrir_navegador(site)
    raise Erro(f"Não encontrei o {nome} instalado no PC")


# --- processos e janelas ----------------------------------------------------
def rodando(*exes):
    return any(p in exes for p in processos())


def obs_rodando():
    return rodando("obs64.exe", "obs32.exe")


def mostrar_obs():
    """Traz para a frente a janela do OBS que já está aberta."""
    for j in janelas():
        # Título do OBS: "OBS 31.0 - Perfil: X - Cenas: Y".
        titulo = texto(user32.GetWindowTextW, j)
        if user32.IsWindowVisible(j) and re.match(r"OBS (Studio )?\d.* - .+: .* - .+: ", titulo) and (
                PureWindowsPath(caminho_do_processo(processo_da_janela(j))).stem.lower().startswith("obs")):
            if user32.IsIconic(j):
                user32.ShowWindowAsync(j, 9)
            # O Windows só deixa trocar a janela da frente quem mexeu no mouse ou no teclado
            # por último. Um movimento de mouse vazio cumpre isso sem efeito nenhum.
            vazio = _Entrada()
            user32.SendInput(1, ctypes.byref(vazio), ctypes.sizeof(vazio))
            if user32.SetForegroundWindow(j):
                return
    raise Erro("O OBS já está aberto. Procure perto do relógio do Windows")


def mexer_janela(acao):
    if acao == "minimizar_tudo":
        return apertar_teclas(["super", "d"])
    j = user32.GetForegroundWindow()
    if not j or texto(user32.GetClassNameW, j) in SISTEMA:
        raise Erro("Nenhuma janela em uso no PC")
    if acao == "fechar":
        user32.PostMessageW(j, 0x10, 0, 0)  # o mesmo que clicar no X: o programa ainda pode perguntar
    else:
        user32.ShowWindowAsync(j, 6 if acao == "minimizar" else 9 if user32.IsZoomed(j) else 3)


# --- música -----------------------------------------------------------------
def tocar_midia(acao):
    atual = escolha.atual(midia.players())
    if atual is None:
        raise Erro("Nenhum player aberto no PC")
    midia.acionar(atual[0], acao)
    escolha.apertou(acao, atual)


def _som_spotify():
    return next((a for a in som.apps() if a["id"] == "spotify"), None)


def tocar_spotify(acao):
    if acao == "abrir":
        return abrir_app("spotify")
    if acao in ("aumentar", "diminuir"):
        # O Windows não dá acesso ao volume de dentro do Spotify; muda o dele no misturador de som.
        s = _som_spotify()
        if not s:
            raise Erro("O Spotify não está com som agora")
        return som.mudar("spotify", "volume", str(max(0, min(100, s["volume"] + (5 if acao == "aumentar" else -5)))))
    if acao == "tocar" and not rodando("spotify.exe"):
        abrir_app("spotify")
        return True
    midia.acionar_spotify(acao)


def ler_estado():
    """Estado real do PC. None quer dizer desconhecido."""
    try:
        mic, mudo = som.estado()
    except Erro:
        mic = mudo = None
    try:
        player = escolha.atual(midia.players())
    except Erro:
        player = None
    return {"microfone": mic, "mudo": mudo, "tocar": None if player is None else player[1]}


def ler_spotify():
    dados = midia.ler_spotify()
    if dados is None:  # pode estar aberto, mas ainda sem música carregada
        return {"aberto": rodando("spotify.exe")}
    try:
        s = _som_spotify()
    except Erro:
        s = None
    return {**dados, "volume": s and s["volume"]}


ler_capa = midia.ler_capa


# --- botões -----------------------------------------------------------------
def executar(b):
    """Devolve True se abriu um programa, que continua aberto."""
    if "comando" in b:
        return rodar(b["comando"], shell=True)
    elif "app" in b:
        if eh_obs(b["app"]) and obs_rodando():
            return mostrar_obs()
        abrir_app(b["app"])
    elif "navegador" in b:
        abrir_navegador(b["navegador"], b.get("em"))
    elif "spotify" in b:
        return tocar_spotify(b["spotify"])
    elif "abrir" in b:
        abrir(os.path.expandvars(os.path.expanduser(b["abrir"])))
    elif "midia" in b:
        tocar_midia(b["midia"])
    elif b.get("volume") in VOLUME:
        som.botao(b["volume"], b.get("modo"))
    elif "janela" in b:
        mexer_janela(b["janela"])
    elif "captura" in b:
        apertar_teclas(["super", "print"])  # o Windows salva em Imagens, Capturas de tela
    elif "teclas" in b:
        try:
            apertar_teclas([t.strip().lower() for t in b["teclas"].split("+")])
        except KeyError as e:
            raise Erro(f"Valor desconhecido: {e}")
    else:
        raise Erro("Este botão não tem ação")


apertar = criar_apertar(som, executar, som.volume_geral)


# --- diagnóstico ------------------------------------------------------------
def diagnostico():
    """O que o deck usa no PC e o que falta em cada item."""
    def item(nome, ok, detalhe, **extra):
        return {"nome": nome, "ok": ok, "detalhe": detalhe, **extra}

    def testar(nome, funcao, certo):
        try:
            funcao()
            return item(nome, True, certo)
        except Erro as e:
            return item(nome, False, str(e))
    if achar_adb():
        cabo = item("Cabo USB", True, "Pronto para usar o cabo")
    else:
        cabo = item("Cabo USB", None, "Só para usar o celular pelo cabo: falta o adb, um programa gratuito do Google "
                                      "(cerca de 8 MB, com os termos de uso do Android SDK)",
                    resolver="adb", botao="Baixar o adb")
    itens = [cabo, testar("Volume e saídas de som", som.saidas, "Funcionando"),
             testar("Música e Spotify", midia.players, "Funcionando"),
             testar("Aplicativos", catalogo, "Lista do menu Iniciar carregada")]
    try:
        obs.pedir("GetVersion")
        itens.append(item("OBS Studio", True, "Conectado"))
    except ErroOBS as e:
        itens.append(item("OBS Studio", None, str(e)))
    ok, detalhe = navegadores.situacao(instalados)
    itens.append(item("Navegador", ok, detalhe))
    return {"itens": itens}


def resolver(qual):
    """Baixa do site do Google o programa que fala com o celular pelo cabo."""
    if qual != "adb":
        raise Erro("Não sei resolver isso")
    try:
        with urlopen(ADB_SITE, timeout=30) as resp:
            dados = resp.read(60_000_001)
        if len(dados) > 60_000_000:
            raise ValueError
        with zipfile.ZipFile(io.BytesIO(dados)) as z:
            nomes = [n for n in z.namelist() if re.fullmatch(r"platform-tools/[\w.-]+", n)]
            if "platform-tools/adb.exe" not in nomes:
                raise ValueError
            ADB_BAIXADO.parent.mkdir(parents=True, exist_ok=True)
            # O adb.exe por último: enquanto ele não existe, ninguém tenta usar a pasta incompleta.
            for n in sorted(nomes, key=lambda n: n.endswith("/adb.exe")):
                (ADB_BAIXADO.parent / n.split("/")[1]).write_bytes(z.read(n))
    except (ValueError, zipfile.BadZipFile):
        raise Erro("O arquivo baixado veio com defeito. Tente de novo") from None
    except OSError as e:
        raise Erro(f"Não consegui baixar: {getattr(e, 'reason', None) or e}") from None
