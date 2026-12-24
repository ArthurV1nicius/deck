"""A janela do editor, aberta sem aparecer na tela. Precisa do PySide6."""
import json
import unittest
from unittest import mock

import apoio
import config

try:
    import PySide6.QtSvgWidgets  # noqa: F401
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton
except ImportError as e:
    raise unittest.SkipTest(f"falta o PySide6 ({e})")

app = QApplication.instance() or QApplication(["deck"])


class Editor(unittest.TestCase):
    def setUp(self):
        import dialogos_qt
        import editor_qt
        for alvo in ((editor_qt, "em_segundo_plano"), (dialogos_qt, "em_segundo_plano")):
            p = mock.patch.object(*alvo, lambda *a, **k: None)
            p.start()
            self.addCleanup(p.stop)
        ler = lambda arq: json.loads((config.RECURSOS / arq).read_text(encoding="utf-8"))
        self.modelos, self.dialogos = ler("modelos.json")["paginas"], dialogos_qt
        self.e = editor_qt.Editor()
        self.addCleanup(self.e.deleteLater)
        self.e.resize(1280, 800)
        self.e.abrir({"config": ler("botoes-padrao.json"), "versao": "v1", "modelos": self.modelos,
                      "liberar_watts": "", "apelidos": {}})
        self.e.show()
        app.processEvents()

    def test_abre_cada_peca_de_cada_tela(self):
        for m in self.modelos:
            self.e.doc.nova_tela(m)
        for t, p in enumerate(self.e.doc.cfg["paginas"]):
            for i in (None, *range(len(p["botoes"]))):
                self.e.doc.selecionar(t, i)
                app.processEvents()
                self.assertFalse(self.e.grab().isNull())

    def test_mudar_o_nome_e_desfazer(self):
        self.e.doc.selecionar(0, 0)
        app.processEvents()
        campo = self.e.opcoes.findChild(QLineEdit, "nome")
        campo.selectAll()
        QTest.keyClicks(campo, "Site")
        self.assertEqual(self.e.doc.botao["nome"], "Site")
        self.assertTrue(self.e.salvar_.isEnabled())
        self.e.doc.desfazer()
        app.processEvents()
        self.assertEqual(self.e.doc.botao["nome"], "Brave")
        self.assertFalse(self.e.salvar_.isEnabled())

    def test_clicar_e_apagar_pelo_teclado(self):
        import desenho
        c, b = self.e.celular_, self.e.doc.pagina["botoes"][1]
        meio = desenho.contorno(b)[0].center() * c._escala(c.width()) + c._origem(0)
        QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=QPoint(round(meio.x()), round(meio.y())))
        self.assertIs(self.e.doc.botao, b)
        antes = len(self.e.doc.pagina["botoes"])
        QTest.keyClick(c, Qt.Key.Key_Delete)
        self.assertEqual(len(self.e.doc.pagina["botoes"]), antes - 1)

    def test_salvar_manda_o_que_esta_na_tela(self):
        self.e.doc.renomear_tela("Outra")
        with mock.patch("programa.pedir", return_value={"versao": "v2"}) as pedir:
            self.assertTrue(self.e.salvar())
        self.assertEqual(pedir.call_args[0][1]["config"]["paginas"][0]["nome"], "Outra")
        self.assertFalse(self.e.doc.sujo)

    def test_todas_as_categorias_dos_dialogos(self):
        self.e.doc.selecionar(0, 0)
        d = self.dialogos
        for janela in (d.EscolherAcao(self.e, {}), d.EscolherAcao(self.e, self.e.doc.botao),
                       d.EscolherAcao(self.e, {}, True), d.EscolherIcone(self.e, self.e.doc.botao),
                       d.EscolherPrograma(self.e)):
            for n in range(janela.categorias.count()):
                janela.categorias.setCurrentRow(n)
                app.processEvents()
            janela.deleteLater()
        d.NovaTela(self.e, self.modelos).deleteLater()

    def test_varias_acoes(self):
        doc = self.e.doc
        doc.selecionar(0, 0)
        doc.mudar(lambda: doc.pagina["botoes"].__setitem__(0, apoio.botao(passos=[{"app": "x", "nome": "Abrir x"}])))
        app.processEvents()
        self.e.opcoes.findChild(QPushButton, "addEspera").click()
        app.processEvents()
        self.assertEqual(doc.botao["passos"][-1], {"espera": 2})


if __name__ == "__main__":
    unittest.main()
