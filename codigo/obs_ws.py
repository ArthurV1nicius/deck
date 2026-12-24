"""Controle do OBS pelo WebSocket dele (protocolo 5), só com a biblioteca padrão."""
import base64
import hashlib
import json
import os
import socket
import struct
import threading
from pathlib import Path

CAMERAS = ("v4l2", "dshow", "camera", "droidcam")  # trechos dos tipos de fonte que são câmera
AUDIO = ("pulse", "alsa", "jack", "pipewire", "wasapi")  # começo dos tipos de fonte de som
COM_FONTE = ("mic", "som", "camera")  # ações em que o usuário escolhe a fonte


class ErroOBS(Exception):
    """Erro com mensagem que pode aparecer no celular."""


class Recusado(ErroOBS):
    """O OBS respondeu, mas não aceitou o pedido."""


def ler_config():
    """Porta e senha que o próprio OBS salvou (Windows, pacote normal ou Flatpak)."""
    bases = [Path(os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"),
             Path.home() / ".var/app/com.obsproject.Studio/config"]
    arqs = [b / "obs-studio/plugin_config/obs-websocket/config.json" for b in bases]
    arqs = sorted((a for a in arqs if a.is_file()), key=lambda a: a.stat().st_mtime)
    try:
        return json.loads(arqs[-1].read_text(encoding="utf-8")) if arqs else {}
    except (OSError, ValueError):
        return {}


def _b64sha(texto):
    return base64.b64encode(hashlib.sha256(texto.encode()).digest()).decode()


class OBS:
    def __init__(self):
        self.trava = threading.RLock()
        self.sock = self.leitor = None
        self.numero = 0

    # --- conexão ---------------------------------------------------------
    def fechar(self):
        for x in (self.leitor, self.sock):
            if x:
                try:
                    x.close()
                except OSError:
                    pass
        self.sock = self.leitor = None

    def _ler(self, n):
        dados = self.leitor.read(n)
        if len(dados) != n:
            raise ConnectionError("conexão encerrada")
        return dados

    def _enviar(self, dados, op=1):
        n = len(dados)
        if n < 126:
            cab = struct.pack("!BB", 0x80 | op, 0x80 | n)
        elif n < 65536:
            cab = struct.pack("!BBH", 0x80 | op, 0x80 | 126, n)
        else:
            cab = struct.pack("!BBQ", 0x80 | op, 0x80 | 127, n)
        mascara = os.urandom(4)
        self.sock.sendall(cab + mascara + bytes(b ^ mascara[i % 4] for i, b in enumerate(dados)))

    def _receber(self):
        texto = b""
        while True:
            a, b = self._ler(2)
            n = b & 127
            if n == 126:
                n = struct.unpack("!H", self._ler(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._ler(8))[0]
            dados = self._ler(n)
            op = a & 15
            if op == 8:
                codigo = struct.unpack("!H", dados[:2])[0] if n >= 2 else 0
                if codigo == 4009:
                    raise ErroOBS("O OBS recusou a senha. Reinicie o OBS")
                raise ConnectionError(f"OBS encerrou a conexão ({codigo})")
            if op == 9:
                self._enviar(dados, 10)
            elif op in (0, 1):
                texto += dados
                if a & 0x80:
                    return json.loads(texto)

    def _conectar(self):
        config = ler_config()
        try:
            self.sock = socket.create_connection(
                ("127.0.0.1", config.get("server_port", 4455)), timeout=2)
        except OSError:
            if config.get("server_enabled"):
                raise ErroOBS("O OBS está fechado")
            raise ErroOBS("Abra o OBS e ative o servidor WebSocket")
        self.leitor = self.sock.makefile("rb")
        chave = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            "GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {chave}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        if b" 101 " not in self.leitor.readline(1000):
            raise ConnectionError("resposta inesperada")
        while self.leitor.readline(1000).strip():
            pass
        ola = self._receber()["d"]
        ident = {"rpcVersion": 1, "eventSubscriptions": 0}
        if auth := ola.get("authentication"):
            segredo = _b64sha(config.get("server_password", "") + auth["salt"])
            ident["authentication"] = _b64sha(segredo + auth["challenge"])
        self._enviar(json.dumps({"op": 1, "d": ident}).encode())
        self._receber()

    def pedir(self, tipo, **dados):
        with self.trava:
            try:
                if not self.sock:
                    self._conectar()
                self.numero += 1
                self._enviar(json.dumps({"op": 6, "d": {
                    "requestType": tipo, "requestId": str(self.numero),
                    "requestData": dados}}).encode())
                while True:
                    m = self._receber()
                    if m["op"] == 7 and m["d"]["requestId"] == str(self.numero):
                        break
            except ErroOBS:
                self.fechar()
                raise
            except (OSError, ValueError, KeyError) as e:
                self.fechar()
                raise ErroOBS("Sem resposta do OBS") from e
        situacao = m["d"]["requestStatus"]
        if not situacao["result"]:
            raise Recusado(f"OBS: {situacao.get('comment') or 'pedido recusado'}"[:120])
        return m["d"].get("responseData") or {}

    # --- o que o deck usa --------------------------------------------------
    def _audio(self, qual):
        """Nome da entrada de áudio: 'mic' ou 'desktop'. None se não existir."""
        especiais = self.pedir("GetSpecialInputs")
        for chave in sorted(especiais):
            if chave.startswith(qual) and especiais[chave]:
                return especiais[chave]
        tipo = "input_capture" if qual == "mic" else "output_capture"
        for e in self.pedir("GetInputList")["inputs"]:
            if tipo in e["inputKind"] and e["inputKind"].startswith(AUDIO):
                return e["inputName"]
        return None

    def _itens(self, cena):
        """O que a cena mostra, incluindo o que está dentro de grupos. "dono" é a cena ou o grupo."""
        for i in self.pedir("GetSceneItemList", sceneName=cena)["sceneItems"]:
            yield {**i, "dono": cena}
            if i.get("isGroup"):
                for g in self.pedir("GetGroupSceneItemList", sceneName=i["sourceName"])["sceneItems"]:
                    yield {**g, "dono": i["sourceName"]}

    def _cameras(self, cena, fonte=None):
        """A fonte escolhida ou, sem escolha, todas as câmeras da cena."""
        return [i for i in self._itens(cena) if (i["sourceName"] == fonte if fonte else
                                                 any(c in (i.get("inputKind") or "") for c in CAMERAS))]

    def _mudo(self, nome):
        return self.pedir("GetInputMute", inputName=nome)["inputMuted"] if nome else None

    def fontes(self):
        """Fontes do OBS que cada tipo de botão pode controlar."""
        with self.trava:
            lista = {"mic": [], "som": []}
            for e in self.pedir("GetInputList")["inputs"]:
                nome, tipo = e["inputName"], e["inputKind"]
                try:
                    self._mudo(nome)
                except Recusado:
                    continue  # não tem som
                # Captura de entrada é microfone; o resto é som do PC: saída, jogo, mídia…
                qual = "mic" if "input_capture" in tipo else "som"
                lista[qual].append({"nome": nome, "detalhe": self._aparelho(nome) or (
                    "Microfone" if qual == "mic" else
                    "Som do computador" if "output_capture" in tipo else "Outra fonte com som")})
            videos = {}
            for c in reversed(self.pedir("GetSceneList")["scenes"]):
                for i in self._itens(c["sceneName"]):
                    tipo = i.get("inputKind") or ""
                    if tipo.startswith(AUDIO) and ("input_capture" in tipo or "output_capture" in tipo):
                        continue
                    v = videos.setdefault(i["sourceName"], {"camera": any(x in tipo for x in CAMERAS), "cenas": []})
                    if c["sceneName"] not in v["cenas"]:
                        v["cenas"].append(c["sceneName"])
            lista["camera"] = [{"nome": n, "detalhe": ("Câmera, em: " if v["camera"] else "Em: ") + ", ".join(v["cenas"])}
                               for n, v in sorted(videos.items(), key=lambda x: (not x[1]["camera"], x[0].lower()))]
            return lista

    def _aparelho(self, fonte):
        """Nome do aparelho que a fonte usa, para diferenciar fontes de nomes parecidos."""
        try:
            usado = self.pedir("GetInputSettings", inputName=fonte)["inputSettings"].get("device_id", "default")
            itens = self.pedir("GetInputPropertiesListPropertyItems", inputName=fonte,
                               propertyName="device_id")["propertyItems"]
        except Recusado:
            return ""  # este tipo de fonte não usa um aparelho
        return next((i["itemName"] for i in itens if i["itemValue"] == usado), "Aparelho desconectado")

    def _escolhida(self, acao, fonte, cena):
        """Situação de uma fonte escolhida; None se ela não existe ou não está na cena."""
        try:
            if acao != "camera":
                return self._mudo(fonte)
            cams = self._cameras(cena, fonte) if cena else []
            return any(c["sceneItemEnabled"] for c in cams) if cams else None
        except Recusado:
            return None

    def estado(self, escolhidas=()):
        """escolhidas: pares (ação, fonte) dos botões que controlam uma fonte específica."""
        with self.trava:
            live = self.pedir("GetStreamStatus")
            grav = self.pedir("GetRecordStatus")
            lista = self.pedir("GetSceneList")
            cena = lista["currentProgramSceneName"]
            cams = self._cameras(cena) if cena else []
            total = live["outputTotalFrames"]
            return {
                "conectado": True,
                "obs_live": live["outputActive"], "obs_gravar": grav["outputActive"],
                "obs_mic": self._mudo(self._audio("mic")),
                "obs_som": self._mudo(self._audio("desktop")),
                "obs_camera": any(c["sceneItemEnabled"] for c in cams) if cams else None,
                "reconectando": live["outputReconnecting"],
                "pausada": grav["outputPaused"],
                "tempo": live["outputDuration"] // 1000,
                "tempo_gravacao": grav["outputDuration"] // 1000,
                "perdidos": round(100 * live["outputSkippedFrames"] / total, 1) if total else 0,
                "cena": cena,
                # O OBS devolve de baixo para cima; aqui fica na ordem da tela dele.
                "cenas": [c["sceneName"] for c in reversed(lista["scenes"])],
                **{f"obs_{a}:{f}": self._escolhida(a, f, cena) for a, f in escolhidas},
            }

    def trocar_cena(self, nome):
        self.pedir("SetCurrentProgramScene", sceneName=nome)

    def executar(self, acao, mostrado, modo=None, fonte=None):
        """mostrado: "1" se o celular exibia como ligado. Evita, por exemplo,
        encerrar a live quando a tela ainda dizia "Iniciar".
        modo: "ligar" ou "desligar" deixa como pedido; sem ele, inverte.
        fonte: nome do microfone, som ou câmera no OBS; sem ela, o deck procura."""
        with self.trava:
            if acao in ("live", "gravar"):
                nome = "Stream" if acao == "live" else "Record"
                ativo = self.pedir(f"Get{nome}Status")["outputActive"]
                if modo and ativo == (modo == "ligar"):
                    return
                if not modo and mostrado != ("1" if ativo else "0"):
                    raise ErroOBS("O estado mudou no OBS. Confira e toque de novo")
                self.pedir(f"{'Stop' if ativo else 'Start'}{nome}")
            elif acao in ("mic", "som"):
                nome = fonte or self._audio("mic" if acao == "mic" else "desktop")
                if not nome:
                    raise ErroOBS("Não achei esse áudio no OBS")
                if fonte and self._escolhida(acao, fonte, None) is None:
                    raise ErroOBS(f'O OBS não tem mais a fonte "{fonte}". Escolha outra no programa do Deck')
                self.pedir("SetInputMute", inputName=nome, inputMuted=modo == "desligar" if modo else not self._mudo(nome))
            elif acao == "camera":
                cena = self.pedir("GetSceneList")["currentProgramSceneName"]
                cams = self._cameras(cena, fonte)
                if not cams:
                    raise ErroOBS(f'A fonte "{fonte}" não está na cena atual' if fonte else "Esta cena não tem câmera")
                ligada = any(c["sceneItemEnabled"] for c in cams)
                if modo and ligada == (modo == "ligar"):
                    return
                for c in cams:
                    self.pedir("SetSceneItemEnabled", sceneName=c["dono"],
                               sceneItemId=c["sceneItemId"], sceneItemEnabled=not ligada)
            else:
                raise ErroOBS("Ação desconhecida")
