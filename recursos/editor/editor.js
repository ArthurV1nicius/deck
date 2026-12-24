// O editor dos botões: lista de telas, imitação do celular, opções da peça e aba Conexão.
const $ = id => document.getElementById(id);
const doc = new Documento(mudou);
let chave = '', modelos = [], liberarWatts = '', testando = false, pendente = false, volumeVisto = null, passoAtual = -1;

// --- conversa com o Deck ---
async function buscar(url, opcoes = {}, espera = 8000) {
  let r;
  try {
    r = await fetch(url, {...opcoes, headers: {'X-Token': chave}, signal: AbortSignal.timeout(espera)});
  } catch {
    throw new Erro(`O Deck está parado. Abra o Deck ${MENU()} para continuar`);
  }
  if (r.ok) return r;
  const e = new Erro(r.status === 401 && chave ? `A chave do Deck mudou. Abra o Deck ${MENU()}`
    : (await r.json().catch(() => ({}))).erro || 'O Deck não entendeu o pedido');
  e.codigo = r.status;
  throw e;
}
const MENU = () => PC.windows || navigator.userAgent.includes('Windows') ? 'pelo menu Iniciar' : 'pelo menu de aplicativos';
const api = async (url, corpo, espera) =>
  (await buscar(url, corpo && {method: 'POST', body: JSON.stringify(corpo)}, espera)).json();
const baixar = async url => URL.createObjectURL(await (await buscar(url, {}, 20000)).blob());

/** Troca o código do endereço pela chave, que fica só nesta aba. */
async function entrar() {
  const codigo = location.hash.slice(1);
  history.replaceState(null, '', '/');
  try {
    if (codigo) sessionStorage.setItem('chave', (await api('/api/entrar', {codigo})).chave);
    chave = sessionStorage.getItem('chave') || '';
    if (!chave) throw new Erro(`Abra o Deck ${MENU()}. Por segurança, este endereço sozinho não dá acesso aos seus botões.`);
    const [dados, logos] = await Promise.all([api('/api/config', undefined, 20000), buscar('/logos.json', {}, 30000)
      .then(r => r.json())]);
    prepararCatalogo(dados, logos);
    abrir(dados);
  } catch (e) {
    $('entrada').replaceChildren(el('img', {src: '/deck.svg', alt: '', width: 72}), el('p', {role: 'alert'}, e.message),
      sessionStorage.getItem('chave') ? el('button', {class: 'forte', onclick: () => location.reload()}, 'Tentar de novo') : '');
    return;
  }
  $('entrada').hidden = true;
  $('programa').hidden = false;
  buscarSons();
  listarApps().then(refazer, () => {});
  listarNavegadores().then(refazer, () => {});
  listarJogos().then(refazer, () => {});
  vigiar();
  setInterval(vigiar, 4000);
  if (sessionStorage.getItem('atualizado')) avisar('O Deck foi atualizado');
  sessionStorage.removeItem('atualizado');
  procurarVersao().catch(() => {});  // sem internet: pergunta na próxima vez
  setInterval(() => !arrasto && doc.pagina.botoes.some(b => b.painel === 'relogio') && desenharCelular(), 1000);
}

function abrir(dados) {
  ({modelos, liberar_watts: liberarWatts} = dados);
  REGRAS = dados.paineis;
  doc.catalogo.apelidos = dados.apelidos;
  doc.abrir(dados.config, dados.versao);
  refazer();
}

async function buscarSons() {
  try {
    const [saidas, sons] = await Promise.all([api('/api/saidas'), api('/api/sons')]);
    if (igual([saidas, sons], [doc.catalogo.saidas, doc.catalogo.sons])) return;
    Object.assign(doc.catalogo, {saidas, sons});
    refazer();
  } catch { /* sem som no PC: a prévia usa nomes de exemplo */ }
}

/** Mostra se o celular está conectado e traz o que mudou fora desta aba. */
async function vigiar() {
  if (document.hidden) return;
  let estado = 'parado', texto = 'O Deck está parado';
  try {
    const d = await api('/api/celular', undefined, 3000), nome = d.modelo || 'Celular';
    const meio = d.modo === 'usb' ? 'pelo cabo' : 'por Wi-Fi';
    estado = d.aberto ? 'ok' : 'sem';
    texto = d.modo === 'autorizar' ? 'Autorize o PC na tela do celular' : !d.modo ? 'Nenhum celular conectado'
      : d.aberto ? `${nome} conectado ${meio}` : `${nome} ${meio}, com a página fechada`;
    // Um celular acabou de usar o código que está na tela: mostra o próximo e a lista nova.
    if (celularesVistos !== d.celulares && !$('conexao').hidden && !document.querySelector('dialog')) mostrarConexao();
  } catch { /* fica como parado */ }
  if ($('estado').textContent !== texto) $('estado').textContent = texto;
  $('estado').className = estado;
}

document.addEventListener('visibilitychange', async () => {
  if (document.hidden || !chave || doc.sujo || document.querySelector('dialog')) return;
  vigiar();
  try {
    const dados = await api('/api/config');
    if (!doc.sujo && dados.versao !== doc.versao) abrir(dados);
  } catch { /* o aviso do alto já diz que está parado */ }
});
window.addEventListener('beforeunload', e => { if (doc.sujo || gravando) e.preventDefault() });

// --- atualizar a página ---
/** A lateral só é refeita depois do evento que causou a mudança, e nunca enquanto se escreve nela. */
function mudou(completo) {
  topo();
  if (!completo) {
    redesenhar();
    mostrarTelas();
  } else if (!pendente) {
    pendente = true;
    queueMicrotask(() => pendente && refazer());
  }
}

function refazer() {
  pendente = false;
  mostrarTelas();
  mostrarOpcoes();
  desenharCelular();
  topo();
  const b = doc.botao;
  if (b?.painel === 'volume' && b !== volumeVisto) {
    volumeVisto = b;
    buscarSons();
  }
}

let quadroPedido = 0;
function redesenhar() {
  cancelAnimationFrame(quadroPedido);
  quadroPedido = requestAnimationFrame(() => {
    desenharCelular();
    document.querySelectorAll('#opcoes [data-icone]').forEach(e => e.innerHTML = ladrilho(e.dataset.icone));
  });
}

function topo() {
  const {sujo} = doc;
  $('salvar').disabled = !sujo;
  $('salvar').textContent = sujo ? 'Salvar' : 'Salvo';
  $('desfazer').disabled = !doc.historico.length;
  document.title = sujo ? '• Deck' : 'Deck';
}

let relogioAviso;
function avisar(texto, erro = false) {
  const a = $('aviso');
  // Dentro da janela aberta, senão o aviso ficaria atrás dela.
  ([...document.querySelectorAll('dialog[open]')].at(-1) || document.body).append(a);
  a.textContent = texto;
  a.className = erro ? 'erro' : '';
  a.hidden = false;
  clearTimeout(relogioAviso);
  relogioAviso = setTimeout(() => { a.hidden = true; document.body.append(a) }, erro ? 6000 : 2500);
}

/** Faz algo que pode ser recusado; o motivo aparece no aviso. */
function tentar(fazer) {
  try { fazer(); return true } catch (e) {
    if (!(e instanceof Erro)) throw e;
    avisar(e.message, true);
    return false;
  }
}

async function copiar(texto) {
  try { await navigator.clipboard.writeText(texto); avisar('Copiado') } catch { avisar('O navegador não deixou copiar', true) }
}

// --- salvar ---
let salvando = false;
async function salvar(forcar = false) {
  if (salvando || !doc.sujo && !forcar) return;
  salvando = true;
  const enviado = structuredClone(doc.cfg);
  let conflito = false;
  try {
    const r = await api('/api/config', {config: enviado, versao: forcar ? null : doc.versao});
    doc.marcarSalvo(r.versao, enviado);
    topo();
    avisar('Salvo. O celular atualiza em alguns segundos');
  } catch (e) {
    conflito = e.codigo === 409;
    if (!conflito) avisar(e.message, true);
  }
  salvando = false;
  if (!conflito) return;
  const r = await perguntar('Os botões foram mudados fora desta aba', 'Outra aba ou outro programa editou o arquivo depois '
    + 'que você abriu esta página.', {minhas: 'Usar as minhas mudanças', arquivo: 'Carregar o que está no arquivo'});
  if (r === 'minhas') return salvar(true);
  if (r === 'arquivo') try { abrir(await api('/api/config')) } catch (e) { avisar(e.message, true) }
}

// --- arrastar para mudar a ordem ---
/** O navegador pode mandar um clique ao soltar o que foi arrastado. Só esse é ignorado. */
function ignorarClique() {
  const parar = e => e.stopPropagation();
  addEventListener('click', parar, true);
  setTimeout(() => removeEventListener('click', parar, true));
}

/** lista: elemento cujos filhos .item trocam de lugar. aoMover(de, para). */
function ordenavel(lista, aoMover) {
  lista.addEventListener('pointerdown', ev => {
    const item = ev.target.closest('.item'), itens = [...lista.querySelectorAll('.item')], de = itens.indexOf(item);
    if (de < 0 || ev.button) return;
    let para = null;
    const mover = e => {
      if (para === null && Math.abs(e.clientY - ev.clientY) < 6) return;
      item.classList.add('levando');
      const outros = itens.filter(i => i !== item);
      para = outros.filter(i => { const r = i.getBoundingClientRect(); return e.clientY > r.top + r.height / 2 }).length;
      itens.forEach(i => i.classList.remove('antes', 'depois'));
      if (outros.length) (outros[para] || outros.at(-1)).classList.add(outros[para] ? 'antes' : 'depois');
    };
    const fim = e => {
      removeEventListener('pointermove', mover);
      removeEventListener('pointerup', fim);
      removeEventListener('pointercancel', fim);
      itens.forEach(i => i.classList.remove('antes', 'depois', 'levando'));
      if (para === null) return;
      ignorarClique();
      setTimeout(() => e.type === 'pointerup' && para !== de && aoMover(de, para));
    };
    addEventListener('pointermove', mover);
    addEventListener('pointerup', fim);
    addEventListener('pointercancel', fim);
  });
  lista.addEventListener('keydown', ev => {
    const passo = {ArrowUp: -1, ArrowDown: 1}[ev.key], itens = [...lista.querySelectorAll('.item')];
    const i = itens.indexOf(ev.target.closest('.item'));
    if (!passo || i < 0) return;
    ev.preventDefault();
    if (!itens[i + passo]) return;
    if (ev.altKey) aoMover(i, i + passo);
    else itens[i + passo].focus();
  });
}

// --- telas ---
function mostrarTelas() {
  const focada = $('telas').contains(document.activeElement);
  $('telas').replaceChildren(...doc.cfg.paginas.map((p, i) => el('button', {class: 'item', 'data-tela': i,
    'aria-current': i === doc.tela, title: (p.pasta ? 'Pasta: só abre por um botão. ' : '')
      + (p.botoes.length === 1 ? '1 peça' : `${p.botoes.length} peças`),
    onclick: () => doc.selecionar(i)}, ...comIcone(p.pasta ? 'pasta' : 'cena', p.nome || 'Sem nome'))));
  if (focada) $('telas').children[doc.tela].focus();
}
ordenavel($('telas'), (de, para) => doc.moverTela(de, para));

async function novaTela() {
  const m = await escolherModelo(modelos);
  if (!m) return;
  doc.novaTela(m);
  refazer();
  const campo = $('opcoes').querySelector('[data-nome=nomeTela]');
  campo.focus();
  campo.select();
}

// --- a tela do celular ---
let arrasto = null;  // {i, tipo, inicio, quadro, nova, tela, cabe}
const porcento = r => `left:${r.x / LARGURA * 100}%;top:${r.y / ALTURA * 100}%;width:${r.w / LARGURA * 100}%;`
  + `height:${r.h / ALTURA * 100}%`;

/** Troca só o que mudou: um clique dado no meio de um desenho não se perde. */
function trocarFilhos(pai, novos) {
  novos.forEach((novo, i) => {
    const velho = pai.children[i];
    if (!velho) pai.append(novo);
    else if (novo.className === 'quadro') trocarFilhos(velho, [...novo.children]);
    else if (!velho.isEqualNode(novo)) velho.replaceWith(novo);
  });
  while (pai.children.length > novos.length) pai.lastElementChild.remove();
}

function desenharCelular() {
  if (arrasto?.andando) return;
  const {botoes} = doc.pagina, focada = $('celular').contains(document.activeElement) && document.activeElement.dataset;
  numeros.c = 0;
  trocarFilhos($('celular'), Array.from({length: quadros(botoes)}, (_, q) => {
    const vagos = [];
    for (let y = q * LINHAS; y < (q + 1) * LINHAS; y += 2)
      for (let x = 0; x < COLUNAS; x += 2) if (livre(botoes, {x, y})) vagos.push([x, y]);
    return el('div', {class: 'quadro', 'data-quadro': q},
      ...vagos.map(([x, y]) => el('button', {class: 'vago', style: porcento(areaBotao(x, y)), 'data-vago': `${x},${y}`,
        'aria-label': `Adicionar na linha ${y % LINHAS / 2 + 1}, coluna ${x / 2 + 1}`, title: 'Adicionar aqui'}, '+')),
      ...botoes.map((b, i) => [b, i]).filter(([b]) => quadroDe(b) === q).map(([b, i]) => {
        const r = contorno(b), texto = doc.catalogo.descrever(b)[0];
        return el('button', {class: 'peca', style: porcento(r), 'data-peca': i, 'aria-pressed': i === doc.sel, title: texto,
          'aria-label': 'painel' in b || !b.nome ? texto : `${b.nome}: ${texto}`,
          innerHTML: svgSolto(r, desenharPeca(b, doc.catalogo)) + (regra(b) ? '<span class="canto"></span>' : '')});
      }));
  }));
  if (!focada || !focada.vago && document.activeElement.dataset.peca === String(doc.sel)) return;
  const alvo = focada.vago && $('celular').querySelector(`[data-vago="${focada.vago}"]`)
    || $('celular').querySelector(`[data-peca="${doc.sel ?? focada.peca}"]`) || $('celular').querySelector('button');
  alvo?.focus({preventScroll: true});
}

/** Ponto do mouse na escala do desenho, no quadro mais próximo: {q, x, y, escala}. */
function noQuadro(ev) {
  const lista = [...document.querySelectorAll('.quadro')].map(e => e.getBoundingClientRect());
  let q = lista.findIndex(r => ev.clientY < r.bottom + 9);
  if (q < 0) q = lista.length - 1;
  const r = lista[q], escala = r.width / LARGURA;
  return {q, x: (ev.clientX - r.left) / escala, y: (ev.clientY - r.top) / escala, escala};
}

function posicaoNova(ev) {
  const {i, tipo, inicio, folga} = arrasto, b = doc.pagina.botoes[i], d = passoDe(b), [w, h] = tamanho(b), p = noQuadro(ev);
  const perto = (n, min, max) => Math.max(min, Math.min(max, Math.round(n / d) * d));
  if (tipo === 'canto') {
    const [wMin, hMin] = regra(b);
    const dx = (ev.clientX - inicio.clientX) / p.escala / PASSO_X, dy = (ev.clientY - inicio.clientY) / p.escala / PASSO_Y;
    return {...b, w: Math.max(wMin, Math.min(COLUNAS - b.x, w + Math.round(dx / d) * d)),
      h: Math.max(hMin, Math.min(LINHAS - b.y % LINHAS, h + Math.round(dy / d) * d))};
  }
  if (p.x < -30 || p.y < -30 || p.x > LARGURA + 30 || p.y > ALTURA + 30) return null;
  const zero = contorno({...b, x: 0, y: 0});
  return {...b, x: perto((p.x - folga.x - zero.x) / PASSO_X, 0, COLUNAS - w),
    y: p.q * LINHAS + perto((p.y - folga.y - zero.y) / PASSO_Y, 0, LINHAS - h)};
}

function largar() {
  document.querySelectorAll('.fantasma').forEach(e => e.remove());
  document.querySelectorAll('.peca.levando, .item.alvo').forEach(e => e.classList.remove('levando', 'alvo'));
  document.body.classList.remove('arrastando');
  removeEventListener('pointermove', arrastar);
  removeEventListener('pointerup', soltar);
  removeEventListener('pointercancel', largar);
  arrasto = null;
}

function arrastar(ev) {
  const a = arrasto, b = doc.pagina.botoes[a.i];
  if (!a.andando) {
    if (Math.hypot(ev.clientX - a.inicio.clientX, ev.clientY - a.inicio.clientY) < 6) return;
    a.andando = true;
    document.body.classList.add('arrastando');
    if (a.tipo === 'peca') a.e.classList.add('levando');
  }
  const item = a.tipo === 'peca' && document.elementFromPoint(ev.clientX, ev.clientY)?.closest('[data-tela]');
  a.tela = item && +item.dataset.tela !== doc.tela ? +item.dataset.tela : null;
  document.querySelectorAll('[data-tela]').forEach(e => e.classList.toggle('alvo', +e.dataset.tela === a.tela));
  a.nova = a.tela === null ? posicaoNova(ev) : null;
  document.querySelectorAll('.fantasma').forEach(e => e.remove());
  if (!a.nova) return;
  const deu = encaixar(doc.pagina.botoes, b, a.nova);
  document.querySelector(`[data-quadro="${quadroDe(a.nova)}"]`)
    ?.append(el('div', {class: deu ? 'fantasma' : 'fantasma nao', style: porcento(contorno(a.nova))}));
}

function soltar() {
  const {i, andando, nova, tela} = arrasto;
  largar();
  if (!andando) return;
  ignorarClique();
  setTimeout(() => {  // depois do clique que o navegador manda ao soltar
    if (tela !== null) tentar(() => doc.levar(i, tela));
    else if (nova && !igual(nova, doc.pagina.botoes[i])) tentar(() => doc.trocar(i, nova));
    desenharCelular();
  });
}

$('celular').addEventListener('pointerdown', ev => {
  const e = ev.target.closest('.peca');
  if (!e || ev.button || arrasto) return;
  const i = +e.dataset.peca, r = contorno(doc.pagina.botoes[i]), p = noQuadro(ev);
  arrasto = {i, e, tipo: ev.target.closest('.canto') ? 'canto' : 'peca', inicio: ev, folga: {x: p.x - r.x, y: p.y - r.y},
    nova: null, tela: null};
  addEventListener('pointermove', arrastar);
  addEventListener('pointerup', soltar);
  addEventListener('pointercancel', largar);
});

$('celular').addEventListener('click', ev => {
  const e = ev.target.closest('button');
  if (e?.dataset.peca) doc.selecionar(doc.tela, +e.dataset.peca);
  else if (e?.dataset.vago) {
    const [x, y] = e.dataset.vago.split(',').map(Number);
    adicionar({x, y});
  }
});

$('celular').addEventListener('keydown', ev => {
  const b = doc.botao, d = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[ev.key];
  if (['Delete', 'Backspace'].includes(ev.key) && b) doc.remover();
  else if (d && ev.altKey) {
    const nova = b && {...b, x: b.x + d[0] * passoDe(b), y: b.y + d[1] * passoDe(b)};
    if (nova && cabe(nova) && quadroDe(nova) === quadroDe(b)) tentar(() => doc.trocar(doc.sel, nova));
  } else if (d) andar(...d);
  else return;
  ev.preventDefault();  // Alt com seta voltaria a página
});

/** Seleciona a peça mais próxima na direção da seta. */
function andar(dx, dy) {
  const b = doc.botao, {botoes} = doc.pagina, meio = o => [o.x + tamanho(o)[0] / 2, o.y + tamanho(o)[1] / 2];
  if (!b) return botoes.length && doc.selecionar(doc.tela, 0);
  const [x, y] = meio(b);
  const opcoes = botoes.map((o, i) => {
    const [ox, oy] = meio(o), frente = (ox - x) * dx + (oy - y) * dy;
    return [frente > .4 ? frente + 3 * (Math.abs((ox - x) * dy) + Math.abs((oy - y) * dx)) : Infinity, i];
  }).filter(o => o[0] < Infinity).sort((a, b) => a[0] - b[0]);
  if (opcoes.length) doc.selecionar(doc.tela, opcoes[0][1]);
}

// --- ações ---
/** Usa a ação escolhida; por(botão novo) coloca o botão na tela. */
async function porAcao({valor, nome}, b, por) {
  let imagem = '';
  if ('app' in valor) {  // sem logo com o nome do aplicativo, usa o ícone dele
    const s = doc.catalogo.sugestao(valor);
    if (!s.icone && s.app?.icone) imagem = await guardarIconeApp(s.app.id).catch(() => '');
  } else if (jogoDe(valor)) imagem = await guardarCapaJogo(jogoDe(valor)).catch(() => 'steam');
  tentar(() => doc.mudar(() => {
    const a = {...valor};
    if ('tela' in a) a.tela = doc.telaParaAbrir(a.tela);
    const nova = doc.comAcao(b, a, imagem);
    if (nome) nova.nome = nome;
    por(nova);
  }));
}

async function adicionar(onde) {
  const r = await escolherAcao({});
  if (r) porAcao(r, {}, nova => doc.porNova(nova, onde));
}

async function trocarAcao() {
  const b = doc.botao, r = await escolherAcao(b);
  if (r) porAcao(r, b, nova => doc.porNova(nova, b, b));
}

async function trocarIcone() {
  const icone = await escolherIcone(doc.botao);
  if (icone) doc.mudar(() => doc.botao.icone = icone);
}

const esperar = ms => new Promise(r => setTimeout(r, ms));

async function testar() {
  if (testando) return;
  testando = true;
  const b = structuredClone(doc.botao), mostrar = t => {
    const e = $('opcoes').querySelector('[data-nome=testar]');
    if (e) e.textContent = t;
  };
  try {
    // Atalhos e janelas agem na janela em foco: dá tempo de clicar na certa.
    if ([b, ...(b.passos || [])].some(x => 'teclas' in x || 'janela' in x))
      for (let s = 4; s; s--) { mostrar(`Clique na janela: ${s}`); await esperar(1000) }
    const {sequencia} = await api('/api/testar', {botao: b}, 20000);
    while (sequencia) {
      const s = await api('/api/sequencia/' + sequencia);
      if (s.erro) throw new Erro(s.erro);
      if (s.fim) break;
      mostrar(`${s.passo} de ${s.total}`);
      await esperar(300);
    }
    avisar('Botão acionado');
  } catch (e) { avisar(e.message, true) }
  testando = false;
  mostrar('Testar');
}

// --- copiar ---
let copiada = null;  // peça copiada, que vale para qualquer tela até fechar a aba
const nomeDaPeca = b => 'painel' in b ? primeiraMaiuscula(nomePeca(b).split(' ').slice(1).join(' '))
  : b.nome || doc.catalogo.descrever(b)[0];

function copiarPeca() {
  copiada = structuredClone(doc.botao);
  avisar(`${nomeDaPeca(copiada)}: copiado. Abra outra tela e use Ctrl + V ou o botão Colar`);
}
const colarPeca = () => copiada && tentar(() => doc.colar(copiada));
const duplicarPeca = () => doc.botao && tentar(() => doc.colar(doc.botao));

// --- opções da peça ou da tela ---
const grupo = (rotulo, ...partes) => el('div', {class: 'grupo'}, rotulo && el('h3', {}, rotulo), ...partes);
const campoTexto = (nome, rotulo, valor, exemplo, aoMudar, maximo = 2000) => el('label', {class: 'grupo'}, rotulo,
  el('input', {'data-nome': nome, value: valor, placeholder: exemplo, maxlength: maximo, oninput: e => aoMudar(e.target.value)}));
const campoDoBotao = (chave, rotulo, exemplo, maximo) => campoTexto(chave, rotulo, doc.botao[chave] || '', exemplo, v =>
  doc.mudar(() => doc.botao[chave] = chave === 'navegador' ? v.trim() : v, `${chave}${doc.tela}/${doc.sel}`), maximo);
const botaoEscolha = (nome, texto, figura, aoClicar) =>
  el('button', {class: 'escolhido', 'data-nome': nome, title: texto, onclick: aoClicar}, figura, el('span', {}, texto));
const interruptor = (nome, texto, explicacao, ligado, aoMudar, disabled = false) => el('div', {class: 'grupo'},
  el('label', {class: 'chave'}, el('input', {type: 'checkbox', 'data-nome': nome, checked: ligado, disabled,
    onchange: e => aoMudar(e.target.checked)}), texto), explicacao && nota(explicacao));
const lista = (nome, rotulo, opcoes, atual, aoMudar) => el('label', {class: 'grupo'}, rotulo, el('select', {'data-nome': nome,
  onchange: e => aoMudar(e.target.value)}, ...opcoes.map(([v, t]) => el('option', {value: v, selected: v === atual}, t))));
const botaoRemover = () => el('button', {'data-nome': 'remover', onclick: () => doc.remover()}, 'Remover');
const botaoCopiar = () => el('button', {'data-nome': 'copiar', title: 'Ctrl + C', onclick: copiarPeca}, 'Copiar');

function mostrarOpcoes() {
  const o = $('opcoes'), rolagem = o.scrollTop, focado = o.contains(document.activeElement) && document.activeElement.dataset.nome;
  const b = doc.botao;
  o.replaceChildren(...(b ? regra(b) ? opcoesPainel(b) : opcoesBotao(b) : opcoesTela()).filter(Boolean));
  if (focado) o.querySelector(`[data-nome="${focado}"]`)?.focus({preventScroll: true});
  o.scrollTop = rolagem;
}

function opcoesTela() {
  const p = doc.pagina, programas = p.programas || [], cat = doc.catalogo;
  const mudarProgramas = l => doc.mudar(() => { if (l.length) p.programas = l; else delete p.programas });
  return [el('h2', {}, 'Tela'),
    campoTexto('nomeTela', 'Nome', p.nome, 'Nome da tela', v => doc.renomearTela(v), 40),
    interruptor('pasta', 'Usar como pasta', 'Sai do deslizar e só abre por um botão.', !!p.pasta, v =>
      doc.mudar(() => { if (v) doc.pagina.pasta = true; else delete doc.pagina.pasta }), !doc.podeSair(p)),
    p.pasta && !doc.abrem(p.id) && !programas.length
      && nota('Nenhum botão abre esta pasta ainda. Em outra tela, clique em + e escolha Abrir tela ou pasta.', true),
    grupo('Abrir esta tela quando eu usar', ...programas.map(x => el('div', {class: 'programa'},
      el('span', {}, cat.nomePrograma(x)), el('button', {'aria-label': `Remover ${cat.nomePrograma(x)}`, title: 'Remover',
        onclick: () => mudarProgramas(programas.filter(y => y !== x))}, '×'))),
    el('button', {'data-nome': 'addPrograma', onclick: async () => {
      const v = await escolherPrograma();
      if (v && !programas.includes(v)) mudarProgramas([...programas, v]);
    }}, 'Adicionar programa'),
    nota('O celular troca para esta tela sozinho quando a janela do programa vem para a frente, e volta para a de antes '
      + 'quando você sai do programa.')),
    nota('Arraste as telas na lista para mudar a ordem em que aparecem no celular.'),
    copiada && grupo('Peça copiada', el('button', {'data-nome': 'colar', title: 'Ctrl + V', onclick: colarPeca},
      `Colar ${nomeDaPeca(copiada)}`)),
    el('div', {class: 'fim'}, el('button', {'data-nome': 'duplicarTela', onclick: () => doc.duplicarTela()}, 'Duplicar tela'), el('button', {'data-nome': 'apagarTela',
      disabled: doc.cfg.paginas.length < 2 || !doc.podeSair(p), onclick: apagarTela}, 'Apagar tela'))];
}

async function apagarTela() {
  const p = doc.pagina, extra = doc.abrem(p.id) ? ', e o que abre esta tela nas outras sai junto' : '';
  if (await perguntar(`Apagar a tela ${p.nome}?`, `Os botões dela também serão apagados${extra}. Você pode usar Desfazer.`,
    {sim: 'Apagar tela'})) doc.apagarTela();
}

function opcoesPainel(b) {
  const k = b.painel, minimo = regra(b), cat = doc.catalogo;
  const semRepetir = (nova, nome) => {
    if (doc.pagina.botoes.some(o => o !== b && regra(o) && mesma(o, nova))) {
      avisar(`Esta tela já tem ${nome} assim`, true);
      return mostrarOpcoes();
    }
    doc.mudar(() => doc.pagina.botoes[doc.sel] = nova);
  };
  const extras = {
    volume() {
      const sons = [...cat.sons];
      if (b.alvo && !sons.some(s => s.id === b.alvo)) sons.push({id: b.alvo, nome: b.nome || b.alvo});
      return [lista('alvo', 'Controlar', [['', 'Volume geral'], ...sons.map(s => [s.id, s.nome])], b.alvo || '', alvo =>
        semRepetir({...sem(b, 'nome'), alvo, ...(alvo && {nome: sons.find(s => s.id === alvo).nome})}, 'um volume'))];
    },
    relogio() {
      const parte = chave => v => doc.mudar(() => { if (v) delete doc.botao[chave]; else doc.botao[chave] = false });
      return [lista('estilo', 'Estilo', [['digital', 'Digital'], ['ponteiro', 'Ponteiro']], b.estilo || 'digital',
        estilo => semRepetir({...b, estilo}, 'um relógio')),
      interruptor('segundos', 'Mostrar os segundos', '', b.segundos !== false, parte('segundos')),
      interruptor('data', 'Mostrar a data', 'Aparece quando há altura para ela.', b.data !== false, parte('data'))];
    },
    clima: () => opcoesCidade(b),
    cpu: () => liberarWatts ? [grupo('', nota('Para mostrar também o consumo em watts, rode este comando no terminal. Ele '
      + 'pede sua senha uma vez:'), el('code', {}, liberarWatts), el('button', {onclick: () => copiar(liberarWatts)},
      'Copiar comando'))] : [],
  };
  const medidas = [['Largura', 'w', COLUNAS - b.x, minimo[0], COLUNAS], ['Altura', 'h', LINHAS - b.y % LINHAS, minimo[1], LINHAS]];
  const nome = k ? nomeDaPeca(b) : 'Lista de cenas';
  return [el('h2', {}, nome), ...(tem(extras, k) ? extras[k]() : []),
    el('div', {class: 'medidas'}, ...medidas.map(([rotulo, c, limite, menor, total]) => el('label', {class: 'grupo'}, rotulo,
      el('span', {class: 'linha'}, el('input', {type: 'number', 'data-nome': c, min: menor, max: limite, step: passoDe(b),
        value: b[c], onchange: e => {
          let v = Math.max(menor, Math.min(limite, Math.round(+e.target.value) || menor));
          v -= (v - menor) % passoDe(b);
          if (v === b[c] || !tentar(() => doc.trocar(doc.sel, {...b, [c]: v}))) mostrarOpcoes();
        }}), `de ${total}`)))),
    NOTAS[k || 'cenas'] && nota(NOTAS[k || 'cenas']), el('div', {class: 'fim'}, botaoCopiar(), botaoRemover())];
}

function opcoesCidade(b) {
  const aviso = nota(''), achadas = new Lista(cidade => doc.mudar(() => doc.botao.cidade = cidade));
  achadas.e.hidden = aviso.hidden = true;
  const busca = el('input', {'data-nome': 'cidade', placeholder: 'Nome da cidade', 'aria-label': 'Nome da cidade',
    onkeydown: e => e.key === 'Enter' && procurar()});
  async function procurar() {
    const q = busca.value.trim();
    if (q.length < 2) return;
    aviso.hidden = !(aviso.textContent = 'Procurando…');
    try {
      const cidades = await api('/api/cidades?q=' + encodeURIComponent(q), undefined, 20000);
      achadas.limpar();
      for (const c of cidades) achadas.linha(c.nome, c);
      achadas.e.hidden = !cidades.length;
      aviso.hidden = !(aviso.textContent = cidades.length ? '' : 'Nenhuma cidade com esse nome.');
    } catch (e) { aviso.textContent = e.message }
  }
  return [grupo('Cidade', b.cidade ? el('p', {}, b.cidade.nome) : nota('Escolha a cidade para o clima aparecer.', true),
    el('div', {class: 'linha cheia'}, busca, el('button', {onclick: procurar}, 'Buscar')), aviso, achadas.e,
    nota('Previsão do Open-Meteo.com. O serviço recebe a localização da cidade escolhida, não a do seu celular.'))];
}

function opcoesBotao(b) {
  const k = chaveAcao(b), [texto, figura] = doc.catalogo.descrever(b), pronta = daLista(b).opcao, passos = b.passos || [];
  const live = passos.some(x => x.obs === 'live'), fonte = tem(FONTES, b.obs) && FONTES[b.obs];
  const soCelular = k === 'tela' || [b, ...passos].some(x => ['live', 'gravar'].includes(x.obs));
  const modo = nome => v => doc.mudar(() => {
    const x = doc.botao;
    delete x.segurar;
    delete x.repetir;
    if (v) x[nome] = true;
  });
  const campos = {navegador: ['Endereço do site', 'https://'], abrir: ['Arquivo ou pasta', '~/Documentos'],
    comando: ['Comando', exemploComando()]};
  return [el('h2', {}, 'Botão'), campoDoBotao('nome', 'Nome', 'Sem nome', 60),
    grupo('Ícone', botaoEscolha('trocarIcone', b.icone ? nomeIcone(b.icone) : 'Sem ícone',
      b.icone && el('span', {class: 'ladrilho', 'data-icone': b.icone, innerHTML: ladrilho(b.icone)}), trocarIcone)),
    grupo('Cor', opcoesCor(b)),
    grupo('Ação', botaoEscolha('trocarAcao', texto, simbolo(figura), trocarAcao)),
    fonte && grupo(`${fonte[1]} no OBS`, botaoEscolha('trocarFonte', b.fonte || 'Automático', simbolo(fonte[2]), trocarFonte),
      !b.fonte && nota(b.obs === 'camera' ? 'Mostra e esconde todas as câmeras da cena. Clique para escolher uma.'
        : 'Usa a primeira que o Deck encontrar no OBS. Clique para escolher.')),
    !pronta && !jogoDe(b) && tem(campos, k) && campoDoBotao(k, ...campos[k]),
    !pronta && k === 'navegador' && nota('Vazio abre só o navegador.'),
    k === 'navegador' && doc.catalogo.navegadores.lista.length > 0 && grupo('Abrir em',
      escolhaDeNavegador(b.em, 'O navegador da aba Conexão', em => doc.mudar(() => {
        doc.pagina.botoes[doc.sel] = doc.comAcao(b, {navegador: b.navegador, ...(b.segurar && {segurar: true}), ...(em && {em})});
      }))),
    !pronta && k === 'teclas' && grupo('Atalho', gravador(b.teclas, v => v && doc.mudar(() => doc.botao.teclas = v))),
    k === 'passos' && opcoesPassos(b),
    k === 'tela' && interruptor('porCima', 'Abrir por cima desta tela', 'Os botões aparecem em um cartão, sem sair da tela. '
      + 'Tocar fora dele fecha.', !!b.por_cima, v => doc.mudar(() => {
      if (v) doc.botao.por_cima = true; else delete doc.botao.por_cima;
    })),
    k === 'tela' && el('button', {'data-nome': 'irTela', disabled: !doc.cfg.paginas.some(p => p.id === b.tela),
      onclick: () => doc.selecionar(doc.cfg.paginas.findIndex(p => p.id === b.tela))}, 'Editar os botões que ele abre'),
    interruptor('segurar', 'Segurar para acionar', live ? 'Sempre ligado quando mexe na live.'
      : 'Exige 1 segundo, evita toque sem querer.', !!b.segurar || live, modo('segurar'), live),
    ['volume', 'spotify', 'teclas'].includes(k)
      && interruptor('repetir', 'Repetir enquanto segura', 'Bom para volume e setas.', !!b.repetir, modo('repetir')),
    el('div', {class: 'fim'},
      el('button', {'data-nome': 'duplicar', title: 'Ctrl + D', onclick: duplicarPeca}, 'Duplicar'), botaoCopiar(),
      el('button', {'data-nome': 'testar', onclick: testar,
      disabled: soCelular || !k || k === 'passos' && !passos.length,
      title: !soCelular ? null : k === 'tela' ? 'Só pelo celular' : 'Só pelo celular, para não transmitir nem gravar sem querer'},
    'Testar'), botaoRemover())];
}

function opcoesCor(b) {
  const atual = b.cor || '', propria = atual && !CORES_BOTAO.some(c => c[0] === atual);
  const usar = cor => doc.mudar(() => { if (cor) doc.botao.cor = cor; else delete doc.botao.cor });
  return el('div', {class: 'cores'}, ...CORES_BOTAO.map(([cor, nome], i) => el('button', {title: nome, 'aria-label': nome,
    'aria-pressed': atual === cor, 'data-nome': 'cor' + i, style: `background:${cor || FUNDO_BOTAO}`, onclick: () => usar(cor)})),
  el('input', {type: 'color', title: 'Outra cor', 'aria-label': 'Outra cor', 'data-nome': 'outraCor', class: propria ? 'marcada' : 'livre',
    value: corValida(atual) || '#3b414c', onchange: e => usar(e.target.value)}));
}

async function trocarFonte() {
  const b = doc.botao, r = await escolherFonte(b.obs, b.fonte || '', b.nome || '');
  if (r) doc.mudar(() => {
    const x = doc.botao;
    delete x.fonte;
    Object.assign(x, r.fonte, r.nome && {nome: r.nome});
  });
}

/** Lista de ações de um botão, na ordem em que o PC faz. */
function opcoesPassos(b) {
  const {passos} = b, cat = doc.catalogo, atual = passos[passoAtual], cheia = passos.length >= 20;
  const mudar = (fazer, escolhido) => {
    passoAtual = escolhido;
    doc.mudar(() => {
      const x = doc.botao, novos = structuredClone(passos);
      fazer(novos);
      x.passos = novos;
      if (novos.some(a => a.obs === 'live')) { x.segurar = true; delete x.repetir }
    });
  };
  const linhas = el('div', {class: 'passos'}, ...passos.map((x, i) => {
    const [texto, figura] = 'espera' in x ? [`Esperar ${String(x.espera).replace('.', ',')} s`, 'espera'] : cat.descrever(x);
    return el('button', {class: 'item', 'aria-pressed': i === passoAtual, 'data-nome': 'passo' + i, ondblclick: editar,
      onclick: () => { passoAtual = i; mostrarOpcoes() }}, ...comIcone(figura || 'raio', texto));
  }));
  ordenavel(linhas, (de, para) => mudar(n => n.splice(para, 0, ...n.splice(de, 1)), para));
  async function editar() {
    const i = passoAtual, x = passos[i];
    if (!tem(FONTES, x?.obs)) return;
    const r = await escolherFonte(x.obs, x.fonte || '', null), novo = r && {...sem(x, 'fonte', 'nome'), ...r.fonte};
    if (novo) mudar(n => n[i] = {...novo, nome: cat.descrever(novo)[0]}, i);
  }
  async function adicionar() {
    const r = await escolherAcao({}, true);
    if (r) mudar(n => {
      const a = sem(r.valor, 'repetir', 'segurar');
      if ('tela' in a) a.tela = doc.telaParaAbrir(a.tela);
      n.push({...a, nome: cat.descrever(a)[0]});
    }, passos.length);
  }
  return grupo('Ações, na ordem', passos.length ? linhas : nota('Adicione pelo menos uma ação.'),
    atual && el('div', {class: 'linha'}, 'espera' in atual && el('label', {class: 'segundos'}, 'Segundos', el('input', {
      type: 'number', min: .1, max: 60, step: .1, value: atual.espera, 'data-nome': 'segundos', onchange: e => {
        const v = Math.max(.1, Math.min(60, Math.round(+e.target.value * 10) / 10 || .1));
        mudar(n => n[passoAtual] = {espera: v}, passoAtual);
      }})),
    tem(FONTES, atual.obs) && el('button', {'data-nome': 'editarPasso', onclick: editar}, 'Escolher fonte'),
    el('button', {'data-nome': 'tirarPasso', onclick: () => { const i = passoAtual; mudar(n => n.splice(i, 1), -1) }},
      'Remover esta ação')),
    el('div', {class: 'linha'}, el('button', {'data-nome': 'addPasso', disabled: cheia, onclick: adicionar}, 'Adicionar ação'),
      el('button', {'data-nome': 'addEspera', disabled: cheia, onclick: () => mudar(n => n.push({espera: 2}), passos.length)},
        'Adicionar espera')),
    passos.length > 0 && nota((passos.length > 1 ? 'Arraste para mudar a ordem. ' : '')
      + 'Se uma ação falhar, as próximas não são feitas. Ações do OBS esperam ele terminar de abrir.'));
}

// --- conexão ---
let celularesVistos = null;  // muda quando um celular entra ou sai

/** Quando o celular foi usado: agora, a hora de hoje ou o dia. */
function quando(segundos) {
  const d = new Date(segundos * 1000), hoje = new Date();
  if (hoje - d < 60000) return 'em uso agora';
  return d.toDateString() === hoje.toDateString()
    ? 'usado hoje às ' + d.toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'})
    : 'usado em ' + d.toLocaleDateString('pt-BR', {day: 'numeric', month: 'long', ...(d.getFullYear() !== hoje.getFullYear()
      && {year: 'numeric'})});
}

// --- versão ---
let versao = {}, procurando = false;

const dia = data => new Date(data).toLocaleDateString('pt-BR', {day: 'numeric', month: 'long', year: 'numeric'});

/** Pergunta ao GitHub se há versão nova. Sem agora, só se o aviso estiver ligado e já fizer algumas horas. */
async function procurarVersao(agora = false) {
  versao = await api('/api/procurar-versao', {agora}, 60000);
  mostrarVersao();
}

function mostrarVersao() {
  const {nova, avisar: ligado, falhou, teste} = versao;
  // Quem testa uma versão fora da main, ou já viu a nova não abrir, não é chamado de novo: só vê na aba Conexão.
  $('nova-versao').hidden = !nova || !ligado || teste || falhou === nova.para;
  $('versao')?.replaceChildren(...secaoVersao());
}

function secaoVersao() {
  const {nova, vista, falhou, motivo, teste, data} = versao;
  const estado = procurando ? 'Procurando…' : nova ? falhou === nova.para
    ? `A última tentativa de atualizar não deu certo, e o Deck ficou como estava. ${motivo}` : teste
      ? 'Esta é uma versão de teste. Atualizar troca pela versão da main.' : nova.data ? `Há uma versão nova, de ${dia(nova.data)}.`
        : 'Há uma versão nova.' : teste ? 'Esta é uma versão de teste, mais nova que a da main.' : vista ? 'É a mais nova.' : '';
  return [el('h2', {}, 'Versão do Deck'), el('p', {}, data ? `Instalada: ${dia(data)}. ` : 'Não sei qual versão está instalada. ',
    estado), el('div', {class: 'linha'}, nova && el('button', {class: 'forte', onclick: atualizarDeck}, 'Atualizar…'),
    el('button', {disabled: procurando, onclick: async () => {
      procurando = true;
      mostrarVersao();
      try { await procurarVersao(true) } catch (e) { avisar(e.message, true) }
      procurando = false;
      mostrarVersao();
    }}, 'Procurar agora')),
  interruptor('avisarVersao', 'Avisar quando houver versão nova', 'Ao abrir o editor, o Deck pergunta ao GitHub.', versao.avisar,
    async ligar => {
      try { versao = await api('/api/avisar-versao', {ligar}) } catch (e) { avisar(e.message, true) }
      mostrarVersao();
    })];
}

async function atualizarDeck() {
  if (doc.sujo) return avisar('Salve as mudanças antes de atualizar', true);
  const {para, mudancas} = versao.nova, mostra = mudancas.slice(0, 8);
  if (!await abrirJanela('Atualizar o Deck?', 'pergunta', (d, fechar) => d.append(
    ...mostra.length ? [el('p', {}, 'O que muda:'), el('ul', {class: 'mudancas'}, ...mostra.map(m => el('li', {}, m)),
      mudancas.length > 8 && el('li', {}, `e mais ${mudancas.length - 8}`))] : [],
    nota('O celular fica sem os botões por alguns segundos e volta sozinho. As suas telas não mudam.'),
    rodape(cancelar(fechar), el('button', {class: 'forte', autofocus: true, onclick: () => fechar(true)}, 'Atualizar'))))) return;
  const dizer = (...partes) => $('entrada').replaceChildren(...partes);
  $('programa').hidden = true;
  $('entrada').hidden = false;
  dizer(el('p', {role: 'status'}, 'Baixando a versão nova…'));
  const voltar = texto => { $('programa').hidden = false; $('entrada').hidden = true; avisar(texto, true) };
  try { await api('/api/atualizar', {para}, 180000) } catch (e) { return voltar(e.message) }
  dizer(el('p', {role: 'status'}, 'Reiniciando o Deck…'));
  for (const fim = Date.now() + 100000; Date.now() < fim;) {
    await new Promise(r => setTimeout(r, 700));
    let d;
    try { d = await api('/api/versao', undefined, 3000) } catch (e) {
      if (e.codigo !== 404) continue;
      d = {versao: para};  // uma versão de antes de existir a atualização
    }
    if (d.versao === para) {
      sessionStorage.setItem('atualizado', 1);
      return location.reload();
    }
    if (d.falhou === para) {
      versao = {...versao, ...d, nova: versao.nova};
      mostrarVersao();
      return voltar(`O Deck voltou para a versão anterior. ${d.motivo}`);
    }
  }
  dizer(el('p', {role: 'alert'}, `O Deck não respondeu depois de atualizar. Abra o Deck ${MENU()}.`));
}

const celularConectado = c => el('li', {}, el('div', {}, el('strong', {}, c.nome),
  nota(`${c.meio === 'usb' ? 'Pelo cabo' : 'Por Wi-Fi'}, ${quando(c.visto)}`)), el('span'),
el('button', {'aria-label': `Remover ${c.nome}`, onclick: () => removerCelular(c)}, 'Remover'));

async function removerCelular(c) {
  if (!await perguntar(`Remover ${c.nome}?`, 'Ele deixa de acionar os botões na hora. Para voltar, precisa ler um código novo. '
    + 'Os outros celulares da lista continuam funcionando.', {sim: 'Remover'})) return;
  try { await api('/api/remover-celular', {id: c.id}); avisar(`${c.nome} foi removido`) } catch (e) { avisar(e.message, true) }
  mostrarConexao();
}

const qrCode = (svg, lado) => el('img', {src: 'data:image/svg+xml,' + encodeURIComponent(svg), alt: 'Código QR', width: lado,
  height: lado, class: 'qr'});

async function mostrarConexao() {
  const c = $('conexao');
  if (!c.children.length) c.append(el('p', {class: 'espera'}, 'Verificando…'));
  let d, cel;
  try { [d, cel] = await Promise.all([api('/api/situacao', undefined, 20000), api('/api/celular'),
    listarNavegadores()]) } catch (e) {
    return c.replaceChildren(el('p', {class: 'espera'}, e.message),
      el('p', {class: 'espera'}, el('button', {onclick: mostrarConexao}, 'Tentar de novo')));
  }
  celularesVistos = cel.celulares;
  const [titulo, texto] = {usb: [`${cel.modelo} conectado`, cel.aberto ? 'O Deck está aberto no celular.'
    : 'O Deck não está aberto no celular.'],
  autorizar: ['Falta autorizar', 'Desbloqueie o celular e toque em Permitir depuração USB.']}[cel.modo]
    || ['Nenhum celular no cabo', 'Ligue a Depuração USB no celular e use um cabo que transfira arquivos.'];
  const verificar = el('button', {onclick: () => {
    verificar.disabled = true;
    verificar.textContent = 'Verificando…';
    mostrarConexao();
  }}, 'Verificar de novo');
  c.replaceChildren(el('div', {class: 'conexoes'},
    el('section', {}, el('h2', {}, 'Wi-Fi'), ...conexaoWifi(d)),
    el('section', {}, el('h2', {}, 'Cabo USB'), el('p', {}, el('strong', {}, titulo)), el('p', {}, texto),
      nota('É a conexão mais estável, e a tela do celular fica acesa.')),
    el('section', {class: 'itens', id: 'celulares'}, el('h2', {}, 'Celulares conectados'), d.celulares.length
      ? el('ul', {}, ...d.celulares.map(celularConectado)) : nota('Nenhum ainda. Leia o código do Wi-Fi ou ligue o cabo.'),
    d.celulares.length > 0 && nota('O mesmo celular aparece duas vezes se for usado pelo cabo e pelo Wi-Fi.')),
    el('section', {class: 'itens'}, el('h2', {}, 'O que o Deck usa'), el('ul', {}, ...d.itens.map(itemUsado)),
      verificar),
    el('section', {class: 'itens', id: 'versao'}, ...secaoVersao()),
    el('section', {class: 'itens'}, el('h2', {}, 'Neste PC'),
      d.inicio !== null && interruptor('inicio', 'Ligar o Deck junto com o PC', '', d.inicio, mudarInicio),
      el('p', {}, el('button', {onclick: desligar}, 'Desligar o Deck')),
      nota(`O celular fica sem os botões até você abrir o Deck ${MENU()}.`))));
}

function conexaoWifi(d) {
  if (!d.link) return [el('p', {class: 'nota'}, 'Desligado: o Deck está no modo só cabo USB. Para ligar, rode o instalar.sh sem a opção ',
    el('span', {class: 'junto'}, '--usb.'))];
  const cert = d.certificado;
  return [el('div', {class: 'wifi'}, el('div', {},
    el('p', {}, 'Leia o código com a câmera do celular. Os dois precisam estar na mesma rede.'),
    nota('Vale para um celular só; depois de usado, aparece outro. Não o compartilhe: ele dá acesso aos botões.'),
    PC.windows && nota('Se a página não abrir no celular, permita o Python no Firewall do Windows.'),
    nota(cert ? 'Se o celular avisar que a conexão não é particular, toque em Avançado e em Ir para o site. É normal: o '
      + 'certificado foi criado por este PC.' : 'Sem https a conexão não é criptografada e a tela do celular pode apagar. '
      + 'Instale o openssl no PC e reinicie o Deck.'),
    el('div', {class: 'linha'}, el('button', {onclick: () => copiar(d.link)}, 'Copiar endereço'),
      cert && el('button', {onclick: () => mostrarCertificado(cert)}, 'Tirar o aviso…'))),
  d.qr ? qrCode(d.qr, 200) : nota('Para ver o código QR aqui, instale o qrencode. O comando está abaixo, em O que o Deck usa.'))];
}

const mostrarCertificado = cert => abrirJanela('Tirar o aviso do navegador', 'pergunta', (d, fechar) => d.append(
  el('p', {}, 'Leia este código com a câmera do celular. A página que abre tem o certificado deste PC e os passos para '
    + 'instalar. É só uma vez em cada celular.'),
  cert.qr ? qrCode(cert.qr, 240) : el('code', {}, cert.link),
  nota('Se aparecer o aviso, toque em Avançado e em Ir para o site. O certificado só vale para endereços da sua rede '
    + 'local. Instale apenas em celulares seus.'),
  rodape(el('button', {onclick: () => fechar(null)}, 'Fechar'))));

function itemUsado(i) {
  const [classe, estado] = i.ok ? ['ok', 'Pronto'] : i.ok === null ? ['sem', 'Opcional'] : ['falta', 'Precisa de atenção'];
  let extra = '';
  if (i.comando) extra = el('button', {onclick: () => copiar(i.comando)}, 'Copiar comando');
  else if (i.resolver) extra = el('button', {onclick: async e => {
    e.target.disabled = true;
    e.target.textContent = 'Aguarde…';
    try { await api('/api/resolver', {qual: i.resolver}, 180000); avisar('Pronto') } catch (x) { avisar(x.message, true) }
    mostrarConexao();
  }}, i.botao || 'Ligar serviço');
  else if (i.nome === 'Navegador') {
    const {padrao, atual} = doc.catalogo.navegadores;
    // Sem escolha feita aqui, vale o que o Deck está usando: pode ser o Brave, de uma versão anterior.
    extra = escolhaDeNavegador(doc.cfg.navegador || ('perfil_brave' in doc.cfg ? atual : null),
      'Padrão do sistema' + (padrao.nome && ` (${padrao.nome})`), novo => {
        doc.usarNavegador(novo);
        avisar('Clique em Salvar para usar este navegador');
      });
  }
  return el('li', {}, el('div', {}, el('strong', {}, i.nome), nota(i.detalhe + (i.comando ? ': ' + i.comando : ''))),
    el('span', {class: 'situacao ' + classe}, estado), extra);
}

async function mudarInicio(ligar) {
  try { avisar((await api('/api/inicio', {ligar}, 15000)).ligado ? 'O Deck vai ligar junto com o PC' : 'O Deck não liga mais sozinho') }
  catch (e) { avisar(e.message, true); mostrarConexao() }
}

async function desligar() {
  if (doc.sujo) return avisar('Salve as mudanças antes de desligar', true);
  if (!await perguntar('Desligar o Deck?', `O celular fica sem os botões até você abrir o Deck ${MENU()}.`, {sim: 'Desligar'})) return;
  try { await api('/api/encerrar', {x: 1}) } catch (e) { return avisar(e.message, true) }
  $('programa').hidden = true;
  $('entrada').hidden = false;
  $('entrada').replaceChildren(el('p', {},
    `O Deck foi desligado. Para ligar de novo, abra o Deck ${MENU()}. Pode fechar esta aba.`));
}

// --- abas e atalhos ---
function mostrarAba(nome) {
  for (const n of ['botoes', 'conexao']) {
    $(n).hidden = n !== nome;
    $('aba-' + n).setAttribute('aria-selected', n === nome);
  }
  if (nome === 'conexao') mostrarConexao();
}
$('aba-botoes').onclick = () => mostrarAba('botoes');
$('aba-conexao').onclick = () => mostrarAba('conexao');
$('salvar').onclick = () => salvar();
$('desfazer').onclick = () => doc.desfazer();
$('nova-tela').onclick = novaTela;
$('exportar').onclick = exportar;
$('importar').onclick = importar;
$('nova-versao').onclick = () => atualizarDeck();
addEventListener('keydown', ev => {
  if (ev.key === 'Escape' && arrasto) return largar();
  if (!(ev.ctrlKey || ev.metaKey) || ev.shiftKey || ev.altKey || document.querySelector('dialog')) return;
  const tecla = ev.key.toLowerCase();
  if (tecla === 's') { ev.preventDefault(); salvar() }
  // Dentro de um campo de texto, ou com um texto marcado, os outros atalhos são os do navegador.
  if (ev.target.matches('input:not([type=checkbox])') || String(getSelection())) return;
  const fazer = {z: () => doc.desfazer(), ...(!$('botoes').hidden && {c: doc.botao && copiarPeca, v: copiada && colarPeca,
    d: doc.botao && duplicarPeca})}[tecla];
  if (!fazer) return;
  ev.preventDefault();
  fazer();
});

entrar();
