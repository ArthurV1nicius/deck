// As telas: deslizar, pastas e a montagem das peças na grade.
// Pastas são telas escondidas: só aparecem quando um botão, uma sequência ou o programa em uso as abre.
let pasta = null,
  volta = []; // pasta: id da que está aberta; volta: o que mostrar ao sair de cada uma
const visiveis = () => [...main.children].filter(s => !s.hidden);
const telaAtual = () => Math.round(main.scrollLeft / (main.clientWidth || 1)),
  secaoAtual = () => visiveis()[telaAtual()];

function mostrarTelas() {
  for (const s of main.children) s.hidden = s.ponto.hidden = pasta == null ? s.pasta : s.dono !== pasta;
  $('#voltar').hidden = pasta == null;
  // Sem outra tela para deslizar, o dedo que escorrega de lado também vale como toque.
  main.classList.toggle('uma', visiveis().length === 1);
}

function irPara(s, suave) {
  if (s) main.scrollTo({left: s.offsetLeft, behavior: suave ? 'smooth' : 'instant'});
  marcar();
}

function abrirTela(n) {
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
    d.onclick = () => main.scrollTo({left: s.offsetLeft, behavior: 'smooth'});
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
}
