"""Controle do OBS, falando com um OBS de mentira pelo mesmo protocolo."""
import base64
import hashlib
import json
import socketserver
import struct
import threading
import unittest
from unittest import mock

import apoio  # noqa: F401 - prepara as pastas
import obs_ws


def sha(t):
    return base64.b64encode(hashlib.sha256(t.encode()).digest()).decode()


class Falso(socketserver.StreamRequestHandler):
    def mandar(self, dados, op=1):
        n = len(dados)
        self.wfile.write(bytes((0x80 | op,)) + (bytes((n,)) if n < 126 else struct.pack("!BH", 126, n)) + dados)

    def json(self, op, d):
        self.mandar(json.dumps({"op": op, "d": d}).encode())

    def ler(self):
        while True:
            a, b = self.rfile.read(2)
            n = b & 127
            if n == 126:
                n = struct.unpack("!H", self.rfile.read(2))[0]
            m = self.rfile.read(4)
            dados = bytes(x ^ m[i % 4] for i, x in enumerate(self.rfile.read(n)))
            if a & 15 == 1:
                return json.loads(dados)["d"]

    def handle(self):
        while self.rfile.readline().strip():
            pass
        self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
        self.json(0, {"authentication": {"salt": "sal", "challenge": "desafio"}})
        if self.ler()["authentication"] != sha(sha("senha" + "sal") + "desafio"):
            return self.mandar(struct.pack("!H", 4009), 8)
        self.json(2, {})
        e = self.server.estado
        try:
            while True:
                p = self.ler()
                tipo, d = p["requestType"], p["requestData"]
                self.server.pedidos.append(tipo)
                r, ok = {}, True
                if tipo == "GetStreamStatus":
                    r = {"outputActive": e["live"], "outputTotalFrames": 200, "outputSkippedFrames": 3,
                         "outputReconnecting": False, "outputDuration": 61500}
                elif tipo == "GetRecordStatus":
                    r = {"outputActive": False, "outputPaused": False, "outputDuration": 0}
                elif tipo in ("StartStream", "StopStream"):
                    e["live"] = tipo == "StartStream"
                elif tipo == "GetSceneList":
                    r = {"currentProgramSceneName": "Jogo", "scenes": [{"sceneName": "Fim"}, {"sceneName": "Jogo"}]}
                elif tipo == "GetSceneItemList":
                    r = {"sceneItems": [{"sourceName": "Grupo", "isGroup": True, "sceneItemId": 1,
                                         "sceneItemEnabled": True, "inputKind": None}]}
                elif tipo == "GetGroupSceneItemList":
                    r = {"sceneItems": [{"sourceName": "Webcam", "inputKind": "v4l2_input", "sceneItemId": 7,
                                         "sceneItemEnabled": e["camera"]}]}
                elif tipo == "SetSceneItemEnabled":
                    self.server.ultimo, e["camera"] = d, d["sceneItemEnabled"]
                elif tipo == "GetSpecialInputs":
                    r = {"desktop1": "Som", "mic1": "Mic", "mic2": None}
                elif tipo in ("GetInputMute", "SetInputMute"):
                    ok = d["inputName"] in e["mudos"]
                    if ok and tipo == "SetInputMute":
                        e["mudos"][d["inputName"]] = d["inputMuted"]
                    r = {"inputMuted": e["mudos"].get(d["inputName"])}
                self.mandar(b"oi", 9)  # um ping no meio não pode atrapalhar
                self.json(5, {"eventType": "Qualquer"})
                self.json(7, {"requestId": p["requestId"], "responseData": r,
                              "requestStatus": {"result": ok, "comment": "não existe"}})
        except (ValueError, OSError):
            pass  # o Deck desligou


class Controle(unittest.TestCase):
    def setUp(self):
        self.s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Falso)
        self.s.daemon_threads = True
        self.s.estado = {"live": False, "camera": True, "mudos": {"Mic": False, "Som": False}}
        self.s.pedidos, self.s.ultimo = [], None
        threading.Thread(target=self.s.serve_forever, args=(.05,), daemon=True).start()
        self.config = {"server_port": self.s.server_address[1], "server_password": "senha", "server_enabled": True}
        p = mock.patch.object(obs_ws, "ler_config", lambda: self.config)
        p.start()
        self.obs = obs_ws.OBS()
        for limpar in (self.s.server_close, self.s.shutdown, self.obs.fechar, p.stop):
            self.addCleanup(limpar)

    def test_estado(self):
        e = self.obs.estado([("mic", "Mic"), ("mic", "Sumiu"), ("camera", "Webcam")])
        self.assertEqual((e["cena"], e["cenas"], e["tempo"], e["perdidos"]), ("Jogo", ["Jogo", "Fim"], 61, 1.5))
        self.assertEqual((e["obs_live"], e["obs_mic"], e["obs_camera"]), (False, False, True))
        self.assertEqual((e["obs_mic:Mic"], e["obs_mic:Sumiu"], e["obs_camera:Webcam"]), (False, None, True))

    def test_live_nao_inverte_com_a_tela_atrasada(self):
        self.s.estado["live"] = True
        with self.assertRaisesRegex(obs_ws.ErroOBS, "mudou"):
            self.obs.executar("live", "0")
        self.assertTrue(self.s.estado["live"])
        self.obs.executar("live", None, "ligar")  # já está ligada: não faz nada
        self.assertNotIn("StopStream", self.s.pedidos)
        self.obs.executar("live", "1")
        self.assertFalse(self.s.estado["live"])

    def test_microfone_e_camera(self):
        self.obs.executar("mic", None)
        self.assertTrue(self.s.estado["mudos"]["Mic"])
        self.obs.executar("mic", None, "ligar")
        self.assertFalse(self.s.estado["mudos"]["Mic"])
        self.obs.executar("camera", None)
        self.assertEqual(self.s.ultimo, {"sceneName": "Grupo", "sceneItemId": 7, "sceneItemEnabled": False})
        with self.assertRaisesRegex(obs_ws.ErroOBS, "não tem mais a fonte"):
            self.obs.executar("mic", None, fonte="Sumiu")

    def test_senha_errada_e_obs_fechado(self):
        self.config["server_password"] = "outra"
        with self.assertRaisesRegex(obs_ws.ErroOBS, "senha"):
            self.obs.estado()
        self.config["server_port"] = 1
        with self.assertRaisesRegex(obs_ws.ErroOBS, "fechado"):
            self.obs.estado()


if __name__ == "__main__":
    unittest.main()
