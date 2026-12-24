"""O que os botões fazem no Linux. O módulo igual a este, para o Windows, é acoes_windows.py."""
import glob
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

import navegadores
import pacotes
import som_linux as som
from acoes_comum import TECLAS, criar_apertar, escolha, obs
from comum import consultar
from config import Erro
from obs_ws import ErroOBS

MIDIA = {"tocar": "play-pause", "proxima": "next", "anterior": "previous"}
VOLUME = {
    "aumentar": ["set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "2%+"],
    "diminuir": ["set-volume", "@DEFAULT_AUDIO_SINK@", "2%-"],
    "mudo": ["set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"],
    "microfone": ["set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
}
# O cliente oficial aparece como "spotify"; assim o deck nunca controla outro player.
SPOTIFY = {
    "tocar": ["play-pause"], "proxima": ["next"], "anterior": ["previous"],
    "aleatorio": ["shuffle", "Toggle"],
    "aumentar": ["volume", "0.05+"], "diminuir": ["volume", "0.05-"],
}
REPETIR = {"None": "Playlist", "Playlist": "Track", "Track": "None"}
CAPAS = (".scdn.co", ".spotifycdn.com")  # únicos sites de onde o deck baixa capas
# Programas e Flatpaks de cada navegador, e onde ficam os perfis: na pasta de configuração ou, com ponto, na pessoal.
# Um navegador que não está aqui também pode ser escolhido; só os perfis dele não aparecem.
PERFIS = {nome: pastas.split() for nomes, pastas in (
    ("google-chrome com.google.Chrome", "google-chrome"),
    ("google-chrome-beta", "google-chrome-beta"), ("google-chrome-unstable", "google-chrome-unstable"),
    ("chromium chromium-browser org.chromium.Chromium io.github.ungoogled_software.ungoogled_chromium", "chromium"),
    ("microsoft-edge com.microsoft.Edge", "microsoft-edge"),
    ("microsoft-edge-beta", "microsoft-edge-beta"), ("microsoft-edge-dev", "microsoft-edge-dev"),
    ("brave brave-browser com.brave.Browser", "BraveSoftware/Brave-Browser"),
    ("brave-browser-beta", "BraveSoftware/Brave-Browser-Beta"),
    ("brave-browser-nightly", "BraveSoftware/Brave-Browser-Nightly"),
    ("brave-origin", "BraveSoftware/Brave-Origin"), ("brave-origin-beta", "BraveSoftware/Brave-Origin-Beta"),
    ("brave-origin-nightly", "BraveSoftware/Brave-Origin-Nightly"),
    ("vivaldi com.vivaldi.Vivaldi", "vivaldi"), ("vivaldi-snapshot", "vivaldi-snapshot"),
    ("helium helium-browser", "net.imput.helium"),
    ("firefox org.mozilla.firefox", ".mozilla/firefox mozilla/firefox"),
    ("zen zen-browser app.zen_browser.zen", ".zen zen"),
    ("librewolf io.gitlab.librewolf-community", ".librewolf librewolf"),
    ("floorp one.ablaze.floorp", ".floorp floorp"),
    ("waterfox net.waterfox.waterfox", ".waterfox waterfox"),
) for nome in nomes.split()}
# Nomes curtos aceitos em "app": arquivos .desktop possíveis (pacote ou Flatpak)
# e, se nenhum estiver instalado, o site equivalente.
APPS = {
    "spotify": (["spotify", "spotify-launcher", "com.spotify.Client"], "https://open.spotify.com"),
    "discord": (["discord", "com.discordapp.Discord", "vesktop", "dev.vencord.Vesktop"],
                "https://discord.com/app"),
    "whatsapp": (["com.rtosta.zapzap"], "https://web.whatsapp.com"),
    "vscode": (["code", "visual-studio-code", "com.visualstudio.code", "code-oss",
                "codium", "vscodium", "com.vscodium.codium"], None),
    "steam": (["steam", "steam-native", "com.valvesoftware.Steam"], None),
    "obs": (["com.obsproject.Studio", "obs"], None),
}
# Ação de janela: (nome no KWin, comando do Hyprland, teclas nos demais)
JANELA = {
    "maximizar": ("Window Maximize", ["fullscreen", "1"], "super+cima"),
    "minimizar": ("Window Minimize", ["movetoworkspacesilent", "special"], "super+h"),
    "minimizar_tudo": ("Show Desktop", None, "super+d"),
    "fechar": ("Window Close", ["killactive"], "alt+f4"),
}
def pastas_apps():
    casa = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    dirs = [casa, casa / "flatpak/exports/share", Path("/var/lib/flatpak/exports/share")]
    dirs += [Path(d) for d in (os.environ.get("XDG_DATA_DIRS")
                               or "/usr/local/share:/usr/share").split(":") if d]
    return [d / "applications" for d in dirs]


def pastas_steam():
    """Onde a Steam pode estar: pacote comum, Flatpak ou Snap."""
    return [Path.home() / p for p in (".steam/steam", ".local/share/Steam",
                                      ".var/app/com.valvesoftware.Steam/.local/share/Steam",
                                      "snap/steam/common/.local/share/Steam")]


def achar_desktop(ids):
    for i in ids:
        for d in pastas_apps():
            arq = d / f"{i}.desktop"
            if arq.is_file():
                return str(arq)
    return None


def _pastas_dos_perfis(args, nome):
    """Onde um navegador guarda os perfis, pelo comando e pelo nome no menu: (a pasta, a mesma vista por ele)."""
    casa, flatpak = Path.home(), os.path.basename(args[0]) == "flatpak"
    # O nome no menu serve para os AppImages, em que o arquivo pode se chamar de qualquer jeito.
    for a in (*(a for a in args if "=" not in a), nome.lower().replace(" ", "-")):
        programa = os.path.basename(a).removesuffix("-stable")
        # firefox-esr, firefox-developer-edition e outros usam a mesma pasta.
        pastas = PERFIS.get("firefox" if programa.startswith("firefox") else programa)
        if not pastas:
            continue
        bases = [casa, Path(os.environ.get("XDG_CONFIG_HOME") or casa / ".config")]
        if flatpak:
            bases = [casa / ".var/app" / a, casa / ".var/app" / a / "config"]
        elif a.startswith("/snap/"):
            bases = [casa / "snap" / programa / p for p in ("common", "current", "current/.config")]
        pasta = navegadores.achar_pasta(b / p for b in bases for p in pastas)
        # Dentro do Flatpak, as pastas com ponto aparecem na pasta pessoal.
        if pasta and flatpak and pasta.relative_to(bases[0]).parts[0].startswith("."):
            return pasta, casa / pasta.relative_to(bases[0])
        return pasta, pasta
    return None, None


def _ler_navegador(arq):
    """O navegador de um arquivo .desktop, ou None se ele não abre links."""
    c = ler_desktop(arq)
    if "x-scheme-handler/https" not in c.get("MimeType", "").split(";") or c.get("Hidden") == "true":
        return None
    try:
        args = shlex.split(c.get("Exec", ""))
    except ValueError:
        return None
    # %u é o lugar do endereço, e @@u marca o mesmo no Flatpak: aqui ele vai sempre no fim.
    args = [a for a in args if not re.fullmatch(r"%[a-zA-Z]|@@u?", a)]
    if not args or not c.get("Name"):
        return None
    pasta, por_dentro = _pastas_dos_perfis(args, c["Name"])
    return {"id": arq.stem, "nome": c["Name"], "comando": args, "pasta": pasta, "por_dentro": por_dentro,
            "escondido": c.get("NoDisplay") == "true"}


def instalados():
    """Os navegadores do PC: os aplicativos que se oferecem para abrir links."""
    arquivos = {}
    for d in pastas_apps():
        for arq in d.glob("*.desktop") if d.is_dir() else []:
            arquivos.setdefault(arq.stem, arq)  # a pasta que vem antes vale mais
    achados = [n for arq in arquivos.values() if (n := _ler_navegador(arq)) and not n["escondido"]]
    return sorted(achados, key=lambda n: (n["nome"].casefold(), n["id"]))


def navegador_padrao():
    ident = (consultar("xdg-mime", "query", "default", "x-scheme-handler/https") or "").strip().removesuffix(".desktop")
    arq = achar_desktop([ident]) if ident else None
    return _ler_navegador(Path(arq)) if arq else None


def montar_navegador(url="", em=None):
    return (navegadores.comando(instalados, navegador_padrao, url, em)
            or ["xdg-open", url or "https://duckduckgo.com"])


def achar_app_web(nome):
    """Acha um site instalado como aplicativo por um navegador.

    Se houver mais de um, prefere o do navegador e perfil configurados.
    """
    achados = []
    for d in pastas_apps():
        for arq in sorted(d.glob("*.desktop")) if d.is_dir() else []:
            try:
                texto = arq.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            titulos = [t[5:].casefold() for t in texto.splitlines() if t.startswith("Name=")]
            if "--app-id=" in texto and any(nome.casefold() in t for t in titulos):
                achados.append((str(arq), texto))
    if len(achados) > 1:
        try:
            navegador, perfil = navegadores.escolher(instalados)
            do_perfil = navegadores.argumentos(navegador, perfil)[:1] if navegador else []
        except Erro:
            return achados[0][0]
        if navegador:  # aspas à parte: o arquivo pode ter --profile-directory="Profile 1"
            quais = [*navegador["comando"][-1:], *do_perfil]
            achados.sort(key=lambda a: [q in a[1].replace('"', "") for q in quais], reverse=True)
    return achados[0][0] if achados else None


def montar_app(nome):
    ids, site = APPS.get(nome.lower(), ([nome], None))
    if arq := achar_desktop(ids) or achar_app_web(nome):
        return ["gio", "launch", arq]
    if programa := next((i for i in ids if shutil.which(i)), None):
        return [programa]
    if site:
        return montar_navegador(site)
    raise Erro(f"Não encontrei o {nome} instalado no PC")


def montar_spotify(acao):
    if acao == "abrir":
        return montar_app("spotify")
    args = None if acao == "repetir" else SPOTIFY[acao]
    if not shutil.which("playerctl"):
        raise Erro("Instale o playerctl no PC")
    if consultar("playerctl", "-p", "spotify", "status") is None:
        if acao == "tocar":
            return montar_app("spotify")
        raise Erro("O Spotify não está aberto")
    if acao == "repetir":
        atual = (consultar("playerctl", "-p", "spotify", "loop") or "").strip()
        args = ["loop", REPETIR.get(atual, "Playlist")]
    return ["playerctl", "-p", "spotify", *args]


def player_atual():
    saida = consultar("playerctl", "-a", "status", "--format",
                      "{{playerInstance}}\t{{status}}") or ""
    players = dict(linha.split("\t", 1) for linha in saida.splitlines() if "\t" in linha)
    return escolha.atual({n: status == "Playing" for n, status in players.items()})


def montar_midia(acao):
    comando = MIDIA[acao]
    if not shutil.which("playerctl"):
        raise Erro("Instale o playerctl no PC")
    atual = player_atual()
    if atual is None:
        raise Erro("Nenhum player aberto no PC")
    escolha.apertou(acao, atual)
    return ["playerctl", "-p", atual[0], comando]


def porcentagem(texto):
    """Primeiro número (0.65) de um texto como porcentagem (65), ou None."""
    achado = re.search(r"\d+(?:\.\d+)?", texto or "")
    return round(float(achado[0]) * 100) if achado else None


def ler_estado():
    """Estado real do PC. None quer dizer desconhecido."""
    mic = consultar("wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@")
    som = consultar("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
    player = player_atual()
    return {
        "microfone": None if mic is None else "[MUTED]" in mic,
        "mudo": None if som is None else "[MUTED]" in som,
        "tocar": None if player is None else player[1],
    }


def ler_spotify():
    campos = ["status", "shuffle", "loop", "position", "mpris:length", "mpris:artUrl",
              "title", "artist", "volume"]
    saida = consultar("playerctl", "-p", "spotify", "metadata", "--format",
                      "\t".join("{{%s}}" % c for c in campos))
    if saida is None:
        # Aberto, mas ainda sem música carregada.
        return {"aberto": consultar("playerctl", "-p", "spotify", "status") is not None}
    v = dict(zip(campos, saida.rstrip("\n").split("\t")))

    def segundos(campo):
        try:
            return int(v.get(campo) or 0) / 1e6
        except ValueError:
            return 0
    return {
        "aberto": True, "titulo": v.get("title", ""), "artista": v.get("artist", ""),
        "capa": v.get("mpris:artUrl", ""),
        "volume": porcentagem(v.get("volume")),
        "posicao": segundos("position"), "duracao": segundos("mpris:length"),
        "sp_tocar": v["status"] == "Playing",
        "sp_aleatorio": v.get("shuffle", "").lower() in ("true", "on"),
        "sp_repetir": {"Playlist": 1, "Track": 2}.get(v.get("loop"), 0),
    }


capa_guardada = ("", b"", "")


def ler_capa():
    """Baixa a capa pelo PC: no cabo, o celular pode estar sem internet."""
    global capa_guardada
    url = (consultar("playerctl", "-p", "spotify", "metadata", "mpris:artUrl") or "").strip()
    if capa_guardada[0] == url and url:
        return capa_guardada[1:]
    partes = urlsplit(url)
    if partes.scheme != "https" or not (partes.hostname or "").endswith(CAPAS):
        raise Erro("Sem capa")
    with urlopen(url, timeout=5) as resp:
        tipo = resp.headers.get_content_type()
        dados = resp.read(3_000_000)
    if tipo not in ("image/jpeg", "image/png", "image/webp"):
        raise Erro("Sem capa")
    capa_guardada = (url, dados, tipo)
    return dados, tipo


def obs_rodando():
    """Procura um processo do OBS deste usuário (pacote normal ou Flatpak)."""
    for pasta in Path("/proc").glob("[0-9]*"):
        try:
            if ((pasta / "comm").read_text().strip() == "obs"
                    and pasta.stat().st_uid == os.getuid()
                    and "\nState:\tZ" not in (pasta / "status").read_text()):
                return True
        except OSError:
            continue  # o processo terminou no meio da busca
    return False


def mostrar_obs():
    """Traz para a frente a janela do OBS que já está aberta (KDE)."""
    kwin = ["org.kde.KWin", "/WindowsRunner", "org.kde.krunner1"]
    saida = consultar("busctl", "--user", "--json=short", "call", *kwin, "Match", "s", "OBS")
    if saida is None:
        raise Erro("O OBS já está aberto no PC")
    try:
        janelas = json.loads(saida)["data"][0]
    except (ValueError, KeyError, IndexError):
        janelas = []
    for janela in janelas:
        # Título do OBS: "OBS 31.0 - Perfil: X - Cenas: Y". Evita, por exemplo,
        # uma aba do navegador que tenha OBS no nome.
        if re.match(r"OBS (Studio )?\d.* - .+: .* - .+: ", janela[1]):
            if consultar("busctl", "--user", "call", *kwin, "Run", "ss", janela[0], "") is not None:
                return
    raise Erro("O OBS já está aberto. Procure na bandeja do sistema")


def montar_janela(acao):
    kwin, hyprland, teclas = JANELA[acao]
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        if not hyprland:
            raise Erro("O Hyprland não tem essa função")
        return ["hyprctl", "dispatch", *hyprland]
    # KDE: aciona o atalho do KWin pelo nome, seja qual for a tecla configurada.
    destino = ["busctl", "--user", "call", "org.kde.kglobalaccel", "/component/kwin"]
    if consultar(*destino, "org.freedesktop.DBus.Peer", "Ping") is not None:
        return [*destino, "org.kde.kglobalaccel.Component", "invokeShortcut", "s", kwin]
    return montar({"teclas": teclas})  # GNOME e parecidos


def montar_captura():
    """Captura a tela inteira e salva na pasta padrão do programa de captura."""
    if shutil.which("spectacle"):
        return ["spectacle", "--background", "--fullscreen"]
    if shutil.which("gnome-screenshot"):
        return ["gnome-screenshot"]
    if shutil.which("grim"):
        return ["grim"]
    return montar({"teclas": "print"})


def montar(b):
    """Converte um botão do JSON na lista de argumentos a executar."""
    try:
        if "comando" in b:
            return ["sh", "-c", b["comando"]]
        if "app" in b:
            return montar_app(b["app"])
        if "navegador" in b:
            return montar_navegador(b["navegador"], b.get("em"))
        if "spotify" in b:
            return montar_spotify(b["spotify"])
        if "abrir" in b:
            return ["xdg-open", os.path.expanduser(b["abrir"])]
        if "midia" in b:
            return montar_midia(b["midia"])
        if "volume" in b:
            args = VOLUME[b["volume"]]
            if b.get("modo"):
                args = [*args[:-1], "1" if b["modo"] == "desligar" else "0"]
            return ["wpctl", *args]
        if "janela" in b:
            return montar_janela(b["janela"])
        if "captura" in b:
            return montar_captura()
        if "teclas" in b:
            cods = [TECLAS[t.strip().lower()] for t in b["teclas"].split("+")]
            return ["ydotool", "key", *[f"{c}:1" for c in cods],
                    *[f"{c}:0" for c in reversed(cods)]]
    except KeyError as e:
        raise Erro(f"Valor desconhecido: {e}")
    raise Erro("Este botão não tem ação")


def eh_obs(app):
    return app in ("obs", "com.obsproject.Studio")


def apelidos():
    """Nomes curtos e os aplicativos que cada um pode ser."""
    return {k: v[0] for k, v in APPS.items()}


def executar(b):
    """Devolve True se abriu um programa, que continua aberto."""
    if eh_obs(b.get("app")) and obs_rodando():
        return mostrar_obs()
    args = montar(b)
    if not shutil.which(args[0]):
        raise Erro(pacotes.como_instalar(args[0])[0] + " no PC")
    ambiente = None
    if args[0] == "ydotool":
        if ydotool_antigo():
            raise Erro(YDOTOOL_ANTIGO)
        # O ydotool só procura o serviço na pasta da sessão; o que é do sistema responde em outro lugar.
        if soquete := soquete_ydotool():
            ambiente = {**os.environ, "YDOTOOL_SOCKET": soquete}
    programa = args[0] not in ("playerctl", "wpctl", "ydotool")
    # Arquivo em vez de pipe: um programa aberto pelo deck nunca trava na saída.
    with tempfile.TemporaryFile() as saida:
        p = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=saida,
                             stderr=saida, start_new_session=True, cwd=Path.home(), env=ambiente)
        try:
            codigo = p.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            return programa  # continua aberto: não é uma falha
        if codigo:
            saida.seek(0)
            texto = saida.read(2000).decode(errors="replace").strip()
            raise Erro(texto.splitlines()[-1][:120] if texto else f"Falhou (código {codigo})")
    return "spotify" in b and programa  # o Play com o Spotify fechado


def ler_volume():
    return porcentagem(consultar("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"))


apertar = criar_apertar(som, executar, ler_volume)


# --- aplicativos instalados -------------------------------------------------
def ler_desktop(arq):
    """Campos da seção principal de um arquivo .desktop."""
    campos, dentro = {}, False
    try:
        for linha in arq.read_text(encoding="utf-8", errors="replace").splitlines():
            if linha.startswith("["):
                dentro = linha.strip() == "[Desktop Entry]"
            elif dentro and "=" in linha and not linha.startswith("#"):
                k, v = linha.split("=", 1)
                campos.setdefault(k.strip(), v.strip())
    except OSError:
        pass
    return campos


def listar_apps():
    apps = {}
    for d in pastas_apps():
        for arq in d.glob("*.desktop") if d.is_dir() else []:
            if arq.stem in apps:
                continue
            c = ler_desktop(arq)
            local = lambda k: c.get(f"{k}[pt_BR]") or c.get(f"{k}[pt]") or c.get(k, "")
            oculto = "true" in (c.get("NoDisplay"), c.get("Hidden"))
            valido = c.get("Type") == "Application" and local("Name") and not oculto
            apps[arq.stem] = valido and {
                "id": arq.stem, "nome": local("Name"), "icone": bool(c.get("Icon")),
                "detalhe": local("GenericName") or local("Comment")}
    return sorted(filter(None, apps.values()), key=lambda a: a["nome"].casefold())


def nomes_janela(app):
    """Nomes, em minúsculas, que a janela de um aplicativo pode ter."""
    nomes = {app}
    for i in APPS.get(app.lower(), ([app], None))[0]:
        nomes.add(i)
        if "/" in i or not (arq := achar_desktop([i])):
            continue
        campos = ler_desktop(Path(arq))
        nomes.add(campos.get("StartupWMClass", ""))
        comando = campos.get("Exec", "").replace('"', "").split()
        programa = next((c for c in comando if c != "env" and "=" not in c), "").rsplit("/", 1)[-1]
        # Num site instalado como aplicativo o comando é o do navegador, e não identifica nada.
        if programa != "flatpak" and "--app-id=" not in campos.get("Exec", ""):
            nomes.add(programa)
    return {n.casefold() for n in nomes if n}


def _tema_icones():
    texto = consultar("kreadconfig6", "--group", "Icons", "--key", "Theme") or ""
    return [t for t in dict.fromkeys((texto.strip(), "hicolor", "breeze", "Papirus", "Adwaita"))
            if t and "/" not in t]


def achar_icone(app):
    """Arquivo de imagem do ícone de um aplicativo instalado, ou None."""
    arq = achar_desktop([app]) if "/" not in app else None
    nome = ler_desktop(Path(arq)).get("Icon", "") if arq else ""
    tipos = (".svg", ".png", ".webp", ".jpg")
    if nome.startswith("/"):
        return Path(nome) if nome.endswith(tipos) and Path(nome).is_file() else None
    if not nome or "/" in nome:
        return None

    def nota(p):
        tamanho = re.search(r"/(\d+)(?:x\d+)?(?:@\d+x?)?/", str(p))
        return 1000 if p.suffix == ".svg" else int(tamanho[1]) if tamanho else 40
    bases = [d.parent for d in pastas_apps()]
    limpo = glob.escape(nome)
    for tema in _tema_icones():
        achados = [p for b in bases for padrao in (f"*/apps/{limpo}.*", f"apps/*/{limpo}.*")
                   for p in (b / "icons" / tema).glob(padrao) if p.suffix in tipos]
        if achados:
            return max(achados, key=nota)
    for b in bases:
        for sufixo in tipos:
            if (p := b / "pixmaps" / f"{nome}{sufixo}").is_file():
                return p
    return None


# --- diagnóstico ------------------------------------------------------------
YDOTOOL_ANTIGO = "O ydotool desta distribuição é antigo. Os atalhos precisam da versão 1 ou mais nova"


def ydotool_antigo():
    """Até a versão 0.2 as teclas eram escritas de outro jeito. Ela sai com erro ao mostrar a ajuda; a atual, não."""
    return consultar("ydotool", "--help") is None


def soquete_ydotool():
    """Onde o serviço do ydotool está respondendo, ou None se estiver parado ou não aceitar este usuário."""
    caminhos = [os.environ.get("YDOTOOL_SOCKET"),
                f"{os.environ.get('XDG_RUNTIME_DIR', '/nada')}/.ydotool_socket",
                "/tmp/.ydotool_socket"]
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        for c in filter(None, caminhos):
            try:
                s.connect(c)
                return c
            except OSError:
                continue
    return None


def ver_atalhos():
    """(ok, detalhe, o que mais vai no item) dos atalhos de teclado."""
    if ydotool_antigo():
        return False, YDOTOOL_ANTIGO, {}
    if soquete_ydotool():
        return True, "Serviço do ydotool ligado", {}
    if consultar("systemctl", "--user", "cat", "ydotool.service") is None:
        return False, "Falta ligar o serviço do ydotool. O README diz como, em Atalhos de teclado", {}
    return False, "O serviço do ydotool está parado", {"resolver": "ydotool"}


def diagnostico():
    """O que o deck usa no PC e o que falta em cada item."""
    def item(nome, ok, detalhe, **extra):
        return {"nome": nome, "ok": ok, "detalhe": detalhe, **extra}

    def pacote(nome, programa):
        if shutil.which(programa):
            return item(nome, True, f"{programa} instalado")
        aviso, comando = pacotes.como_instalar(programa)
        return item(nome, False, aviso, **{"comando": comando} if comando else {})
    itens = [pacote("Cabo USB", "adb"),
             pacote("Volume e microfone", "wpctl"),
             pacote("Volume por aplicativo e saídas", "pactl"),
             pacote("Música e Spotify", "playerctl")]
    teclado = pacote("Atalhos de teclado", "ydotool")
    if teclado["ok"]:
        ok, detalhe, extra = ver_atalhos()
        teclado = item("Atalhos de teclado", ok, detalhe, **extra)
    itens.append(teclado)
    if not (qr := pacote("Código QR do Wi-Fi", "qrencode"))["ok"]:
        itens.append({**qr, "ok": None})  # sem ele o endereço ainda pode ser copiado
    try:
        obs.pedir("GetVersion")
        itens.append(item("OBS Studio", True, "Conectado"))
    except ErroOBS as e:
        itens.append(item("OBS Studio", None, str(e)))
    ok, detalhe = navegadores.situacao(instalados)
    itens.append(item("Navegador", ok, detalhe))
    return {"itens": itens}


def resolver(qual):
    if qual != "ydotool":
        raise Erro("Não sei resolver isso")
    try:
        r = subprocess.run(["systemctl", "--user", "enable", "--now", "ydotool.service"],
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Erro(f"Não consegui ligar o serviço: {e}")
    if r.returncode:
        raise Erro((r.stderr.strip().splitlines() or ["Não consegui ligar o serviço"])[-1][:160])
    time.sleep(2.5)  # o serviço espera 2 s antes de abrir
    if not soquete_ydotool():
        raise Erro("O serviço ligou, mas não respondeu. Falta permissão de teclado (/dev/uinput)")
