"""Os dois servidores, com pedidos de verdade: o do celular e o do editor."""
import base64
import http.client
import json
import socket
import ssl
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock
from urllib.parse import quote

import apoio
import celulares
import certificado
import config
import programa
import servidor
from apoio import botao, telas
from comum import para_png

SEGREDO = "comando-secreto"


def pedir(porta, caminho, metodo="GET", corpo=None, https=False, **cabecalhos):
    """(código, resposta) de um pedido feito a este PC."""
    if https:
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
        con = http.client.HTTPSConnection("127.0.0.1", porta, timeout=10, context=c)
    else:
        con = http.client.HTTPConnection("127.0.0.1", porta, timeout=10)
    try:
        con.request(metodo, caminho, corpo, {k.replace("_", "-"): v for k, v in cabecalhos.items()})
        r = con.getresponse()
        dados = r.read()
        return r.status, json.loads(dados) if "json" in r.headers["Content-Type"] else dados
    finally:
        con.close()


class Celular(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        servidor.HTTPS = False
        cls.chave = celulares.conectar(celulares.convite("wifi"), "Teste", "wifi")
        cls.s = servidor.ServidorCelular(("127.0.0.1", 0), servidor.Celular)
        cls.porta = cls.s.server_address[1]
        threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def setUp(self):
        self.versao = config.salvar(telas(botao(comando=SEGREDO), botao(2, tela="t2"), botao(
            4, passos=[{"obs": "live", "modo": "ligar"}])) | {"perfil_brave": ""}, None)

    def pedir(self, caminho, metodo="GET", chave=None, **k):
        return pedir(self.porta, caminho, metodo, X_Token=self.chave if chave is None else chave, **k)

    def apertar(self, n=0, versao=None, **k):
        return self.pedir(f"/apertar/0/{n}", "POST", X_Versao=versao or self.versao, **k)

    def test_sem_a_chave_nada_responde(self):
        with mock.patch.object(servidor.acoes, "apertar") as acionar:
            for chave in ("", "errada", self.chave + "2", "ç", celulares.convite("wifi"),
                          celulares.listar()[0]["id"], celulares._ler()[0]["resumo"]):
                for caminho, metodo in (("/api/botoes", "GET"), ("/api/estado", "GET"), ("/apertar/0/0", "POST"),
                                        ("/som/volume//50", "POST"), ("/cena/x", "POST")):
                    with self.subTest(chave=chave, caminho=caminho):
                        self.assertEqual(self.pedir(caminho, metodo, chave)[0], 401)
            acionar.assert_not_called()

    def test_paginas_abertas_sem_chave(self):
        self.assertIn(b"<title>Deck", self.pedir("/", chave="")[1])
        for caminho in servidor.PAGINA:
            self.assertEqual(self.pedir(caminho, chave="")[0], 200, caminho)
        self.assertEqual(self.pedir("/../codigo/config.py")[0], 404)

    def test_o_celular_nao_ve_os_comandos(self):
        codigo, d = self.pedir("/api/botoes")
        self.assertEqual((codigo, d["versao"]), (200, self.versao))
        self.assertNotIn(SEGREDO, json.dumps(d))
        self.assertTrue(d["paginas"][0]["botoes"][2]["segurar"], "sequência que mexe na live exige segurar")

    def test_botao_do_navegador(self):
        with botao_do_navegador():
            b = self.pedir("/api/botoes")[1]["paginas"][0]["botoes"][0]
        self.assertEqual((b["nome"], b["icone"], len(b["svg"])), ("Zen", "logo:zenbrowser", 2))

    def test_apertar(self):
        with mock.patch.object(servidor.acoes, "apertar", return_value={"ok": True}) as acionar:
            self.assertEqual(self.apertar(), (200, {"ok": True}))
            self.assertEqual(acionar.call_args[0][0]["comando"], SEGREDO)
            acionar.reset_mock()
            self.assertEqual(self.apertar(versao="velha")[0], 409)
            self.assertEqual(self.apertar(99)[0], 404)
            self.assertEqual(self.pedir("/apertar/x/y", "POST", X_Versao=self.versao)[0], 404)
            acionar.assert_not_called()

    def test_o_mesmo_toque_so_vale_uma_vez(self):
        liberar, vezes = threading.Event(), []

        def acionar(*_):
            vezes.append(1)
            liberar.wait(5)
            if len(vezes) == 2:
                raise servidor.Erro("motivo")
            return {"ok": True, "volume": 40}
        with mock.patch.object(servidor.acoes, "apertar", acionar), ThreadPoolExecutor() as fios:
            # O celular desistiu de esperar e mandou de novo enquanto o PC ainda fazia o primeiro.
            respostas = [fios.submit(self.apertar, X_Toque="a") for _ in range(3)]
            time.sleep(0.2)
            liberar.set()
            self.assertEqual({r.result()[1]["volume"] for r in respostas}, {40})
            self.assertEqual(len(vezes), 1)
            for _ in range(2):
                self.assertEqual(self.apertar(X_Toque="b"), (500, {"erro": "motivo"}))
            self.assertEqual(len(vezes), 2)
            for n in range(300):
                servidor.uma_vez(f"c{n}", lambda: None)
            self.assertLessEqual(len(servidor._toques), 200)

    def test_fila_de_cada_botao(self):
        for b, fila in (({"midia": "proxima"}, "musica"), ({"spotify": "tocar"}, "musica"), ({"volume": "mudo"}, "som"),
                        ({"obs": "mic"}, "obs"), ({"comando": "x"}, "sozinha"), ({"teclas": "ctrl+c"}, "teclas"),
                        ({"spotify": "abrir"}, None), ({"obs": "live"}, None), ({"app": "x"}, None),
                        ({"passos": [{"comando": "x"}]}, None)):
            with self.subTest(b):
                self.assertEqual(servidor.aparencia({"x": 0, "y": 0, **b}, []).get("fila"), fila)

    def test_arquivo_editado_a_mao_com_erro_da_mensagem(self):
        # Sem resposta, o celular diria "Sem conexão com o PC", que não é o problema.
        for defeito in ({"app": 5}, {"teclas": 7}, {"comando": "a\0b"}, {"passos": 3}):
            with self.subTest(defeito):
                self.versao = config.salvar(telas({"x": 0, "y": 0, **defeito}), None)
                codigo, d = self.apertar()
                self.assertEqual(codigo, 500)
                self.assertTrue(d["erro"])

    @unittest.skipIf(apoio.WINDOWS, "comandos do Linux")
    def test_comando_de_verdade(self):
        with tempfile.TemporaryDirectory() as pasta:
            alvo = Path(pasta) / "criado"
            self.versao = config.salvar(telas(botao(comando=f"touch '{alvo}'"),
                                              botao(2, comando="echo motivo >&2; exit 3")), None)
            self.assertEqual(self.apertar()[0], 200)
            self.assertTrue(alvo.exists())
            self.assertEqual(self.apertar(1), (500, {"erro": "motivo"}))
            self.versao = config.salvar(telas(botao(comando="exec sleep 3")), None)
            self.assertEqual(self.apertar(), (200, {"ok": True, "aberto": True}), "é um programa, que continua aberto")

    def test_jogos_so_com_o_painel_em_alguma_tela(self):
        lista = {"jogos": [{"id": "570", "nome": "Dota 2", "capa": "1a"}]}
        with (mock.patch.object(servidor.jogos, "listar", return_value=lista),
              mock.patch.object(servidor.jogos, "ler_capa", return_value=(b"capa", "image/jpeg")) as capa,
              mock.patch.object(servidor.jogos, "abrir", return_value={"ok": True}) as abrir):
            for caminho, metodo in (("/api/jogos", "GET"), ("/capa-jogo/570-1a", "GET"), ("/jogo/570", "POST")):
                self.assertNotEqual(self.pedir(caminho, metodo)[0], 200)
            abrir.assert_not_called()
            capa.assert_not_called()
            config.salvar(telas({"x": 0, "y": 0, "painel": "jogos", "w": 10, "h": 6}), None)
            self.assertEqual(self.pedir("/api/jogos"), (200, lista))
            self.assertEqual(self.pedir("/capa-jogo/570-1a"), (200, b"capa"))
            capa.assert_called_once_with("570")
            for _ in range(2):  # a rede falhou e o celular mandou de novo
                self.assertEqual(self.pedir("/jogo/570", "POST", X_Toque="jogo1"), (200, {"ok": True}))
            abrir.assert_called_once_with("570")
            for caminho in ("/jogo/570/../1", "/jogo/x", "/jogo/"):
                self.assertNotEqual(self.pedir(caminho, "POST")[0], 200)
            self.assertEqual(self.pedir("/api/jogos", chave="errada")[0], 401)

    def test_celular_entra_e_e_removido(self):
        convite = celulares.convite("usb")
        entrar = lambda chave: self.pedir("/conectar", "POST", chave, X_Aparelho="Moto%20G")
        codigo, d = entrar(convite)
        self.assertEqual((codigo, entrar(convite)[0]), (200, 401))
        self.assertEqual(entrar(d["chave"]), (200, d))
        self.assertEqual(self.pedir("/api/botoes", chave=d["chave"])[0], 200)
        novo = next(c for c in celulares.listar() if c["nome"] != "Teste")
        self.assertEqual((novo["nome"], novo["meio"]), ("Moto G", "usb"))
        celulares.remover(novo["id"])
        for caminho, metodo in (("/api/botoes", "GET"), ("/apertar/0/0", "POST"), ("/conectar", "POST")):
            self.assertEqual(self.pedir(caminho, metodo, d["chave"])[0], 401)
        self.assertEqual(self.pedir("/api/botoes")[0], 200, "o outro continua")

    def test_pagina_aberta_desde_a_chave_antiga_se_recarrega(self):
        with mock.patch.object(celulares, "chave_antiga", return_value="todos-usavam"):
            codigo, d = self.pedir("/api/botoes", chave="todos-usavam")
            self.assertEqual((codigo, d["paginas"], d["pagina"]), (200, [], "chave"))
            self.assertEqual(self.apertar(chave="todos-usavam")[0], 401)

    def test_https(self):
        if not certificado.preparar():
            self.skipTest("sem openssl nem cryptography")
        with mock.patch.object(servidor, "HTTPS", True):
            self.assertEqual(self.pedir("/api/botoes", https=True)[0], 200)
            self.assertEqual(self.pedir("/api/botoes", https=True, chave="")[0], 401)
            codigo, der = self.pedir("/deck.crt", chave="", https=True)
            self.assertEqual((codigo, der[:1]), (200, b"\x30"))
            self.assertNotIn(b"PRIVATE", der)


def botao_do_navegador():
    """Grava um botão com o nome de outro navegador, e deixa só o Zen instalado."""
    config.salvar(telas({"nome": "Brave", "icone": "brave", "x": 0, "y": 0, "navegador": ""}) | {"navegador": {"id": "z"}}, None)
    zen = {"id": "z", "nome": "Zen Browser", "comando": ["zen"], "pasta": None}
    return mock.patch.object(programa.acoes, "instalados", lambda: [zen])


class Fila(unittest.TestCase):
    def test_muitas_conexoes_ao_mesmo_tempo(self):
        """O navegador abre várias de uma vez, antes de o Deck atender a primeira."""
        with servidor.ServidorCelular(("127.0.0.1", 0), servidor.Celular) as s:
            for n in range(60):
                with self.subTest(n):
                    self.addCleanup(socket.create_connection(s.server_address, timeout=1).close)


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        programa.iniciar(lambda: None)

    def pedir(self, caminho, corpo=None, **k):
        k = {"X_Token": programa.CHAVE, "Host": f"127.0.0.1:{programa.PORTA}"} | k
        return pedir(programa.PORTA, caminho, "GET" if corpo is None else "POST",
                     None if corpo is None else corpo if isinstance(corpo, str) else json.dumps(corpo), **k)

    def test_botao_do_navegador(self):
        with botao_do_navegador():
            b = self.pedir("/api/config")[1]["config"]["paginas"][0]["botoes"][0]
        self.assertEqual((b["nome"], b["icone"]), ("Zen", "logo:zenbrowser"))
        self.assertEqual(config.ler_config()["paginas"][0]["botoes"][0]["nome"], "Brave", "o arquivo só muda ao salvar")

    def test_so_com_a_chave_e_por_este_pc(self):
        self.assertEqual(self.pedir("/api/config")[0], 200)
        self.assertEqual(self.pedir("/api/config", X_Token="")[0], 401)
        self.assertEqual(self.pedir("/api/testar", {"botao": {}}, X_Token="x")[0], 401)
        self.assertEqual(self.pedir("/api/config", Host="site.exemplo")[0], 403)

    def test_a_pagina_abre_sem_chave_e_nao_tem_nada_do_usuario(self):
        config.salvar(telas(botao(comando=SEGREDO)), None)
        for caminho in programa.PAGINA:
            with self.subTest(caminho):
                codigo, dados = self.pedir(caminho, X_Token="")
                self.assertEqual(codigo, 200)
                for segredo in (SEGREDO, programa.CHAVE):
                    self.assertNotIn(segredo, str(dados))
                self.assertEqual(self.pedir(caminho, Host="site.exemplo")[0], 403)
        for caminho in ("/editor.py", "/../codigo/config.py", "/.chave-programa", "/icone/" + "0" * 16 + ".png"):
            self.assertEqual(self.pedir(caminho, X_Token="")[0], 401)

    def test_o_endereco_de_entrada_vale_uma_vez(self):
        entrar = lambda c: self.pedir("/api/entrar", {"codigo": c}, X_Token="")
        codigo = programa.endereco().split("#")[1]
        self.assertNotIn(programa.CHAVE, codigo)
        self.assertEqual(entrar(codigo), (200, {"chave": programa.CHAVE}))
        self.assertEqual(entrar(codigo)[0], 401)
        for ruim in ("", "x", None, 5, []):
            self.assertEqual(entrar(ruim)[0], 401)
        self.assertEqual(self.pedir("/api/entrar", {}, X_Token="")[0], 401, "só quem tem a chave cria endereços")
        velho = programa.endereco().split("#")[1]
        with mock.patch.object(programa.time, "monotonic", return_value=time.monotonic() + programa.VALE + 1):
            self.assertEqual(entrar(velho)[0], 401)

    def test_conferir_nao_grava(self):
        antes = config.ler_com_versao()[1]
        c = telas(botao(comando="ls"))
        self.assertEqual(self.pedir("/api/conferir", {"config": c}), (200, {"config": c}))
        for ruim in (None, {}, {"paginas": []}, telas(botao(tela="sumiu")), telas({"x": 0, "y": 0, "nome": "sem ação"})):
            self.assertEqual(self.pedir("/api/conferir", {"config": ruim})[0], 400)
        self.assertEqual(config.ler_com_versao()[1], antes)

    def test_icones(self):
        png = para_png(bytes((0, 0, 255, 255)) * 4, 2, 2)
        nome = self.pedir("/api/icone", {"png": base64.b64encode(png).decode()})[1]["icone"][4:]
        self.assertEqual(self.pedir(f"/icone/{nome}"), (200, png))
        for ruim in ("", "!!", base64.b64encode(b"<svg/>").decode()):
            self.assertEqual(self.pedir("/api/icone", {"png": ruim})[0], 400)
        self.assertEqual(self.pedir("/icone/../../.token")[0], 404)
        self.assertEqual(self.pedir("/icone/" + "0" * 16 + ".png")[0], 500)

    def test_ligar_com_o_pc(self):
        with mock.patch.object(programa.sessao, "mudar_inicio") as mudar, \
                mock.patch.object(programa.sessao, "inicio_ligado", return_value=True):
            self.assertEqual(self.pedir("/api/inicio", {"ligar": True}), (200, {"ligado": True}))
            mudar.assert_called_once_with(True)
            mudar.side_effect = OSError("não deu")
            self.assertGreaterEqual(self.pedir("/api/inicio", {"ligar": False})[0], 400)

    def test_celulares(self):
        antes = self.pedir("/api/celular")[1]["celulares"]
        chave = celulares.conectar(celulares.convite("wifi"), "Perdido", "wifi")
        self.assertNotEqual(self.pedir("/api/celular")[1]["celulares"], antes, "a página percebe que mudou")
        lista = self.pedir("/api/situacao")[1]["celulares"]
        ident = next(c["id"] for c in lista if c["nome"] == "Perdido")
        self.assertEqual(self.pedir("/api/remover-celular", {"id": ident}, X_Token=chave)[0], 401, "só o editor remove")
        self.assertEqual(self.pedir("/api/remover-celular", {"id": ident})[0], 200)
        self.assertEqual(len(self.pedir("/api/situacao")[1]["celulares"]), len(lista) - 1)
        self.assertIsNone(celulares.quem(chave))

    def test_escolher_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            pasta = Path(pasta).resolve()
            (pasta / "Vídeos & fotos").mkdir()
            (pasta / "a.txt").touch()
            (pasta / ".oculto").touch()
            d = self.pedir("/api/pasta?caminho=" + quote(str(pasta)))[1]
            self.assertEqual([[i["nome"] for i in d[k]] for k in ("pastas", "arquivos")], [["Vídeos & fotos"], ["a.txt"]])
            self.assertEqual((d["caminho"], d["acima"]), (str(pasta), str(pasta.parent)))
            # De um arquivo, ou do que não existe, mostra a pasta mais próxima.
            for perto in ("a.txt", "nada/aqui"):
                self.assertEqual(self.pedir("/api/pasta?caminho=" + quote(str(pasta / perto)))[1]["caminho"], str(pasta))

    def test_salvar(self):
        versao = self.pedir("/api/config")[1]["versao"]
        codigo, d = self.pedir("/api/config", {"config": telas(botao(8)), "versao": versao})
        self.assertEqual(codigo, 200)
        self.assertEqual(config.ler_com_versao(), (telas(botao(8)), d["versao"]))
        self.assertEqual(self.pedir("/api/config", {"config": telas(), "versao": versao})[0], 409)
        self.assertEqual(self.pedir("/api/config", {"config": telas(botao(9)), "versao": None})[0], 400)

    def test_pedidos_ruins_sempre_tem_resposta(self):
        for corpo in ("{", "[]", '"x"', "{}", '{"config": 3}'):
            with self.subTest(corpo):
                self.assertEqual(self.pedir("/api/config", corpo)[0], 400)
        cortado = telas(botao(nome="\ud83c", midia="tocar"))
        self.assertEqual(self.pedir("/api/config", {"config": cortado, "versao": None})[0], 400)
        self.assertEqual(self.pedir("/api/testar", {"botao": {"comando": "a\0b"}})[0], 400)
        self.assertEqual(self.pedir("/api/nada")[0], 404)

    def test_live_so_pelo_celular(self):
        for b in ({"obs": "live"}, {"obs": "gravar"}, {"passos": [{"obs": "live", "modo": "ligar"}]}):
            with self.subTest(b):
                self.assertIn("só pode ser usado pelo celular", self.pedir("/api/testar", {"botao": b})[1]["erro"])


class Sequencia(unittest.TestCase):
    def rodar(self, passos, falhas=(), chave="teste"):
        import sequencia
        feitos = []

        def acionar(p):
            if p["app"] in falhas:
                raise config.Erro("não abriu")
            feitos.append(p["app"])
        with mock.patch.object(sequencia.acoes, "apertar", acionar):
            n = sequencia.iniciar({"passos": passos}, chave)
            fim = time.monotonic() + 10
            while not (s := sequencia.situacao(n))["fim"] and time.monotonic() < fim:
                time.sleep(.01)
        return feitos, s

    def test_em_ordem(self):
        feitos, s = self.rodar([{"app": "a"}, {"tela": "t2"}, {"espera": .1}, {"app": "b"}])
        self.assertEqual((feitos, s["erro"], s["tela"], s["vez"]), (["a", "b"], None, "t2", 1))

    def test_falha_para_as_proximas(self):
        feitos, s = self.rodar([{"app": "a"}, {"app": "ruim", "nome": "Ruim"}, {"app": "b"}], ["ruim"])
        self.assertEqual(feitos, ["a"])
        self.assertEqual(s["erro"], "Parou na ação 2 (Ruim): não abriu")

    def test_parar_e_nao_rodar_duas_vezes(self):
        import sequencia
        b = {"passos": [{"espera": 30}, {"app": "nunca"}]}
        n = sequencia.iniciar(b, "dupla")
        self.assertRaises(config.Erro, sequencia.iniciar, b, "dupla")
        sequencia.parar(n)
        fim = time.monotonic() + 5
        while not sequencia.situacao(n)["fim"] and time.monotonic() < fim:
            time.sleep(.01)
        self.assertEqual(sequencia.situacao(n)["erro"], "Parado na ação 1 de 2")


if __name__ == "__main__":
    unittest.main()
