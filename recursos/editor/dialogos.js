// Peças da página e janelas de escolha: ação, fonte do OBS, ícone, programa, arquivo e modelo de tela.

/** Cria um elemento. props: atributos; "on…" vira evento, "class" e "data-…" valem como no HTML. */
function el(tag, props = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (['value', 'checked', 'disabled', 'selected', 'innerHTML'].includes(k)) e[k] = v;
    else if (k.startsWith('aria-') && typeof v === 'boolean') e.setAttribute(k, String(v));
    else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...filhos.flat().filter(f => f != null && f !== false));
  return e;
}
const nota = (texto, alerta = false) => el('p', {class: alerta ? 'nota alerta' : 'nota'}, texto);
const simbolo = nome => nome ? icone(nome) : '';
const ladrilhoEl = nome => el('span', {class: 'ladrilho', innerHTML: ladrilho(nome)});
const comIcone = (nome, texto) => [simbolo(nome), el('span', {}, texto)];

// --- imagens, que só vêm com a chave ---
const urlsImagens = new Map(), imagensPedidas = new Map();

/** Endereço, só desta página, de uma imagem guardada pelo Deck. "" se ela não existe mais. */
function imagemDe(nome) {
  if (!/^[0-9a-f]{16}\.png$/.test(nome)) return Promise.resolve('');
  if (!imagensPedidas.has(nome)) imagensPedidas.set(nome, baixar('/icone/' + nome).catch(() => '').then(url => {
    urlsImagens.set(nome, url);
    return url;
  }));
  return imagensPedidas.get(nome);
}

/** A imagem, se já chegou. Se não, pede e desenha de novo quando chegar. */
function imagemPronta(nome) {
  if (!urlsImagens.has(nome) && !imagensPedidas.has(nome)) imagemDe(nome).then(url => url && redesenhar());
  return urlsImagens.get(nome) || '';
}

const iconesApps = new Map();
const iconeApp = id => {
  if (!iconesApps.has(id)) iconesApps.set(id, baixar('/api/icone-app?id=' + encodeURIComponent(id)).catch(() => ''));
  return iconesApps.get(id);
};

// Capas dos jogos: {número do jogo e versão da capa: promessa do endereço dela}
const capasJogos = new Map(), capasProntas = new Map();
function capaDoJogo(j) {
  const k = `${j.id}-${j.capa}`;
  if (!capasJogos.has(k)) capasJogos.set(k, !j.capa ? Promise.resolve('')
    : baixar('/api/capa-jogo?id=' + j.id).catch(() => '').then(url => { capasProntas.set(k, url); return url }));
  return capasJogos.get(k);
}

/** A capa, se já chegou. Se não, pede e desenha de novo quando chegar. */
function capaPronta(j) {
  const k = `${j.id}-${j.capa}`;
  if (j.capa && !capasJogos.has(k)) capaDoJogo(j).then(url => url && redesenhar());
  return capasProntas.get(k) || '';
}

/** Jogos da Steam. Lidos de novo a cada vez: a pessoa pode ter acabado de instalar um. */
async function listarJogos() {
  const {jogos, aviso} = await api('/api/jogos', undefined, 20000);
  doc.catalogo.jogos = jogos;
  return aviso;
}

/** Qualquer imagem vira um PNG de 128 pontos, que o celular carrega rápido. Devolve o nome para usar no botão.
    recortar: a imagem enche o quadrado, de cantos redondos, em vez de aparecer inteira. */
async function guardarImagem(url, recortar = false) {
  const i = new Image(), c = el('canvas', {width: 128, height: 128});
  i.src = url;
  try { await i.decode() } catch { throw new Erro('Não consegui abrir esta imagem') }
  const w = i.naturalWidth || 128, h = i.naturalHeight || 128, p = c.getContext('2d');
  const e = 128 / Math[recortar ? 'min' : 'max'](w, h);
  p.imageSmoothingQuality = 'high';
  if (recortar && p.roundRect) {
    p.beginPath();
    p.roundRect(0, 0, 128, 128, 26);
    p.clip();
  }
  p.drawImage(i, (128 - w * e) / 2, (128 - h * e) / 2, w * e, h * e);
  return (await api('/api/icone', {png: c.toDataURL('image/png').split(',')[1]})).icone;
}

async function guardarIconeApp(id) {
  const url = await iconeApp(id);
  if (!url) throw new Erro('Não encontrei o ícone deste aplicativo');
  return guardarImagem(url);
}

async function guardarCapaJogo(id) {
  const j = doc.catalogo.jogos.find(j => j.id === id), url = j && await capaDoJogo(j);
  if (!url) throw new Erro('Este jogo não tem capa');
  return guardarImagem(url, true);
}

/** Aplicativos instalados, buscados uma vez. */
let buscaApps;
const listarApps = () => buscaApps ||= api('/api/apps', undefined, 30000).then(apps => doc.catalogo.apps = apps, e => {
  buscaApps = null;
  throw e;
});

/** Navegadores do PC e os perfis deles. Lidos de novo a cada vez: a pessoa pode ter acabado de criar um perfil. */
const listarNavegadores = async () => doc.catalogo.navegadores = await api('/api/navegadores');

/** Escolha do navegador e, se ele tiver mais de um, do perfil. atual: {id, perfil}. mudou recebe o mesmo, ou null. */
function escolhaDeNavegador(atual, primeira, mudou) {
  const {lista} = doc.catalogo.navegadores, caixa = el('div', {class: 'navegadores'});
  const seletor = (rotulo, opcoes, valor, onchange) => el('select', {'aria-label': rotulo, 'data-nome': 'em' + rotulo,
    onchange: e => onchange(e.target.value)}, ...opcoes.map(([v, t]) => el('option', {value: v, selected: v === valor}, t)));
  function desenhar({id = '', perfil = ''}) {
    const n = lista.find(n => n.id === id), perfis = n?.perfis || [];
    const p = perfis.find(p => p.id === perfil) || perfis.find(p => p.nome.toLowerCase() === perfil.toLowerCase());
    const trocar = (novo, qual) => { desenhar(novo); caixa.children[qual].focus(); mudou(novo.id ? novo : null) };
    caixa.replaceChildren(seletor('Navegador', [['', primeira], ...lista.map(n => [n.id, n.nome]),
      ...(id && !n ? [[id, 'Não está neste PC']] : [])], id, id => trocar({id}, 0)));
    if (perfis.length < 2 && !perfil) return;
    const nomes = perfis.map(p => p.nome);
    caixa.append(seletor('Perfil', [['', 'O navegador decide o perfil'], ...perfis.map(({id, nome}) =>
      [id, nomes.filter(x => x === nome).length > 1 ? `${nome} (${id})` : nome]),
    ...(perfil && !p ? [[perfil, `${perfil} (não existe)`]] : [])], p ? p.id : perfil,
    perfil => trocar({id, ...(perfil && {perfil})}, 1)));
  }
  desenhar(atual || {});
  return caixa;
}

// --- base das janelas ---
/** Abre uma janela e espera. montar(janela, fechar) põe o conteúdo; fechar(valor) entrega a resposta. */
function abrirJanela(titulo, classe, montar) {
  return new Promise(responder => {
    let valor = null;
    const d = el('dialog', {class: classe, 'aria-label': titulo}, el('h2', {}, titulo));
    const antes = document.activeElement;
    d.addEventListener('close', () => { d.remove(); if (antes?.isConnected) antes.focus(); responder(valor) });
    d.addEventListener('cancel', e => gravando && e.preventDefault());
    document.body.append(d);
    montar(d, v => { valor = v; d.close() });
    d.showModal();
  });
}
const rodape = (...partes) => el('footer', {}, ...partes);
const cancelar = fechar => el('button', {onclick: () => fechar(null)}, 'Cancelar');

/** Devolve a chave do botão clicado, ou null. botoes: {chave: texto}; o primeiro é o recomendado. */
const perguntar = (titulo, texto, botoes) => abrirJanela(titulo, 'pergunta', (d, fechar) => d.append(el('p', {}, texto),
  rodape(cancelar(fechar), ...Object.entries(botoes).reverse().map(([k, t], i, todos) =>
    el('button', {class: i === todos.length - 1 ? 'forte' : '', autofocus: i === todos.length - 1, onclick: () => fechar(k)}, t)))));

/** Lista de escolha: guarda um valor em cada linha e pode ter títulos de grupo. */
class Lista {
  constructor(aoEscolher, aoConfirmar = () => {}, classe = '') {
    Object.assign(this, {aoEscolher, valores: new Map(), atual: null});
    this.e = el('div', {class: 'lista ' + classe, role: 'listbox', tabindex: 0});
    this.e.addEventListener('click', ev => this.marcar(ev.target.closest('[role=option]')));
    this.e.addEventListener('dblclick', ev => ev.target.closest('[role=option]') && aoConfirmar());
    this.e.addEventListener('keydown', ev => {
      if (ev.key === 'Enter' && this.atual) { ev.preventDefault(); return aoConfirmar() }
      const linhas = [...this.valores.keys()], i = linhas.indexOf(this.atual), larga = classe === 'galeria';
      const porLinha = larga ? Math.max(1, linhas.filter(l => l.offsetTop === linhas[0].offsetTop).length) : 1;
      const anda = {ArrowDown: porLinha, ArrowUp: -porLinha, ...(larga && {ArrowRight: 1, ArrowLeft: -1})}[ev.key];
      if (!anda || !linhas.length) return;
      ev.preventDefault();
      this.marcar(linhas[i < 0 ? 0 : Math.max(0, Math.min(linhas.length - 1, i + anda))]);
    });
  }

  marcar(linha) {
    if (!linha || !this.valores.has(linha)) return;
    this.atual?.setAttribute('aria-selected', 'false');
    linha.setAttribute('aria-selected', 'true');
    linha.id ||= 'op' + Math.random().toString(36).slice(2);
    this.e.setAttribute('aria-activedescendant', linha.id);
    this.atual = linha;
    linha.scrollIntoView({block: 'nearest'});
    this.aoEscolher(this.valores.get(linha));
  }

  limpar() { this.valores.clear(); this.atual = null; this.e.replaceChildren() }
  titulo(texto) { this.e.append(el('h3', {}, texto)) }
  aviso(texto) { this.e.append(nota(texto)) }

  linha(texto, valor, figura = '', detalhe = '', marcada = false) {
    const l = el('div', {role: 'option', 'aria-selected': 'false', title: detalhe || null}, figura,
      el('span', {}, texto, detalhe && el('small', {}, detalhe)));
    this.valores.set(l, valor);
    this.e.append(l);
    if (marcada) queueMicrotask(() => this.valores.has(l) && this.marcar(l));
    return l;
  }
}

/** Troca a figura da linha por uma imagem do PC quando ela aparecer na tela. */
const figuras = new WeakMap();  // {linha: função que busca a imagem}
const aoAparecer = new IntersectionObserver(vistas => vistas.filter(v => v.isIntersecting).forEach(async v => {
  aoAparecer.unobserve(v.target);
  const url = await figuras.get(v.target)();
  if (url) v.target.firstChild.replaceWith(el('img', {src: url, alt: ''}));
}));
function mostrarFigura(linha, buscar) {
  figuras.set(linha, buscar);
  aoAparecer.observe(linha);
}
const mostrarIconeApp = (linha, app) => app?.icone && mostrarFigura(linha, () => iconeApp(app.id));

/** Categorias à esquerda, opções à direita. mostrar(chave, j) preenche j.lado; j.escolher(valor) marca a escolha.
    confirmar(valor) pode trocar a resposta ou devolver null para continuar escolhendo. */
const escolher = (titulo, categorias, atual, mostrar, {usar = 'Usar', confirmar = v => v} = {}) =>
  abrirJanela(titulo, 'escolha', (d, fechar) => {
    const lado = el('div', {class: 'lado'}), nav = el('nav', {'aria-label': 'Categorias'});
    const j = {lado, valor: null, rodada: 0,
      escolher(v) { j.valor = v; botao.disabled = v === null },
      async confirmar() {
        if (j.valor === null || botao.disabled) return;
        botao.disabled = true;
        try {
          const v = await confirmar(j.valor);
          if (v !== null) return fechar(v);
        } catch (e) { avisar(e.message, true) }
        botao.disabled = false;
      },
      lista: classe => new Lista(j.escolher, j.confirmar, classe),
      /** Entrega o resultado, se a pessoa não mudou de categoria. */
      async buscar(promessa, certo, lista) {
        const {rodada} = j;
        try {
          const r = await promessa;
          if (rodada === j.rodada) certo(r);
        } catch (e) { if (rodada === j.rodada) lista.aviso(e.message) }
      }};
    const botao = el('button', {class: 'forte', disabled: true, onclick: () => j.confirmar()}, usar);
    const trocar = chave => {
      j.rodada++;
      j.escolher(null);
      lado.replaceChildren();
      for (const b of nav.children) b.setAttribute('aria-current', b.dataset.chave === chave);
      mostrar(chave, j);
    };
    nav.append(...categorias.map(([chave, nome, i]) =>
      el('button', {'data-chave': chave, onclick: () => trocar(chave)}, ...comIcone(i, nome))));
    d.append(el('div', {class: 'colunas'}, nav, lado), rodape(cancelar(fechar), botao));
    trocar(categorias.some(c => c[0] === atual) ? atual : categorias[0][0]);
  });

const campoDeBusca = (exemplo, aoMudar) =>
  el('input', {type: 'search', placeholder: exemplo, 'aria-label': exemplo, autofocus: true, oninput: aoMudar});

/** Busca e lista dos aplicativos instalados. valor(app) é o que fica escolhido. */
function listaDeApps(j, valor, atual = null, soComIcone = false) {
  const lista = j.lista(), busca = campoDeBusca('Buscar nos aplicativos instalados', ver);
  let pronta = false;
  function ver() {
    const q = norma(busca.value);
    lista.limpar();
    j.escolher(null);
    const achados = doc.catalogo.apps.filter(a => norma(a.nome + a.detalhe).includes(q) && (a.icone || !soComIcone));
    for (const a of achados) mostrarIconeApp(lista.linha(a.nome, valor(a), simbolo('janelas'), a.detalhe, a.id === atual), a);
    if (!achados.length) lista.aviso(pronta ? 'Nenhum aplicativo com esse nome.' : 'Procurando aplicativos…');
  }
  j.lado.append(busca, lista.e);
  ver();
  j.buscar(listarApps(), () => { pronta = true; ver() }, lista);
  busca.focus();
}

function listaDeJogos(j, atual) {
  const lista = j.lista(), busca = campoDeBusca('Buscar nos jogos instalados', ver);
  let vazio = 'Procurando os jogos…';
  function ver() {
    const q = norma(busca.value), achados = doc.catalogo.jogos.filter(x => norma(x.nome).includes(q));
    lista.limpar();
    j.escolher(null);
    for (const x of achados)
      mostrarFigura(lista.linha(x.nome, abrirJogo(x.id), simbolo('controle'), '', x.id === atual), () => capaDoJogo(x));
    if (!achados.length) lista.aviso(doc.catalogo.jogos.length ? 'Nenhum jogo com esse nome.' : vazio);
  }
  j.lado.append(busca, lista.e);
  ver();
  j.buscar(listarJogos(), aviso => { vazio = aviso; ver() }, lista);
  busca.focus();
}

// --- ação ---
/** b: botão atual ({} se for novo). emSequencia: para dentro de "Várias ações". Devolve {valor, nome}. */
function escolherAcao(b, emSequencia = false) {
  const k = chaveAcao(b), cat = doc.catalogo;
  const categorias = CATEGORIAS.filter(c => !emSequencia || !['painel', 'passos'].includes(c[0]));
  const inicial = daLista(b).categoria || (['saida', 'som_app'].includes(k) ? 'som' : jogoDe(b) ? 'jogo' : k) || 'app';
  const pode = a => emSequencia || mesma(b, a) || !repetida(doc.pagina.botoes, a);
  const figuraSom = s => ladrilhoEl(logoDe(s.nome) || 'nota');

  function prontas(c, j) {
    const lista = j.lista(), opcoes = (emSequencia ? EM_SEQUENCIA : LISTAS)[c].filter(o => pode(o.acao));
    let grupo = '';
    for (const o of opcoes) {
      if (o.grupo !== grupo) lista.titulo(grupo = o.grupo);
      lista.linha(o.nome, o.acao, simbolo(o.icone), '', mesma(b, o.acao));
    }
    j.lado.append(lista.e);
    if (c === 'painel') {
      if (!opcoes.length) lista.aviso('Todos os painéis já estão nesta tela.');
      j.buscar(api('/api/sons'), sons => {
        cat.sons = sons;
        const volumes = sons.map(s => [s, {painel: 'volume', alvo: s.id, nome: s.nome}]).filter(x => pode(x[1]));
        if (volumes.length) lista.titulo('Volume de um programa que está com som agora');
        for (const [s, a] of volumes) lista.linha(s.nome, a, figuraSom(s));
      }, lista);
    } else if (c === 'som') {
      j.buscar(Promise.all([api('/api/sons'), api('/api/saidas')]), ([sons, saidas]) => {
        Object.assign(cat, {sons, saidas});
        if (sons.length) lista.titulo('Programas que estão com som agora');
        for (const s of sons) for (const modo of emSequencia ? ['desligar', 'ligar'] : ['']) {
          const a = {som_app: s.id, programa: s.nome, ...(modo && {modo})};
          lista.linha(cat.descrever(a)[0], a, figuraSom(s), '', mesma(b, a));
        }
        if (saidas.length) lista.titulo('Saídas de som');
        for (const s of saidas)
          lista.linha('Usar saída: ' + s.nome, {saida: s.id}, simbolo('saida'), s.detalhe || '', b.saida === s.id);
      }, lista);
    }
  }

  function campo(j, chave, titulo, exemplo, texto, extra = null) {
    const c = el('input', {value: k === chave && !jogoDe(b) ? b[chave] : '', placeholder: exemplo, spellcheck: 'false', autofocus: true,
      oninput: mudou, onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); j.confirmar() } }});
    function mudou() {
      let v = c.value.trim();
      if (chave === 'navegador' && v && !v.split('/')[0].includes(':')) v = 'https://' + v;
      j.escolher(v || chave === 'navegador' ? {[chave]: v, ...(em && {em})} : null);
    }
    let em = k === chave ? b.em : null;
    j.lado.append(el('label', {}, titulo, c), extra ? extra(v => { c.value = v; mudou() }, () => c.value) : '', nota(texto));
    if (chave === 'navegador') {
      const lugar = el('div', {class: 'onde'}, el('strong', {}, 'Abrir em'), nota('Procurando os navegadores…'));
      j.lado.append(lugar);
      listarNavegadores().then(() => lugar.lastChild.replaceWith(
        escolhaDeNavegador(em, 'O navegador da aba Conexão', novo => { em = novo; mudou() })),
      e => lugar.lastChild.replaceWith(nota(e.message, true)));
    }
    mudou();
    c.focus();
  }

  const outras = {
    tela(j) {
      const lista = j.lista();
      for (const p of doc.cfg.paginas) if (p !== doc.pagina)
        lista.linha(p.nome, {tela: p, ...(b.por_cima && {por_cima: true})}, simbolo(p.pasta ? 'pasta' : 'cena'), p.pasta ? 'Pasta' : 'Tela',
          !!p.id && b.tela === p.id);
      lista.linha('Criar uma pasta nova', {tela: null}, simbolo('pasta'), 'Uma tela escondida, que só abre por este botão');
      if (!emSequencia) lista.linha('Criar botões que abrem por cima', {tela: null, por_cima: true}, simbolo('pasta'),
        'Uma pasta nova que aparece sobre a tela, sem sair dela');
      j.lado.append(lista.e);
    },
    passos(j) {
      j.lado.append(nota('Um botão que faz várias coisas em ordem, com esperas entre elas. Exemplo: abrir o OBS, esperar '
        + '3 segundos, silenciar o Discord e ir para a tela Live. Depois de escolher, monte a lista na lateral.'));
      let passos = [];
      if (k === 'passos') passos = b.passos;
      else if (k && !('painel' in b) && !('obs' in b) && !['mudo', 'microfone'].includes(b.volume)) {
        // A ação que o botão já tinha vira a primeira da lista.
        const a = Object.fromEntries([k, 'modo', 'programa', 'em'].filter(c => c in b).map(c => [c, b[c]]));
        passos = [{...a, nome: cat.descrever(a)[0]}];
      }
      j.escolher({passos});
    },
    jogo: j => listaDeJogos(j, jogoDe(b)),
    app: j => listaDeApps(j, a => ({app: a.id}), k === 'app' ? cat.app(b.app)?.id : null),
    navegador: j => campo(j, 'navegador', 'Endereço do site', 'https://www.exemplo.com',
      'Deixe vazio para abrir só o navegador.'),
    comando: j => campo(j, 'comando', 'Comando', exemploComando(),
      'Roda no computador como se você digitasse no terminal. Só use comandos que você conhece.'),
    abrir: j => campo(j, 'abrir', 'Arquivo ou pasta', '~/Documentos', 'Use ~ para a sua pasta pessoal.', botoesDeArquivo),
    teclas(j) {
      j.lado.append(gravador(b.teclas || '', v => j.escolher(v ? {teclas: v} : null)));
      j.escolher(k === 'teclas' ? {teclas: b.teclas} : null);
    },
  };
  return escolher('Escolher ação', categorias, inicial, (c, j) => c in LISTAS ? prontas(c, j) : outras[c](j), {
    async confirmar(valor) {
      if (!tem(FONTES, valor.obs)) return {valor, nome: ''};
      const igualAntes = mesma(b, valor);
      const r = await escolherFonte(valor.obs, igualAntes ? b.fonte : '', emSequencia ? null : igualAntes ? b.nome || '' : '');
      return r && {valor: {...valor, ...r.fonte}, nome: r.nome};
    }});
}
const exemploComando = () => PC.windows ? 'Ex.: calc' : 'Ex.: kcalc';

// --- fonte do OBS ---
/** Qual microfone, som ou câmera do OBS o botão controla. nome=null: não pergunta o nome do botão.
    Devolve {fonte: {fonte} ou {}, nome}. */
function escolherFonte(tipo, atual = '', nome = '') {
  const [pergunta, , figura, plural] = FONTES[tipo];
  const padrao = LISTAS.obs.find(o => o.acao.obs === tipo).sugestao, sugerir = f => nomeDaFonte({fonte: f}) || padrao;
  return abrirJanela(pergunta, 'media', (d, fechar) => {
    let fonte = {}, proprio = !!nome && ![padrao, atual].includes(nome);
    const usar = () => fechar({fonte, nome: nome === null ? '' : campo.value.trim()});
    // O nome acompanha a fonte enquanto a pessoa não escrever um.
    const campo = el('input', {value: nome || sugerir(atual), maxlength: 60, oninput: () => proprio = !!campo.value.trim()});
    const lista = new Lista(f => {
      fonte = f ? {fonte: f} : {};
      if (!proprio) campo.value = sugerir(f);
    }, usar);
    const aviso = nota('', true), tentar = el('button', {onclick: buscar}, 'Tentar de novo');
    async function buscar() {
      aviso.hidden = !(aviso.textContent = 'Procurando no OBS…');
      tentar.hidden = true;
      lista.limpar();
      let fontes = null, texto = '';
      try { fontes = (await api('/api/fontes-obs', undefined, 15000))[tipo] } catch (e) {
        texto = `${e.message}. As fontes aparecem aqui com o OBS aberto.`;
      }
      const sumiu = atual && !(fontes || []).some(f => f.nome === atual);
      if (fontes && !fontes.length) texto = `O OBS não tem nenhuma fonte deste tipo. Adicione ${plural} no OBS primeiro.`;
      else if (fontes && sumiu) texto = `"${atual}" não está entre ${plural} do OBS. Escolha outra fonte.`;
      aviso.hidden = !(aviso.textContent = texto);
      tentar.hidden = !!fontes;
      for (const f of fontes || []) lista.linha(f.nome, f.nome, simbolo(figura), f.detalhe, f.nome === atual);
      if (sumiu) lista.linha(atual, atual, simbolo(figura), 'Escolhida antes', true);
      lista.linha('Automático', '', simbolo(figura), tipo === 'camera' ? 'Todas as câmeras da cena'
        : 'A primeira que o Deck encontrar', !atual);
    }
    d.append(aviso, tentar, lista.e, nome === null ? '' : el('label', {}, 'Nome no botão', campo),
      rodape(cancelar(fechar), el('button', {class: 'forte', onclick: usar}, 'Usar')));
    buscar();
  });
}

// --- ícone ---
/** Devolve o nome do ícone. */
function escolherIcone(b) {
  const por = (g, nome, texto) => g.linha(texto, () => nome, ladrilhoEl(nome), '', b.icone === nome).title = texto;
  const categorias = [['logos', 'Logos de aplicativos', 'abrir'], ['apps', 'Instalados no PC', 'cena'],
    ['simbolos', 'Símbolos', 'coracao'], ['emojis', 'Emojis', 'nota'], ['imagem', 'Imagem do PC', 'pasta']];
  const partes = {
    logos(j) {
      const g = j.lista('galeria'), fim = nota(''), total = Object.keys(LOGOS).length;
      const busca = campoDeBusca(`Buscar entre ${total} logos`, ver);
      function ver() {
        const q = norma(busca.value);
        let ks = POPULARES.filter(k => tem(LOGOS, k)), fixos = ['vscode'];
        if (q) {
          const nomes = Object.fromEntries(Object.entries(LOGOS).map(([k, v]) => [k, norma(v[0])]));
          const ordem = k => (nomes[k].startsWith(q) ? 0 : 1000) + nomes[k].length;
          ks = Object.keys(nomes).filter(k => nomes[k].includes(q) || k.includes(q)).sort((a, b) => ordem(a) - ordem(b));
          fixos = Object.keys(L).filter(k => norma(nomeIcone(k)).includes(q) && !ks.includes(k));
        }
        g.limpar();
        j.escolher(null);
        for (const k of fixos) por(g, k, nomeIcone(k));
        for (const k of ks.slice(0, 120)) por(g, 'logo:' + k, LOGOS[k][0]);
        fim.textContent = ks.length > 120 ? `Mostrando 120 de ${ks.length}. Escreva mais do nome para filtrar.`
          : !ks.length && !fixos.length ? 'Nenhum logo com esse nome. Veja em Instalados no PC ou use uma imagem.'
            : q ? '' : 'Estes são os mais comuns. Use a busca para ver os outros.';
      }
      j.lado.append(busca, g.e, fim);
      ver();
      busca.focus();
    },
    apps: j => listaDeApps(j, a => () => guardarIconeApp(a.id), null, true),
    simbolos(j) {
      const g = j.lista('galeria');
      for (const k of Object.keys(I)) por(g, k, nomeIcone(k));
      j.lado.append(g.e);
    },
    emojis(j) {
      const g = j.lista('galeria'), rotulo = 'Ou escreva um emoji ou até 3 letras';
      g.e.classList.add('pequena');
      for (const e of EMOJIS) {
        const l = g.linha('', () => e, ladrilhoEl(e), '', b.icone === e);
        l.title = e;
        l.setAttribute('aria-label', e);
      }
      j.lado.append(el('input', {placeholder: rotulo, 'aria-label': rotulo, maxlength: 12, oninput: ev => {
        const t = ev.target.value.trim();
        j.escolher(t && !/^(img|logo):/.test(t) ? () => t : null);
      }}), g.e);
    },
    imagem(j) {
      const ver = el('div', {class: 'amostra-imagem'});
      j.lado.append(el('label', {}, 'Imagem', el('input', {type: 'file', accept: 'image/*', onchange: async ev => {
        const arq = ev.target.files[0];
        j.escolher(null);
        if (!arq) return;
        const url = URL.createObjectURL(arq), i = el('img', {src: url, alt: ''});
        try { await i.decode() } catch { return ver.replaceChildren(nota('Não consegui abrir esta imagem.', true)) }
        ver.replaceChildren(i);
        j.escolher(() => guardarImagem(url));
      }})), nota('Imagens quadradas e com fundo transparente ficam melhores.'), ver);
    },
  };
  return escolher('Escolher ícone', categorias, 'logos', (c, j) => partes[c](j), {usar: 'Usar ícone', confirmar: f => f()});
}

// --- programa que faz o celular abrir uma tela ---
const escolherPrograma = () => escolher('Escolher programa',
  [['usados', 'Usados há pouco', 'janelas'], ['app', 'Todos os instalados', 'abrir']], 'usados', (c, j) => {
    if (c === 'app') return listaDeApps(j, a => a.id);
    const lista = j.lista();
    j.lado.append(lista.e);
    j.buscar(Promise.all([api('/api/janelas'), listarApps().catch(() => [])]), ([idents]) => {
      for (const i of idents) {
        const a = doc.catalogo.app(i);
        mostrarIconeApp(lista.linha(a?.nome || i, i, simbolo('janelas'), a ? i : ''), a);
      }
      if (!idents.length) lista.aviso('Nenhum ainda. Clique na janela do programa que você quer, volte aqui e abra esta '
        + 'lista de novo.' + (PC.windows ? '' : ' Funciona no KDE e no Hyprland.'));
    }, lista);
  });

// --- arquivo ou pasta do PC ---
const botoesDeArquivo = (usar, atual) => el('div', {class: 'linha'}, ...[['Escolher arquivo…', false],
  ['Escolher pasta…', true]].map(([texto, pasta]) => el('button', {onclick: async () => {
  const v = await escolherArquivo(pasta, atual());
  if (v) usar(v);
}}, texto)));

/** O navegador não conta onde os arquivos ficam; por isso quem lista as pastas é o Deck. */
function escolherArquivo(soPasta, inicio) {
  return abrirJanela(soPasta ? 'Escolher pasta' : 'Escolher arquivo', 'media', (d, fechar) => {
    let aqui = '';
    const onde = el('p', {class: 'caminho'}), lista = new Lista(v => usar.disabled = !soPasta && v.pasta, abrir);
    const acima = el('button', {}, 'Pasta de cima'), discos = el('div', {class: 'linha'});
    const usar = el('button', {class: 'forte', onclick: () =>
      fechar(soPasta ? aqui : lista.valores.get(lista.atual).caminho)}, soPasta ? 'Usar esta pasta' : 'Usar arquivo');
    function abrir() {
      const v = lista.valores.get(lista.atual);
      if (v.pasta) ir(v.caminho);
      else fechar(v.caminho);
    }
    async function ir(caminho) {
      let r;
      try { r = await api('/api/pasta?caminho=' + encodeURIComponent(caminho)) } catch (e) { return avisar(e.message, true) }
      aqui = onde.textContent = r.caminho;
      acima.disabled = !r.acima;
      acima.onclick = () => ir(r.acima);
      discos.replaceChildren(...r.discos.map(x => el('button', {onclick: () => ir(x)}, x)));
      lista.limpar();
      usar.disabled = !soPasta;
      for (const i of r.pastas) lista.linha(i.nome, {...i, pasta: true}, simbolo('pasta'));
      if (!soPasta) for (const i of r.arquivos) lista.linha(i.nome, i, simbolo('copiar'));
      if (!lista.valores.size) lista.aviso(soPasta ? 'Nenhuma pasta aqui dentro.' : 'Esta pasta está vazia.');
      lista.e.scrollTop = 0;
    }
    d.append(onde, el('div', {class: 'linha'}, acima, discos), lista.e, nota('Dois cliques abrem uma pasta.'),
      rodape(cancelar(fechar), usar));
    ir(inicio || '');
  });
}

// --- modelo de tela ---
const escolherModelo = modelos => abrirJanela('Nova tela', 'larga', (d, fechar) => {
  const opcoes = [{nome: 'Nova tela', titulo: 'Vazia', texto: 'Comece do zero', botoes: []}, ...modelos];
  d.append(el('div', {class: 'modelos'}, ...opcoes.map(m => el('button', {onclick: () => fechar(m)},
    el('span', {innerHTML: miniatura(m.botoes, doc.catalogo)}), el('strong', {}, m.titulo || m.nome), el('small', {}, m.texto)))),
  rodape(nota('Depois você pode mudar tudo.'), cancelar(fechar)));
});

// --- atalho de teclado: gravado ao vivo ou montado à mão ---
let gravando = false;
function gravador(valor, mudou) {
  let teclas = valor.split('+').map(t => t.trim().toLowerCase()).filter(Boolean), gravou = false;
  const gravar = el('button', {class: 'gravar', 'data-nome': 'gravar', onclick: () => {
    gravando = true;
    gravar.textContent = 'Pressione as teclas…';
    gravar.focus();
  }, onblur: () => { gravando = false; ver() }, onkeydown: e => {
    if (!gravando) return;
    e.preventDefault();
    e.stopPropagation();
    const t = teclaDoCodigo(e.code);
    if (!PC.teclas.includes(t) || MODIFICADORES.includes(t)) return;
    gravando = false;
    gravou = true;
    usar([e.ctrlKey && 'ctrl', e.shiftKey && 'shift', e.altKey && 'alt', e.metaKey && 'super', t].filter(Boolean));
  }, onkeyup: e => {  // soltar o espaço clicaria no botão de novo
    if (gravou) e.preventDefault();
    gravou = false;
  }});
  const mods = Object.fromEntries(MODIFICADORES.map(m => [m, el('button', {onclick: () => {
    mods[m].setAttribute('aria-pressed', mods[m].getAttribute('aria-pressed') !== 'true');
    montar();
  }}, nomeTecla(m))]));
  const tecla = el('select', {'aria-label': 'Tecla', onchange: montar}, el('option', {value: ''}, 'Só modificadores'),
    ...PC.teclas.filter(t => !MODIFICADORES.includes(t)).map(t => el('option', {value: t}, nomeTecla(t))));
  function ver() {
    gravar.textContent = teclas.length ? verTeclas(teclas.join('+')) : 'Clique e pressione as teclas';
    for (const m of MODIFICADORES) mods[m].setAttribute('aria-pressed', teclas.includes(m));
    tecla.value = teclas.find(t => !MODIFICADORES.includes(t)) || '';
  }
  function montar() {
    usar([...MODIFICADORES.filter(m => mods[m].getAttribute('aria-pressed') === 'true'), tecla.value].filter(Boolean));
  }
  function usar(novas) { teclas = novas; ver(); mudou(teclas.join('+')) }
  ver();
  return el('div', {class: 'gravador'}, gravar,
    nota('O navegador ou o sistema podem capturar alguns atalhos antes, como Ctrl + W. Esses, monte aqui:'),
    el('div', {class: 'linha mods'}, ...Object.values(mods)), tecla);
}
