// Jogos instalados no PC: capas em pé, que rolam para cima. Para o lado, o dedo continua trocando de tela.
let paineisJogos = [],
  jogos = null, // {jogos: [{id, nome, capa}], aviso}
  jogosAte = 0,
  abrindo = null; // {id, ate}: o jogo que acabou de ser tocado
const VAO = 8,
  CORES_JOGO = ['#1d5fbf', '#0e7490', '#1c7a35', '#5145cd', '#c2410c', '#b4232f']; // de quem não tem capa

// As capas têm proporção de 2 por 3. Entram quantas couberem inteiras lado a lado, e a sobra é dividida entre elas.
const medirJogos = new ResizeObserver(vistas => {
  for (const {target, contentRect: r} of vistas) {
    if (!r.width) continue;
    const cabem = Math.floor((r.width + VAO) / (Math.min((r.height * 2) / 3, 270) + VAO)),
      n = Math.max(r.width >= 340 ? 2 : 1, cabem),
      largura = (r.width - (n - 1) * VAO) / n;
    target.style.setProperty('--n', n);
    target.style.setProperty('--alt', Math.min(r.height, largura * 1.5) + 'px');
    target.classList.toggle('miudas', largura < 140);
    marcarRolagem(target);
  }
});

// A capa só é pedida quando está perto de aparecer.
const verCapa = new IntersectionObserver(
  vistas => {
    for (const {isIntersecting, target: e} of vistas)
      if (isIntersecting) {
        verCapa.unobserve(e);
        porCapa(e);
      }
  },
  {rootMargin: '400px 100px'}
);

async function porCapa(e) {
  const nome = `${e.jogo.id}-${e.jogo.capa}`,
    url = await imagemDe(nome, '/capa-jogo/');
  if (!url || nome !== `${e.jogo.id}-${e.jogo.capa}`) return;
  const i = el('img');
  i.alt = '';
  i.src = url;
  try {
    await i.decode();
  } catch {
    return; // imagem estragada: fica o cartão com o nome
  }
  e.querySelector('img')?.remove();
  e.append(i);
  e.classList.add('com');
}

function montarJogos() {
  const e = el('div', 'jogos'),
    capas = el('div', 'capas');
  e.append(capas, el('i'));
  capas.onscroll = () => marcarRolagem(capas);
  e.oncontextmenu = v => v.preventDefault();
  medirJogos.observe(capas);
  paineisJogos.push({capas, cartoes: new Map(), forma: ''});
  return e;
}

/** A barrinha do lado mostra que há mais jogos, e onde a lista está. */
function marcarRolagem(capas) {
  const {scrollTop, clientHeight, scrollHeight} = capas,
    barra = capas.nextElementSibling;
  barra.hidden = scrollHeight - clientHeight < 2;
  barra.style.setProperty('--de', scrollTop / scrollHeight);
  barra.style.setProperty('--parte', clientHeight / scrollHeight);
}

function cartaoJogo(jogo) {
  const e = el('button');
  e.style.background = CORES_JOGO[jogo.id % CORES_JOGO.length];
  e.append(el('b'), el('span', '', 'Abrindo…'));
  e.onclick = () => abrirJogo(e.jogo);
  return e;
}

function pintarJogos() {
  const forma = JSON.stringify(jogos);
  for (const p of paineisJogos) {
    if (p.forma !== forma) {
      p.forma = forma;
      if (!jogos?.jogos?.length) {
        p.cartoes.clear();
        p.capas.replaceChildren(el('p', '', jogos ? jogos.aviso : 'Procurando os jogos…'));
      } else {
        // Os cartões são aproveitados: a ordem muda depois de jogar, e as capas não piscam.
        const antes = p.cartoes;
        p.cartoes = new Map(jogos.jogos.map(j => [j.id, antes.get(j.id) || cartaoJogo(j)]));
        for (const j of jogos.jogos) {
          const e = p.cartoes.get(j.id),
            nova = j.capa && j.capa !== e.jogo?.capa;
          e.jogo = j;
          e.firstChild.textContent = j.nome;
          if (nova) verCapa.observe(e);
          else if (!j.capa && e.classList.contains('com')) {
            e.classList.remove('com');
            e.querySelector('img').remove();
          }
        }
        p.capas.replaceChildren(...p.cartoes.values());
      }
      marcarRolagem(p.capas);
    }
    for (const [id, e] of p.cartoes) e.classList.toggle('abrindo', abrindo?.id === id);
  }
}

async function abrirJogo(jogo) {
  // A Steam demora a mostrar o jogo. Quem toca de novo só está com pressa.
  if (abrindo) return;
  const este = (abrindo = {id: jogo.id});
  const acabar = () => {
    if (abrindo === este) abrindo = null;
    pintarJogos();
  };
  navigator.vibrate?.(15);
  pintarJogos();
  try {
    await acionar('/jogo/' + jogo.id, {});
    setTimeout(acabar, 6000);
  } catch (x) {
    acabar();
    avisar(x.message);
  }
}

async function lerJogos() {
  if (Date.now() < jogosAte) return;
  try {
    const d = await api('/api/jogos');
    if (tocando()) return; // a ordem não pode mudar embaixo do dedo
    jogos = d;
    jogosAte = Date.now() + 10000;
  } catch (x) {
    jogosAte = Date.now() + 5000;
    if (!jogos?.jogos?.length) jogos = {aviso: x.message};
  }
  pintarJogos();
}
