"""O que o Deck aceita e recusa ao salvar os botões."""
import json
import random
import unittest

import apoio
import config
import programa
from acoes_comum import validar_acao
from config import Erro


class Acoes(unittest.TestCase):
    def test_aceita(self):
        for b in ({"app": "spotify"}, {"navegador": ""}, {"navegador": "https://exemplo.com/a?b=c"},
                  {"navegador": "", "em": {"id": "zen"}}, {"passos": [{"navegador": "", "em": {"id": "a", "perfil": "b"}}]},
                  {"teclas": "Ctrl + Shift+p"}, {"volume": "mudo", "modo": "ligar"}, {"obs": "mic", "fonte": "Mic"},
                  {"painel": "relogio", "estilo": "ponteiro", "segundos": False}, {"captura": "tela"},
                  {"tela": "a1", "por_cima": True},
                  {"painel": "clima", "cidade": {"nome": "Teresina", "lat": -5.09, "lon": -42.8}},
                  {"passos": [{"app": "obs"}, {"espera": 0.5}, {"obs": "live", "modo": "ligar"}]}):
            with self.subTest(b):
                validar_acao(b)

    def test_recusa(self):
        for b in ({}, {"app": "x", "comando": "y"}, {"app": "  "}, {"app": 5}, {"volume": "alto"},
                  {"navegador": "javascript:alert(1)"}, {"navegador": "file:///etc/passwd"}, {"teclas": "ctrl+"},
                  {"navegador": "", "em": "zen"}, {"navegador": "", "em": {"id": ""}}, {"app": "x", "em": {"id": "zen"}},
                  {"navegador": "", "em": {"id": "zen", "perfil": 1}},
                  {"app": "x", "modo": "ligar"}, {"obs": "live", "fonte": "x"}, {"painel": "relogio", "estilo": "x"},
                  {"painel": "clima", "cidade": {"nome": "X", "lat": 200, "lon": 0}}, {"comando": "x" * 2001},
                  {"tela": "a1", "por_cima": "sim"}, {"app": "x", "por_cima": True},
                  {"passos": []}, {"passos": [{"espera": 0}]}, {"passos": [{"espera": True}]},
                  {"passos": [{"espera": float("nan")}]}, {"passos": [{"obs": "live"}]},
                  {"passos": [{"passos": [{"app": "x"}]}]}, {"passos": [{"painel": "cpu"}]},
                  {"passos": [{"app": "x"}] * 21}):
            with self.subTest(b), self.assertRaises(Erro):
                validar_acao(b)


class Telas(unittest.TestCase):
    def recusa(self, c, trecho):
        with self.assertRaisesRegex(Erro, trecho):
            programa.validar(c)

    def test_padrao_e_modelos_sao_validos(self):
        for arq in ("botoes-padrao.json", "modelos.json"):
            with self.subTest(arq):
                programa.validar(json.loads((config.RECURSOS / arq).read_text(encoding="utf-8")))

    def test_mensagem_diz_qual_botao(self):
        self.recusa(apoio.telas(apoio.botao(nome="Abrir", app="")), 'Botão "Abrir" da tela Principal: preencha')

    def test_recusa_telas_invalidas(self):
        self.recusa(None, "pelo menos uma tela")
        self.recusa({"paginas": []}, "pelo menos uma tela")
        self.recusa({"paginas": [{"nome": " ", "botoes": []}]}, "nome")
        self.recusa(apoio.telas(pasta=True), "não pode ser pasta")
        self.recusa(apoio.telas(apoio.botao(tela="naoexiste")), "não existe")
        self.recusa(apoio.telas(apoio.botao(passos=[{"tela": "naoexiste"}])), "não existe")
        self.recusa(apoio.telas(apoio.botao(), apoio.botao(1, 1)), "em cima")
        self.recusa(apoio.telas(apoio.botao(9)), "não cabe")

    def test_emoji_cortado_ao_meio_da_mensagem(self):
        # O arquivo não aceita a metade; sem a conferência, salvar ficava sem resposta.
        self.recusa(apoio.telas(apoio.botao(nome="Jogo \ud83c", midia="tocar")), "caractere")

    def test_lixo_nunca_derruba_a_conferencia(self):
        sorte = random.Random(7)
        valores = [None, 0, -1, 1.5, True, "", "x", "ligar", [], [None], {}, {"nome": 1}, "a" * 3000]
        base = json.loads((config.RECURSOS / "modelos.json").read_text(encoding="utf-8"))
        chaves = ("nome", "x", "y", "w", "h", "painel", "obs", "passos", "cor", "icone", "tela", "modo", "fonte",
                  "cidade", "botoes", "programas", "id", "tipo", "estilo", "teclas", "alvo", "volume", "espera")
        for _ in range(4000):
            c = json.loads(json.dumps(base))
            for _ in range(sorte.randint(1, 3)):
                p = sorte.choice(c["paginas"])
                alvos = [p, *(b for b in p["botoes"] if isinstance(b, dict))] if isinstance(
                    p.get("botoes"), list) else [p]
                sorte.choice(alvos)[sorte.choice(chaves)] = sorte.choice(valores)
            try:
                programa.validar(c)
            except Erro:
                pass


if __name__ == "__main__":
    unittest.main()
