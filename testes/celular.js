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
  const musica = {aberto: true, titulo: 'Música', artista: 'Artista', posicao: 63, duracao: 200, volume: 40, sp_tocar: 1};
  const falso = {
    spotify: musica,
    som: {geral: {volume: 55, mudo: false}, apps: [{id: 'jogo', nome: 'Jogo', volume: 30, mudo: true}],
      saidas: [{id: 'a', nome: 'Caixa', atual: true}, {id: 'b', nome: 'Fone', atual: false}]},
    obs: {conectado: true, obs_live: true, tempo: 3723, cena: 'Jogo', cenas: [], obs_gravar: false, perdidos: 0.4},
    sistema: {cpu: {uso: 34, nome: 'Processador X', watts: 20}, temperatura: 92, historia: {cpu: [10, 34]}},
  };
  const pedidos = [];
  for (const k in falso) await p.route(`**/api/${k}`, r => r.fulfill({json: falso[k]}));
  await p.route('**/som/**', r => { pedidos.push(r.request().url().split('/som/')[1]); r.fulfill({json: {ok: true}}) });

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
  const irPara = async n => { await p.locator('footer .p').nth(n).tap(); await p.waitForTimeout(500) };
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
    assert.equal(await p.locator('footer .p:not([hidden])').count(), 4, 'a pasta não aparece ao deslizar');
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
    await segurar(botao('toque'), 50, 40);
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
    assert.equal(vezes('toque'), 1, 'arrastar não aciona');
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
    assert.equal(await tela(), 'Dentro');
    await p.locator('#voltar').tap();
    assert.equal(await tela(), 'Principal');
    assert.ok(await p.locator('#voltar').isHidden());
  });

  await etapa('player do Spotify', async () => {
    await irPara(1);
    const [i, f] = [0, 1].map(n => p.locator('.tempos span').nth(n));
    await espera(() => f.innerText(), '3:20');
    const antes = await i.innerText();
    assert.match(antes, /^1:0\d$/);
    await p.waitForTimeout(1300);
    assert.ok(await i.innerText() > antes, 'o tempo tocado aumenta');
    assert.equal(await f.innerText(), '3:20', 'a duração não muda');
    await botao('Pausar').waitFor();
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

  await etapa('em pé, nada sai da tela', async () => {
    await p.setViewportSize({width: 360, height: 740});
    await p.waitForTimeout(200);
    for (let n = 0; n < 4; n++) {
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
    let vez = 100;
    await p.route('**/api/foco', r => r.fulfill({json: {vez, versao, tela: 1}}));
    await espera(tela, 'Música');
    await irPara(0);
    await p.waitForTimeout(2300);
    assert.equal(await tela(), 'Principal', 'o mesmo programa não puxa de volta');
    vez++;
    await espera(tela, 'Música');
    await p.unroute('**/api/foco');
    await irPara(0);
  });

  await etapa('botões mudados no PC', async () => {
    // As leituras da página esperam o toque: senão ela poderia se atualizar antes dele.
    let soltar;
    const tocado = new Promise(r => soltar = r), leituras = '**/api/{botoes,foco,estado}';
    await p.route(leituras, async r => { await tocado; await r.continue().catch(() => {}) });
    await p.waitForTimeout(100);
    const c = JSON.parse(fs.readFileSync(arquivo, 'utf8'));
    c.paginas[0].botoes[0].nome = 'mudou';
    fs.writeFileSync(arquivo, JSON.stringify(c));
    await botao('toque').tap();
    soltar();
    await aviso('Os botões mudaram');
    await botao('mudou').tap();
    await espera(() => vezes('toque'), 2);
    await p.unroute(leituras);
  });

  await etapa('sem conexão', async () => {
    await contexto.setOffline(true);
    await botao('mudou').tap();
    await aviso('Sem conexão com o PC');
    await p.locator('.b.erro').waitFor({state: 'detached'});
    await contexto.setOffline(false);
    await p.waitForFunction(() => !document.querySelector('#aviso').textContent);
    await botao('mudou').tap();
    await espera(() => vezes('toque'), 3);
  });

  await navegador.close();
  assert.deepEqual(erros, []);
})().catch(e => { console.error(e.message || e); process.exit(1) });
