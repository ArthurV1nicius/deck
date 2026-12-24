"""Leitura das respostas dos programas do Linux, sem precisar deles instalados."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apoio
from acoes_comum import Escolha
from config import Erro


class Player(unittest.TestCase):
    def test_play_retoma_o_que_foi_pausado(self):
        e = Escolha()
        self.assertIsNone(e.atual({}))
        atual = e.atual({"spotify": True, "firefox": True})
        self.assertEqual(atual[0], "spotify")
        e.apertou("tocar", atual)
        # O Firefox já constava como tocando: o Play continua sendo do Spotify.
        self.assertEqual(e.atual({"spotify": False, "firefox": True})[:2], ("spotify", False))

    def test_outro_que_comecou_depois_tem_a_vez(self):
        e = Escolha()
        e.apertou("tocar", e.atual({"spotify": True, "vlc": False}))
        self.assertEqual(e.atual({"spotify": False, "vlc": True})[:2], ("vlc", True))


@unittest.skipIf(apoio.WINDOWS, "só no Linux")
class Sessao(unittest.TestCase):
    def rodar(self, *ligados, funcao, args=()):
        import sessao_linux
        chamadas = []

        def run(comando, **_):
            chamadas.append(comando[2:])
            return mock.Mock(returncode=0 if comando[2] in ligados else 1)
        with mock.patch.object(sessao_linux.subprocess, "run", run):
            return getattr(sessao_linux, funcao)(*args), chamadas

    def test_ligar_com_o_pc(self):
        self.assertIsNone(self.rodar(funcao="inicio_ligado")[0], "sem instalar, não há o que mostrar")
        self.assertFalse(self.rodar("cat", funcao="inicio_ligado")[0])
        self.assertTrue(self.rodar("cat", "is-enabled", funcao="inicio_ligado")[0])
        for ligar, comando in ((True, "enable"), (False, "disable")):
            self.assertEqual(self.rodar(comando, funcao="mudar_inicio", args=(ligar,))[1], [[comando, "deck.service"]])
        with self.assertRaises(OSError):
            self.rodar(funcao="mudar_inicio", args=(True,))

    def test_encerrar_sem_nunca_ter_usado(self):
        with tempfile.TemporaryDirectory() as pasta:
            r = subprocess.run([sys.executable, str(apoio.RAIZ / "deck.py"), "--encerrar"], capture_output=True, text=True,
                               env=apoio.ambiente(pasta), timeout=30)
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            self.assertFalse((Path(pasta) / "dados").exists(), "não cria a pasta de dados só para desligar")


@unittest.skipIf(apoio.WINDOWS, "só no Linux")
class Acoes(unittest.TestCase):
    def setUp(self):
        import acoes_linux
        self.a = acoes_linux

    def test_teclas(self):
        self.assertEqual(self.a.montar({"teclas": "ctrl+shift+f13"}),
                         ["ydotool", "key", "29:1", "42:1", "183:1", "183:0", "42:0", "29:0"])

    def test_volume_com_modo(self):
        self.assertEqual(self.a.montar({"volume": "microfone", "modo": "desligar"}),
                         ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1"])
        self.assertEqual(self.a.montar({"volume": "mudo"})[-1], "toggle")

    def test_porcentagem(self):
        for texto, n in (("Volume: 0.65 [MUTED]", 65), ("Volume: 1.00", 100), ("", None), (None, None)):
            self.assertEqual(self.a.porcentagem(texto), n)

    def test_spotify(self):
        saida = "Playing\ttrue\tTrack\t61000000\t180000000\thttps://i.scdn.co/x\tMúsica\tArtista\t0.5\n"
        with mock.patch.object(self.a, "consultar", return_value=saida):
            d = self.a.ler_spotify()
        self.assertEqual((d["titulo"], d["posicao"], d["duracao"], d["volume"], d["sp_repetir"]),
                         ("Música", 61, 180, 50, 2))

    def test_capa_so_do_spotify(self):
        for url in ("http://i.scdn.co/x", "https://scdn.co.exemplo.com/x", "file:///etc/passwd", ""):
            with self.subTest(url), mock.patch.object(self.a, "consultar", return_value=url):
                self.assertRaises(Erro, self.a.ler_capa)

    def test_sem_brave_usa_o_navegador_padrao(self):
        with mock.patch.object(self.a, "achar_brave", side_effect=Erro("x")):
            self.assertEqual(self.a.montar_navegador("https://a.com"), ["xdg-open", "https://a.com"])


@unittest.skipIf(apoio.WINDOWS, "só no Linux")
class Som(unittest.TestCase):
    def setUp(self):
        import som_linux
        self.som, self.mandados = som_linux, []
        volume = lambda n: {"front-left": {"value_percent": f"{n}%"}, "front-right": {"value_percent": f"{n - 5}%"}}
        porta = lambda nome, texto, tem: {"name": nome, "description": texto, "availability": tem}
        respostas = {
            "info": {"default_sink_name": "placa"},
            "list sinks": [
                {"index": 1, "name": "placa", "description": "Placa", "mute": False, "volume": volume(40),
                 "active_port": "caixa", "ports": [porta("caixa", "Caixa", "available"),
                                                   porta("fone", "Fone", "availability unknown")]},
                {"index": 2, "name": "hdmi", "description": "HDMI", "mute": False, "volume": volume(90),
                 "ports": [porta("tv", "TV", "not available")]}],
            "list sink-inputs": [
                {"index": n, "mute": mudo, "volume": volume(v), "properties": {
                    "application.name": nome, "application.process.binary": binario}}
                for n, mudo, v, nome, binario in ((5, True, 30, "Chromium", "/opt/brave"), (6, False, 70, "Brave", "brave"),
                                                  (7, False, 50, "Spotify", "spotify"))]}

        def consultar(*args):
            if args[1] == "-f":
                return json.dumps(respostas[" ".join(args[3:])])
            self.mandados.append(args[1:])
            return ""
        p = mock.patch.object(som_linux, "consultar", consultar)
        p.start()
        self.addCleanup(p.stop)

    def test_leitura(self):
        d = self.som.ler()
        self.assertEqual(d["geral"], {"volume": 40, "mudo": False})
        self.assertEqual([(s["id"], s["atual"]) for s in d["saidas"]], [("placa|caixa", True), ("placa|fone", False)])
        self.assertEqual([(a["id"], a["volume"], a["mudo"]) for a in d["apps"]],
                         [("brave", 70, False), ("spotify", 50, False)])

    def test_mudar(self):
        self.som.mudar("brave", "volume", "250")
        self.som.mudar("", "mudo", "1")
        self.assertEqual(self.mandados, [("set-sink-input-volume", "5", "100%"), ("set-sink-input-volume", "6", "100%"),
                                         ("set-sink-mute", "@DEFAULT_SINK@", "1")])
        self.assertRaises(Erro, self.som.mudar, "fechado", "volume", "10")

    def test_proxima_saida(self):
        self.assertEqual(self.som.trocar_saida("proxima"), "Fone")
        self.assertEqual(self.mandados, [("set-sink-port", "placa", "fone"), ("set-default-sink", "placa")])


if __name__ == "__main__":
    unittest.main()
