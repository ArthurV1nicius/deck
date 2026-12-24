"""Posição das peças e conversão de arquivos de versões antigas."""
import unittest

import apoio  # noqa: F401 - prepara as pastas
import grade
from config import Erro


class Conferir(unittest.TestCase):
    def test_quinze_botoes_cabem(self):
        grade.conferir([{"x": x, "y": y} for y in (0, 2, 4) for x in range(0, 10, 2)])

    def test_segundo_quadro(self):
        grade.conferir([{"x": 0, "y": 4}, {"x": 0, "y": 6}])

    def test_recusa(self):
        for botoes in ([{"x": 0}], [{"x": True, "y": 0}], [{"x": -2, "y": 0}], [{"x": 0, "y": 5}],
                       [{"painel": "cpu", "x": 0, "y": 0, "w": 1, "h": 3}],
                       [{"painel": "cpu", "x": 0, "y": 4, "w": 5, "h": 3}],
                       [{"painel": "cpu", "x": 0, "y": 0, "w": 5, "h": 3}, {"x": 4, "y": 2}]):
            with self.subTest(botoes), self.assertRaises(Erro):
                grade.conferir(botoes)


class Converter(unittest.TestCase):
    def converter(self, botoes, **campos):
        c = {"paginas": [{"nome": "A", "botoes": botoes, **campos}]}
        mudou = grade.converter(c)
        grade.conferir(c["paginas"][0]["botoes"])
        self.assertFalse(grade.converter(c), "converter de novo não pode mudar nada")
        return mudou, c["paginas"][0]

    def test_lista_simples_com_espacos_vazios(self):
        _, p = self.converter([{"app": "a"}, None, {"app": "b"}, *[None] * 3, {"app": "c"}])
        self.assertEqual([(b["app"], b["x"], b["y"]) for b in p["botoes"]], [("a", 0, 0), ("b", 4, 0), ("c", 2, 2)])

    def test_paineis_presos(self):
        for tipo in ("spotify", "obs", "som", "sistema"):
            with self.subTest(tipo):
                mudou, p = self.converter([{"obs": "cenas"}, *({"app": str(n)} for n in range(14))]
                                          if tipo in ("spotify", "obs") else [], tipo=tipo)
                self.assertTrue(mudou)
                self.assertNotIn("tipo", p)
                if tipo in ("spotify", "obs"):  # nenhum botão pode sumir na conversão
                    self.assertEqual({b["app"] for b in p["botoes"] if "app" in b}, {str(n) for n in range(14)})

    def test_botao_escrito_a_mao_sem_posicao(self):
        _, p = self.converter([{"app": "a", "x": 0, "y": 0}, {"app": "b"}, {"painel": "cpu"}])
        self.assertEqual(len(p["botoes"]), 3)

    def test_tela_atual_fica_como_esta(self):
        self.assertFalse(self.converter([{"app": "a", "x": 4, "y": 2}])[0])


if __name__ == "__main__":
    unittest.main()
