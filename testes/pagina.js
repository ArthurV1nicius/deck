// Usado por test_pagina.py. Argumentos: endereço de entrada do editor e a pasta temporária do teste.
const {chromium} = require('playwright'), assert = require('assert/strict'), fs = require('fs'), path = require('path');
const [link, pasta] = process.argv.slice(2), arquivo = path.join(pasta, 'dados', 'deck', 'botoes.json');
const ler = () => JSON.parse(fs.readFileSync(arquivo, 'utf8'));

(async () => {
  const navegador = await chromium.launch(), erros = [];
  // No lugar do GitHub: os testes não usam a internet.
  const versao = {versao: 'a'.repeat(40), data: '2026-12-20T12:00:00Z', avisar: true, falhou: null, motivo: '', vista: true, nova: null};
  const nova = async () => {
    const p = await (await navegador.newContext({viewport: {width: 1280, height: 800}})).newPage();
    p.setDefaultTimeout(8000);
    await p.route('**/api/procurar-versao', r => r.fulfill({json: versao}));
    p.on('pageerror', e => erros.push(e.stack));
    p.on('console', m => /Content Security Policy/.test(m.text()) && erros.push(m.text()));
    return p;
  };
  const p = await nova(), campo = nome => p.locator(`#opcoes [data-nome=${nome}]`), peca = i => p.locator(`[data-peca="${i}"]`);
  const pecas = () => p.locator('.peca').count(), janela = () => p.locator('dialog[open]').last();
  const aviso = async texto => p.locator('#aviso', {hasText: texto}).waitFor();
  const arrastar = async (de, para, posicao) => {
    const a = await de.boundingBox(), b = await para.boundingBox();
    await p.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
    await p.mouse.down();
    await p.mouse.move(b.x + b.width / 2, b.y + b.height * (posicao ?? .5), {steps: 6});
    await p.mouse.up();
    await p.waitForTimeout(80);
  };
  /** Espera ler() devolver o esperado: algumas escolhas passam pelo servidor antes de aparecer. */
  const espera = async (ler, esperado) => {
    let visto;
    for (let n = 0; n < 60; n++) {
      visto = await ler();
      try { return assert.deepEqual(visto, esperado) } catch { await p.waitForTimeout(50) }
    }
    assert.deepEqual(visto, esperado);
  };
  const etapa = async (nome, fazer) => {
    try { await fazer() } catch (e) {
      await p.screenshot({path: path.join(pasta, 'falha.png')});
      throw new Error(`${nome}: ${e.stack}`);
    }
  };

  await etapa('entrar', async () => {
    await p.goto(link);
    await p.locator('#programa').waitFor();
    assert.equal(await pecas(), 15);
    assert.ok(!p.url().includes('#'), 'o código sai do endereço');
    await p.reload();
    await p.locator('#programa').waitFor();
    const outra = await nova();
    await outra.goto(link);
    await outra.getByText('já foi usado').waitFor();
    await outra.close();
  });

  await etapa('nome, desfazer e salvar', async () => {
    await peca(0).click();
    const antes = await campo('nome').inputValue();  // o do navegador padrão, se der para saber qual é
    await campo('nome').fill('');
    await campo('nome').pressSequentially('Site');
    await peca(0).locator('text', {hasText: /^Site$/}).waitFor();
    await p.locator('#desfazer').click();
    assert.equal(await campo('nome').inputValue(), antes);
    assert.ok(await p.locator('#salvar').isDisabled());
    await campo('nome').fill('Site');
    await p.keyboard.press('Control+s');
    await aviso('Salvo');
    assert.equal(ler().paginas[0].botoes[0].nome, 'Site');
  });

  await etapa('escolher o navegador', async () => {
    const lista = (raiz, nome) => raiz.getByRole('combobox', {name: nome, exact: true}), conexao = p.locator('#conexao');
    const [nome, id] = process.platform === 'win32' ? ['Microsoft Edge', 'Microsoft Edge'] : ['Vivaldi', 'vivaldi-stable'];
    await p.locator('#aba-conexao').click();
    await lista(conexao, 'Navegador').selectOption(nome);
    await p.locator('#salvar').click();
    await espera(() => ler().navegador, {id});
    const {nome: seu, icone} = ler().paginas[0].botoes[0];
    assert.deepEqual([seu, icone], ['Site', nome === 'Vivaldi' ? 'logo:vivaldi' : 'logo:microsoftedge']);
    await p.locator('#aba-botoes').click();
    if (process.platform === 'win32') return;  // os perfis de lá são os do PC de verdade
    await peca(0).click();
    await campo('trocarAcao').click();
    await janela().getByLabel('Endereço do site').fill('a.com');
    await lista(janela(), 'Navegador').selectOption('Vivaldi');
    await lista(janela(), 'Perfil').selectOption('Jogos');
    await janela().getByRole('button', {name: 'Usar'}).click();
    await p.locator('#opcoes').getByText('Abrir site (Vivaldi)').waitFor();
    await p.locator('#salvar').click();
    await espera(() => ler().paginas[0].botoes.filter(b => b.em).map(b => [b.navegador, b.em]),
      [['https://a.com', {id: 'vivaldi-stable', perfil: 'Profile 1'}]]);
    await campo('testar').click();
    const abriu = path.join(pasta, 'vivaldi');
    for (let i = 0; i < 50 && !fs.existsSync(abriu); i++) await p.waitForTimeout(100);
    assert.equal(fs.readFileSync(abriu, 'utf8'), '--profile-directory=Profile 1 https://a.com');
    await campo('emNavegador').selectOption('');
    await p.locator('#opcoes').getByText('Abrir site', {exact: true}).waitFor();
    assert.equal(await campo('emPerfil').count(), 0);
    for (let i = 0; i < 2; i++) await p.locator('#desfazer').click();
  });

  await etapa('arrastar', async () => {
    const lugar = i => peca(i).evaluate(e => [e.offsetLeft, e.offsetTop]), [a, b] = [await lugar(0), await lugar(6)];
    await arrastar(peca(0), peca(6));
    assert.deepEqual([await lugar(0), await lugar(6)], [b, a], 'trocam de lugar');
    await p.locator('#desfazer').click();
    await arrastar(peca(14), p.locator('[data-tela="2"]'));
    assert.equal(await p.locator('[data-tela="2"]').getAttribute('aria-current'), 'true');
    await p.locator('#desfazer').click();
    assert.equal(await pecas(), 15);
    await arrastar(p.locator('[data-tela="0"]'), p.locator('[data-tela="1"]'), .9);
    assert.equal(await p.locator('[data-tela="1"]').innerText(), 'Principal');
    await p.locator('#desfazer').click();
  });

  await etapa('mudar o tamanho de um painel', async () => {
    await p.locator('[data-tela="5"]').click();
    await peca(0).click();
    const antes = await campo('w').inputValue(), c = await peca(0).locator('.canto').boundingBox();
    await p.mouse.move(c.x + 11, c.y + 11);
    await p.mouse.down();
    await p.mouse.move(c.x - 130, c.y + 11, {steps: 6});
    await p.mouse.up();
    await p.waitForTimeout(80);
    assert.ok(+await campo('w').inputValue() < +antes);
    await campo('h').fill('2');
    await campo('h').press('Tab');
    assert.equal(await campo('h').inputValue(), '2');
  });

  await etapa('teclado', async () => {
    await p.locator('[data-tela="0"]').click();
    await peca(0).focus();
    await p.keyboard.press('Enter');
    await p.keyboard.press('ArrowRight');
    assert.equal(await peca(1).getAttribute('aria-pressed'), 'true');
    await p.keyboard.press('Delete');
    assert.equal(await pecas(), 14);
  });

  await etapa('duplicar e copiar', async () => {
    await campo('nome').count() || await peca(0).click();
    const nome = await campo('nome').inputValue(), antes = await pecas();
    await campo('duplicar').click();
    await espera(pecas, antes + 1);
    assert.equal(await campo('nome').inputValue(), nome);
    await p.keyboard.press('Control+z');
    await espera(pecas, antes);
    await peca(0).click();
    await p.keyboard.press('Control+c');
    await aviso('copiado');
    await p.locator('[data-tela="2"]').click();
    const la = await pecas();
    await p.keyboard.press('Control+v');
    await espera(pecas, la + 1);
    await p.locator('[data-tela="2"]').click();
    await campo('colar').click();
    await espera(pecas, la + 2);
    // Dentro de um campo, copiar e colar são os do navegador.
    await campo('nome').selectText();
    await p.keyboard.press('Control+c');
    await p.keyboard.press('End');
    await p.keyboard.press('Control+v');
    await espera(pecas, la + 2);
    await p.locator('[data-tela="2"]').click();
    const telas = await p.locator('[data-tela]').count();
    await campo('duplicarTela').click();
    await espera(() => p.locator('[data-tela]').count(), telas + 1);
    assert.equal(await p.locator('[data-tela][aria-current=true]').innerText(), 'Atalhos 2');
    for (let n = 0; n < (await p.locator('#desfazer').isEnabled() ? 4 : 0); n++) await p.locator('#desfazer').click();
    await espera(() => p.locator('[data-tela]').count(), telas);
    await p.locator('[data-tela="0"]').click();
  });

  await etapa('criar um botão com atalho gravado', async () => {
    await p.locator('.vago').first().click();
    for (const c of await janela().locator('nav button').all()) await c.click();
    await janela().locator('[data-chave=teclas]').click();
    await janela().locator('.gravar').click();
    await p.keyboard.press('Control+Shift+K');
    assert.equal(await janela().locator('.gravar').innerText(), 'Ctrl + Shift + K');
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await espera(() => campo('nome').inputValue(), 'Ctrl + Shift + K');
  });

  await etapa('ícones', async () => {
    await campo('trocarIcone').click();
    await janela().locator('[type=search]').fill('blender');
    await janela().getByRole('option', {name: 'Blender', exact: true}).dblclick();
    await espera(() => campo('trocarIcone').innerText(), 'Blender');
    await campo('trocarIcone').click();
    await janela().locator('[data-chave=imagem]').click();
    await janela().locator('[type=file]').setInputFiles(path.join(__dirname, '..', 'recursos', 'deck.svg'));
    await janela().getByRole('button', {name: 'Usar ícone'}).click();
    await p.locator('.peca[aria-pressed=true] image').waitFor({state: 'attached'});
  });

  await etapa('várias ações', async () => {
    await campo('trocarAcao').click();
    await janela().locator('[data-chave=passos]').click();
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await campo('addEspera').click();
    await campo('segundos').fill('0.2');
    await campo('segundos').press('Tab');
    await campo('addPasso').click();
    await janela().locator('[data-chave=comando]').click();
    await janela().locator('.lado input').fill(`echo x > "${path.join(pasta, 'acionado')}"`);
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await espera(() => p.locator('.passos .item').allInnerTexts(),
      ['Atalho Ctrl + Shift + K', 'Esperar 0,2 s', 'Executar comando']);
    await arrastar(p.locator('.passos .item').nth(0), p.locator('.passos .item').nth(2), .9);
    await campo('passo2').click();
    await campo('tirarPasso').click();
    await campo('testar').click();
    await aviso('Botão acionado');
    assert.ok(fs.existsSync(path.join(pasta, 'acionado')));
  });

  await etapa('botões por cima da tela', async () => {
    const telas = () => p.locator('[data-tela]').count(), antes = await telas();
    const b = () => p.evaluate(() => doc.botao), porCima = p.getByLabel('Abrir por cima desta tela');
    await p.locator('[data-tela="2"]').click();
    await p.locator('.vago').first().click();
    await janela().locator('[data-chave=tela]').click();
    await janela().getByRole('option', {name: 'Criar botões que abrem por cima'}).click();
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await p.locator('#opcoes').getByText('Abrir por cima: Pasta').waitFor();
    assert.deepEqual([await telas(), (await b()).por_cima, await porCima.isChecked()], [antes + 1, true, true]);
    // Um botão que já trocava de tela passa a abrir por cima, e volta.
    await porCima.click();
    assert.ok(!('por_cima' in await b()));
    await p.locator('#opcoes').getByText('Abrir pasta: Pasta').waitFor();
    await porCima.click();
    assert.equal((await b()).por_cima, true);
    await campo('irTela').click();
    assert.equal(await campo('nomeTela').inputValue(), 'Pasta');
    await p.locator('#salvar').click();
    await aviso('Salvo');
    assert.ok(ler().paginas[2].botoes.some(x => x.por_cima && x.tela === ler().paginas.at(-1).id));
    // Com outra ação, a opção some do botão.
    await p.evaluate(() => doc.selecionar(2, doc.cfg.paginas[2].botoes.length - 1));
    await campo('trocarAcao').click();
    await janela().locator('[data-chave=comando]').click();
    await janela().locator('.lado input').fill('echo');
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await espera(async () => { const {comando, por_cima} = await b(); return [comando, por_cima] }, ['echo', undefined]);
    for (let i = 0; i < 4; i++) await p.locator('#desfazer').click();  // sem o botão nem a pasta
    assert.equal(await telas(), antes);
  });

  await etapa('escolher arquivo', async () => {
    fs.mkdirSync(path.join(pasta, 'Documentos'));
    await p.locator('[data-tela="2"]').click();
    await p.locator('.vago').first().click();
    await janela().locator('[data-chave=abrir]').click();
    await janela().getByRole('button', {name: 'Escolher pasta…'}).click();
    await janela().getByRole('option', {name: 'Documentos'}).dblclick();
    await janela().getByText('Nenhuma pasta aqui dentro.').waitFor();
    await janela().getByRole('button', {name: 'Usar esta pasta'}).click();
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await espera(() => campo('nome').inputValue(), 'Documentos');
  });

  await etapa('jogos da Steam', async () => {
    const jogos = [{id: '570', nome: 'Dota 2', capa: '1a'}, {id: '400', nome: 'Portal'}, {id: '620', nome: 'Portal 2', capa: '2b'}];
    await p.route('**/api/jogos', r => r.fulfill({json: {jogos}}));
    await p.route('**/api/capa-jogo?*', r => r.fulfill({path: path.join(__dirname, 'capa.png')}));
    await p.locator('[data-tela="2"]').click();
    const escolher = async (busca, nome) => {
      await p.locator('.vago').first().click();
      await janela().locator('[data-chave=jogo]').click();
      await janela().getByRole('option', {name: 'Dota 2'}).waitFor();
      await janela().locator('.lado input').fill(busca);
      await janela().getByRole('option', {name: nome, exact: true}).click();
      await janela().getByRole('button', {name: 'Usar', exact: true}).click();
      await espera(() => campo('nome').inputValue(), nome);
      return p.evaluate(() => doc.botao);
    };
    const com = await escolher('dota', 'Dota 2'), sem = await escolher('portal', 'Portal');
    assert.equal(com.abrir, 'steam://rungameid/570');
    assert.match(com.icone, /^img:[0-9a-f]{16}\.png$/, 'a capa vira o ícone');
    assert.equal(sem.icone, 'steam', 'sem capa, o logo da Steam');
    await p.locator('#opcoes').getByText('Abrir jogo: Portal').waitFor();
    await campo('trocarAcao').click();  // já abre na lista de jogos, com o atual marcado
    await janela().locator('[aria-selected=true]', {hasText: 'Portal'}).waitFor();
    await janela().getByRole('option', {name: 'Portal 2'}).click();
    await janela().getByRole('button', {name: 'Usar', exact: true}).click();
    await espera(() => campo('nome').inputValue(), 'Portal 2');  // o nome e a imagem acompanham
    assert.match((await p.evaluate(() => doc.botao)).icone, /^img:/);
    for (let i = 0; i < 3; i++) await p.locator('#desfazer').click();
  });

  await etapa('cada modelo e cada peça', async () => {
    await p.locator('#nova-tela').click();
    const modelos = await janela().locator('.modelos button').count();
    await p.keyboard.press('Escape');
    for (let m = 0; m < modelos; m++) {
      await p.locator('#nova-tela').click();
      await janela().locator('.modelos button').nth(m).click();
      await espera(() => p.evaluate(() => document.activeElement.dataset.nome), 'nomeTela');
      for (let i = 0, n = await pecas(); i < n; i++) {
        await peca(i).click();
        assert.ok(await p.locator('#opcoes h2').innerText());
      }
    }
    await p.locator('#salvar').click();
    await aviso('Salvo');
  });

  await etapa('apagar tela', async () => {
    const telas = await p.locator('[data-tela]').count();
    await p.locator('[data-tela]').last().click();
    await campo('apagarTela').click();
    await janela().getByRole('button', {name: 'Apagar tela'}).click();
    await espera(() => p.locator('[data-tela]').count(), telas - 1);
    await p.locator('#desfazer').click();
  });

  await etapa('exportar e importar', async () => {
    const telas = await p.locator('[data-tela]').count(), arq = path.join(pasta, 'exportado.json');
    const exportar = async qual => {
      await p.locator('#exportar').click();
      const [baixado] = await Promise.all([p.waitForEvent('download'), janela().getByRole('button', {name: qual}).click()]);
      await baixado.saveAs(arq);
      return [baixado.suggestedFilename(), JSON.parse(fs.readFileSync(arq, 'utf8'))];
    };
    const importar = async conteudo => {
      if (conteudo) fs.writeFileSync(arq, conteudo);
      const [escolha] = await Promise.all([p.waitForEvent('filechooser'), p.locator('#importar').click()]);
      await escolha.setFiles(arq);
    };
    const [nome, tudo] = await exportar('Todas as telas');
    assert.match(nome, /^deck-\d{4}-\d\d-\d\d\.json$/);
    assert.equal(tudo.config.paginas.length, telas);
    const imagens = Object.keys(tudo.icones);
    assert.equal(imagens.length, 1, 'leva a imagem escolhida na etapa dos ícones');
    fs.rmSync(path.join(pasta, 'dados', 'deck', 'icones', imagens[0]));  // como em um PC que não a tem
    await importar();
    await janela().getByText('Importe só se confia').waitFor();
    assert.match(await janela().locator('.comandos').innerText(), /loginctl|LockWorkStation/);
    await janela().getByRole('button', {name: 'Juntar às minhas'}).click();
    await aviso('importadas');
    await espera(() => p.locator('[data-tela]').count(), telas * 2);
    assert.ok(fs.existsSync(path.join(pasta, 'dados', 'deck', 'icones', imagens[0])));
    await p.locator('#salvar').click();
    await aviso('Salvo');
    await p.locator('[data-tela="1"]').click();
    assert.equal((await exportar('Só esta tela'))[0], 'deck-Spotify.json');
    await importar();
    await janela().getByRole('button', {name: 'Trocar as minhas'}).click();
    await espera(() => p.locator('[data-tela]').allInnerTexts(), ['Spotify']);
    await p.locator('#desfazer').click();
    await espera(() => p.locator('[data-tela]').count(), telas * 2);
    for (const [ruim, texto] of [['oi', 'não é do Deck'], ['{"paginas":[{"nome":"X","botoes":[{"nome":"Y"}]}]}', 'da tela X']]) {
      await importar(ruim);
      await aviso(texto);
    }
  });

  await etapa('mudança feita fora da página', async () => {
    const c = ler();
    c.paginas[1].nome = 'De fora';
    fs.writeFileSync(arquivo, JSON.stringify(c));
    await p.locator('[data-tela="0"]').click();
    await campo('nomeTela').fill('Minha');
    await p.locator('#salvar').click();
    await janela().getByText('mudados fora desta aba').waitFor();
    assert.notEqual(ler().paginas[0].nome, 'Minha');
    await janela().getByRole('button', {name: 'Carregar o que está no arquivo'}).click();
    await p.locator('[data-tela="1"]', {hasText: 'De fora'}).waitFor();
  });

  await etapa('versão nova', async () => {
    const chamar = p.locator('#nova-versao'), para = 'b'.repeat(40), secao = p.locator('#versao');
    const procurar = () => p.getByRole('button', {name: 'Procurar agora'}).click();
    const atualizar = async () => {
      await secao.getByRole('button', {name: 'Atualizar…'}).click();
      await janela().getByRole('button', {name: 'Atualizar'}).click();
    };
    await p.locator('#aba-conexao').click();
    await secao.getByText('Instalada: 20 de dezembro de 2026. É a mais nova.').waitFor();
    assert.ok(await chamar.isHidden());
    versao.nova = {para, data: '2026-12-24T12:00:00Z', mudancas: ['Uma <b>novidade</b>', ...Array(9).fill('Outra')]};
    await procurar();
    await secao.getByText('Há uma versão nova, de 24 de dezembro de 2026.').waitFor();
    await chamar.click();
    await janela().getByText('Uma <b>novidade</b>').waitFor();
    await janela().getByText('e mais 2').waitFor();
    await janela().getByRole('button', {name: 'Cancelar'}).click();

    // Recusada antes da troca: nada muda.
    await p.route('**/api/atualizar', r => r.fulfill({status: 400, json: {erro: 'Falta um pacote neste PC'}}));
    await atualizar();
    await aviso('Falta um pacote neste PC');
    assert.ok(await p.locator('#programa').isVisible());

    // Trocou, não abriu e voltou: conta o que houve e não chama de novo para a mesma versão.
    let pedidos = 0;
    await p.route('**/api/atualizar', r => { assert.equal(r.request().postDataJSON().para, para); r.fulfill({json: {ok: true}}) });
    await p.route('**/api/versao', r => ++pedidos < 2 ? r.abort() : r.fulfill({json: {...versao, falhou: para, motivo: 'Ela não abriu'}}));
    await atualizar();
    await aviso('voltou para a versão anterior. Ela não abriu');
    await secao.getByText('não deu certo').waitFor();
    assert.ok(await chamar.isHidden());

    // Deu certo: a página se recarrega sozinha.
    await p.route('**/api/versao', r => r.fulfill({json: {...versao, versao: para}}));
    await atualizar();
    versao.nova = null;
    await aviso('O Deck foi atualizado');
    assert.ok(await p.locator('#programa').isVisible() && await chamar.isHidden());

    await p.locator('#aba-conexao').click();
    await secao.getByLabel('Avisar quando houver versão nova').click();
    const anotado = path.join(pasta, 'dados', 'deck', 'atualizacao.json');
    await espera(() => fs.existsSync(anotado) && JSON.parse(fs.readFileSync(anotado, 'utf8')).avisar, false);
  });

  await etapa('conexão e desligar', async () => {
    await p.locator('#aba-conexao').click();
    await p.getByText('O que o Deck usa').waitFor();
    await p.getByRole('button', {name: 'Desligar o Deck'}).click();
    await janela().getByRole('button', {name: 'Desligar'}).click();
    await p.getByText('O Deck foi desligado').waitFor();
  });

  await navegador.close();
  assert.deepEqual(erros, []);
})().catch(e => { console.error(e.message || e); process.exit(1) });
