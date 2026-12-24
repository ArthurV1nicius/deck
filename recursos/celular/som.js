// --- volume de cada programa e saída de som ---
let mixers = [],
  listas = [],
  medidores = [],
  som = null,
  pc = null;
// b.alvo: só o volume de um programa ("" é o geral); sem ele, a lista de todos.
function montarVolume(b, w, h) {
  const e = el('div', 'mix' + (b.painel === 'volume' ? ' um' : '') + (h > 1 && b.painel === 'volume' ? ' alto' : ''));
  mixers.push({e, b, alvo: b.painel === 'volume' ? b.alvo || '' : null, titulo: h > 3, linhas: new Map(), forma: ''});
  return e;
}

function montarSaidas(b, w, h) {
  const e = el('div', 'saidas');
  listas.push({e, titulo: h > 3, forma: ''});
  return e;
}

// Enquanto o dedo arrasta, manda só o valor mais novo, um pedido por vez.
function linhaVolume(m, id, nome, ic) {
  const l = el('div', 'lin'),
    r = el('input'),
    v = el('span'),
    b = el('button'),
    o = {l, r, v, b, dedo: false, ate: 0, mudo: false};
  const falta = {}; // o último valor pedido de cada ação; vão um por vez, para não chegarem trocados
  let envio = false;
  r.type = 'range';
  r.min = 0;
  r.max = 100;
  r.setAttribute('aria-label', 'Volume de ' + nome);
  const mandar = async (acao, n) => {
    o.ate = Date.now() + 1200;
    falta[acao] = n;
    if (envio) return;
    envio = true;
    for (let k; (k = Object.keys(falta)[0]); ) {
      const valor = falta[k];
      delete falta[k];
      try {
        await api(`/som/${k}/${encodeURIComponent(id)}/${valor}`, 'POST');
        o.ate = Date.now() + 1200;
      } catch (x) {
        o.ate = 0;
        avisar(x.message);
      }
    }
    envio = false;
  };
  r.oninput = () => {
    mostrar(o, +r.value, o.mudo);
    mandar('volume', r.value);
  };
  r.onpointerdown = () => (o.dedo = true);
  r.onpointerup = r.onpointercancel = () => (o.dedo = false);
  b.onclick = () => {
    navigator.vibrate?.(15);
    mostrar(o, +r.value, !o.mudo);
    mandar('mudo', o.mudo ? 1 : 0);
  };
  l.append(ic, el('b', '', nome), r, v, b);
  m.linhas.set(id, o);
  return l;
}

function mostrar(o, n, mudo) {
  const novo = !o.b.firstChild || o.mudo !== mudo;
  o.mudo = mudo;
  if (+o.r.value !== n) o.r.value = n;
  o.r.style.setProperty('--v', n + '%');
  o.v.textContent = n + '%';
  o.l.classList.toggle('mudo', mudo);
  if (novo) {
    o.b.replaceChildren(icone(mudo ? 'mudo' : 'mais'));
    o.b.setAttribute('aria-label', mudo ? 'Ligar o som' : 'Silenciar');
  }
}

const iconeSom = a => (a.id === '' ? icone('mais') : icone(tem(L, a.logo) ? a.logo : a.svg ? '' : 'nota', a));

function pintarSom() {
  const d = som,
    ruim = !d || d.erro,
    texto = d?.erro || 'Lendo o som do PC…';
  for (const m of mixers) {
    if (ruim) {
      m.forma = '';
      m.linhas.clear();
      m.e.replaceChildren(el('p', '', texto));
      continue;
    }
    let todos = [...(d.geral ? [{id: '', nome: 'Volume geral', ...d.geral}] : []), ...d.apps];
    if (m.alvo != null) {
      todos = todos.filter(a => a.id === m.alvo);
      if (!todos.length)
        todos = [
          {
            id: m.alvo,
            nome: m.b.nome || m.alvo || 'Volume geral',
            logo: m.b.logo,
            svg: m.b.svg,
            volume: 0,
            mudo: false,
            parado: true
          }
        ];
    }
    // Refazer a lista cancelaria o dedo no meio do arraste: espera soltar.
    const forma = JSON.stringify(todos.map(a => [a.id, a.nome, a.parado]));
    if (forma !== m.forma && ![...m.linhas.values()].some(o => o.dedo)) {
      m.forma = forma;
      m.linhas.clear();
      m.e.replaceChildren(
        ...(m.titulo && m.alvo == null ? [el('h2', '', 'Volume')] : []),
        ...todos.map(a => linhaVolume(m, a.id, a.nome, iconeSom(a))),
        ...(m.alvo != null || d.apps.length ? [] : [el('p', '', 'Os programas aparecem aqui quando tocam som.')])
      );
    }
    for (const a of todos) {
      const o = m.linhas.get(a.id);
      if (o && !o.dedo && Date.now() > o.ate) {
        mostrar(o, a.volume, a.mudo);
        o.l.classList.toggle('parado', !!a.parado);
        if (a.parado) o.v.textContent = '–';
      }
    }
  }
  for (const m of listas) {
    if (ruim) {
      m.forma = '';
      m.e.replaceChildren(el('p', '', texto));
      continue;
    }
    const forma = JSON.stringify(d.saidas);
    if (forma === m.forma) continue;
    m.forma = forma;
    m.e.replaceChildren(
      ...(m.titulo ? [el('h2', '', 'Saída de som')] : []),
      ...d.saidas.map(s => {
        const b = el('button', '', s.nome);
        if (s.detalhe) b.append(el('small', '', s.detalhe));
        b.setAttribute('aria-pressed', s.atual);
        b.onclick = async () => {
          navigator.vibrate?.(15);
          try {
            await api('/som/saida/' + encodeURIComponent(s.id), 'POST');
          } catch (x) {
            avisar(x.message);
          }
          lerSom();
        };
        return b;
      })
    );
  }
}

async function lerSom() {
  try {
    som = await api('/api/som');
  } catch (x) {
    som = {erro: x.message};
  }
  pintarSom();
}
