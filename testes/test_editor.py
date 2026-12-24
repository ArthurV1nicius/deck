"""A lógica do editor, que roda no navegador: ações oferecidas, encaixe das peças, telas e Desfazer. Precisa do Node.js."""
import json
import re
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import apoio
import config
import grade
import navegadores
import programa
from acoes_comum import ACOES, TECLAS, validar_acao, validar_passos

NODE = apoio.NODE


def ler(arq):
    return json.loads((config.RECURSOS / arq).read_text(encoding="utf-8"))["paginas"]


def rodar(codigo, bloquear=config.BLOQUEAR, windows=config.WINDOWS, **dados):
    """Roda codigo com o editor carregado e devolve o que ele devolver."""
    dados |= {"pc": {"windows": windows, "bloquear": bloquear, "teclas": list(TECLAS)},
              "regras": {**grade.PAINEIS, "cenas": grade.CENAS}}
    r = subprocess.run([NODE, str(Path(__file__).with_name("carregar_editor.js"))], text=True, capture_output=True,
                       input=json.dumps({"codigo": codigo, "dados": dados}), encoding="utf-8", timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr[-3000:])
    return json.loads(r.stdout)


ABRIR = "const d = new Documento(); d.abrir(structuredClone(dados.c), 'v1');"


@unittest.skipUnless(NODE, "falta o Node.js")
class Catalogo(unittest.TestCase):
    def test_toda_opcao_oferecida_e_valida(self):
        d = rodar("return {soltas: Object.values(LISTAS).flat(), passos: Object.values(EM_SEQUENCIA).flat(), ACOES}")
        for o in d["soltas"]:
            with self.subTest(o["nome"]):
                validar_acao(o["acao"])
        for o in d["passos"]:
            with self.subTest(o["nome"], sequencia=True):
                validar_passos([o["acao"]])
        self.assertEqual(d["ACOES"], list(ACOES))

    def test_todo_painel_tem_nome_e_todo_icone_existe(self):
        paineis, listas, existem = rodar(
            "return [Object.keys(PAINEIS), Object.values(LISTAS).flat().map(o => o.icone), Object.keys({...I, ...L})]")
        self.assertEqual(set(paineis), set(grade.PAINEIS))
        paginas = ler("botoes-padrao.json") + ler("modelos.json")
        usados = set(listas) | {b["icone"] for p in paginas for b in p["botoes"] if "icone" in b}
        self.assertEqual(usados - set(existem), set())

    def test_bloquear_usa_o_comando_do_sistema(self):
        for comando in ("loginctl lock-session", "rundll32.exe user32.dll,LockWorkStation"):
            achados = rodar("return [LISTAS, EM_SEQUENCIA].map(l => l.janela.find(o => 'comando' in o.acao).acao.comando)",
                            bloquear=comando)
            self.assertEqual(achados, [comando, comando])

    def test_teclas_do_navegador(self):
        codigos = {"KeyA": "a", "Digit7": "7", "Numpad7": "num7", "F13": "f13", "Escape": "esc", "ControlRight": "ctrl",
                   "IntlBackslash": "intl2", "NumpadEnter": "numenter", "AudioVolumeUp": None, "AltRight": None}
        d = rodar("return {achadas: dados.codigos.map(teclaDoCodigo), todas: Object.values(DO_NAVEGADOR)}",
                  codigos=list(codigos))
        self.assertEqual(d["achadas"], list(codigos.values()))
        letras_numeros_e_f = {t for t in TECLAS if re.fullmatch(r"[a-z0-9]|num\d|f\d+", t)}
        self.assertEqual(set(d["todas"]) | letras_numeros_e_f, set(TECLAS), "toda tecla do Deck pode ser gravada")

    def test_nomes_automaticos(self):
        casos = (({"navegador": "https://www.youtube.com"}, "YouTube"), ({"teclas": "ctrl+c"}, "Ctrl + C"),
                 ({"abrir": "~/Documentos/"}, "Documentos"), ({"abrir": "C:\\Fotos\\praia.png"}, "praia.png"),
                 ({"app": "vscode"}, "VS Code"), ({"navegador": ""}, "Navegador"), ({"navegador": "http://["}, ""))
        nomes = rodar("const c = new Catalogo(); return dados.botoes.map(b => c.sugestao(b).nome)",
                      botoes=[b for b, _ in casos])
        self.assertEqual(nomes, [n for _, n in casos])

    def test_todo_navegador_conhecido_tem_o_logo(self):
        logos = json.loads((config.RECURSOS / "logos.json").read_text(encoding="utf-8"))
        for nome, icone in navegadores.LOGOS.items():
            with self.subTest(nome):
                self.assertTrue(icone in ("globo", "brave") or icone.removeprefix("logo:") in logos, icone)

    def test_todo_botao_padrao_tem_descricao(self):
        botoes = [b for p in ler("botoes-padrao.json") + ler("modelos.json") for b in p["botoes"]]
        for b, (texto, icone) in zip(botoes, rodar(
                "const c = new Catalogo(); return dados.botoes.map(b => c.descrever(b))", botoes=botoes)):
            with self.subTest(b):
                self.assertTrue(texto and icone)


@unittest.skipUnless(NODE, "falta o Node.js")
class Pecas(unittest.TestCase):
    def test_soltar_sobre_outro_botao_troca_os_dois(self):
        lista = rodar("const [a, b] = dados.b; return encaixar([a, b], a, {...a, x: 4, y: 2}).map(o => [o.x, o.y])",
                      b=[apoio.botao(0, 0), apoio.botao(4, 2)])
        self.assertEqual(lista, [[4, 2], [0, 0]])

    def test_copia_vai_para_o_lugar_livre_mais_perto(self):
        r = rodar(ABRIR + "d.colar(d.pagina.botoes[0]); d.selecionar(1); d.colar(d.cfg.paginas[0].botoes[0]);"
                  "const c = structuredClone(d.cfg); d.desfazer(); d.desfazer(); return [c, d.sujo]",
                  c={"paginas": [{"nome": "A", "botoes": [apoio.botao(4, 2, passos=[{"app": "x"}]), apoio.botao(0, 0)]},
                                 {"nome": "B", "botoes": [apoio.botao(0, 0)]}]})
        lugar = lambda b: (b["x"], b["y"])
        a, b = (p["botoes"] for p in r[0]["paginas"])
        self.assertEqual(abs(a[2]["x"] - 4) + abs(a[2]["y"] - 2), 2, "ao lado da original")
        self.assertEqual({**a[2], "x": 4, "y": 2}, a[0])
        self.assertEqual(lugar(b[1]), (4, 2), "em outra tela, no mesmo lugar")
        self.assertFalse(r[1])

    def test_copia_recusada(self):
        tentar = "const e = []; for (const b of dados.b) try { d.colar(b); e.push('') } catch (x) { e.push(x.message) }"
        r = rodar(ABRIR + tentar + "return [e, d.sujo]", c=apoio.telas({"painel": "cpu", "x": 0, "y": 0, "w": 5, "h": 3}),
                  b=[{"painel": "cpu", "x": 0, "y": 0, "w": 5, "h": 3}, apoio.botao(0, tela="sumiu"),
                     apoio.botao(0, passos=[{"tela": "sumiu"}])])
        self.assertIn("já está na tela", r[0][0])
        self.assertIn("não existe mais", r[0][1])
        self.assertEqual(r[0][1], r[0][2])
        self.assertFalse(r[1])

    def test_tela_cheia(self):
        cheia = apoio.telas(*(apoio.botao(x, y) for y in (0, 2, 4) for x in range(0, 10, 2)))
        erro, sujo = rodar(ABRIR + "let e = ''; try { d.porNova({app: 'x'}, {x: 0, y: 0}) } catch (x) { e = x.message }"
                           "return [e, d.sujo]", c=cheia)
        self.assertIn("cheia", erro)
        self.assertFalse(sujo)

    def test_painel_novo_diminui_para_caber(self):
        botoes = rodar(ABRIR + "d.porNova({painel: 'volumes'}, {x: 4, y: 0}); return d.pagina.botoes",
                       c=apoio.telas(apoio.botao(0, 0), apoio.botao(6, 4)))
        self.assertEqual(len(botoes), 3)
        grade.conferir(botoes)

    def test_mudancas_ao_acaso_nunca_quebram_a_tela(self):
        """O servidor confere cada tela que o editor produz, com as regras dele."""
        r = rodar("""
            let s = 3;
            const sorte = n => { s = (s * 48271) % 2147483647; return s % n };
            const telas = new Map(), problemas = [];
            const total = c => c.paginas.reduce((n, p) => n + p.botoes.length, 0);
            for (let vez = 0; vez < 25; vez++) {
              const d = new Documento();
              d.abrir(structuredClone(dados.c), 'v1');
              let feitas = 0;
              for (let n = 0; n < 60; n++) {
                d.selecionar(sorte(d.cfg.paginas.length));
                const {botoes} = d.pagina, antes = structuredClone(d.cfg);
                const x = sorte(10), y = sorte(6), caso = sorte(4), i = botoes.length && sorte(botoes.length);
                let esperado = total(antes);
                try {
                  if (caso === 0) {
                    const nomes = Object.keys(PAINEIS);
                    d.porNova(sorte(2) ? {app: 'x'} : {painel: nomes[sorte(nomes.length)]}, {x: x - x % 2, y: y - y % 2});
                    esperado++;
                  } else if (botoes.length) {
                    const b = botoes[i], n = passoDe(b);
                    if (caso === 1) d.trocar(i, {...b, x: x - x % n, y: y - y % n});
                    else if (caso === 2) d.levar(i, sorte(d.cfg.paginas.length));
                    else { d.sel = i; d.remover(); esperado-- }
                  }
                } catch (e) {
                  if (!(e instanceof Erro)) throw e;
                  if (!igual(d.cfg, antes)) problemas.push('uma mudança recusada deixou rastro');
                  continue;
                }
                feitas += !igual(d.cfg, antes);
                if (total(d.cfg) !== esperado) problemas.push('sumiu ou sobrou uma peça');
                for (const p of d.cfg.paginas) telas.set(JSON.stringify(p.botoes), p.botoes);
              }
              if (d.historico.length !== feitas) problemas.push('histórico errado');
              while (d.historico.length) d.desfazer();
              if (!igual(d.cfg, dados.c)) problemas.push('Desfazer não voltou ao início');
            }
            return {problemas, telas: [...telas.values()]}""", c={"paginas": ler("modelos.json")})
        self.assertEqual(r["problemas"], [])
        self.assertGreater(len(r["telas"]), 500)
        for botoes in r["telas"]:
            grade.conferir(botoes)


@unittest.skipUnless(NODE, "falta o Node.js")
class Mudancas(unittest.TestCase):
    def test_escrever_num_campo_desfaz_de_uma_vez(self):
        nome, sujo = rodar(ABRIR + "for (const n of ['J', 'Jo', 'Jogos']) d.renomearTela(n); d.desfazer();"
                           "return [d.pagina.nome, d.sujo]", c=apoio.telas(apoio.botao()))
        self.assertEqual((nome, sujo), ("Principal", False))

    def test_salvar_comeca_outro_passo(self):
        r = rodar(ABRIR + "d.renomearTela('A'); d.marcarSalvo('v2'); d.renomearTela('AB'); const antes = d.sujo;"
                  "d.desfazer(); return [antes, d.pagina.nome, d.sujo]", c=apoio.telas())
        self.assertEqual(r, [True, "A", False])

    def test_mudar_enquanto_salva_continua_por_salvar(self):
        r = rodar(ABRIR + "d.renomearTela('A'); const enviado = structuredClone(d.cfg); d.renomearTela('AB');"
                  "d.marcarSalvo('v2', enviado); return d.sujo", c=apoio.telas())
        self.assertTrue(r)

    def test_duplicar_tela(self):
        longo = "🎮" * 40
        c = {"paginas": [{"nome": "Cena 1", "id": "f1", "pasta": True, "programas": ["obs"], "botoes": [apoio.botao(0)]},
                         {"nome": longo, "botoes": [apoio.botao(0, tela="f1")]}]}
        c = rodar(ABRIR + "d.duplicarTela(); d.selecionar(2); d.duplicarTela(); d.duplicarTela(); return d.cfg", c=c)
        self.assertEqual([p["nome"] for p in c["paginas"]],
                         ["Cena 1", "Cena 2", longo, "🎮" * 36 + " 2", "🎮" * 36 + " 3"])
        self.assertEqual(c["paginas"][1], {"nome": "Cena 2", "pasta": True, "botoes": c["paginas"][0]["botoes"]})
        programa.validar(c)

    def test_botoes_acompanham_o_navegador_escolhido(self):
        """Só o que abre o navegador sem site, e menos o nome ou ícone que a pessoa escolheu."""
        def abre(x, nome, icone, **mais):
            return {"nome": nome, "icone": icone, "x": x, "y": 0, "navegador": "", **mais}

        achados = [{"id": i, "nome": n, "pasta": None} for i, n in (("v", "Vivaldi"), ("e", "Microsoft Edge"), ("n", "Novo"))]
        with mock.patch("navegadores.ler_config", dict):
            nav = navegadores.para_o_editor(lambda: achados, lambda: achados[1])
        c = {"perfil_brave": "", "paginas": [{"nome": "A", "botoes": [
            abre(0, "Brave", "brave"), abre(1, "Internet", "globo"), abre(2, "Navegador", "img:0123456789abcdef.png"),
            abre(3, "Novo", "globo", em={"id": "n"}), abre(4, "Brave", "brave", navegador="https://brave.com")]}]}
        mudou, padrao, voltou, modelo, novo, no_botao = rodar(ABRIR + """
            const ver = i => d.cfg.paginas[i].botoes.map(b => [b.nome, b.icone]);
            d.catalogo.navegadores = dados.nav;
            d.usarNavegador({id: 'v', perfil: 'x'});
            const mudou = [ver(0), 'perfil_brave' in d.cfg, d.cfg.navegador];
            d.novaTela({nome: 'M', botoes: [{x: 0, y: 0, nome: 'Navegador', icone: 'globo', navegador: ''}]});
            const modelo = ver(1), novo = d.comAcao({}, {navegador: ''}), noBotao = d.comAcao(novo, {navegador: '', em: {id: 'n'}});
            d.desfazer();
            d.usarNavegador(null);
            const padrao = ver(0);
            d.desfazer(); d.desfazer();
            return [mudou, padrao, d.cfg, modelo, novo, noBotao]""", c=c, nav=nav)
        resto = [["Novo", "globo"], ["Brave", "brave"]]
        self.assertEqual(mudou, [[["Vivaldi", "logo:vivaldi"], ["Internet", "logo:vivaldi"],
                                  ["Vivaldi", "img:0123456789abcdef.png"], *resto], False, {"id": "v", "perfil": "x"}])
        self.assertEqual(padrao[0], ["Microsoft Edge", "logo:microsoftedge"], "o padrão do sistema também tem nome")
        self.assertEqual(voltou, c, "um Desfazer volta a escolha e os botões")
        self.assertEqual(modelo, [["Vivaldi", "logo:vivaldi"]])
        self.assertEqual((novo["nome"], no_botao["nome"], no_botao["icone"]), ("Vivaldi", "Novo", "globo"))

    def test_exportar_e_importar(self):
        c = {"navegador": {"id": "zen"}, "novidades": 4, "paginas": [
            {"nome": "A", "id": "a1", "programas": ["obs"], "botoes": [apoio.botao(0, tela="f1"), apoio.botao(2, tela="a1")]},
            {"nome": "F", "id": "f1", "pasta": True, "botoes": [apoio.botao(0, passos=[{"tela": "a1"}, {"app": "x"}])]}]}
        tudo, uma, juntou, trocou, voltou = rodar(ABRIR + """
            const tudo = d.paraExportar(false), so = [0, 1].map(i => { d.selecionar(i); return d.paraExportar(true) });
            d.importar(tudo, false);
            const juntou = structuredClone(d.cfg);
            d.importar(so[0], true);
            const trocou = structuredClone(d.cfg);
            d.desfazer(); d.desfazer();
            return [tudo, so, juntou, trocou, d.cfg]""", c=c)
        self.assertEqual(tudo, {"paginas": c["paginas"]}, "o navegador escolhido é deste PC")
        self.assertEqual([len(u["paginas"][0]["botoes"]) for u in uma], [1, 1], "sai só o que abre outra tela")
        self.assertEqual(uma[1]["paginas"][0]["botoes"][0]["passos"], [{"app": "x"}])
        for x in (*uma, juntou, trocou):
            programa.validar(x)
        self.assertEqual([p["nome"] for p in juntou["paginas"]], ["A", "F", "A 2", "F 2"])
        self.assertEqual(juntou["paginas"][:2], c["paginas"], "as telas que já existiam não mudam")
        a, f = juntou["paginas"][2:]
        self.assertEqual((a["botoes"][0]["tela"], a["botoes"][1]["tela"]), (f["id"], a["id"]), "abrem as cópias")
        self.assertNotIn("programas", a, "o programa continua abrindo a tela que já tinha")
        self.assertEqual((trocou["novidades"], trocou["navegador"], len(trocou["paginas"])), (4, {"id": "zen"}, 1))
        self.assertEqual(voltou, c)

    def test_apagar_tela_tira_o_que_a_abria(self):
        c = {"paginas": [
            {"nome": "A", "botoes": [apoio.botao(0, tela="f1"), apoio.botao(2, passos=[{"tela": "f1"}]),
                                     apoio.botao(4, passos=[{"app": "x"}, {"tela": "f1"}])]},
            {"nome": "F", "id": "f1", "pasta": True, "botoes": []}]}
        abrem, passos, voltou = rodar(ABRIR + "d.selecionar(1); const n = d.abrem('f1'); d.apagarTela();"
                                      "const p = d.pagina.botoes.map(b => b.passos); d.desfazer(); return [n, p, d.cfg]", c=c)
        self.assertEqual((abrem, passos, voltou), (3, [[{"app": "x"}]], c))

    def test_trocar_a_acao_respeita_o_que_foi_escolhido(self):
        r = rodar(ABRIR + """return [
            d.comAcao({x: 0, y: 0}, {midia: 'tocar'}),
            d.comAcao({nome: 'Play', icone: 'tocar', cor: VERDE, midia: 'tocar'}, {midia: 'proxima'}),
            d.comAcao({nome: 'Meu', icone: '🎮', cor: '#123456', midia: 'tocar', segurar: true}, {midia: 'proxima'})]""",
                  c=apoio.telas())
        self.assertEqual(r, [
            {"x": 0, "y": 0, "nome": "Play", "icone": "tocar", "cor": "#1c7a35", "midia": "tocar"},
            {"nome": "Próxima", "icone": "proxima", "cor": "#5145cd", "midia": "proxima"},
            {"nome": "Meu", "icone": "🎮", "cor": "#123456", "midia": "proxima"}])

    def test_todos_os_modelos_viram_telas_validas(self):
        c = rodar(ABRIR + "for (const m of [...dados.m, ...dados.m]) d.novaTela(m); return d.cfg", c=apoio.telas(),
                  m=ler("modelos.json"))
        programa.validar(c)
        nomes = [p["nome"] for p in c["paginas"]]
        self.assertEqual(len(nomes), len(set(nomes)))


if __name__ == "__main__":
    unittest.main()
