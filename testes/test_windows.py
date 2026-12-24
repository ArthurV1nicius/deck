"""Os módulos do Windows, com o Windows de verdade. São pulados no Linux."""
import asyncio
import ctypes
import os
import subprocess
import tempfile
import threading
import time
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import apoio
import navegadores
from config import Erro


@unittest.skipUnless(apoio.WINDOWS, "só no Windows")
class Windows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import acoes_windows
        import comum_windows
        import janela_windows
        import midia_windows
        import programa
        import sistema_windows
        import som_windows
        cls.a, cls.c, cls.janela, cls.midia = acoes_windows, comum_windows, janela_windows, midia_windows
        cls.programa, cls.sistema, cls.som = programa, sistema_windows, som_windows

    def test_diagnostico(self):
        itens = {i["nome"]: i for i in self.a.diagnostico()["itens"]}
        self.assertTrue(itens["Aplicativos"]["ok"], itens["Aplicativos"])
        self.assertTrue(all(i["detalhe"] for i in itens.values()))

    def test_o_que_demorou_nao_vale_depois(self):
        feitos, no_fio = [], self.c.no_fio("deck-teste", espera=0.2)
        lento, rapido = no_fio(lambda: time.sleep(0.6)), no_fio(lambda: feitos.append(1))
        for funcao in (lento, rapido):
            with self.assertRaisesRegex(Erro, "demorou"):
                funcao()
        time.sleep(0.4)
        self.assertEqual(feitos, [], "o celular já mostrou o erro")
        rapido()
        self.assertEqual(feitos, [1])

    def test_aplicativos_e_icones(self):
        apps = self.a.listar_apps()
        self.assertGreater(len(apps), 3)
        self.assertTrue(all(a["id"] and a["nome"] for a in apps))
        icones = [arq for a in apps[:15] if (arq := self.a.achar_icone(a["id"]))]
        self.assertTrue(icones, "nenhum ícone")
        self.assertTrue(all(arq.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for arq in icones))
        self.assertIsNone(self.a.achar_icone("nao-existe"))
        self.assertIsNone(self.a.achar_app("nao-existe"))

    def test_onde_a_steam_esta(self):
        self.assertIn("Steam", {p.name for p in self.a.pastas_steam()}, "sem nada anotado, a pasta de costume")
        with (mock.patch.object(self.a.winreg, "OpenKey", mock.MagicMock()),
              mock.patch.object(self.a.winreg, "QueryValueEx", return_value=("d:/jogos/steam", 1))):
            self.assertEqual(self.a.pastas_steam()[0], Path(r"D:\jogos\Steam"))

    def test_perfis_de_cada_navegador(self):
        casos = (  # onde o programa fica, onde ficam os perfis
            (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "Local/Google/Chrome/User Data"),
            (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "Local/Microsoft/Edge/User Data"),
            (r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
             "Local/BraveSoftware/Brave-Browser/User Data"),
            (r"C:\Users\x\AppData\Local\Vivaldi\Application\vivaldi.exe", "Local/Vivaldi/User Data"),
            (r"C:\Users\x\AppData\Local\imput\Helium\Application\chrome.exe", "Local/imput/Helium/User Data"),
            (r"C:\Program Files\Mozilla Firefox\firefox.exe", "Roaming/Mozilla/Firefox"),
            (r"C:\Program Files\Zen Browser\zen.exe", "Roaming/zen"),
            (r"C:\Program Files\LibreWolf\librewolf.exe", "Roaming/librewolf"),
            (r"C:\Program Files\Ablaze Floorp\floorp.exe", "Roaming/Floorp"),
            (r"C:\Program Files\Waterfox\waterfox.exe", "Roaming/Waterfox"),
        )
        with tempfile.TemporaryDirectory() as pasta, mock.patch.dict(
                os.environ, LOCALAPPDATA=str(Path(pasta, "Local")), APPDATA=str(Path(pasta, "Roaming"))):
            for _, perfis in casos:
                Path(pasta, perfis).mkdir(parents=True)
                Path(pasta, perfis, navegadores.CHROMIUM if "Local" in perfis else navegadores.FIREFOX).touch()
            for exe, perfis in casos:
                with self.subTest(exe):
                    achada = self.a._pasta_dos_perfis(Path(exe))
                    self.assertTrue(achada and achada.samefile(Path(pasta, perfis)), achada)

    @unittest.skipUnless(os.environ.get("CI"), "abriria os navegadores do seu PC")
    def test_player_sem_informacao_por_um_instante(self):
        tocando, parado = (mock.Mock(playback_status=n, is_shuffle_active=False) for n in (4, 5))
        aceita = mock.AsyncMock(return_value=True)
        s = mock.Mock(source_app_user_model_id="Spotify.exe", try_toggle_play_pause_async=aceita,
                      try_change_shuffle_active_async=aceita)
        with mock.patch.object(self.midia, "_sessoes", mock.AsyncMock(return_value=[s])):
            s.get_playback_info.side_effect = [tocando, None, tocando, None, parado]
            self.midia.acionar("Spotify.exe", "tocar")
            self.assertEqual(s.get_playback_info.call_count, 5, "espera o player confirmar")
            s.get_playback_info.side_effect = None
            s.get_playback_info.return_value = None
            for acao in ("tocar", "aleatorio"):
                self.midia.acionar_spotify(acao)
            self.assertEqual(aceita.call_count, 3)
            self.assertEqual(self.midia.players(), {"Spotify.exe": False})
            with self.assertRaisesRegex(Erro, "não respondeu"):
                self.midia.ler_spotify()

    @unittest.skipUnless(os.environ.get("CI"), "toca som e mexe no que estiver tocando")
    def test_toques_seguidos_em_um_player_de_verdade(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        pagina = Path(pasta.name, "p.html")
        with wave.open(str(pagina.with_name("a.wav")), "wb") as som:
            som.setparams((1, 1, 8000, 0, "NONE", ""))
            som.writeframes(bytes(128 + 60 * (n // 10 % 2) for n in range(8000 * 60)))
        pagina.write_text("""<audio src="a.wav" autoplay loop></audio><script>
            let n = 0;
            const mudar = d => { n += d; navigator.mediaSession.metadata = new MediaMetadata({title: 'faixa ' + n}) };
            navigator.mediaSession.setActionHandler('nexttrack', () => mudar(1));
            navigator.mediaSession.setActionHandler('previoustrack', () => mudar(-1));
            mudar(0)</script>""", encoding="utf-8")
        chrome = subprocess.Popen([*self.navegador("chrome")["comando"], "--no-first-run", "--user-data-dir=" + pasta.name,
                                   "--autoplay-policy=no-user-gesture-required", pagina.as_uri()])
        self.addCleanup(chrome.wait, 10)
        self.addCleanup(subprocess.run, ["taskkill", "/f", "/t", "/pid", str(chrome.pid)], capture_output=True)

        @self.midia.midia
        def titulo():
            async def ler():
                return (await (await self.midia._sessoes())[0].try_get_media_properties_async()).title
            return asyncio.run(ler())

        def espera(ler, certo, porque=""):
            fim = time.monotonic() + 3
            while (visto := ler()) != certo and time.monotonic() < fim:
                time.sleep(.05)
            self.assertEqual(visto, certo, porque)

        fim = time.monotonic() + 60
        while True not in self.midia.players().values() and time.monotonic() < fim:
            time.sleep(.3)
        toca = lambda: next(iter(self.midia.players().values()))
        self.assertTrue(toca())
        for vezes in (1, 1, 2, 2, 5, 5, 3, 3):  # sem nenhuma pausa entre eles
            certo = toca() ^ vezes % 2
            for _ in range(vezes):
                self.a.apertar({"midia": "tocar"})
            time.sleep(.3)
            espera(toca, bool(certo), f"{vezes} toques")
        for acao, certo in (("proxima", "faixa 6"), ("anterior", "faixa 0")):
            for _ in range(6):
                self.a.apertar({"midia": acao})
            espera(titulo, certo)

    @unittest.skipUnless(os.environ.get("CI"), "fecha os navegadores que estiverem abertos")
    def test_abre_em_cada_navegador(self):
        """Os navegadores de verdade: abre um site em cada um e, no segundo pedido, em um perfil dele."""
        pedidos, chegou = [], threading.Condition()

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                with chegou:
                    pedidos.append(self.path)
                    chegou.notify_all()

            def log_message(self, *_):
                pass

        # Com um pedido por vez, uma conexão que o Chrome abre e não usa impediria os outros de carregar o site.
        site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, daemon=True).start()
        self.addCleanup(site.server_close)
        self.addCleanup(site.shutdown)
        # Os navegadores usam a pasta de verdade, e não a que apoio.py põe no lugar dela.
        dados = mock.patch.dict(os.environ, APPDATA=str(Path.home() / "AppData/Roaming"))
        dados.start()
        self.addCleanup(dados.stop)
        # Sem este arquivo, o Chrome mostra as boas-vindas em vez do site na primeira vez.
        chrome = Path(os.environ["LOCALAPPDATA"], "Google/Chrome/User Data")
        chrome.mkdir(parents=True, exist_ok=True)
        (chrome / "First Run").touch()
        achados = {Path(n["comando"][0]).stem.lower(): n["id"] for n in self.a.instalados()}
        self.assertTrue(self.a.navegador_padrao(), "não achou o navegador padrão")
        self.assertLessEqual({"chrome", "msedge", "firefox"}, set(achados))

        def abrir(caminho, em):
            self.a.abrir_navegador(f"http://127.0.0.1:{site.server_port}{caminho}", em)
            with chegou:
                self.assertTrue(chegou.wait_for(lambda: caminho in pedidos, 60), f"não abriu {caminho}")

        for programa in ("chrome", "msedge", "firefox"):
            with self.subTest(programa):
                self.addCleanup(subprocess.run, ["taskkill", "/f", "/im", f"{programa}.exe"], capture_output=True)
                abrir(f"/{programa}", {"id": achados[programa]})
                fim = time.monotonic() + 20  # a lista de perfis é gravada um pouco depois de abrir
                while not (perfis := navegadores.ler_perfis(self.navegador(programa))) and time.monotonic() < fim:
                    time.sleep(.5)
                self.assertTrue(perfis, f"nenhum perfil em {self.navegador(programa)}")
                abrir(f"/{programa}/perfil", {"id": achados[programa], "perfil": next(iter(perfis.values()))})
                with self.assertRaisesRegex(Erro, "Sem perfil"):
                    self.a.abrir_navegador("", {"id": achados[programa], "perfil": "não existe"})

    def navegador(self, programa):
        return next(n for n in self.a.instalados() if Path(n["comando"][0]).stem.lower() == programa)

    def test_processos_e_janelas(self):
        eu = self.c.caminho_do_processo(os.getpid())
        self.assertIn(os.path.basename(eu).lower(), self.c.processos())
        self.assertTrue(self.c.descricao(os.path.join(os.environ["SystemRoot"], "explorer.exe")))
        self.assertIsInstance(self.c.janelas(), list)
        self.assertEqual(len(self.janela.programa_em_uso()), 2)

    def test_so_a_area_de_trabalho_conta_como_sair_do_programa(self):
        avisos = []
        vistos = [("Spotify.exe", "Spotify"), ("", ""), ("Chrome._crx_abc", "chrome"), ("sem-programa", ""), KeyboardInterrupt]
        with mock.patch.object(self.janela, "programa_em_uso", side_effect=vistos), \
                mock.patch.object(self.janela, "registrar", lambda *nomes: avisos.append(nomes)), \
                mock.patch.object(self.janela.time, "sleep"), self.assertRaises(KeyboardInterrupt):
            self.janela.vigiar()
        self.assertEqual(avisos, [("Spotify", "Spotify.exe"), ("", ""), ("", "Chrome._crx_abc")])

    def test_medidores(self):
        self.sistema.ler()
        time.sleep(1.1)  # o uso é medido entre duas leituras
        d = self.sistema.ler()
        self.assertTrue(0 <= d["cpu"]["uso"] <= 100)
        self.assertTrue(d["cpu"]["nome"])
        self.assertTrue(0 < d["memoria"]["usada"] < d["memoria"]["total"])

    def test_som_e_musica(self):
        """Um PC sem placa de som não pode derrubar nada: ou responde, ou explica."""
        for ler in (self.som.ler, self.som.estado, self.som.volume_geral, self.midia.players, self.midia.ler_spotify,
                    self.a.ler_estado, self.a.ler_spotify):
            with self.subTest(ler.__name__):
                try:
                    ler()
                except Erro as e:
                    self.assertNotIn("Falta uma parte", str(e))

    def test_comandos(self):
        self.a.executar({"comando": "exit 0"})
        # Sem "ã": o terminal do Windows em inglês não tem essa letra; o do Windows em português tem.
        with self.assertRaisesRegex(Erro, "^nao é público$"):
            self.a.executar({"comando": "echo nao é público& exit 3"})
        with self.assertRaisesRegex(Erro, "código 3"):
            self.a.executar({"comando": "exit 3"})
        for ruim in ({"abrir": r"C:\nao\existe.txt"}, {"app": "nao-existe"}, {"teclas": "ctrl+nada"}):
            with self.subTest(ruim), self.assertRaises(Erro):
                self.a.executar(ruim)

    def test_teclas(self):
        self.assertEqual(ctypes.sizeof(self.a._Entrada), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
        if not os.environ.get("CI"):
            self.skipTest("apertaria uma tecla no seu PC")
        self.a.executar({"teclas": "ctrl+f24"})

    def test_codigo_qr(self):
        self.assertIn("<svg", self.programa.qr_wifi("https://192.168.0.2:8765/#teste"))


if __name__ == "__main__":
    unittest.main()
