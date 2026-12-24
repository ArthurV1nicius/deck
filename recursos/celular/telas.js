// As telas: deslizar, pastas e a montagem das peças na grade.
// Pastas são telas escondidas: só aparecem quando um botão, uma sequência ou o programa em uso as abre.
let pasta = null,
  volta = []; // pasta: id da que está aberta; volta: o que mostrar ao sair de cada uma
const visiveis = () => [...main.children].filter(s => !s.hidden && s !== cima?.s);
const telaAtual = () => Math.round(main.scrollLeft / (main.clientWidth || 1)),
  secaoAtual = () => visiveis()[telaAtual()];

const escondida = s => (pasta == null ? s.pasta : s.dono !== pasta);

function mostrarTelas() {
  fecharCima();
  for (const s of main.children) s.hidden = s.ponto.hidden = escondida(s);
  $('#voltar').hidden = pasta == null;
  // Sem outra tela para deslizar, o dedo que escorrega de lado também vale como toque.
  main.classList.toggle('uma', visiveis().length === 1);
}

function irPara(s, suave) {
  if (s) main.scrollTo({left: s.offsetLeft, behavior: suave ? 'smooth' : 'instant'});
  marcar();
}

// --- por cima: os botões de outra tela em um cartão, sem sair da atual ---
let cima = null; // {s: a tela no cartão, vaga: o que guarda o lugar dela entre as outras, de: onde o dedo tocou}
const fundo = $('#fundo');

/** n: número da tela; de: {x, y} do botão que abre, de onde o cartão sai; refeito: ele já estava aberto. */
function abrirPorCima(n, de, refeito = false) {
  const p = paginasAtuais[n],
    partes = [...main.children].filter(s => s.dataset.pag === String(n)),
    [s] = partes;
  if (!p || secaoAtual()?.dono === p.id) return fecharCima();
  if (!s.children.length) return avisar(`${p.nome} ainda não tem botões`);
  if (partes.length > 1) return abrirTela(n); // tem mais de uma tela de botões: não cabe em um cartão
  fecharCima();
  let vaga = null;
  if (!s.hidden) {
    // Uma tela que também aparece ao deslizar: sem algo no lugar, as outras andariam.
    vaga = Object.assign(el('section'), {ponto: s.ponto, dono: s.dono, pasta: s.pasta});
    s.before(vaga);
  }
  cima = {s, vaga, de, quando: refeito ? 0 : Date.now()};
  s.classList.add('cima');
  s.hidden = fundo.hidden = $('#voltar').hidden = false;
  arrumarCima();
  if (refeito) return s.style.setProperty('animation', 'none');
  s.classList.add('chegando');
  // O segundo toque de quem tocou duas vezes com pressa não pode cair em um botão do cartão.
  setTimeout(() => s.classList.remove('chegando'), 300);
}

function fecharCima() {
  if (!cima) return;
  const {s, vaga} = cima;
  cima = null;
  s.classList.remove('cima', 'chegando');
  s.removeAttribute('style');
  for (const e of s.children) e.style.setProperty('--area', area(...e.lugar));
  vaga?.remove();
  s.hidden = escondida(s);
  fundo.hidden = true;
  $('#voltar').hidden = pasta == null;
}

/** O cartão fica do tamanho dos botões que tem, com as células iguais às da tela, e perto do botão que o abriu. */
function arrumarCima() {
  if (!cima) return;
  const {s, de} = cima,
    vao = 8,
    borda = 12,
    emPe = matchMedia('(orientation: portrait)').matches,
    lugares = [...s.children].map(e => e.lugar),
    menor = i => Math.min(...lugares.map(l => (i ? l[i] % LINHAS : l[i]))),
    x0 = menor(0),
    y0 = menor(1),
    lado = parseFloat(getComputedStyle(secaoAtual()).paddingLeft),
    tela = main.getBoundingClientRect(),
    largura = tela.width - 2 * lado,
    altura = tela.height - 10,
    celula = (total, n, usadas) =>
      Math.min((total - vao * (n - 1)) / n, (total - 2 * borda - vao * (usadas - 1)) / usadas) + 'px';
  // Em pé as peças se acomodam sozinhas, em até 6 colunas; deitado, cada uma fica onde está no editor.
  const larguras = lugares.map(l => (l[2] > 3 ? 6 : l[2])),
    colunas = emPe
      ? Math.min(6, Math.max(...larguras, larguras.reduce((a, b) => a + b)))
      : Math.max(...lugares.map(l => l[0] + l[2])) - x0;
  s.style.setProperty('--n', colunas);
  s.style.setProperty('--cw', celula(largura, emPe ? 6 : COLUNAS, colunas));
  for (const e of s.children) {
    const [x, y, w, h] = e.lugar;
    e.style.setProperty('--area', area(x - x0, (y % LINHAS) - y0, w, h));
  }
  const linhas = getComputedStyle(s).gridTemplateRows.split(' ').length;
  s.style.setProperty('--ch', celula(altura, emPe ? COLUNAS : LINHAS, linhas));
  const perto = (centro, tamanho, de, ate) => Math.max(de, Math.min(centro - tamanho / 2, ate - tamanho)),
    esquerda = perto(de.x, s.offsetWidth, lado, tela.width - lado),
    topo = perto(de.y, s.offsetHeight, tela.top + 10, tela.bottom);
  s.style.left = esquerda + 'px';
  s.style.top = topo + 'px';
  s.style.transformOrigin = `${de.x - esquerda}px ${de.y - topo}px`;
}

fundo.onclick = () => {
  if (cima && Date.now() - cima.quando > 300) fecharCima();
};

function abrirTela(n) {
  fecharCima();
  const p = paginasAtuais[n],
    atual = secaoAtual();
  if (!p || atual?.dataset.pag === String(n)) return;
  const s = [...main.children].find(s => s.dataset.pag === String(n));
  if (p.pasta) {
    volta.push({pasta, pag: atual?.dataset.pag});
    pasta = p.id;
    mostrarTelas();
    irPara(s);
  } else {
    const saindo = pasta != null;
    pasta = null;
    volta = [];
    mostrarTelas();
    irPara(s, !saindo);
  }
}

$('#voltar').onclick = () => {
  if (cima) return fecharCima();
  const v = volta.pop();
  pasta = v?.pasta ?? null;
  mostrarTelas();
  irPara(visiveis().find(s => s.dataset.pag === v?.pag) || visiveis()[0]);
};

/** Onde o celular está, para voltar depois com voltarPara(), mesmo que as telas sejam refeitas até lá. */
function ondeEstou() {
  const s = secaoAtual();
  return {pasta, volta: [...volta], tela: s?.dono, parte: visiveis().filter(x => x.dono === s?.dono).indexOf(s)};
}

function voltarPara(o) {
  if (o.pasta != null && !paginasAtuais.some(p => p.pasta && p.id === o.pasta)) return;
  const suave = pasta == null && o.pasta == null;
  pasta = o.pasta;
  volta = o.volta;
  mostrarTelas();
  const partes = visiveis().filter(s => s.dono === o.tela);
  irPara(partes[o.parte] || partes[0] || visiveis()[0], suave);
}

function marcar() {
  const a = secaoAtual();
  for (const s of main.children) s.ponto.setAttribute('aria-current', s === a);
}

let paginasAtuais = [];

function desenhar(paginas) {
  const cartao = cima && {id: cima.s.dono, de: cima.de};
  fecharCima();
  const antes = telaAtual();
  paginasAtuais = paginas;
  if (pasta != null && !paginas.some(p => p.pasta && p.id === pasta)) {
    pasta = null;
    volta = [];
  }
  comEstado = [];
  faixas = [];
  paineis = [];
  mixers = [];
  listas = [];
  medidores = [];
  relogios = [];
  climas = [];
  paineisJogos = [];
  medirJogos.disconnect();
  main.replaceChildren();
  rodape.querySelectorAll('.p').forEach(p => p.remove());
  const ponto = (s, nome, p) => {
    const d = (s.ponto = el('button', 'p'));
    s.setAttribute('aria-label', nome);
    d.setAttribute('aria-label', nome);
    s.pasta = p.pasta;
    s.dono = p.id;
    d.onclick = () => {
      fecharCima();
      main.scrollTo({left: s.offsetLeft, behavior: 'smooth'});
    };
    main.append(s);
    rodape.insertBefore(d, cheia);
  };
  paginas.forEach((p, pag) => {
    for (let q = 0; q < quadros(p.botoes); q++) {
      const s = el('section', 'grade');
      let lista = null;
      s.dataset.pag = pag;
      // Cada tela busca só os dados das peças que mostra.
      s.ler = new Set();
      const por = (e, x, y, w, h) => {
        e.lugar = [x, y, w, h];
        e.style.setProperty('--area', area(x, y, w, h));
        e.style.setProperty('--w', w > 3 ? 6 : w);
        e.style.setProperty('--h', h);
        s.append(e);
      };
      p.botoes
        .map((b, i) => ({b, i}))
        .filter(({b}) => quadroDe(b) === q)
        .sort((m, n) => m.b.y - n.b.y || m.b.x - n.b.x)
        .forEach(({b, i}) => {
          const [w, h] = medida(b);
          if (b.spotify) s.ler.add(lerSpotify);
          if (b.obs) s.ler.add(lerObs);
          if (b.painel) {
            const [montar, ler] = PECAS[b.painel] || [];
            if (montar) {
              if (ler) s.ler.add(ler);
              por(montar(b, w, h), b.x, b.y, w, h);
            }
          } else if (b.obs === 'cenas') {
            const c = Math.floor(w / 2),
              n = c * Math.floor(h / 2);
            lista = n;
            cenas
              .slice(0, n)
              .forEach((x, k) => por(botaoCena(x), b.x + 2 * (k % c), b.y + 2 * Math.floor(k / c), 2, 2));
          } else por(criar(b, `/apertar/${pag}/${i}`), b.x, b.y, w, h);
        });
      ponto(s, p.nome, p);
      // Cenas que não couberam na lista: a tela seguinte mostra todas.
      if (lista != null && cenas.length > lista)
        for (let k = 0; k < cenas.length; k += 15) {
          const x = el('section');
          x.ler = new Set([lerObs]);
          cenas.slice(k, k + 15).forEach(c => x.append(botaoCena(c)));
          ponto(x, 'Cenas', p);
        }
    }
  });
  mostrarTelas();
  main.scrollLeft = antes * main.clientWidth;
  marcar();
  pintar();
  pintarFaixa();
  pintarObs();
  pintarSom();
  pintarPc();
  pintarClima();
  pintarJogos();
  // Os botões mudaram no editor com o cartão aberto: ele continua, já com a mudança.
  const n = cartao ? paginas.findIndex(p => p.id === cartao.id) : -1;
  if (n >= 0) abrirPorCima(n, cartao.de, true);
}
