// Usado por test_celular.py, que monta as telas.
// Argumentos: endereço do Deck, a pasta temporária do teste, o link com o convite e o endereço do editor.
const {chromium} = require('playwright'), assert = require('assert/strict'), fs = require('fs'), path = require('path');
const [url, pasta, link, editor] = process.argv.slice(2);
const arquivo = path.join(pasta, 'dados', 'deck', 'botoes.json');
/** Quantas vezes o PC rodou o comando de um botão. */
const vezes = nome => {
  try { return fs.readFileSync(path.join(pasta, nome), 'utf8').split('\n').length - 1 } catch { return 0 }
};

(async () => {
  const navegador = await chromium.launch(), erros = [];
  const contexto = await navegador.newContext({viewport: {width: 800, height: 360}, hasTouch: true, isMobile: true});
  const p = await contexto.newPage();
  p.setDefaultTimeout(8000);
  p.on('pageerror', e => erros.push(e.stack));
  p.on('console', m => /Content Security Policy/.test(m.text()) && erros.push(m.text()));

  // Som, Spotify, OBS e medidores respondem como em um PC que tem tudo.
  const inicio = Date.now();
  const musica = {aberto: true, titulo: 'Música', artista: 'Artista', duracao: 200, volume: 40, sp_tocar: 1,
    get posicao() { return 63 + (Date.now() - inicio) / 1000 }};
  const falso = {
    spotify: musica,
    som: {geral: {volume: 55, mudo: false}, apps: [{id: 'jogo', nome: 'Jogo', volume: 30, mudo: true}],
      saidas: [{id: 'a', nome: 'Caixa', atual: true}, {id: 'b', nome: 'Fone', atual: false}]},
    obs: {conectado: true, obs_live: true, tempo: 3723, cena: 'Jogo', cenas: [], obs_gravar: false, perdidos: 0.4},
    sistema: {cpu: {uso: 34, nome: 'Processador X', watts: 20}, temperatura: 92, historia: {cpu: [10, 34]}},
  };
  const jogos = Array.from({length: 8}, (_, i) => ({id: String(100 + i), nome: `Jogo ${i}`, ...(i !== 1 && {capa: '1a'})}));
  Object.defineProperty(falso, 'jogos', {enumerable: true, get: () => ({jogos})});
  const pedidos = [], capas = [], abertos = [];
  for (const k in falso) await p.route(`**/api/${k}`, r => r.fulfill({json: falso[k]}));
  await p.route('**/som/**', r => { pedidos.push(r.request().url().split('/som/')[1]); r.fulfill({json: {ok: true}}) });

  await p.route('**/capa-jogo/*', r => {
    capas.push(r.request().url().split('/capa-jogo/')[1]);
    r.fulfill({path: path.join(__dirname, 'capa.png')});
  });
  await p.route(url + 'jogo/*', r => { abertos.push(r.request().url().split('/jogo/')[1]); r.fulfill({json: {ok: true}}) });

  const botao = nome => p.locator('section:not([hidden]) .b', {hasText: nome}), aviso = t => p.locator('#aviso', {hasText: t}).waitFor();
  const tela = () => p.evaluate(() => secaoAtual()?.getAttribute('aria-label'));
  const espera = async (ler, esperado) => {
    let visto;
    for (let n = 0; n < 120 && (visto = await ler()) !== esperado; n++) await p.waitForTimeout(50);
    assert.equal(visto, esperado);
  };
  /** Aperta e segura por um tempo. */
  const segurar = async (alvo, ms, andar = 0) => {
    const r = await alvo.boundingBox(), [x, y] = [r.x + r.width / 2, r.y + r.height / 2];
    await p.mouse.move(x, y);
    await p.mouse.down();
    if (andar) await p.mouse.move(x + andar, y, {steps: 4});
    await p.waitForTimeout(ms);
    await p.mouse.up();
  };
  /** Dedos de verdade, que o navegador pode transformar em deslize: um passo é {número do dedo: [andou x, andou y]}. */
  const cdp = await contexto.newCDPSession(p);
  const dedos = async (alvo, passos, ms = 20) => {
    const r = await alvo.boundingBox(), [x, y] = [r.x + r.width / 2, r.y + r.height / 2];
    let antes = 0;
    for (const passo of [...passos, {}]) {
      const touchPoints = Object.entries(passo).map(([id, [dx, dy]]) => ({id: +id, x: x + dx, y: y + dy}));
      const n = touchPoints.length, type = n > antes ? 'touchStart' : n < antes ? 'touchEnd' : 'touchMove';
      await cdp.send('Input.dispatchTouchEvent', {type, touchPoints});
      antes = n;
      await p.waitForTimeout(ms);
    }
  };
  const irPara = async n => {
    await p.locator('footer .p').nth(n).tap();
    await p.waitForFunction(n => Math.abs(main.scrollLeft - main.children[n].offsetLeft) < 1, n);  // terminou de deslizar
    await p.waitForTimeout(100);
  };
  const etapa = async (nome, fazer) => {
    try { await fazer() } catch (e) { throw new Error(`${nome}: ${e.stack}`) }
  };

  await etapa('chave', async () => {
    await p.goto(url);
    await aviso('não está conectado');
    assert.equal(await p.locator('.b').count(), 0);
    await p.goto(link);  // com a página já aberta, só o fim do endereço muda
    await botao('toque').waitFor();
    assert.equal(p.url(), url, 'o convite sai do endereço');
    await p.goto(url);  // o celular guarda a chave: depois da primeira vez, o endereço basta
    await botao('toque').waitFor();
    assert.equal(await p.locator('footer .p:not([hidden])').count(), 5, 'a pasta não aparece ao deslizar');
  });

  await etapa('outro celular', async () => {
    const outro = await (await navegador.newContext({hasTouch: true, isMobile: true})).newPage();
    outro.setDefaultTimeout(8000);
    const chaveEditor = fs.readFileSync(path.join(pasta, 'dados', 'deck', '.chave-programa'), 'utf8').trim();
    const pedir = async (caminho, corpo) => (await fetch(editor + caminho, {method: corpo ? 'POST' : 'GET',
      headers: {'X-Token': chaveEditor}, body: corpo && JSON.stringify(corpo)})).json();
    const recusado = () => outro.locator('#aviso', {hasText: 'não está conectado'}).waitFor();
    await outro.goto(link);
    await recusado();
    const [primeiro] = (await pedir('/api/situacao')).celulares;
    await outro.goto(url + '#chave-antiga');  // conectado desde antes de cada um ter a sua
    await outro.locator('.b').first().waitFor();
    assert.notEqual(await outro.evaluate(() => localStorage.chave), 'chave-antiga');
    const {celulares} = await pedir('/api/situacao');
    assert.equal(celulares.length, 2);
    await pedir('/api/remover-celular', {id: celulares.find(c => c.id !== primeiro.id).id});
    await recusado();
    await outro.goto(url + '#chave-antiga');
    await recusado();
    await outro.context().close();  // o primeiro continua: as próximas etapas usam ele
  });

  await etapa('toque, segurar e repetir', async () => {
    await botao('toque').tap();
    await espera(() => vezes('toque'), 1);
    await botao('segura').tap();
    await aviso('Segure por 1 segundo');
    await segurar(botao('segura'), 600);
    assert.equal(vezes('segura'), 0);
    await segurar(botao('segura'), 1150);
    await espera(() => vezes('segura'), 1);
    await segurar(botao('repete'), 900);
    const repetiu = vezes('repete');
    assert.ok(repetiu >= 2, `repetiu ${repetiu}`);
    await p.waitForTimeout(300);
    assert.ok(vezes('repete') <= repetiu + 1, 'para ao soltar');
    assert.equal(vezes('toque'), 1);
  });

  await etapa('nenhum toque se perde', async () => {
    let n = vezes('toque');
    const chegam = async (quantos, porque) => {
      await p.waitForTimeout(400);
      await espera(() => vezes('toque') - n, quantos).catch(e => { throw Error(`${porque}: ${e.message}`) });
      n = vezes('toque');
    };
    const rapido = async (nome, quantos) => { for (let i = 0; i < quantos; i++) await dedos(botao(nome), [{0: [0, 0]}]) };
    // Uma rede lenta: o segundo toque sai antes de o primeiro terminar.
    await p.route('**/apertar/**', async r => { await p.waitForTimeout(120); await r.continue() });
    await rapido('toque', 8);
    await chegam(8, 'toques rápidos');
    await p.unroute('**/apertar/**');
    await dedos(botao('toque'), [{0: [0, 0]}, {0: [4, 20]}]);
    await chegam(1, 'o dedo escorregou dentro do botão');
    await dedos(botao('toque'), [{0: [-9, 0]}, {0: [-9, 0], 1: [9, 0]}, {1: [9, 0]}]);
    await chegam(2, 'dois polegares');
    await dedos(botao('toque'), [{0: [0, 0]}, {0: [0, 90]}, {0: [0, 170]}]);
    await chegam(0, 'saiu do botão para desistir');
    // Mais da metade da tela: a troca não depende da velocidade. Um toque abriria a pasta.
    await dedos(botao('Pasta'), [0, -20, -60, -250, -480].map(x => ({0: [x, 0]})));
    await espera(tela, 'Música');
    await irPara(0);

    // A rede falha antes de o PC receber; depois, só na hora da resposta.
    for (const chegou of [false, true]) {
      let falhou = false;
      await p.route('**/apertar/**', async r => {
        if (falhou) return r.continue();
        falhou = true;
        if (chegou) await r.fetch();
        await r.abort();
      });
      await botao('toque').tap();
      await chegam(1, chegou ? 'a resposta se perdeu' : 'o pedido se perdeu');
      await p.unroute('**/apertar/**');
    }
  });

  await etapa('tocar de novo não abre o programa duas vezes', async () => {
    await irPara(3);
    let abriu = 0;
    await p.route('**/apertar/3/3', async r => { abriu++; await p.waitForTimeout(500); await r.fulfill({json: {ok: true}}) });
    for (let i = 0; i < 3; i++) await dedos(botao('Programa'), [{0: [0, 0]}]);
    await aviso('Aguarde');
    await p.waitForTimeout(600);
    assert.equal(abriu, 1);
    await botao('Programa').tap();
    await espera(() => abriu, 2);
    await p.unroute('**/apertar/3/3');
    await irPara(0);
  });

  await etapa('várias ações param no segundo toque', async () => {
    await botao('Várias').tap();
    await espera(() => vezes('passo'), 1);
    await p.locator('.b.verde', {hasText: '3 de 4'}).tap();
    await botao('Várias').waitFor();
    assert.equal(await p.locator('.b.verde').count(), 0);
    assert.equal(vezes('nunca'), 0);
  });

  await etapa('pasta', async () => {
    await botao('Pasta').tap();
    await botao('dentro').tap();
    await espera(() => vezes('dentro'), 1);
    // Aqui não há para onde deslizar: o dedo que escorrega de lado também vale.
    await dedos(botao('dentro'), [{0: [0, 0]}, {0: [-20, 0]}, {0: [-45, 0]}]);
    await espera(() => vezes('dentro'), 2);
    assert.equal(await tela(), 'Dentro');
    await p.locator('#voltar').tap();
    assert.equal(await tela(), 'Principal');
    assert.ok(await p.locator('#voltar').isHidden());
  });

  await etapa('botões por cima da tela', async () => {
    const cartao = p.locator('.cima'), fora = () => p.locator('#fundo').tap({position: {x: 790, y: 300}});
    const aberto = () => cartao.count(), pontos = () => p.locator('footer .p:not([hidden])').count();
    await botao('Mais').tap();
    await p.waitForTimeout(400);
    assert.equal(await tela(), 'Principal', 'a tela de trás não muda');
    const r = await p.evaluate(() => {
      const c = document.querySelector('.cima').getBoundingClientRect(), t = document.querySelector('.b').getBoundingClientRect();
      return {dentro: c.left >= 0 && c.top >= 0 && c.right <= innerWidth && c.bottom <= innerHeight, colunas: c.width / t.width,
        cabem: [...document.querySelectorAll('.cima .b')].every(b => {
          const q = b.getBoundingClientRect();
          return q.left > c.left && q.right < c.right && q.top > c.top && q.bottom < c.bottom;
        })};
    });
    assert.ok(r.dentro && r.cabem && r.colunas < 2.5, `do tamanho dos botões que tem: ${JSON.stringify(r)}`);

    // O que abre alguma coisa no PC fecha o cartão; o resto continua à mão.
    await botao('perto').tap();
    await espera(() => vezes('perto'), 1);
    await p.waitForTimeout(200);
    assert.equal(await aberto(), 1);
    await dedos(botao('abaixo'), [0, -20, -60, -250, -480].map(x => ({0: [x, 0]})));
    await p.waitForTimeout(500);
    assert.deepEqual([await tela(), vezes('abaixo'), await aberto()], ['Principal', 0, 1], 'deslizar no cartão não faz nada');
    await p.route('**/apertar/6/1', r => r.fulfill({json: {ok: true}}));
    await botao('Abre algo').tap();
    await espera(aberto, 0);

    // Fecha tocando fora ou em Voltar. Quem toca duas vezes com pressa não aciona o que apareceu embaixo do dedo.
    for (let i = 0; i < 2; i++) await dedos(botao('Mais').first(), [{0: [0, 0]}], 5);
    await p.waitForTimeout(500);
    assert.deepEqual([await aberto(), vezes('perto'), vezes('abaixo')], [1, 1, 0]);
    await fora();
    await espera(aberto, 0);
    assert.ok(await p.locator('#voltar').isHidden() && await p.locator('#fundo').isHidden());

    // Uma tela que também aparece ao deslizar continua no lugar dela.
    const antes = await pontos();
    await botao('Ver som').tap();
    await p.locator('.cima .mix').waitFor();
    assert.deepEqual([await tela(), await pontos()], ['Principal', antes]);
    await p.waitForTimeout(350);
    await p.locator('#voltar').tap();
    await espera(aberto, 0);
    await irPara(2);
    assert.equal(await tela(), 'Som');

    // O celular gira com o cartão aberto: a tela de trás e o cartão continuam.
    await irPara(0);
    await botao('Mais').tap();
    for (const [width, height] of [[360, 740], [800, 360]]) {
      await p.setViewportSize({width, height});
      await p.waitForTimeout(300);
      const c = await cartao.boundingBox();
      assert.ok(c.x >= 0 && c.y >= 0 && c.x + c.width <= width && c.y + c.height <= height, JSON.stringify(c));
      assert.equal(await tela(), 'Principal');
    }
    // Os botões mudam no editor com o cartão aberto.
    await p.route('**/api/botoes', async r => {
      const d = await (await r.fetch()).json();
      d.paginas[6].botoes[0].nome = 'outro nome';
      await r.fulfill({json: d});
    });
    await p.locator('.cima').getByText('outro nome').waitFor();
    await p.unroute('**/api/botoes');
    await p.locator('.cima').getByText('perto').waitFor();
    await fora();
    await espera(aberto, 0);
  });

  await etapa('girar o celular', async () => {
    for (const n of [1, 3]) {
      await irPara(n);
      const antes = await tela();
      for (const [width, height] of [[360, 740], [800, 360]]) {
        await p.setViewportSize({width, height});
        await p.waitForTimeout(300);
        assert.equal(await tela(), antes);
      }
    }
    await irPara(0);
  });

  await etapa('player do Spotify', async () => {
    await irPara(1);
    const [i, f] = [0, 1].map(n => p.locator('.tempos span').nth(n));
    await espera(() => f.innerText(), '3:20');
    const antes = await i.innerText();
    assert.match(antes, /^[1-3]:\d\d$/);
    await p.waitForTimeout(1300);
    assert.ok(await i.innerText() > antes, 'o tempo tocado aumenta');
    assert.equal(await f.innerText(), '3:20', 'a duração não muda');
    await botao('Pausar').waitFor();
  });

  await etapa('ligar e desligar rápido', async () => {
    await irPara(1);
    let pedido = 0, toca = true;
    // Um player que demora: a leitura sai antes do comando e chega depois dele.
    await p.route('**/api/spotify', async r => {
      const visto = toca;
      await p.waitForTimeout(150);
      await r.fulfill({json: {...musica, sp_tocar: visto}});
    });
    await p.route('**/apertar/1/1', async r => {
      pedido++;
      await p.waitForTimeout(100);
      toca = !toca;
      await r.fulfill({json: {ok: true}});
    });
    await botao('Pausar').waitFor();
    for (const [toques, nome] of [[1, 'Play'], [1, 'Pausar'], [5, 'Play'], [4, 'Play'], [3, 'Pausar']]) {
      const antes = pedido;
      for (let i = 0; i < toques; i++) await dedos(p.locator('section .b', {hasText: /^(Play|Pausar)$/}), [{0: [0, 0]}]);
      assert.equal(await botao(nome).count(), 1, `${toques} toques: o botão muda na hora`);
      await p.waitForTimeout(700);
      assert.equal(toca, nome === 'Pausar', `${toques} toques: o PC fica como o celular mostra`);
      assert.equal(await botao(nome).count(), 1, `${toques} toques: uma leitura atrasada não desfaz`);
      assert.ok(pedido - antes <= toques);
    }
    await p.unroute('**/apertar/1/1');
    await p.unroute('**/api/spotify');
    await p.route('**/api/spotify', r => r.fulfill({json: musica}));
    await irPara(0);
  });

  await etapa('volumes', async () => {
    await irPara(2);
    const barra = p.locator('.lin input').first(), r = await barra.boundingBox();
    assert.equal(await p.locator('.lin').first().locator('span').innerText(), '55%');
    await p.touchscreen.tap(r.x + r.width * .9, r.y + r.height / 2);
    await espera(async () => pedidos.some(x => /^volume\/\/(8\d|9\d)$/.test(x)), true);
    await p.locator('.lin.mudo button').tap();
    await espera(async () => pedidos.includes('mudo/jogo/0'), true);
    await p.locator('.saidas button', {hasText: 'Fone'}).tap();
    await espera(async () => pedidos.includes('saida/b'), true);
  });

  await etapa('PC, OBS e relógio', async () => {
    await irPara(3);
    await p.locator('.med.critico strong', {hasText: '34%'}).waitFor();
    assert.equal(await p.locator('.obs .selo').innerText(), 'AO VIVO');
    assert.equal(await p.locator('.obs .tempo').innerText(), '01:02:03');
    assert.match(await p.locator('.rl').innerText(), /\d\d:\d\d/);
  });

  await etapa('jogos', async () => {
    await irPara(4);
    const jogo = i => p.locator('.jogos button', {hasText: `Jogo ${i}`}), rolou = () => p.evaluate(() => {
      const c = document.querySelector('.jogos .capas');
      return Math.round(c.scrollTop / (c.clientHeight + 8) * 100) / 100;
    });
    const ordem = () => p.locator('.jogos b').allInnerTexts();
    await p.locator('.jogos .com').nth(1).waitFor();
    const linha = await p.evaluate(() => {
      const [c, ...b] = document.querySelectorAll('.jogos .capas, .jogos button'), r = c.getBoundingClientRect();
      return b.map(e => e.getBoundingClientRect()).filter(e => e.top < r.bottom && e.right <= r.right + 1 && e.height > e.width).length;
    });
    assert.equal(linha, 3, 'três capas em pé, lado a lado');
    assert.ok(!await jogo(1).evaluate(e => e.classList.contains('com')), 'sem capa, um cartão com o nome');

    // Para cima rola a lista, de linha em linha; para o lado troca de tela. Nenhum dos dois abre um jogo.
    await dedos(jogo(0), [0, -20, -60, -120, -200].map(y => ({0: [0, y]})));
    await espera(rolou, 1);
    await p.waitForTimeout(200);
    await dedos(jogo(3), [0, 20, 60, 250, 480].map(x => ({0: [x, 0]})));
    await espera(tela, 'PC');
    await irPara(4);
    assert.equal(await rolou(), 1);
    assert.deepEqual(abertos, []);

    // Um toque abre, e quem toca de novo com pressa não abre outra vez.
    await jogo(4).tap();
    await p.locator('.abrindo', {hasText: 'Jogo 4'}).getByText('Abrindo').waitFor();
    await jogo(4).tap();
    await jogo(3).tap();
    await p.waitForTimeout(200);
    assert.deepEqual(abertos, ['104']);

    // Depois de jogar, ele passa a ser o primeiro. As capas que já chegaram não são pedidas de novo.
    const pedidas = capas.length;
    jogos.unshift(...jogos.splice(4, 1));
    await p.evaluate(() => { jogosAte = 0 });
    await espera(async () => (await ordem())[0], 'Jogo 4');
    assert.equal(await p.locator('.jogos button').count(), 8);
    assert.equal(new Set(capas).size, capas.length, 'nenhuma capa pedida duas vezes');
    assert.ok(capas.length - pedidas <= 3, 'só as que entraram na tela');
    await irPara(0);
  });

  await etapa('em pé, nada sai da tela', async () => {
    await p.setViewportSize({width: 360, height: 740});
    await p.waitForTimeout(200);
    for (let n = 0; n < 5; n++) {
      await irPara(n);
      const fora = await p.evaluate(() => [...secaoAtual().children].filter(e => {
        const r = e.getBoundingClientRect();
        return r.left < 0 || r.right > innerWidth + 1 || r.top < 0 || r.bottom > innerHeight + 1;
      }).length);
      assert.equal(fora, 0, `tela ${n}`);
    }
    await p.setViewportSize({width: 800, height: 360});
    await irPara(0);
  });

  await etapa('troca de tela conforme o programa em uso', async () => {
    const {versao} = await (await fetch(url + 'api/foco', {headers: {'X-Token': await p.evaluate(() => chave)}})).json();
    let vez = 100, alvo = 1;
    await p.route('**/api/foco', r => r.fulfill({json: {vez, versao, tela: alvo}}));
    await espera(tela, 'Música');
    await irPara(0);
    await p.waitForTimeout(2300);
    assert.equal(await tela(), 'Principal', 'o mesmo programa não puxa de volta');
    vez++;
    await espera(tela, 'Música');

    // Ao sair do programa, volta para onde estava.
    const usar = async (n, esperada) => { alvo = n; vez++; await p.waitForTimeout(100); await espera(tela, esperada) };
    await usar(null, 'Principal');
    await usar(1, 'Música');
    await usar(3, 'PC');  // de um programa com tela para outro
    await usar(null, 'Principal');
    await usar(1, 'Música');
    await irPara(2);
    await p.waitForTimeout(1600);
    await usar(null, 'Som');
    await p.waitForTimeout(1500);
    assert.equal(await tela(), 'Som', 'quem já foi para outra tela fica nela');
    await usar(2, 'Som');
    await p.waitForTimeout(1500);
    await usar(null, 'Som');
    await p.waitForTimeout(1500);
    assert.equal(await tela(), 'Som', 'já estava na tela do programa');
    await irPara(0);
    await botao('Pasta').tap();
    await espera(tela, 'Dentro');
    await usar(1, 'Música');
    await usar(null, 'Dentro');
    await p.locator('#voltar').tap();
    await espera(tela, 'Principal');
    await p.unroute('**/api/foco');
  });

  await etapa('botões mudados no PC', async () => {
    // As leituras da página esperam o toque: senão ela poderia se atualizar antes dele.
    let soltar;
    const tocado = new Promise(r => soltar = r), leituras = '**/api/{botoes,foco,estado}';
    await p.route(leituras, async r => { await tocado; await r.continue().catch(() => {}) });
    await p.waitForTimeout(100);
    const c = JSON.parse(fs.readFileSync(arquivo, 'utf8')), antes = vezes('toque');
    c.paginas[0].botoes[0].nome = 'mudou';
    fs.writeFileSync(arquivo, JSON.stringify(c));
    const repete = vezes('repete');
    await botao('toque').tap();
    await botao('repete').tap();
    soltar();
    await espera(() => vezes('repete'), repete + 1);  // só o outro mudou: este toque vale
    await botao('mudou').waitFor();
    assert.equal(vezes('toque'), antes, 'o botão que mudou não aciona sem querer');
    await botao('mudou').tap();
    await espera(() => vezes('toque'), antes + 1);
    await p.unroute(leituras);
  });

  await etapa('sem conexão', async () => {
    let antes = vezes('toque');
    await contexto.setOffline(true);
    for (let i = 0; i < 3; i++) await botao('mudou').tap();
    await p.waitForTimeout(800);
    await contexto.setOffline(false);
    await espera(() => vezes('toque'), antes += 3);  // uma queda curta não perde nenhum
    await contexto.setOffline(true);
    for (let i = 0; i < 3; i++) await botao('mudou').tap();
    await p.locator('.b.erro').waitFor();
    await aviso('Sem conexão com o PC');
    await p.locator('.b.erro').waitFor({state: 'detached'});
    await contexto.setOffline(false);
    await p.waitForFunction(() => !document.querySelector('#aviso').textContent);
    assert.equal(vezes('toque'), antes, 'os toques sem conexão não valem depois, de surpresa');
    await botao('mudou').tap();
    await espera(() => vezes('toque'), antes + 1);
  });

  await navegador.close();
  assert.deepEqual(erros, []);
})().catch(e => { console.error(e.message || e); process.exit(1) });
