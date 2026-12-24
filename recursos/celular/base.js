// Conversa com o PC, avisos e imagens. Usado por todos os outros arquivos.
const FOLGA = 14,
  $ = s => document.querySelector(s),
  main = $('main'),
  rodape = $('footer'),
  cheia = $('#cheia');
const dormir = ms => new Promise(r => setTimeout(r, ms));
let chave = location.hash.slice(1),
  ultimo = '',
  relogio,
  offline = false,
  estado = {},
  comEstado = [];
try {
  chave ? (localStorage.chave = chave) : (chave = localStorage.chave || '');
} catch {}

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
  const d = await r.json();
  if (!r.ok) throw Object.assign(Error(d.erro), {codigo: r.status});
  return d;
}

// Ícones em imagem, enviados pelo programa do PC.
const imagens = new Map();

function imagemDe(nome) {
  if (!imagens.has(nome))
    imagens.set(
      nome,
      fetch('/icone/' + nome, {headers: {'X-Token': chave}})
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
