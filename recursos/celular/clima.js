// Relógio e clima.
// --- relógio: usa a hora do próprio celular ---
let relogios = [];

function montarRelogio(b) {
  const e = pecaRelogio(b);
  relogios.push(e);
  return e;
}

(function tique() {
  if (!document.hidden) for (const r of relogios) r.andar(new Date());
  setTimeout(tique, 1005 - (Date.now() % 1000));
})();

// --- clima ---
let climas = [];
const previsoes = {};

function montarClima(b, w, h) {
  const e = el('div', classeClima(w, h));
  climas.push({e, b, w, h});
  return e;
}

function pintarClima() {
  for (const {e, b, w, h} of climas) {
    const d = previsoes[b.cidade]?.d,
      forma = JSON.stringify(d || 0);
    if (e.dataset.forma === forma) continue;
    e.dataset.forma = forma;
    if (!b.cidade || !d || d.erro || d.buscando) {
      e.replaceChildren(
        el('p', '', !b.cidade ? 'Escolha a cidade no editor do Deck' : d?.erro || 'Buscando a previsão…')
      );
      continue;
    }
    e.replaceChildren(...pecasClima(d, b.cidade, w, h));
  }
}

// Só as cidades da tela aberta; o PC guarda a resposta e consulta o serviço a cada 15 minutos.
async function lerClima() {
  const agora = Date.now(),
    s = secaoAtual();
  for (const n of new Set(climas.filter(c => c.b.cidade && s?.contains(c.e)).map(c => c.b.cidade))) {
    const p = previsoes[n];
    if (p && agora < p.ate) continue;
    try {
      const d = await api('/api/clima/' + encodeURIComponent(n));
      previsoes[n] = {d, ate: agora + (d.buscando ? 1500 : 30000)};
    } catch (x) {
      previsoes[n] = {d: p?.d && !p.d.erro ? p.d : {erro: x.message}, ate: agora + 5000};
    }
  }
  pintarClima();
}
