"""Botões e chaves guardados na pasta do usuário."""
import json
import threading
import unittest

import apoio
import config


class Chaves(unittest.TestCase):
    def test_a_mesma_chave_volta_sempre(self):
        self.assertEqual(config.segredo(".teste-igual"), config.segredo(".teste-igual"))
        self.assertGreater(len(config.segredo(".teste-igual")), 20)

    def test_arquivo_vazio_nao_vira_chave_vazia(self):
        # Uma chave vazia deixaria entrar qualquer aparelho da rede, sem chave nenhuma.
        (config.DADOS / ".teste-vazia").write_text("\n")
        chave = config.segredo(".teste-vazia")
        self.assertGreater(len(chave), 20)
        self.assertEqual(chave, config.segredo(".teste-vazia"))

    def test_janela_e_servidor_criando_ao_mesmo_tempo(self):
        for n in range(60):
            valores, erros, juntos = set(), [], threading.Barrier(4)

            def ler(n=n, valores=valores, erros=erros, juntos=juntos):
                juntos.wait()
                try:
                    valores.add(config.segredo(f".teste-junto{n}"))
                except OSError as e:
                    erros.append(e)
            fios = [threading.Thread(target=ler) for _ in range(4)]
            for f in fios:
                f.start()
            for f in fios:
                f.join()
            self.assertEqual(erros, [])
            self.assertEqual(len(valores), 1)

    @unittest.skipIf(apoio.WINDOWS, "permissões do Linux")
    def test_so_o_dono_le_a_chave(self):
        config.segredo(".teste-dono")
        self.assertEqual((config.DADOS / ".teste-dono").stat().st_mode & 0o777, 0o600)

    def test_aproveita_a_chave_de_versao_antiga(self):
        antiga = config.DADOS / "chave-antiga"
        antiga.write_text("abc123\n")
        self.assertEqual(config.segredo(".teste-antiga", antiga), "abc123")


class Botoes(unittest.TestCase):
    def test_salvar_e_ler_de_volta(self):
        c = apoio.telas(apoio.botao(nome='Ação "ç" 🎮'), apoio.botao(2))
        versao = config.salvar(c, None)
        self.assertEqual(config.ler_com_versao(), (c, versao))

    def test_nao_grava_por_cima_de_mudanca_de_fora(self):
        versao = config.salvar(apoio.telas(apoio.botao()), None)
        config.salvar(apoio.telas(apoio.botao(4)), None)
        self.assertIsNone(config.salvar(apoio.telas(), versao))
        self.assertEqual(config.ler_config(), apoio.telas(apoio.botao(4)))

    def test_guarda_a_versao_anterior(self):
        config.salvar(apoio.telas(apoio.botao(6)), None)
        config.salvar(apoio.telas(), None)
        anterior = json.loads((config.DADOS / "botoes.anterior.json").read_text(encoding="utf-8"))
        self.assertEqual(anterior, apoio.telas(apoio.botao(6)))

    def test_arquivo_quebrado_da_mensagem_e_pode_ser_corrigido(self):
        config.BOTOES.write_text("{", encoding="utf-8")
        self.assertRaises(config.Erro, config.ler_config)
        self.assertTrue(config.salvar(apoio.telas(), "versao-velha"))

    def test_perfil_do_brave_padrao_serve_para_qualquer_pc(self):
        # Um nome de perfil que não existe no PC faz todo botão do Brave dar erro.
        padrao = json.loads((config.RECURSOS / "botoes-padrao.json").read_text(encoding="utf-8"))
        self.assertEqual(padrao["perfil_brave"], "")


if __name__ == "__main__":
    unittest.main()
