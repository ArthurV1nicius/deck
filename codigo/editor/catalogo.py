"""O que um botão pode fazer, com os nomes, ícones e cores que o programa mostra. Sem nada de Qt."""
import json
import re
import unicodedata
from functools import cache
from urllib.parse import urlsplit

from acoes_comum import ACOES
from config import RECURSOS, WINDOWS

# painel: (símbolo, nome na lista, nome em frases)
PAINEIS = {
    "spotify": ("nota", "Player: capa, música e volume", "O player do Spotify"),
    "obs": ("live", "Painel da live: tempo, cena e gravação", "O painel da live"),
    "volumes": ("mais", "Volume de todos os programas", "A lista de volumes"),
    "volume": ("mais", "Volume geral", "O volume"),
    "saidas": ("saida", "Escolha da saída de som", "A escolha de saída"),
    "cpu": ("sistema", "Processador", "O medidor de processador"),
    "memoria": ("memoria", "Memória", "O medidor de memória"),
    "temperatura": ("termometro", "Temperatura", "O medidor de temperatura"),
    "video": ("video", "Placa de vídeo", "O medidor da placa de vídeo"),
    "disco": ("disco", "Disco", "O medidor de disco"),
    "rede": ("rede", "Rede: download e upload", "O medidor de rede"),
    "relogio": ("relogio", "Relógio", "O relógio"),
    "clima": ("nuvem", "Clima", "O clima"),
}
NOTAS = {
    "spotify": "Baixo, ele mostra capa, música e andamento. Com mais altura, mostra também o tempo e o volume.",
    "obs": "Baixo, ele mostra só o tempo no ar. Com mais altura, mostra também a cena e a gravação.",
    "volumes": "Se houver muitos programas, a lista rola com o dedo.",
    "volume": "Aparecem aqui os programas que estão com som agora. Se faltar um, deixe-o tocando algo "
              "e clique na peça de novo.",
    "memoria": "Com 4 de largura e 3 de altura, mostra RAM, VRAM e disco em barras. Menor, mostra um gráfico.",
    "video": "Temperatura, watts e VRAM só aparecem se a sua placa informar.",
    "relogio": "Usa a hora do celular.",
    "clima": "Com mais altura, mostra as próximas horas e os próximos dias.",
    "cenas": "Os nomes vêm direto do OBS. Se houver mais cenas do que espaço, o celular cria outra tela com todas.",
}
AZUL, VERDE, ROXO, LARANJA, PETROLEO, VERMELHO = "#1d5fbf", "#1c7a35", "#5145cd", "#c2410c", "#0e7490", "#b4232f"
CORES = (("", "Cinza-escuro"), (AZUL, "Azul"), (PETROLEO, "Verde-azulado"), (VERDE, "Verde"), (ROXO, "Roxo"),
         (LARANJA, "Laranja"), (VERMELHO, "Vermelho"))


def _op(nome, icone, acao, cor="", sugestao="", grupo=""):
    return {"nome": nome, "icone": icone, "acao": acao, "cor": cor, "sugestao": sugestao or nome, "grupo": grupo}


def _paineis(*nomes):
    return [_op(PAINEIS[n][1], PAINEIS[n][0], {"painel": n, "alvo": ""} if n == "volume" else {"painel": n})
            for n in nomes]


LISTAS = {
    "painel": [
        *_paineis("volumes", "volume", "saidas", "cpu", "memoria", "temperatura", "video", "disco", "rede"),
        _op("Relógio digital", "relogio", {"painel": "relogio", "estilo": "digital"}),
        _op("Relógio de ponteiro", "relogio", {"painel": "relogio", "estilo": "ponteiro"}),
        _op("Clima da sua cidade", "nuvem", {"painel": "clima"}),
        _op("Player do Spotify", "nota", {"painel": "spotify"}),
        _op("Painel da live", "live", {"painel": "obs"})],
    "som": [
        _op("Aumentar volume", "mais", {"volume": "aumentar", "repetir": True}, LARANJA, "Vol +", "Som do PC"),
        _op("Diminuir volume", "menos", {"volume": "diminuir", "repetir": True}, LARANJA, "Vol −", "Som do PC"),
        _op("Silenciar o som", "mudo", {"volume": "mudo"}, LARANJA, "Mudo", "Som do PC"),
        _op("Trocar para a próxima saída de som", "saida", {"saida": "proxima"}, LARANJA, "Trocar saída",
            "Som do PC"),
        _op("Silenciar o microfone", "microfone", {"volume": "microfone"}, PETROLEO, "Microfone", "Microfone")],
    "midia": [
        _op("Tocar ou pausar", "tocar", {"midia": "tocar"}, VERDE, "Play"),
        _op("Próxima", "proxima", {"midia": "proxima"}, ROXO),
        _op("Anterior", "anterior", {"midia": "anterior"}, ROXO)],
    "janela": [
        _op("Minimizar", "minimizar", {"janela": "minimizar"}, AZUL),
        _op("Minimizar tudo", "mintudo", {"janela": "minimizar_tudo"}, AZUL),
        _op("Maximizar", "maximizar", {"janela": "maximizar"}, AZUL),
        _op("Tela cheia", "expandir", {"teclas": "f11"}, AZUL),
        _op("Trocar janela", "janelas", {"teclas": "alt+tab"}, AZUL),
        _op("Fechar janela", "fechar", {"janela": "fechar"}, VERMELHO),
        _op("Captura de tela", "captura", {"captura": "tela"}, ROXO),
        _op("Bloquear o computador", "cadeado", {"comando": "loginctl lock-session"}, "#5b6577", "Bloquear")],
    "spotify": [
        *_paineis("spotify"),
        _op("Tocar ou pausar", "tocar", {"spotify": "tocar"}, VERDE, "Play"),
        _op("Próxima", "proxima", {"spotify": "proxima"}),
        _op("Anterior", "anterior", {"spotify": "anterior"}),
        _op("Aleatório", "aleatorio", {"spotify": "aleatorio"}),
        _op("Repetir", "repetir", {"spotify": "repetir"}),
        _op("Músicas curtidas", "coracao", {"abrir": "spotify:collection:tracks"}, "", "Curtidas"),
        _op("Aumentar volume do Spotify", "mais", {"spotify": "aumentar", "repetir": True}, "", "Vol +"),
        _op("Diminuir volume do Spotify", "menos", {"spotify": "diminuir", "repetir": True}, "", "Vol −"),
        _op("Abrir o Spotify", "spotify", {"spotify": "abrir"}, "", "Abrir")],
    "obs": [
        *(dict(o, grupo="Transmissão") for o in _paineis("obs")),
        _op("Iniciar e encerrar a live", "live", {"obs": "live", "segurar": True}, "", "Iniciar live", "Transmissão"),
        _op("Gravar", "gravar", {"obs": "gravar"}, "", "", "Transmissão"),
        _op("Lista de cenas", "cena", {"obs": "cenas"}, "", "Cenas", "Transmissão"),
        _op("Microfone da live", "microfone", {"obs": "mic"}, PETROLEO, "Mic da live", "Microfone"),
        _op("Som do PC na live", "mais", {"obs": "som"}, LARANJA, "Som do PC", "Som do PC"),
        _op("Câmera", "camera", {"obs": "camera"}, PETROLEO, "", "Câmera")],
}
# Dentro de uma sequência nada inverte: cada ação diz se é para ligar ou desligar.
EM_SEQUENCIA = {
    "som": [o for o in LISTAS["som"] if o["acao"].get("volume") not in ("mudo", "microfone")] + [
        _op("Silenciar o som", "mudo", {"volume": "mudo", "modo": "desligar"}, grupo="Som do PC"),
        _op("Ligar o som", "mais", {"volume": "mudo", "modo": "ligar"}, grupo="Som do PC"),
        _op("Silenciar o microfone", "micmudo", {"volume": "microfone", "modo": "desligar"}, grupo="Microfone"),
        _op("Ligar o microfone", "microfone", {"volume": "microfone", "modo": "ligar"}, grupo="Microfone")],
    "midia": LISTAS["midia"], "janela": LISTAS["janela"],
    "spotify": [o for o in LISTAS["spotify"] if "painel" not in o["acao"]],
    "obs": [_op(nome, icone, {"obs": obs, "modo": modo}, grupo=grupo) for nome, icone, obs, modo, grupo in (
        ("Iniciar a live", "live", "live", "ligar", "Transmissão"),
        ("Encerrar a live", "live", "live", "desligar", "Transmissão"),
        ("Começar a gravar", "gravar", "gravar", "ligar", "Transmissão"),
        ("Parar de gravar", "gravar", "gravar", "desligar", "Transmissão"),
        ("Silenciar o microfone da live", "micmudo", "mic", "desligar", "Microfone"),
        ("Ligar o microfone da live", "microfone", "mic", "ligar", "Microfone"),
        ("Silenciar o som do PC na live", "mudo", "som", "desligar", "Som do PC"),
        ("Ligar o som do PC na live", "mais", "som", "ligar", "Som do PC"),
        ("Mostrar a câmera", "camera", "camera", "ligar", "Câmera"),
        ("Esconder a câmera", "camera", "camera", "desligar", "Câmera"))],
}
CATEGORIAS = (
    ("tela", "Abrir tela ou pasta", "pasta"), ("passos", "Várias ações", "raio"), ("painel", "Painéis", "sistema"),
    ("app", "Aplicativo", "abrir"), ("navegador", "Site", "globo"), ("teclas", "Atalho de teclado", "janelas"),
    ("som", "Som e microfone", "mais"), ("midia", "Mídia", "tocar"), ("janela", "Janelas e sistema", "maximizar"),
    ("spotify", "Spotify", "nota"), ("obs", "OBS", "live"), ("abrir", "Arquivo ou pasta", "pasta"),
    ("comando", "Comando", "cena"))
# Ações do OBS em que se escolhe a fonte: (pergunta, nome curto, símbolo, plural)
FONTES = {"mic": ("Qual microfone?", "Microfone", "microfone", "os microfones"),
          "som": ("Qual som do PC?", "Som do PC", "mais", "os sons do PC"),
          "camera": ("Qual câmera?", "Câmera", "camera", "as câmeras")}
TITULOS = {"spotify": "Spotify", "discord": "Discord", "whatsapp": "WhatsApp", "vscode": "VS Code",
           "steam": "Steam", "obs": "OBS Studio"}
SIMBOLOS = {
    "nuvem": "Nuvem", "rede": "Rede", "anterior": "Anterior", "proxima": "Próxima", "tocar": "Tocar",
    "pausar": "Pausar", "menos": "Volume baixo", "mais": "Volume alto", "mudo": "Mudo", "microfone": "Microfone",
    "micmudo": "Microfone mudo", "live": "Transmissão", "globo": "Globo", "video": "Vídeo", "pasta": "Pasta",
    "cadeado": "Cadeado", "copiar": "Copiar", "colar": "Colar", "desfazer": "Desfazer", "aleatorio": "Aleatório",
    "repetir": "Repetir", "coracao": "Coração", "gravar": "Gravar", "cena": "Monitor", "camera": "Câmera",
    "abrir": "Abrir", "nota": "Música", "expandir": "Tela cheia", "maximizar": "Maximizar",
    "minimizar": "Minimizar", "mintudo": "Minimizar tudo", "fechar": "Fechar", "captura": "Captura",
    "janelas": "Janelas", "saida": "Fone de ouvido", "sistema": "Processador", "memoria": "Memória",
    "termometro": "Termômetro", "disco": "Disco", "raio": "Raio", "espera": "Espera", "relogio": "Relógio"}
EMOJIS = ("🎮 🎧 🎵 🎬 🎤 🎙 📷 📸 🔴 🟢 ⭐ ❤ 🔥 💡 🔔 🔕 💬 📞 📧 📅 📌 📎 📝 📚 📁 💾 💻 🖥 🖨 🖱 🏠 🏫 💼 🛒 💰 📈 🔍 🔒 🔑 🛠 "
          "🧪 🚀 🤖 👾 🕹 🏆 ⚽ ☕ 🍕 😀 😎 😂 👍 👎 👏 🙏 🎉 ✅ ❌ ⏰ ⏳ 🌙 🌐 🔋").split()
POPULARES = ("spotify discord steam obsstudio brave whatsapp youtube telegram twitch instagram netflix firefox "
             "googlechrome github figma blender gimp notion epicgames riotgames reddit tiktok gmail googledrive "
             "vlcmediaplayer androidstudio intellijidea docker python linux krita audacity inkscape kdenlive lutris "
             "heroicgameslauncher x facebook googlemeet zoom claude trello crunchyroll ubisoft roblox").split()
MODIFICADORES = ("ctrl", "shift", "alt", "super")
_TECLAS = {
    "ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "super": "Windows" if WINDOWS else "Super", "esc": "Esc",
    "backspace": "Backspace",
    "tab": "Tab", "enter": "Enter", "espaco": "Espaço", "print": "Print Screen", "home": "Home", "end": "End",
    "pageup": "Page Up", "pagedown": "Page Down", "insert": "Insert", "delete": "Delete", "cima": "↑", "baixo": "↓",
    "esquerda": "←", "direita": "→", "menos": "-", "igual": "=", "abrecolchete": "[ (posição)",
    "fechacolchete": "] (posição)", "pontoevirgula": "; (posição)", "apostrofo": "' (posição)",
    "crase": "` (posição)", "contrabarra": "\\ (posição)", "virgula": ",", "ponto": ".", "barra": "/ (posição)",
    "intl1": "Tecla extra 1", "intl2": "Tecla extra 2", "numvezes": "Num *", "nummenos": "Num -",
    "nummais": "Num +", "numponto": "Num .", "numenter": "Num Enter", "numdividir": "Num /"}
EXEMPLO_COMANDO = "Ex.: calc" if WINDOWS else "Ex.: kcalc"


def nome_tecla(t):
    return _TECLAS.get(t) or (f"Num {t[3]}" if re.fullmatch(r"num\d", t) else t.upper())


def ver_teclas(v):
    return " + ".join(nome_tecla(t.strip().lower()) for t in v.split("+"))


def norma(texto):
    """Só letras sem acento e números, para comparar e buscar nomes."""
    sem_acento = unicodedata.normalize("NFD", texto or "").lower()
    return re.sub(r"[^a-z0-9]", "", sem_acento)


@cache
def logos():
    return json.loads((RECURSOS / "logos.json").read_text(encoding="utf-8"))


@cache
def _desenhos():
    """Os mesmos desenhos que o celular usa: {logo: [[traço, cor], …]} e {símbolo: traço}."""
    texto = (RECURSOS / "icones.js").read_text(encoding="utf-8")
    proprios = json.loads(re.search(r"^const L=(\{.*\});$", texto, re.M)[1])
    base = re.search(r"^const V='([^']+)';$", texto, re.M)[1]
    bloco = re.search(r"^const I=\{(.*?)\};$", texto, re.M | re.S)[1]
    return proprios, {n: (base if v else "") + d for n, v, d in re.findall(r"(\w+):(V\+)?'([^']+)'", bloco)}


def logos_proprios():
    return _desenhos()[0]


def simbolos():
    return _desenhos()[1]


@cache
def _logos_por_nome():
    return {norma(v[0]): k for k, v in reversed(logos().items())}


def logo_de(nome):
    """Logo com o nome de um aplicativo ou site, ou None."""
    n = norma(nome)
    if not n:
        return None
    for k in (n, re.sub(r"(web|desktop|browser|studio)$", "", n), n + "studio"):
        if k and k in logos():
            return f"logo:{k}"
    achado = _logos_por_nome().get(n)
    return achado and f"logo:{achado}"


def nome_icone(i):
    if i.startswith("img:"):
        return "Imagem"
    if i.startswith("logo:"):
        return logos().get(i[5:], ["Logo"])[0]
    return SIMBOLOS.get(i) or TITULOS.get(i) or (i.capitalize() if i in logos_proprios() else i)


def chave_acao(b):
    return next((k for k in ACOES if k in b), None)


def mesma(b, a):
    k = chave_acao(a)
    return chave_acao(b) == k and b[k] == a[k] and all(
        (b.get(c) or "") == (a.get(c) or "") for c in ("alvo", "modo", "estilo"))


def da_lista(b):
    """(categoria, opção) de uma ação que está nas listas prontas."""
    for listas in (EM_SEQUENCIA, LISTAS) if b.get("modo") else (LISTAS,):
        for categoria, opcoes in listas.items():
            for o in opcoes:
                if mesma(b, o["acao"]):
                    return categoria, o
    return None, None


class Catalogo:
    """Nomes que dependem do PC: aplicativos instalados, saídas de som e as telas do usuário."""

    def __init__(self):
        self.apps, self.apelidos, self.saidas, self.sons, self.paginas = [], {}, [], [], []

    def app(self, ident):
        ident = ident or ""
        apelidos = self.apelidos.get(ident.lower())
        ids = apelidos or [ident]
        return (next((a for a in self.apps if a["id"] in ids), None)
                or apelidos and next((a for a in self.apps if norma(a["nome"]).startswith(norma(ident))), None))

    def nome_programa(self, ident):
        return TITULOS.get(ident.lower()) or (self.app(ident) or {}).get("nome") or ident

    def descrever(self, b):
        """(texto, símbolo) do que o botão faz."""
        k = chave_acao(b)
        if not k:
            return "Escolha uma ação", ""
        if o := da_lista(b)[1]:
            return o["nome"] + (f": {b['fonte']}" if b.get("fonte") else ""), o["icone"]
        v = b[k]
        if k == "tela":
            p = next((p for p in self.paginas if p.get("id") == v), None)
            if not p:
                return "Tela que não existe", "pasta"
            return ("Abrir pasta: " if p.get("pasta") else "Abrir tela: ") + p["nome"], "pasta" if p.get("pasta") else "cena"
        if k == "passos":
            return f"Várias ações ({len(v)})", "raio"
        if k == "som_app":
            texto = {"ligar": "Ligar o som: ", "desligar": "Silenciar: "}.get(b.get("modo"), "Silenciar ou ligar: ")
            return texto + (b.get("programa") or v), "mais" if b.get("modo") == "ligar" else "mudo"
        if k == "painel":
            simbolo, nome, _ = PAINEIS.get(v, ("", v, v))
            return (f"Volume: {b.get('nome') or b['alvo']}" if b.get("alvo") else nome), simbolo
        if k == "saida":
            return "Usar saída: " + next((s["nome"] for s in self.saidas if s["id"] == v), v), "saida"
        if k == "app":
            return "Abrir " + self.nome_programa(v), "abrir"
        return {"navegador": ("Abrir site" if v else "Abrir o navegador", "globo"),
                "teclas": ("Atalho " + ver_teclas(v), "janelas") if k == "teclas" else None,
                "abrir": ("Abrir arquivo ou pasta", "pasta")}.get(k) or ("Executar comando", "cena")

    def sugestao(self, b):
        """Nome, ícone e cor que combinam com a ação, para quem não quer escolher."""
        k = chave_acao(b)
        if o := da_lista(b)[1]:
            return {"nome": nome_da_fonte(b) or o["sugestao"], "icone": o["icone"], "cor": o["cor"]}
        s, v = {"nome": "", "icone": "", "cor": ""}, b[k]
        if k == "saida":
            s.update(nome=next((x["nome"] for x in self.saidas if x["id"] == v), "Saída"), icone="saida", cor=LARANJA)
        elif k == "tela":
            p = next((p for p in self.paginas if p.get("id") == v), {})
            s.update(nome=p.get("nome", ""), icone="cena" if p and not p.get("pasta") else "pasta")
        elif k == "passos":
            s.update(nome="Várias ações", icone="raio", cor=ROXO)
        elif k == "som_app":
            s.update(nome="Mudo " + (b.get("programa") or v), icone=logo_de(b.get("programa")) or "mudo")
        elif k == "app":
            nome = self.nome_programa(v) if v.lower() in TITULOS or self.app(v) else ""
            s.update(nome=nome, icone=v if v in logos_proprios() else logo_de(nome) or "", app=self.app(v))
        elif k == "navegador":
            try:
                host = re.sub(r"^www\.", "", urlsplit(v).hostname or "")
            except ValueError:
                host = ""
            parte = (host.split(".")[-2:-1] or [""])[0]
            logo = logo_de(host.split(".")[0]) or logo_de(parte)
            s.update(nome=logos()[logo[5:]][0] if logo else parte.capitalize() if parte else "" if v else "Navegador",
                     icone=logo or "globo")
        else:
            nome = {"teclas": lambda: ver_teclas(v).replace(" (posição)", ""),
                    "abrir": lambda: v.rstrip("/").rsplit("/", 1)[-1].replace("~", "Arquivos")}.get(k, str)()
            s.update(nome=nome, icone={"teclas": "janelas", "abrir": "pasta", "comando": "cena"}[k])
        s["nome"] = s["nome"][:60]
        return s


def nome_da_fonte(b):
    """Nome da fonte do OBS, se couber no botão. Os nomes automáticos do OBS são compridos demais."""
    return b["fonte"] if 0 < len(b.get("fonte") or "") <= 16 else ""
