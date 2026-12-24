// Player do Spotify.
let faixas = [],
  musica = {},
  capaUrl = '',
  capaImg = '';

function faixa(b, w, h) {
  const f = document.createElement('div'),
    c = document.createElement('div'),
    t = document.createElement('b'),
    a = document.createElement('small'),
    r = document.createElement('div'),
    p = document.createElement('div');
  f.className = 'faixa h' + h + (h < 4 || (w * 1.37) / h > 1.9 ? ' lado' : '');
  c.className = 'capa';
  r.className = 'barra';
  r.append(p);
  const vol = document.createElement('div'),
    vb = document.createElement('div'),
    vp = document.createElement('div'),
    vt = document.createElement('span');
  vol.className = 'vol';
  vb.className = 'barra';
  vb.append(vp);
  vol.append(icone('mais'), vb, vt);
  const ts = document.createElement('div'),
    ti = document.createElement('span'),
    tf = document.createElement('span');
  ts.className = 'tempos';
  ts.append(ti, tf);
  f.append(c, t, a, r, ts, vol);
  faixas.push({c, t, a, r, p, ts, ti, tf, vol, vp, vt, img: null});
  return f;
}

// Segurando o botão, atualiza no máximo 5 vezes por segundo sem atrasar a repetição.
let leituraVol = 0;

function lerVolumeSpotify() {
  leituraVol ||= setTimeout(() => {
    leituraVol = 0;
    lerSpotify();
  }, 200);
}

// Entre uma leitura e outra o celular conta o tempo sozinho, para os segundos não pularem.
const minutos = s => {
  s = Math.floor(s);
  const h = Math.floor(s / 3600),
    m = Math.floor(s / 60) % 60;
  return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s % 60).padStart(2, '0');
};

function pintarTempo() {
  const m = musica;
  if (!m.duracao) return;
  const pos = Math.min(m.duracao, m.posicao + (estado.sp_tocar ? (performance.now() - m.lida) / 1000 : 0)),
    i = Math.floor(pos);
  for (const f of faixas) {
    f.p.style.transform = `scaleX(${pos / m.duracao})`;
    f.ti.textContent = minutos(i);
    f.tf.textContent = minutos(m.duracao);
  }
}

setInterval(() => {
  if (!document.hidden && faixas.length) pintarTempo();
}, 250);

function pintarFaixa() {
  pintarTempo();
  const m = musica;
  for (const f of faixas) {
    f.t.textContent = m.titulo || (m.aberto ? 'Nada tocando' : 'Spotify fechado');
    f.a.textContent = m.titulo ? m.artista : m.aberto ? 'Escolha uma música no PC' : 'Toque em Play para abrir';
    f.r.style.visibility = f.ts.style.visibility = m.duracao ? '' : 'hidden';
    f.vol.style.visibility = m.volume == null ? 'hidden' : '';
    f.vp.style.transform = `scaleX(${Math.min(1, (m.volume || 0) / 100)})`;
    f.vt.textContent = (m.volume ?? 0) + '%';
    if (f.img !== capaImg) {
      f.img = capaImg;
      let e;
      if (capaImg) {
        e = new Image();
        e.alt = '';
        e.src = capaImg;
      } else {
        e = document.createElement('div');
        e.className = 'vazia';
        e.append(icone('nota'));
      }
      f.c.replaceChildren(e);
    }
  }
}

async function lerSpotify() {
  const antes = mexeu;
  let lido;
  try {
    lido = await api('/api/spotify');
  } catch {
    return;
  }
  lido.lida = performance.now();
  // Diferença menor que 1,5 s é só atraso da leitura: mantém a contagem atual.
  if (lido.titulo === musica.titulo && lido.sp_tocar && musica.sp_tocar) {
    const conta = musica.posicao + (lido.lida - musica.lida) / 1000;
    if (Math.abs(conta - lido.posicao) < 1.5) lido.posicao = conta;
  }
  musica = lido;
  if (antes === mexeu)
    aceitar({
      sp_tocar: musica.sp_tocar || 0,
      sp_aleatorio: musica.sp_aleatorio || 0,
      sp_repetir: musica.sp_repetir || 0
    });
  pintarFaixa();
  const u = musica.capa || '';
  if (u === capaUrl) return;
  capaUrl = u;
  let nova = '';
  if (u)
    try {
      const r = await fetch('/api/capa', {headers: {'X-Token': chave}});
      if (r.ok) nova = URL.createObjectURL(await r.blob());
    } catch {}
  if (capaUrl !== u) {
    if (nova) URL.revokeObjectURL(nova);
    return;
  }
  const velha = capaImg;
  capaImg = nova;
  pintarFaixa();
  if (velha) URL.revokeObjectURL(velha);
}
