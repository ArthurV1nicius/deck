// --- processador, memória, temperatura, placa de vídeo e disco ---
// O gráfico mostra o último minuto. Em memória, com espaço, aparecem barras no lugar dele.
function montarMedidor(b, w, h) {
  const q = b.painel,
    c = el('div', `med h${h} w${w}`),
    cab = el('header'),
    t = el('h2', '', TITULO[q]),
    d = el('small'),
    v = el('div', 'v'),
    m = {q, c, d, barras: q === 'memoria' && w >= 4 && h >= 3};
  c.style.setProperty('--c', CORES[q]);
  cab.append(t);
  if (w >= 4) cab.append(d);
  c.append(cab);
  if (m.barras) c.append((m.itens = el('div', 'itens')));
  else {
    c.append(v);
    if (q === 'rede') {
      v.append((m.baixa = el('span', 'vel')), (m.sobe = el('span', 'vel')));
      m.sobe.style.color = CORES.sobe;
    } else v.append((m.n = el('strong')), (m.chip = el('span', 'chip')));
    if (q === 'disco') {
      const r = el('div', 'barra');
      r.append((m.p = el('div')));
      c.append(r);
    } else c.append((m.g = grafico(q === 'rede' ? [CORES.rede, CORES.sobe] : [CORES[q]])));
  }
  medidores.push(m);
  return c;
}

const virgula = n => String(n).replace('.', ','),
  gb = (a, b) => `${virgula(a)} de ${virgula(b)} GB`;
const velocidade = n =>
  n >= 99.95e6
    ? Math.round(n / 1e6) + ' MB/s'
    : n >= 1e6
      ? virgula((n / 1e6).toFixed(1)) + ' MB/s'
      : Math.round(n / 1e3) + ' KB/s';
const tempoLigado = s => {
  const m = Math.floor(s / 60),
    h = Math.floor(m / 60),
    d = Math.floor(h / 24);
  return 'Ligado há ' + (d ? `${d} d ${h % 24} h` : h ? `${h} h ${m % 60} min` : `${m} min`);
};

const TITULO = {
  cpu: 'Processador',
  memoria: 'Memória',
  temperatura: 'Temperatura',
  video: 'Placa de vídeo',
  disco: 'Disco',
  rede: 'Rede'
};

const calor = (t, w) => [t != null && t + ' °C', w != null && w + ' W'].filter(Boolean).join(' · '),
  nivel = (v, a, k) => (v == null ? 0 : v >= k ? 2 : v >= a ? 1 : 0);
// {valor, un, chip, sub, nivel: 1 atenção, 2 crítico}
const MEDIR = {
  cpu: ({cpu: c, temperatura: t}) => ({
    valor: c.uso,
    un: '%',
    chip: calor(t, c.watts),
    sub: c.nome,
    nivel: nivel(t, 80, 90)
  }),
  video: ({video: v}) =>
    !v
      ? {texto: 'Não encontrada'}
      : v.repouso
        ? {texto: 'Em repouso', sub: v.nome}
        : {
            valor: v.uso,
            un: '%',
            chip: calor(v.temperatura, v.watts),
            sub: v.nome,
            nivel: nivel(v.temperatura, 85, 95)
          },
  memoria: ({memoria: m, ligado}) => ({
    valor: m.uso,
    un: '%',
    chip: virgula(m.usada) + ' GB',
    sub: ligado == null ? '' : tempoLigado(ligado),
    nivel: nivel(m.uso, 85, 95)
  }),
  temperatura: ({temperatura: t, cpu: c}) =>
    t == null
      ? {texto: 'Sem sensor'}
      : {
          valor: t,
          un: '°C',
          chip: t >= 90 ? 'Muito quente' : t >= 80 ? 'Quente' : 'Normal',
          sub: c.nome,
          nivel: nivel(t, 80, 90)
        },
  disco: ({disco: x}) => ({
    valor: x.uso,
    un: '%',
    chip: x.livre + ' GB livres',
    sub: `${x.usado} de ${x.total} GB`,
    nivel: nivel(x.uso, 85, 95)
  }),
  rede: ({rede: r}) => ({sub: r.tipo})
};

function pintarPc() {
  for (const m of medidores) {
    const ruim = !pc || pc.erro,
      x = ruim ? {texto: pc?.erro || 'Lendo…'} : MEDIR[m.q](pc),
      h = ruim ? {} : pc.historia;
    m.d.textContent = x.sub || '';
    m.c.classList.toggle('alto', x.nivel === 1);
    m.c.classList.toggle('critico', x.nivel === 2);
    if (m.barras) {
      const l = ruim
        ? []
        : [
            ['RAM', pc.memoria.usada, pc.memoria.total, CORES.memoria],
            ...(pc.video?.vram ? [['VRAM', ...pc.video.vram, CORES.video]] : []),
            ['Disco', pc.disco.usado, pc.disco.total, CORES.disco]
          ];
      if (m.itens.children.length !== l.length || ruim)
        m.itens.replaceChildren(
          ...(ruim
            ? [el('small', '', x.texto)]
            : l.map(([n, , , cor]) => {
                const e = el('div'),
                  p = el('p'),
                  r = el('div', 'barra');
                p.append(el('span', '', n), el('b'));
                r.append(el('div'));
                e.style.setProperty('--c', cor);
                e.append(p, r);
                return e;
              }))
        );
      l.forEach(([, a, b], i) => {
        const e = m.itens.children[i];
        e.querySelector('b').textContent = gb(a, b);
        e.querySelector('.barra div').style.transform = `scaleX(${Math.min(1, a / b)})`;
      });
      continue;
    }
    if (m.q === 'rede') {
      m.baixa.textContent = ruim ? x.texto : '↓ ' + velocidade(pc.rede.baixa || 0);
      m.sobe.textContent = ruim ? '' : '↑ ' + velocidade(pc.rede.sobe || 0);
      // A escala acompanha o maior valor do minuto, a partir de 100 KB/s.
      m.g.mostrar([h.baixa, h.sobe], Math.max(1e5, ...(h.baixa || []), ...(h.sobe || [])) * 1.05);
      continue;
    }
    m.n.className = x.texto ? 'txt' : '';
    m.n.textContent = x.texto || x.valor;
    if (!x.texto) m.n.append(el('i', '', x.un));
    m.chip.textContent = x.chip || '';
    if (m.p) m.p.style.transform = `scaleX(${Math.min(1, (x.valor || 0) / 100)})`;
    else m.g.mostrar([x.texto ? [] : h[m.q]], 100);
  }
}

async function lerPc() {
  try {
    pc = await api('/api/sistema');
  } catch (x) {
    pc = {erro: x.message};
  }
  pintarPc();
}
