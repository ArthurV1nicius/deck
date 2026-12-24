"""Atualização: um GitHub de mentira neste PC e uma cópia do Deck que se atualiza de verdade."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import apoio
import atualizar
from config import Erro

A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
DATA = "2026-12-24T10:00:00+00:00"


def commit(texto, pais=1):
    return {"commit": {"message": texto, "committer": {"date": DATA}}, "parents": [{}] * pais}


def comparacao(situacao, *commits):
    return {"status": situacao, "commits": list(commits)}


def zipar(arquivos, versao, pasta="deck-main/"):
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, texto in arquivos.items():
            z.writestr(pasta + nome, texto)
        z.comment = versao.encode()
    return saida.getvalue()


class Procurar(unittest.TestCase):
    def setUp(self):
        self.pedidos, self.respostas = [], {}
        for alvo, nome, valor in ((atualizar, "_consultar", self.consultar), (atualizar, "instalada", lambda: (A, DATA)),
                                  (atualizar, "_achada", {"quando": None, "nova": None, "teste": False})):
            p = mock.patch.object(alvo, nome, valor)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup((atualizar.config.DADOS / "atualizacao.json").unlink, missing_ok=True)

    def consultar(self, caminho):
        self.pedidos.append(caminho)
        return self.respostas.get(caminho.split("?")[0].split("/")[0])

    def com_a_versao(self, versao, **compare):
        self.respostas = {"actions": {"workflow_runs": [{"head_sha": versao}]}, **compare}

    def test_versao_nova_com_o_que_muda(self):
        self.com_a_versao(B, compare=comparacao("ahead", commit("Primeira\n\nDetalhes"), commit("Junta", 2), commit("Segunda")))
        r = atualizar.procurar()
        self.assertEqual(r["nova"], {"para": B, "data": DATA, "mudancas": ["Segunda", "Primeira"]})
        self.assertIn("status=success", self.pedidos[0], "só vale a que passou nos testes")
        self.assertIn("event=push", self.pedidos[0], "o pedido de outra pessoa não conta como versão da main")

    def test_sem_novidade(self):
        self.com_a_versao(A)
        self.assertIsNone(atualizar.procurar()["nova"])
        self.com_a_versao(B, compare=comparacao("behind"))
        r = atualizar.procurar(agora=True)
        self.assertEqual((r["nova"], r["teste"]), (None, True), "uma versão de teste, à frente da main")

    def test_versao_de_fora_da_main_ou_desconhecida(self):
        self.com_a_versao(B, compare=comparacao("diverged", commit("Nova")))
        r = atualizar.procurar()
        self.assertEqual((r["nova"]["para"], r["teste"]), (B, True))
        self.com_a_versao(B)  # o GitHub não conhece a instalada
        r = atualizar.procurar(agora=True)
        self.assertEqual((r["nova"], r["teste"]), ({"para": B, "data": None, "mudancas": []}, False))

    def test_sem_testes_guardados_vale_a_main(self):
        self.respostas = {"actions": {"workflow_runs": []}, "commits": {"sha": A}}
        self.assertIsNone(atualizar.procurar()["nova"])
        self.respostas = {}
        self.assertRaises(Erro, atualizar.procurar, agora=True)

    def test_pergunta_pouco_e_nada_se_desligado(self):
        self.com_a_versao(A)
        atualizar.procurar()
        antes = len(self.pedidos)
        atualizar.procurar()
        self.assertEqual(len(self.pedidos), antes, "acabou de perguntar")
        atualizar._achada["quando"] -= atualizar.VALIDADE + 1
        atualizar.mudar_aviso(False)
        self.assertFalse(atualizar.procurar()["avisar"])
        self.assertEqual(len(self.pedidos), antes, "desligado: nenhum pedido sai do PC")
        atualizar.procurar(agora=True)
        self.assertGreater(len(self.pedidos), antes)

    def test_so_atualiza_para_a_que_foi_achada(self):
        with mock.patch.object(atualizar, "_pedir") as baixar:
            for para in (B, None, "../x"):
                self.assertRaises(Erro, atualizar.atualizar, para)
            baixar.assert_not_called()


class Arquivos(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="deck-atualizar-"))
        self.addCleanup(shutil.rmtree, self.pasta, True)
        trabalho = self.pasta / ".atualizacao"
        p = mock.patch.multiple(atualizar, RAIZ=self.pasta, PASTA=trabalho, NOVA=trabalho / "nova",
                                ANTERIOR=trabalho / "anterior")
        p.start()
        self.addCleanup(p.stop)
        atualizar.NOVA.mkdir(parents=True)

    def ver(self):
        return {p.relative_to(self.pasta).as_posix(): p.read_text() for p in self.pasta.rglob("*")
                if p.is_file() and ".atualizacao" not in p.parts}

    def test_recusa_o_que_nao_e_o_deck(self):
        bom = {"deck.py": "x", "codigo/servidor.py": "x"}
        com_defeito = bytearray(zipar({**bom, "a": "conteudo" * 50}, B))
        com_defeito[45] ^= 255
        for dados in (b"", b"<html>", bytes(com_defeito), zipar(bom, A), zipar({"deck.py": "x"}, B),
                      zipar({**bom, "../../fora": "x"}, B), zipar({**bom, "c:\\fora": "x"}, B), zipar(bom, B, "/")):
            with self.subTest(dados[:30]):
                self.assertRaises(Erro, atualizar._extrair, dados, B)
        self.assertFalse((self.pasta / "fora").exists() or (self.pasta.parent / "fora").exists())
        atualizar._extrair(zipar(bom, B), B)

    def test_troca_e_desfaz(self):
        antes = {"deck.py": "1", "codigo/velho.py": "1", "meu.txt": "meu"}
        for nome, texto in antes.items():
            (self.pasta / nome).parent.mkdir(exist_ok=True)
            (self.pasta / nome).write_text(texto)
        atualizar._extrair(zipar({"deck.py": "2", "codigo/servidor.py": "2", "LEIA": "2"}, B), B)
        desfazer = atualizar._trocar_pastas()
        depois = {"deck.py": "2", "codigo/servidor.py": "2", "LEIA": "2", "meu.txt": "meu"}
        self.assertEqual(self.ver(), depois, "o que saiu do Deck some; o que é do usuário fica")
        desfazer()
        self.assertEqual(self.ver(), antes)
        # Uma falha no meio também volta tudo.
        mover = atualizar._mover
        for passo in range(1, 6):
            vezes = []

            def falhar(origem, destino):
                vezes.append(origem)
                if len(vezes) == passo:
                    raise OSError("disco cheio")
                mover(origem, destino)
            with self.subTest(passo=passo), mock.patch.object(atualizar, "_mover", falhar):
                self.assertRaises(OSError, atualizar._trocar_pastas)
                self.assertEqual(self.ver(), antes)

    @unittest.skipUnless(shutil.which("git"), "falta o git")
    def test_clone_do_git(self):
        git = lambda onde, *a: subprocess.run(["git", "-C", str(onde), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                                              check=True, capture_output=True, text=True).stdout.strip()
        shutil.rmtree(self.pasta)
        with tempfile.TemporaryDirectory(prefix="deck-origem-", ignore_cleanup_errors=True) as origem:
            origem = Path(origem)
            git(origem, "init", "-q", "-b", "main")
            (origem / "codigo").mkdir()
            (origem / "codigo/versao.txt").write_text("$Format:%H %cI$\n")
            (origem / "deck.py").write_text("1")
            git(origem, "add", ".")
            git(origem, "commit", "-qm", "um")
            git(origem.parent, "clone", "-q", str(origem), str(self.pasta))
            de = git(origem, "rev-parse", "HEAD")
            (origem / "deck.py").write_text("2")
            git(origem, "commit", "-qam", "dois")
            para = git(origem, "rev-parse", "HEAD")
            with mock.patch.object(atualizar, "GIT", str(origem)):
                self.assertTrue(atualizar._clone())
                self.assertEqual(atualizar.instalada.__wrapped__()[0], de)
                (self.pasta / "deck.py").write_text("meu")
                self.assertRaisesRegex(Erro, "arquivos do Deck mudados", atualizar._preparar_git, para)
                git(self.pasta, "checkout", "-q", "deck.py")
                git(self.pasta, "switch", "-qc", "teste")
                self.assertRaisesRegex(Erro, "branch teste", atualizar._preparar_git, para)
                git(self.pasta, "switch", "-q", "main")
                atualizar._preparar_git(para)
                desfazer = atualizar._trocar_git({"de": de, "para": para})
                self.assertEqual((self.pasta / "deck.py").read_text(), "2")
                desfazer()
                self.assertEqual(((self.pasta / "deck.py").read_text(), git(self.pasta, "rev-parse", "HEAD")), ("1", de))


class GitHub(BaseHTTPRequestHandler):
    """Responde como o GitHub: a versão testada, a comparação e o ZIP."""
    versao, zip = "", b""

    def do_GET(self):
        if "/runs?" in self.path:
            corpo = json.dumps({"workflow_runs": [{"head_sha": self.versao}]}).encode()
        elif "/compare/" in self.path:
            corpo = json.dumps(comparacao("ahead", commit("Novidade"))).encode()
        else:
            corpo = self.zip
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


# No lugar do systemctl: um serviço só, que para e liga o Deck como o de verdade.
SYSTEMCTL = """#!{python}
import os, shlex, signal, subprocess, sys, time
pasta, a = {pasta!r}, sys.argv[2:]
unidade, pid = pasta + "/dados/systemd/user/deck.service", pasta + "/pid"
open(pasta + "/systemctl.txt", "a").write(" ".join(a) + "\\n")
if a[0] == "cat":
    sys.exit(not os.path.exists(unidade))
if a[0] == "show":
    print(open(pid).read())
if a[0] == "is-enabled":
    print("disabled")
    sys.exit(1)
if a[0] == "restart":
    if os.path.exists(pid):
        os.kill(int(open(pid).read()), signal.SIGTERM)
        time.sleep(.3)
    comando = shlex.split(next(l for l in open(unidade) if l.startswith("ExecStart="))[10:])
    novo = subprocess.Popen([sys.executable, *comando[1:]], start_new_session=True, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    open(pid, "w").write(str(novo.pid))
"""


class DeVerdade(unittest.TestCase):
    """Uma cópia do Deck, ligada em outro processo, que baixa a versão nova e troca os próprios arquivos."""

    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="deck-de-verdade-"))
        self.addCleanup(shutil.rmtree, self.pasta, True)
        self.github = ThreadingHTTPServer(("127.0.0.1", 0), type("Falso", (GitHub,), {}))
        threading.Thread(target=self.github.serve_forever, daemon=True).start()
        self.addCleanup(self.github.server_close)
        self.addCleanup(self.github.shutdown)
        self.env = apoio.ambiente(self.pasta)
        self.deck = self.pasta / "Deck do usuário"
        self.arquivos = {p.relative_to(apoio.RAIZ).as_posix(): p.read_bytes() for nome in ("codigo", "recursos", "deck.py",
                         "instalar.sh") for p in [apoio.RAIZ / nome, *(apoio.RAIZ / nome).rglob("*")]
                         if p.is_file() and "__pycache__" not in p.parts}
        endereco = f"http://127.0.0.1:{self.github.server_port}/"
        self.arquivos["codigo/atualizar.py"] = self.trocar(
            "codigo/atualizar.py", ('f"https://api.github.com/repos/{REPOSITORIO}/"', repr(endereco)),
            ('f"https://codeload.github.com/{REPOSITORIO}/zip/"', repr(endereco + "zip/")), ("espera=30", "espera=5"))
        for nome, dados in {**self.arquivos, **self.carimbo(A), "codigo/antigo.py": b"", "meu.txt": b"meu"}.items():
            (self.deck / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.deck / nome).write_bytes(dados)

    def trocar(self, nome, *trocas):
        texto = self.arquivos[nome].decode()
        for antes, depois in trocas:
            self.assertIn(antes, texto)
            texto = texto.replace(antes, depois)
        return texto.encode()

    @staticmethod
    def carimbo(versao):
        return {"codigo/versao.txt": f"{versao} {DATA}\n".encode()}

    def publicar(self, versao, **mudancas):
        falso = self.github.RequestHandlerClass
        falso.versao, falso.zip = versao, zipar({**self.arquivos, **self.carimbo(versao), **mudancas}, versao)

    def pedir(self, caminho, corpo=None):
        chave = (self.pasta / "dados/deck/.chave-programa").read_text()
        try:
            with urlopen(Request(f"http://127.0.0.1:{self.env['DECK_PORTA_PROGRAMA']}{caminho}", headers={"X-Token": chave},
                                 data=None if corpo is None else json.dumps(corpo).encode()), timeout=60) as r:
                return json.load(r)
        except HTTPError as e:
            return json.load(e)

    def esperar(self, pronto, segundos=25):
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            try:
                if pronto(d := self.pedir("/api/versao")):
                    return d
            except (OSError, ValueError):
                pass
            time.sleep(.1)
        registro = self.deck / ".atualizacao/registro.txt"
        self.fail("O Deck não chegou aonde devia: " + (registro.read_text(errors="replace") if registro.exists() else ""))

    def desligar(self):
        fim = time.monotonic() + 15  # quem trocou os arquivos ainda pode estar conferindo se o Deck abriu
        while (self.deck / ".atualizacao/nova").exists() and time.monotonic() < fim:
            time.sleep(.05)
        try:
            self.pedir("/api/encerrar", {"x": 1})
            time.sleep(.6)  # no Windows, a pasta só pode ser apagada depois que ele sai
        except (OSError, ValueError):
            pass

    def atualizar(self, versao):
        self.assertEqual(self.pedir("/api/procurar-versao", {"agora": True})["nova"]["para"], versao)
        return self.pedir("/api/atualizar", {"para": versao})

    def test_atualiza_e_volta_atras(self):
        aberto = subprocess.Popen([sys.executable, str(self.deck / "deck.py"), "--usb"], env=self.env, cwd=self.pasta,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(aberto.wait, 10)
        self.addCleanup(self.desligar)
        self.assertEqual(self.esperar(lambda d: d["versao"])["versao"], A)

        self.publicar(B, **{"recursos/novo.txt": "novo"})
        self.assertEqual(self.atualizar(B), {"ok": True})
        self.assertIsNone(self.esperar(lambda d: d["versao"] == B)["falhou"])
        self.assertIsNotNone(aberto.wait(10), "o Deck anterior saiu")
        self.assertTrue((self.deck / "recursos/novo.txt").exists())
        self.assertFalse((self.deck / "codigo/antigo.py").exists(), "o que saiu do Deck não fica para trás")
        self.assertEqual((self.deck / "meu.txt").read_text(), "meu")
        self.assertTrue((self.deck / ".atualizacao/anterior/codigo/antigo.py").exists(), "a anterior fica guardada")

        # Uma versão que nem carrega é recusada antes de qualquer troca, com o Deck ligado.
        self.publicar(C, **{"codigo/servidor.py": "import isto_nao_existe\n"})
        self.assertIn("neste PC", self.atualizar(C)["erro"])
        self.assertEqual(self.pedir("/api/versao")["versao"], B)

        # Uma que carrega mas não abre: a anterior volta sozinha.
        self.publicar(D, **{"codigo/servidor.py": self.trocar("codigo/servidor.py", (
            "    so_usb = ", "    raise SystemExit('não abre')\n    so_usb = "))})
        self.assertEqual(self.atualizar(D), {"ok": True})
        d = self.esperar(lambda d: d["falhou"])
        self.assertEqual((d["falhou"], d["versao"], d["motivo"]), (D, B, "Ela não abriu neste PC"))
        shutil.rmtree(self.deck / ".atualizacao/nova")
        self.assertNotIn("não abre", (self.deck / "codigo/servidor.py").read_text(encoding="utf-8"))

    @unittest.skipIf(apoio.WINDOWS, "só no Linux")
    def test_pelo_servico(self):
        programas = self.pasta / "programas"
        (programas / "systemctl").write_text(SYSTEMCTL.format(python=sys.executable, pasta=str(self.pasta)))
        (programas / "systemctl").chmod(0o755)
        (programas / "adb").write_text("#!/bin/sh\nexit 1\n")  # não alcança o celular que estiver no cabo
        (programas / "adb").chmod(0o755)
        self.env["PATH"] += ":" + os.environ["PATH"]  # o instalar.sh usa os programas comuns do sistema
        subprocess.run(["sh", str(self.deck / "instalar.sh"), "--usb"], env=self.env, check=True, capture_output=True)
        self.addCleanup(self.desligar)
        self.esperar(lambda d: d["versao"] == A)
        antes = (self.pasta / "pid").read_text()
        self.publicar(B)
        self.assertEqual(self.atualizar(B), {"ok": True})
        self.esperar(lambda d: d["versao"] == B)
        self.assertNotEqual((self.pasta / "pid").read_text(), antes)
        feitos = (self.pasta / "systemctl.txt").read_text().splitlines()
        self.assertEqual(feitos.count("restart deck.service"), 2, "quem reinicia é o serviço")
        self.assertNotIn("enable deck.service", feitos, "quem desligou o início com o PC continua com ele desligado")
        self.assertIn('deck.py" --usb', (self.pasta / "dados/systemd/user/deck.service").read_text())


if __name__ == "__main__":
    unittest.main()
