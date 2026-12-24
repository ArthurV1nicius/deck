// Conversa com o PC, avisos e imagens. Usado por todos os outros arquivos.
const FOLGA = 14,
  $ = s => document.querySelector(s),
  main = $('main'),
  rodape = $('footer'),
  cheia = $('#cheia');
const dormir = ms => new Promise(r => setTimeout(r, ms));
let chave = '',
  ultimo = '',
  relogio,
  offline = false,
  estado = {},
  comEstado = [];
// O código lido de novo com a página aberta só muda o fim do endereço, sem recarregar.
addEventListener('hashchange', () => location.reload());

function avisar(t, fixo, bom) {
  clearTimeout(relogio);
  $('#aviso').className = bom ? 'bom' : '';
  $('#aviso').textContent = t;
  if (t && !fixo) relogio = setTimeout(() => ($('#aviso').textContent = ''), 3500);
}

async function api(url, method = 'GET', extra = {}) {
  const c = new AbortController(),
    t = setTimeout(() => c.abort(), 8000);
  let r;
  try {
    r = await fetch(url, {method, headers: {'X-Token': chave, ...extra}, signal: c.signal});
  } catch {
    throw Error('Sem conexão com o PC');
  } finally {
    clearTimeout(t);
  }
  const d = await r.json().catch(() => {
    throw Error('Sem conexão com o PC');
  });
  if (!r.ok) throw Object.assign(Error(d.erro), {codigo: r.status});
  return d;
}

/** Modelo do celular, para reconhecê-lo na aba Conexão. Nem todo navegador informa. */
async function modelo() {
  try {
    return (await navigator.userAgentData.getHighEntropyValues(['model'])).model || '';
  } catch {
    return '';
  }
}

/** Troca o convite do link pela chave deste celular, que fica guardada nele. Quem já tem chave continua com ela. */
async function entrar() {
  let guardada = '';
  try {
    guardada = localStorage.chave || '';
  } catch {}
  const aparelho = encodeURIComponent(await modelo());
  for (const c of new Set([guardada, location.hash.slice(1)])) {
    if (!c) continue;
    chave = c;
    try {
      chave = (await api('/conectar', 'POST', {'X-Aparelho': aparelho})).chave;
    } catch (x) {
      if (x.codigo === 401) continue;
      throw x;
    }
    let fim = location.pathname;
    try {
      localStorage.chave = chave;
    } catch {
      fim = '#' + chave; // sem onde guardar, a chave fica no endereço para a página poder ser recarregada
    }
    history.replaceState(null, '', fim);
    return;
  }
  chave = ''; // o servidor responde como conectar
}

// Imagens que vêm do PC: ícones dos botões e capas dos jogos.
const imagens = new Map();

function imagemDe(nome, onde = '/icone/') {
  if (!imagens.has(nome))
    imagens.set(
      nome,
      fetch(onde + nome, {headers: {'X-Token': chave}})
        .then(r => (r.ok ? r.blob() : Promise.reject()))
        .then(b => URL.createObjectURL(b))
        .catch(() => {
          imagens.delete(nome);
          return '';
        })
    );
  return imagens.get(nome);
}

const el = (tag, cls, texto) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (texto != null) e.textContent = texto;
  return e;
};
