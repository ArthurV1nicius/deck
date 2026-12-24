"""Leitura das respostas dos programas do Linux, sem precisar deles instalados."""
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apoio
import navegadores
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
        e.quando -= 3
        self.assertEqual(e.atual({"spotify": False, "vlc": True})[:2], ("vlc", True))

    def test_toques_seguidos_continuam_no_mesmo_player(self):
        # O Spotify demora a mostrar que voltou a tocar, e há uma aba tocando: o terceiro toque não pode ir para ela.
        e = Escolha()
        for visto in (True, False, False, True):
            atual = e.atual({"spotify": visto, "firefox": True})
            self.assertEqual(atual[0], "spotify")
            e.apertou("tocar", atual)
        # Parece parado enquanto troca de música.
        e.apertou("proxima", e.atual({"spotify": True, "firefox": True}))
        self.assertEqual(e.atual({"spotify": False, "firefox": True})[0], "spotify")
        self.assertEqual(e.atual({"firefox": True})[0], "firefox", "o Spotify fechou")


@unittest.skipIf(apoio.WINDOWS, "só no Linux")
class Steam(unittest.TestCase):
    def test_pacote_comum_e_flatpak(self):
        import jogos
        with (tempfile.TemporaryDirectory(prefix="deck-steam-") as casa, mock.patch.dict(os.environ, HOME=casa)):
            comum = Path(casa, ".local/share/Steam")
            flatpak = Path(casa, ".var/app/com.valvesoftware.Steam/.local/share/Steam")
            for n, pasta in enumerate((comum, flatpak)):
                (pasta / f"steamapps/common/{n}").mkdir(parents=True)
                (pasta / f"steamapps/appmanifest_{n}.acf").write_text(
                    f'"AppState" {{ "appid" "{n}" "name" "Jogo {n}" "StateFlags" "4" "installdir" "{n}" }}')
            Path(casa, ".steam").mkdir()
            Path(casa, ".steam/steam").symlink_to(comum)  # a mesma Steam, vista por outro caminho
            jogos._lido["quando"] = None
            self.assertEqual([j["nome"] for j in jogos.listar()["jogos"]], ["Jogo 0", "Jogo 1"])
        jogos._lido["quando"] = None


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


@unittest.skipIf(apoio.WINDOWS, "só no Linux")
class Navegadores(unittest.TestCase):
    """Os navegadores instalados e os perfis de cada um, em uma pasta pessoal de mentira."""
    def setUp(self):
        import acoes_linux
        self.a, self.config = acoes_linux, {}
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.casa = Path(pasta.name)
        limpo = {"HOME": str(self.casa), "XDG_DATA_DIRS": str(self.casa / "usr"), "XDG_CONFIG_HOME": "", "XDG_DATA_HOME": ""}
        for p in (mock.patch.dict(os.environ, limpo), mock.patch("navegadores.ler_config", lambda: self.config),
                  mock.patch.object(self.a, "consultar", lambda *c: self.padrao)):
            p.start()
            self.addCleanup(p.stop)
        self.padrao = ""

    def instalar(self, ident, nome, comando, pasta="usr", extra="", tipo="text/html;x-scheme-handler/https;"):
        arq = self.casa / pasta / "applications" / f"{ident}.desktop"
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(f"[Desktop Entry]\nName={nome}\nExec={comando}\nMimeType={tipo}\n{extra}\n")

    def chromium(self, pasta, **perfis):
        d = self.casa / pasta
        d.mkdir(parents=True)
        (d / "Local State").write_text(json.dumps({"profile": {"info_cache": {
            i.replace("_", " "): {"name": nome} for i, nome in perfis.items()}}}))

    def firefox(self, pasta, **perfis):
        d, ini = self.casa / pasta, "[General]\nVersion=2\n"
        for n, (i, nome) in enumerate(perfis.items()):
            (d / i).mkdir(parents=True)
            (d / i / "prefs.js").touch()
            ini += f"[Profile{n}]\nName={nome}\nIsRelative=1\nPath={i}\n"
        (d / "profiles.ini").write_text(ini)
        return d

    def abrir(self, em=None, url="https://a.com"):
        return self.a.montar_navegador(url, em)

    def test_sem_escolha_usa_o_padrao_do_sistema(self):
        self.instalar("vivaldi-stable", "Vivaldi", "/usr/bin/vivaldi-stable %U")
        self.assertEqual(self.abrir(), ["xdg-open", "https://a.com"])
        self.assertEqual(self.abrir(url=""), ["xdg-open", "https://duckduckgo.com"], "não dá para saber qual é o padrão")
        self.padrao = "vivaldi-stable.desktop\n"
        self.assertEqual(self.abrir(), ["xdg-open", "https://a.com"])
        self.assertEqual(self.abrir(url=""), ["/usr/bin/vivaldi-stable"], "sem site, abre só o navegador")

    def test_lista(self):
        self.instalar("google-chrome", "Google Chrome", "/usr/bin/google-chrome-stable %U")
        self.instalar("com.google.Chrome", "Google Chrome", "/usr/bin/google-chrome-stable %U", extra="NoDisplay=true")
        self.instalar("vlc", "VLC", "vlc %U", tipo="video/mp4;x-scheme-handler/rtsp;")
        self.instalar("quebrado", "Quebrado", 'x "sem fim')
        self.instalar("novo", "Navegador Desconhecido", "env A=1 /opt/novo --x %u")
        self.instalar("novo", "Meu", "/opt/meu %u", pasta=".local/share")
        self.assertEqual([(n["nome"], n["comando"]) for n in self.a.instalados()],
                         [("Google Chrome", ["/usr/bin/google-chrome-stable"]), ("Meu", ["/opt/meu"])])
        self.padrao = "com.google.Chrome.desktop"
        self.assertEqual(self.a.navegador_padrao()["nome"], "Google Chrome", "o padrão pode ser um atalho escondido")

    def test_perfis_de_cada_navegador(self):
        fp = "/usr/bin/flatpak run --branch=stable --command=x --file-forwarding {} @@u %U @@"
        casos = (  # nome no menu, comando, pasta dos perfis, família
            ("Google Chrome", "/usr/bin/google-chrome-stable %U", ".config/google-chrome", "c"),
            ("Chromium Web Browser", "/usr/bin/chromium-browser %U", ".config/chromium", "c"),
            ("Microsoft Edge", "/usr/bin/microsoft-edge-stable %U", ".config/microsoft-edge", "c"),
            ("Brave", "/usr/bin/brave-browser-stable %U", ".config/BraveSoftware/Brave-Browser", "c"),
            ("Vivaldi", "/usr/bin/vivaldi-stable %U", ".config/vivaldi", "c"),
            ("Helium", "helium %U", ".config/net.imput.helium", "c"),
            ("Helium", "/home/x/AppImages/gearlever_1a2b.appimage %U", ".config/net.imput.helium", "c"),
            ("Edge Flatpak", fp.format("com.microsoft.Edge"), ".var/app/com.microsoft.Edge/config/microsoft-edge", "c"),
            ("Chromium snap", "/snap/bin/chromium %U", "snap/chromium/common/chromium", "c"),
            ("Firefox", "firefox %u", ".mozilla/firefox", "f"),
            ("Firefox ESR", "/usr/lib/firefox-esr/firefox-esr %u", ".mozilla/firefox", "f"),
            ("Firefox novo", "firefox %u", ".config/mozilla/firefox", "f"),
            ("Firefox snap", "env BAMF_DESKTOP_FILE_HINT=/x/firefox_firefox.desktop /snap/bin/firefox %u",
             "snap/firefox/common/.mozilla/firefox", "f"),
            ("Zen Browser", "/opt/zen/zen %u", ".config/zen", "f"),
            ("LibreWolf", "/usr/share/librewolf/librewolf %u", ".librewolf", "f"),
            ("Floorp", "floorp %u", ".floorp", "f"),
            ("Waterfox", "/opt/waterfox/waterfox %u", ".waterfox", "f"),
        )
        for nome, comando, pasta, familia in casos:
            with self.subTest(nome, comando=comando):
                self.instalar("n", nome, comando)
                criar = self.chromium if familia == "c" else self.firefox
                criar(pasta, Default="Pessoal", Profile_2="Trabalho")
                esperado = "Profile 2" if familia == "c" else "Profile_2"
                self.assertEqual(navegadores.ler_perfis(self.a.instalados()[0]), {"Default": "Pessoal", esperado: "Trabalho"})
                args = self.abrir({"id": "n", "perfil": "trabalho"})
                self.assertEqual(args[-1], "https://a.com")
                self.assertEqual(args[-2], f"--profile-directory={esperado}" if familia == "c"
                                 else str(self.casa / pasta / esperado))
                shutil.rmtree(self.casa / Path(pasta).parts[0])

    def test_firefox_no_flatpak_ve_a_pasta_em_outro_lugar(self):
        self.instalar("org.mozilla.firefox", "Firefox", "/usr/bin/flatpak run --command=firefox org.mozilla.firefox @@u %u @@")
        self.firefox(".var/app/org.mozilla.firefox/.mozilla/firefox", abc="Casa", xyz="Jogos")
        self.assertEqual(self.abrir({"id": "org.mozilla.firefox", "perfil": "xyz"}), [
            "/usr/bin/flatpak", "run", "--command=firefox", "org.mozilla.firefox",
            "--profile", str(self.casa / ".mozilla/firefox/xyz"), "https://a.com"])

    def test_perfis_novos_do_firefox(self):
        """Os criados pelo menu do Firefox ficam em um banco de dados, e o que nunca foi aberto não aparece."""
        self.instalar("firefox", "Firefox", "firefox %u")
        d = self.firefox(".mozilla/firefox", abc="default-release", velho="default")
        (d / "velho/prefs.js").unlink()
        ini = d / "profiles.ini"
        ini.write_text(ini.read_text().replace("Path=abc", "Path=abc\nStoreID=1f"))
        (d / "Profile Groups").mkdir()
        (d / "novo").mkdir()
        banco = sqlite3.connect(d / "Profile Groups/1f.sqlite")
        banco.execute("CREATE TABLE Profiles (id INTEGER, path TEXT, name TEXT)")
        banco.executemany("INSERT INTO Profiles VALUES (?, ?, ?)", [(1, "abc", "Pessoal"), (2, "novo", "Trabalho"), (3, "x", "X")])
        banco.commit()
        banco.close()
        self.assertEqual(navegadores.ler_perfis(self.a.instalados()[0]), {"abc": "Pessoal", "novo": "Trabalho"})
        (d / "Profile Groups/1f.sqlite").write_bytes(b"quebrado" * 200)
        self.assertEqual(navegadores.ler_perfis(self.a.instalados()[0]), {"abc": "default-release"})

    def test_qual_escolha_vale(self):
        for i in ("edge", "zen"):
            self.instalar(i, i, f"/opt/{i} %u")
        self.config = {"navegador": {"id": "edge"}}
        self.assertEqual(self.abrir()[0], "/opt/edge")
        self.assertEqual(self.abrir({"id": "zen"})[0], "/opt/zen", "a do botão vale mais")
        self.assertEqual(self.abrir({"id": "sumiu"})[0], "/opt/edge")
        self.config = {"navegador": {"id": "sumiu"}}
        self.assertEqual(self.abrir()[0], "xdg-open")
        self.assertFalse(navegadores.situacao(self.a.instalados)[0])

    def test_quem_ja_usava_o_brave_continua_nele(self):
        self.instalar("brave", "Brave", "brave %U")
        self.instalar("brave-origin", "Brave Origin", "brave-origin %U")
        self.chromium(".config/BraveSoftware/Brave-Browser", Default="Pessoal")
        self.config = {"perfil_brave": "pessoal"}
        self.assertEqual(self.abrir(), ["brave", "--profile-directory=Default", "https://a.com"])
        self.chromium(".config/BraveSoftware/Brave-Origin", Default="A", Profile_1="Pessoal")
        self.assertEqual(self.abrir(), ["brave-origin", "--profile-directory=Profile 1", "https://a.com"])
        dados = navegadores.para_o_editor(self.a.instalados, self.a.navegador_padrao)
        self.assertEqual(dados["atual"], {"id": "brave-origin", "perfil": "pessoal"})
        self.config = {"perfil_brave": "pessoal", "navegador": {"id": "brave"}}
        self.assertEqual(self.abrir(), ["brave", "https://a.com"], "a escolha nova vale mais")
        self.config = {"perfil_brave": ""}
        self.assertEqual(self.abrir(), ["brave-origin", "https://a.com"])
        shutil.rmtree(self.casa / ".config/BraveSoftware")
        self.assertEqual(self.abrir(), ["xdg-open", "https://a.com"])

    def test_nome_e_logo_nos_botoes(self):
        """O arquivo pode ter o nome antigo: o celular e o editor recebem o do navegador que abre."""
        def ver(**config):
            self.config = config
            botoes = [{"nome": "Navegador", "icone": "globo", "navegador": ""}, {"nome": "Brave", "icone": "x", "navegador": ""},
                      {"nome": "Brave", "icone": "brave", "navegador": "https://a.com"}, {"nome": "Brave", "app": "brave"}]
            c = {"paginas": [{"botoes": botoes}], **config}
            navegadores.rotular(c, self.a.instalados, self.a.navegador_padrao)
            self.assertEqual([b["nome"] for b in botoes[2:]], ["Brave", "Brave"], "estes não abrem só o navegador")
            return [(b["nome"], b["icone"]) for b in botoes[:2]]

        self.instalar("zen", "Zen Browser", "zen %u")
        self.instalar("firefox", "Firefox Web Browser", "firefox %u")
        self.addCleanup(navegadores._em_uso.cache_clear)
        self.assertEqual(ver(), [("Navegador", "globo"), ("Navegador", "x")], "sem saber qual é o padrão")
        self.assertEqual(ver(navegador={"id": "zen"}), [("Zen", "logo:zenbrowser"), ("Zen", "x")])
        self.padrao = "firefox.desktop"
        navegadores._em_uso.cache_clear()
        self.assertEqual(ver()[0], ("Firefox", "logo:firefoxbrowser"))
        self.assertEqual(ver(navegador={"id": "sumiu"})[0], ("Firefox", "logo:firefoxbrowser"))

    def test_nomes_que_cada_sistema_usa(self):
        for nome, esperado in (("Mozilla Firefox", ("Firefox", "logo:firefoxbrowser")), ("Firefox ESR", ("Firefox ESR", "logo:firefoxbrowser")),
                               ("Brave Web Browser", ("Brave", "brave")), ("Brave Origin", ("Brave Origin", "logo:braveorigin")),
                               ("Opera GX Stable", ("Opera GX Stable", "logo:operagx")), ("Zenith", ("Zenith", "globo"))):
            with self.subTest(nome):
                self.assertEqual(tuple(navegadores.no_botao({"nome": nome}).values()), esperado)

    def test_perfil_apagado_da_mensagem(self):
        self.instalar("vivaldi", "Vivaldi", "vivaldi %U")
        self.chromium(".config/vivaldi", Default="Casa", Profile_1="Jogos")
        self.config = {"navegador": {"id": "vivaldi", "perfil": "Trabalho"}}
        with self.assertRaisesRegex(Erro, 'Sem perfil "Trabalho" no Vivaldi. Existem: Casa, Jogos'):
            self.abrir()
        self.assertEqual(navegadores.situacao(self.a.instalados)[0], False)
        (self.casa / ".config/vivaldi/Local State").write_text("{")
        self.assertEqual(navegadores.ler_perfis(self.a.instalados()[0]), {})


@unittest.skipIf(apoio.WINDOWS, "só no Linux")
class Pacotes(unittest.TestCase):
    """O que falta no PC e como instalar em cada distribuição."""
    def setUp(self):
        import acoes_linux
        import pacotes
        self.a, self.p = acoes_linux, pacotes
        pacotes.distribuicao.cache_clear()
        self.addCleanup(pacotes.distribuicao.cache_clear)

    def em(self, programa, ident, parecida=""):
        self.p.distribuicao.cache_clear()
        with mock.patch.object(self.p.platform, "freedesktop_os_release", return_value={"ID": ident, "ID_LIKE": parecida}):
            return self.p.como_instalar(programa)

    def test_comando_de_cada_distribuicao(self):
        casos = (("arch", "", "sudo pacman -S libpulse"), ("cachyos", "arch", "sudo pacman -S libpulse"),
                 ("debian", "", "sudo apt install pulseaudio-utils"), ("fedora", "", "sudo dnf install pulseaudio-utils"),
                 ("linuxmint", "ubuntu debian", "sudo apt install pulseaudio-utils"),
                 ("centos", "rhel fedora", "sudo dnf install pulseaudio-utils"),
                 ("opensuse-tumbleweed", "opensuse suse", "sudo zypper install pulseaudio-utils"))
        for ident, parecida, comando in casos:
            with self.subTest(ident):
                self.assertEqual(self.em("pactl", ident, parecida)[1], comando)
        self.assertEqual(self.em("adb", "ubuntu", "debian"), ("Falta instalar o adb", "sudo apt install adb"))

    def test_sem_comando_quando_nao_da_para_saber(self):
        self.assertEqual(self.em("pactl", "nixos"), ("Falta instalar o pactl", None))
        self.assertEqual(self.em("grim", "arch"), ("Falta instalar o grim", None))
        self.assertIsNone(self.em("ydotool", "opensuse-leap", "suse opensuse")[1])
        self.p.distribuicao.cache_clear()
        with mock.patch.object(self.p.platform, "freedesktop_os_release", side_effect=OSError):
            self.assertEqual(self.p.como_instalar("adb"), ("Falta instalar o adb", None))

    def test_todo_programa_da_aba_conexao_tem_pacote(self):
        pedidos = []
        with mock.patch.object(self.a.shutil, "which", return_value=None), \
                mock.patch.object(self.p, "como_instalar", lambda p: pedidos.append(p) or ("Falta", "comando")):
            itens = self.a.diagnostico()["itens"]
        self.assertEqual(set(pedidos), set(self.p.PACOTES))
        self.assertEqual([i["comando"] for i in itens[:6]], ["comando"] * 6)

    def atalhos(self, versao, unidade, pasta, soquete=False):
        """O item dos atalhos com um ydotool e um systemctl de mentira. Devolve também o que o atalho executou."""
        pasta = Path(pasta)
        roteiros = {"ydotool": f'[ "$1" = --help ] && exit {int(versao == 0)}\necho "$YDOTOOL_SOCKET $*" > "{pasta}/feito"',
                    "systemctl": f"exit {0 if unidade else 1}"}
        for nome, texto in roteiros.items():
            (pasta / nome).write_text(f"#!/bin/sh\n{texto}\n")
            (pasta / nome).chmod(0o700)
        with mock.patch.dict(self.a.os.environ, PATH=f"{pasta}:/usr/bin:/bin", XDG_RUNTIME_DIR=str(pasta),
                             YDOTOOL_SOCKET=str(pasta / "do-sistema")), socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            if soquete:
                s.bind(str(pasta / "do-sistema"))
            item = next(i for i in self.a.diagnostico()["itens"] if i["nome"] == "Atalhos de teclado")
            try:
                self.a.executar({"teclas": "ctrl+c"})
            except Erro as e:
                return item, str(e)
            return item, (pasta / "feito").read_text().strip()

    def test_atalhos_de_teclado(self):
        with tempfile.TemporaryDirectory() as p:
            item, feito = self.atalhos(0, True, p)
            self.assertEqual((item["ok"], item["detalhe"], feito), (False, self.a.YDOTOOL_ANTIGO, self.a.YDOTOOL_ANTIGO))
            self.assertNotIn("resolver", item, "ligar o serviço não resolveria")
            self.assertEqual(self.atalhos(1, True, p)[0]["resolver"], "ydotool")
            self.assertIn("README", self.atalhos(1, False, p)[0]["detalhe"])
            item, feito = self.atalhos(1, False, p, soquete=True)
            self.assertTrue(item["ok"])
            self.assertEqual(feito, f"{p}/do-sistema key 29:1 46:1 46:0 29:0", "o ydotool recebe o serviço que respondeu")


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
