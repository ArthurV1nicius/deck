// Os botões: toque, segurar, repetir, várias ações e a aparência conforme o estado no PC.
let limparVolume = () => {};
// {botão: número da sequência em andamento}. Fica fora do botão porque a tela pode ser refeita no meio dela.
const andando = new Map();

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
  let toque = null,
    ocupado = false;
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
  const apertar = async () => {
    if (b.abre !== undefined) {
      b.abre == null ? avisar('Esta tela não existe mais') : abrirTela(b.abre);
      return true;
    }
    if (andando.has(url)) {
      try {
        await api('/sequencia/parar/' + andando.get(url), 'POST');
      } catch (x) {
        avisar(x.message);
      }
      return true;
    }
    if (ocupado) return true;
    if (pendente[b.estado]) {
      avisar('Aguarde o OBS terminar');
      return false;
    }
    ocupado = true;
    const alvo = b.obs === 'live' || b.obs === 'gravar' ? !estado[b.estado] : null;
    prever(b.estado);
    try {
      const d = await api(url, 'POST', {
        'X-Versao': versao,
        ...(b.obs ? {'X-Ativo': estado[b.estado] ? '1' : '0'} : {})
      });
      if (d.volume != null) mostrarVolume(d.volume);
      if (d.texto) avisar(d.texto, false, true);
      if (d.sequencia) return await seguir(d.sequencia);
      if (b.estado === 'sp_aumentar' || b.estado === 'sp_diminuir') lerVolumeSpotify();
      else if (b.obs || b.cena) {
        if (alvo != null) {
          pendente[b.estado] = {alvo, ate: Date.now() + 15000};
          pintar();
          pintarObs();
        }
        await dormir(150);
        lerObs();
      } else if (b.estado?.startsWith('sp_')) {
        await dormir(250);
        lerSpotify();
      } else if (b.estado) {
        if (b.estado === 'tocar') await dormir(250);
        lerEstado();
      }
      return true;
    } catch (x) {
      if (x.codigo === 409) buscarBotoes();
      if (previsto[b.estado]) {
        delete previsto[b.estado];
        estado[b.estado] = !estado[b.estado];
        pintar();
      }
      avisar(x.message);
      e.classList.add('erro');
      setTimeout(() => e.classList.remove('erro'), 700);
      return false;
    } finally {
      ocupado = false;
    }
  };
  const soltar = () => {
    clearTimeout(toque?.espera);
    toque = null;
    e.classList.remove('ativo', 'segurando');
  };
  e.onpointerdown = v => {
    if (v.button || toque) return;
    const meu = (toque = {x: v.clientX, y: v.clientY, repetiu: false});
    e.classList.add('ativo');
    if (b.segurar) {
      e.classList.add('segurando');
      meu.espera = setTimeout(() => {
        soltar();
        navigator.vibrate?.(40);
        apertar();
      }, 1000);
    }
    // Segurar parado repete; arrastar vira deslize e cancela.
    if (b.repetir)
      meu.espera = setTimeout(async () => {
        meu.repetiu = true;
        while (toque === meu && e.isConnected && (await apertar())) await dormir(90);
      }, 350);
  };
  e.onpointermove = v => {
    if (toque && Math.hypot(v.clientX - toque.x, v.clientY - toque.y) > FOLGA) soltar();
  };
  e.onpointerup = () => {
    const valeu = toque && !toque.repetiu;
    soltar();
    if (valeu && b.segurar) avisar('Segure por 1 segundo');
    else if (valeu) {
      navigator.vibrate?.(15);
      apertar();
    }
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

// Play/Pausar muda na hora do toque; enquanto o player não confirma, a leitura antiga é ignorada.
const previsto = {};

function prever(k) {
  if ((k !== 'tocar' && k !== 'sp_tocar') || estado[k] == null) return;
  const v = !estado[k];
  estado[k] = v;
  previsto[k] = {v, ate: Date.now() + 2500};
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
  try {
    aceitar(await api('/api/estado'));
  } catch {}
}
