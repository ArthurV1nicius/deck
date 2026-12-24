// Os botões: toque, segurar, repetir, várias ações e a aparência conforme o estado no PC.
let limparVolume = () => {};
// {botão: número da sequência em andamento}. Fica fora do botão porque a tela pode ser refeita no meio dela.
const andando = new Map();

// Os toques vão ao PC um de cada vez, na ordem, e os que chegam antes esperam aqui em vez de se perder.
// Cada assunto (música, som, teclas) tem a sua fila, para um programa lento não segurar os outros botões.
const filas = new Map();

/** toque: {url, inverte, fazer}. Devolve uma promessa com o que fazer() disser, ou true se ele nem precisou ir. */
function naFila(chave, toque) {
  const espera = filas.get(chave);
  if (!espera) {
    filas.set(chave, []);
    return esvaziar(chave, toque);
  }
  // Dois toques seguidos em um liga/desliga dão no mesmo que nenhum: assim o som não pisca depois do dedo parar.
  if (toque.inverte && espera.at(-1)?.url === toque.url) {
    espera.pop().fim(true);
    return true;
  }
  return new Promise(fim => espera.push({...toque, fim}));
}

async function esvaziar(chave, primeiro) {
  const certo = await primeiro.fazer(),
    seguinte = filas.get(chave).shift();
  if (seguinte) esvaziar(chave, seguinte).then(seguinte.fim);
  else filas.delete(chave);
  return certo;
}

/** Os toques que ainda esperavam deixam de valer. */
function esquecer(chave) {
  for (const t of filas.get(chave)?.splice(0) || []) t.fim(false);
}

/** Aciona um botão no PC. Se a rede falhar por um instante, tenta de novo; pelo número, o PC não faz duas vezes. */
async function acionar(url, b, mais) {
  const inicio = Date.now(),
    toque = Math.random().toString(36).slice(2);
  for (;;)
    try {
      return await api(url, 'POST', {'X-Versao': versao, 'X-Toque': toque, ...mais});
    } catch (x) {
      if (x.codigo === 409) {
        for (let n = 0; n < 10 && tocando(); n++) await dormir(100);
        await buscarBotoes();
        // Mudou outra coisa no deck, e este botão continua no lugar: o toque vale.
        const [, , pag, i] = url.split('/');
        if (!b.segurar && JSON.stringify(paginasAtuais[pag]?.botoes[i]) === JSON.stringify(b))
          return api(url, 'POST', {'X-Versao': versao, ...mais});
      }
      if (x.codigo || Date.now() - inicio > 3000) throw x;
      await dormir(300);
    }
}

// Lê o estado só depois que os toques param. "mexeu" muda a cada toque: uma leitura que começou antes dele é velha.
const leituras = new Map();
let mexeu = 0;

function lerDepois(ler, ms) {
  clearTimeout(leituras.get(ler));
  leituras.set(ler, setTimeout(ler, ms));
}

function criar(b, url) {
  const e = document.createElement('button'),
    t = document.createElement('div'),
    n = document.createElement('span');
  e.className = 'b';
  e.dataset.url = url;
  t.className = 't';
  if (b.cor) {
    t.style.setProperty('--c', b.cor);
    t.style.color = corTexto(b.cor);
  }
  n.textContent = b.nome || '';
  t.append(icone(b.icone, b), n);
  e.append(t);
  if (b.estado) comEstado.push({b, e, t, n});
  const toques = new Map(); // um por dedo: com dois polegares no mesmo botão, cada um vale
  const mostrarVolume = v => {
    limparVolume();
    n.textContent = v + '%' + (estado.mudo ? ' (mudo)' : '');
    const volta = () => {
        clearTimeout(t);
        n.textContent = b.nome || '';
        limparVolume = () => {};
      },
      t = setTimeout(volta, 2000);
    limparVolume = volta;
  };
  if (andando.has(url)) e.classList.add('verde');
  // Várias ações: o PC faz em ordem e o celular acompanha. Tocar de novo para no meio.
  const seguir = async n => {
    andando.set(url, n);
    let vez = 0;
    verde(true);
    try {
      for (;;) {
        let s;
        try {
          s = await api('/api/sequencia/' + n);
        } catch (x) {
          if (x.codigo) throw x;
          await dormir(1000);
          continue;
        }
        if (s.vez > vez) {
          vez = s.vez;
          if (s.tela != null) abrirTela(s.tela);
        }
        if (s.erro) throw Error(s.erro);
        if (s.fim) break;
        n_(s);
        await dormir(300);
      }
      avisar((b.nome || 'Ações') + ': pronto', false, true);
      return true;
    } finally {
      andando.delete(url);
      verde(false);
      n_();
    }
  };
  const verde = v => {
    for (const x of document.querySelectorAll('.b')) if (x.dataset.url === url) x.classList.toggle('verde', v);
  };
  const n_ = s => {
    for (const x of document.querySelectorAll('.b'))
      if (x.dataset.url === url)
        x.querySelector('.t span').textContent = s ? `${s.passo} de ${s.total}` : b.nome || '';
  };
  /** Devolve false se o toque não pôde valer. */
  const apertar = () => {
    if (b.abre !== undefined) {
      const r = e.getBoundingClientRect();
      if (b.abre == null) avisar('Esta tela não existe mais');
      else if (b.por_cima) abrirPorCima(b.abre, {x: r.x + r.width / 2, y: r.y + r.height / 2});
      else abrirTela(b.abre);
      return true;
    }
    if (andando.has(url)) {
      api('/sequencia/parar/' + andando.get(url), 'POST').catch(x => avisar(x.message));
      return true;
    }
    if (pendente[b.estado]) {
      avisar('Aguarde o OBS terminar');
      return false;
    }
    // Sem fila: abrir um programa ou começar a live duas vezes seria pior que ignorar o toque.
    if (!b.fila && filas.has(url)) {
      avisar('Aguarde, o toque anterior ainda não terminou');
      return false;
    }
    prever(b.estado);
    return naFila(fila, {url, inverte: INVERTE.test(b.estado), fazer: enviar});
  };
  const fila = b.fila === 'sozinha' ? url : b.fila || url;
  const enviar = async () => {
    const alvo = b.obs === 'live' || b.obs === 'gravar' ? !estado[b.estado] : null;
    try {
      const d = await acionar(url, b, b.obs ? {'X-Ativo': estado[b.estado] ? '1' : '0'} : {});
      if (d.volume != null) mostrarVolume(d.volume);
      if (d.texto) avisar(d.texto, false, true);
      if (d.aberto) esquecer(fila); // era um programa, e já abriu: quem tocou de novo só estava com pressa
      if (d.sequencia) return await seguir(d.sequencia);
      // Abriu alguma coisa no PC: o cartão já serviu. Volume, música e OBS continuam à mão.
      if (!b.fila && !b.obs && cima?.s.contains(e)) fecharCima();
      if (alvo != null) {
        pendente[b.estado] = {alvo, ate: Date.now() + 15000};
        pintar();
        pintarObs();
      }
      return true;
    } catch (x) {
      if (!x.codigo) esquecer(fila); // sem conexão: os outros não podem valer de surpresa quando ela voltar
      desfazer(b.estado);
      avisar(x.message);
      e.classList.add('erro');
      setTimeout(() => e.classList.remove('erro'), 700);
      return false;
    } finally {
      if (b.estado) mexeu++;
      if (b.estado === 'sp_aumentar' || b.estado === 'sp_diminuir') lerVolumeSpotify();
      else if (b.obs || b.cena) lerDepois(lerObs, 150);
      else if (b.estado?.startsWith('sp_')) lerDepois(lerSpotify, 250);
      else if (b.estado) lerDepois(lerEstado, b.estado === 'tocar' ? 250 : 0);
    }
  };
  const soltar = v => {
    clearTimeout(toques.get(v.pointerId)?.espera);
    toques.delete(v.pointerId);
    if (!toques.size) e.classList.remove('ativo', 'segurando');
  };
  // O dedo escorrega alguns milímetros em um toque rápido: vale enquanto ele não sai do botão.
  // Quando vira deslize entre as telas, o próprio navegador cancela o toque.
  const dentro = v => {
    const r = e.getBoundingClientRect();
    return (
      Math.abs(v.clientX - r.x - r.width / 2) < r.width / 2 + FOLGA &&
      Math.abs(v.clientY - r.y - r.height / 2) < r.height / 2 + FOLGA
    );
  };
  e.onpointerdown = v => {
    if (v.button || (b.segurar && toques.size)) return;
    const meu = {repetiu: false};
    toques.set(v.pointerId, meu);
    e.classList.add('ativo');
    if (b.segurar) {
      e.classList.add('segurando');
      meu.espera = setTimeout(() => {
        soltar(v);
        if (apertar() !== false) navigator.vibrate?.(40);
      }, 1000);
    }
    if (b.repetir)
      meu.espera = setTimeout(async () => {
        meu.repetiu = true;
        while (toques.get(v.pointerId) === meu && e.isConnected && (await apertar())) await dormir(90);
      }, 350);
  };
  e.onpointermove = v => {
    if (toques.has(v.pointerId) && !dentro(v)) soltar(v);
  };
  e.onpointerup = v => {
    const meu = toques.get(v.pointerId);
    soltar(v);
    if (!meu || meu.repetiu) return;
    if (b.segurar) avisar('Segure por 1 segundo');
    else if (apertar() !== false) navigator.vibrate?.(15);
  };
  e.onpointercancel = e.onpointerleave = soltar;
  e.onclick = v => {
    if (v.detail === 0 && !b.segurar) apertar();
  };
  e.oncontextmenu = v => v.preventDefault();
  return e;
}

// Botão renomeado mantém o nome, para distinguir dois microfones ou duas câmeras.
const situacaoObs = (nome, padrao, curto, fim) => (!nome || nome === padrao ? curto : nome + fim);

function pintar() {
  for (const {b, e, t, n} of comEstado) {
    if (b.cena) {
      e.classList.toggle('roxo', estado.cena === b.cena);
      continue;
    }
    const x = estado[b.estado],
      v = !!x;
    let ic = b.icone,
      nome = b.nome || '';
    if (b.obs) {
      const o = b.obs;
      e.classList.toggle('semuso', x == null);
      if (o === 'camera') {
        e.classList.toggle('apagado', !v);
        if (x === false) nome = situacaoObs(nome, 'Câmera', 'Câmera off', ' off');
      } else {
        e.classList.toggle('ligado', v);
        if (v) {
          if (o === 'live') nome = 'Encerrar live';
          if (o === 'gravar') nome = 'Parar gravação';
          if (o === 'mic') {
            ic = 'micmudo';
            nome = situacaoObs(nome, 'Mic da live', 'Mic mudo', ' mudo');
          }
          if (o === 'som') {
            ic = 'mudo';
            nome = situacaoObs(nome, 'Som do PC', 'Som mudo', ' mudo');
          }
        }
      }
      if (pendente[b.estado])
        nome = pendente[b.estado].alvo ? 'Iniciando…' : b.obs === 'gravar' ? 'Parando…' : 'Encerrando…';
    } else if (b.estado === 'tocar' || b.estado === 'sp_tocar') {
      if (v) {
        ic = 'pausar';
        nome = 'Pausar';
      }
    } else if (b.estado === 'sp_aleatorio' || b.estado === 'sp_repetir') {
      e.classList.toggle('verde', v);
      if (x === 2) nome = 'Repetir 1';
    } else if (!b.estado.startsWith('sp_')) {
      e.classList.toggle('ligado', v);
      if (v && b.estado === 'microfone') {
        ic = 'micmudo';
        nome = 'Mic mudo';
      }
    }
    if (n.textContent !== nome || !e.dataset.pronto) {
      e.dataset.pronto = 1;
      t.firstChild.replaceWith(icone(ic, ic === b.icone ? b : null));
      n.textContent = nome;
    }
  }
}

// Botões de liga e desliga mudam na hora do toque. Os players demoram a confirmar: até lá, a leitura antiga não vale.
const INVERTE = /^(tocar|mudo|microfone|sp_tocar|sp_aleatorio|obs_(mic|som|camera)(:.*)?)$/,
  previsto = {};

function prever(k) {
  if (k) mexeu++;
  if (!INVERTE.test(k) || estado[k] == null) return;
  estado[k] = !estado[k];
  if (/^(sp_)?(tocar|aleatorio)$/.test(k)) previsto[k] = {v: estado[k], ate: Date.now() + 2500};
  pintar();
}

function desfazer(k) {
  if (!INVERTE.test(k) || estado[k] == null) return;
  delete previsto[k];
  estado[k] = !estado[k];
  pintar();
}

function aceitar(novo) {
  for (const k in novo) {
    const p = previsto[k];
    if (p && !!novo[k] !== p.v && Date.now() < p.ate) continue;
    estado[k] = novo[k];
  }
  pintar();
}

async function lerEstado() {
  const antes = mexeu;
  try {
    const d = await api('/api/estado');
    if (antes === mexeu) aceitar(d);
  } catch {}
}
