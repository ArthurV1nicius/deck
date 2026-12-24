"""Editor sem a janela: encaixe das peças, telas e Desfazer."""
import copy
import json
import random
import unittest

import apoio
import config
import grade
from config import Erro
from documento import Documento, encaixar


def documento(c):
    d = Documento()
    d.abrir(copy.deepcopy(c), "v1")
    return d


def modelos():
    return json.loads((config.RECURSOS / "modelos.json").read_text(encoding="utf-8"))["paginas"]


class Pecas(unittest.TestCase):
    def test_soltar_sobre_outro_botao_troca_os_dois(self):
        a, b = apoio.botao(0, 0), apoio.botao(4, 2)
        lista = encaixar([a, b], a, {**a, "x": 4, "y": 2})
        self.assertEqual([(o["x"], o["y"]) for o in lista], [(4, 2), (0, 0)])

    def test_tela_cheia(self):
        d = documento(apoio.telas(*(apoio.botao(x, y) for y in (0, 2, 4) for x in range(0, 10, 2))))
        with self.assertRaisesRegex(Erro, "cheia"):
            d.por_nova({"app": "x"}, {"x": 0, "y": 0})
        self.assertFalse(d.sujo)

    def test_painel_novo_diminui_para_caber(self):
        d = documento(apoio.telas(apoio.botao(0, 0), apoio.botao(6, 4)))
        d.por_nova({"painel": "volumes"}, {"x": 4, "y": 0})
        grade.conferir(d.pagina["botoes"])

    def test_mudancas_ao_acaso_nunca_quebram_a_tela(self):
        sorte = random.Random(3)
        for _ in range(25):
            d = documento({"paginas": modelos()})
            inicio, feitas = copy.deepcopy(d.cfg), 0
            for _ in range(60):
                d.selecionar(sorte.randrange(len(d.cfg["paginas"])))
                botoes, antes = d.pagina["botoes"], copy.deepcopy(d.cfg)
                total = sum(len(p["botoes"]) for p in antes["paginas"])
                x, y, caso = sorte.randrange(10), sorte.randrange(6), sorte.randrange(4)
                try:
                    if caso == 0:
                        d.por_nova(sorte.choice([{"app": "x"}, {"painel": sorte.choice(list(grade.PAINEIS))}]),
                                   {"x": x // 2 * 2, "y": y // 2 * 2})
                        total += 1
                    elif botoes:
                        i = sorte.randrange(len(botoes))
                        b = botoes[i]
                        if caso == 1:
                            n = 1 if "painel" in b else 2
                            d.trocar(i, {**b, "x": x // n * n, "y": y // n * n})
                        elif caso == 2:
                            d.levar(i, sorte.randrange(len(d.cfg["paginas"])))
                        else:
                            d.sel = i
                            d.remover()
                            total -= 1
                    feitas += d.cfg != antes
                except Erro:
                    self.assertEqual(d.cfg, antes, "uma mudança recusada não pode deixar rastro")
                    continue
                self.assertEqual(sum(len(p["botoes"]) for p in d.cfg["paginas"]), total)
                for p in d.cfg["paginas"]:
                    grade.conferir(p["botoes"])
            self.assertEqual(len(d.historico), feitas)
            while d.historico:
                d.desfazer()
            self.assertEqual(d.cfg, inicio)


class Mudancas(unittest.TestCase):
    def test_escrever_num_campo_desfaz_de_uma_vez(self):
        d = documento(apoio.telas(apoio.botao()))
        for nome in ("J", "Jo", "Jogos"):
            d.renomear_tela(nome)
        d.desfazer()
        self.assertEqual(d.pagina["nome"], "Principal")
        self.assertFalse(d.sujo)

    def test_salvar_comeca_outro_passo(self):
        d = documento(apoio.telas())
        d.renomear_tela("A")
        d.marcar_salvo("v2")
        d.renomear_tela("AB")
        self.assertTrue(d.sujo)
        d.desfazer()
        self.assertEqual(d.pagina["nome"], "A")
        self.assertFalse(d.sujo)

    def test_apagar_tela_tira_o_que_a_abria(self):
        c = {"paginas": [
            {"nome": "A", "botoes": [apoio.botao(0, tela="f1"), apoio.botao(2, passos=[{"tela": "f1"}]),
                                     apoio.botao(4, passos=[{"app": "x"}, {"tela": "f1"}])]},
            {"nome": "F", "id": "f1", "pasta": True, "botoes": []}]}
        d = documento(c)
        d.selecionar(1)
        self.assertEqual(d.abrem("f1"), 3)
        d.apagar_tela()
        self.assertEqual([b.get("passos") for b in d.pagina["botoes"]], [[{"app": "x"}]])
        d.desfazer()
        self.assertEqual(d.cfg, c)

    def test_todos_os_modelos_viram_telas_validas(self):
        import programa
        d = documento(apoio.telas())
        for m in modelos() * 2:
            d.nova_tela(m)
        programa.validar(d.cfg)
        nomes = [p["nome"] for p in d.cfg["paginas"]]
        self.assertEqual(len(nomes), len(set(nomes)))


if __name__ == "__main__":
    unittest.main()
