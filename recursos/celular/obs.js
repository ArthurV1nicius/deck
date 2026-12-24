// Painel da live e lista de cenas do OBS.
let paineis = [],
  cenas = [],
  obsInfo = {motivo: 'Conectando ao OBS…'},
  pendente = {};
const botaoCena = c =>
  criar({nome: c, icone: 'cena', cena: c, estado: 'cena', fila: 'obs'}, '/cena/' + encodeURIComponent(c));
const hms = s => [s / 3600, (s / 60) % 60, s % 60].map(x => String(Math.floor(x)).padStart(2, '0')).join(':');

function painel(b, w, h) {
  const f = el('div', 'faixa obs h' + h);
  paineis.push(f);
  return f;
}

function pintarObs() {
  const m = obsInfo;
  for (const f of paineis) {
    const el = (tag, texto, cls) => {
      const x = document.createElement(tag);
      x.textContent = texto;
      if (cls) x.className = cls;
      return x;
    };
    f.classList.toggle('noar', !!m.obs_live);
    const selo = el(
      'div',
      !m.conectado
        ? 'OBS desconectado'
        : m.reconectando
          ? 'RECONECTANDO'
          : pendente.obs_live
            ? pendente.obs_live.alvo
              ? 'Iniciando…'
              : 'Encerrando…'
            : m.obs_live
              ? 'AO VIVO'
              : 'Fora do ar',
      'selo'
    );
    if (!m.conectado) {
      f.replaceChildren(selo, el('p', m.motivo || ''));
      continue;
    }
    const dl = document.createElement('dl');
    for (const [a, b] of [
      ['Cena', m.cena || '–'],
      ['Gravação', m.obs_gravar ? hms(m.tempo_gravacao) + (m.pausada ? ' (pausa)' : '') : 'Parada'],
      ['Quadros perdidos', m.obs_live ? String(m.perdidos).replace('.', ',') + '%' : '–']
    ]) {
      const d = document.createElement('div');
      d.append(el('dt', a), el('dd', b));
      dl.append(d);
    }
    f.replaceChildren(selo, el('div', hms(m.obs_live ? m.tempo : 0), 'tempo'), dl);
  }
}

async function lerObs() {
  const antes = mexeu;
  let m;
  try {
    m = await api('/api/obs');
  } catch {
    return;
  }
  if (antes !== mexeu) return; // tocaram em um botão enquanto o PC respondia: a próxima leitura vale mais
  obsInfo = m;
  for (const k in pendente) {
    const q = pendente[k];
    if (!m.conectado || m[k] === q.alvo) delete pendente[k];
    else if (Date.now() > q.ate) {
      delete pendente[k];
      avisar('O OBS não confirmou. Confira no PC');
    }
  }
  for (const k of new Set([...Object.keys(estado), ...Object.keys(m)]))
    if (k === 'cena' || k.startsWith('obs_')) estado[k] = m[k] ?? null;
  const novas = m.cenas || [];
  if (JSON.stringify(novas) !== JSON.stringify(cenas) && !tocando()) {
    cenas = novas;
    desenhar(paginasAtuais);
  } else {
    pintar();
    pintarObs();
  }
}
