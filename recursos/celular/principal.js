// Liga as partes: painéis, troca de tela sozinha, tela acesa e as leituras que se repetem.
// Como montar cada painel e de onde vêm os dados dele.
const PECAS = {spotify: [faixa, lerSpotify], obs: [painel, lerObs]};
for (const k of ['volumes', 'volume']) PECAS[k] = [montarVolume, lerSom];
PECAS.saidas = [montarSaidas, lerSom];
for (const k in MEDIR) PECAS[k] = [montarMedidor, lerPc];
PECAS.relogio = [montarRelogio];
PECAS.clima = [montarClima, lerClima];
PECAS.jogos = [montarJogos, lerJogos];
// --- troca de tela conforme o programa em uso no PC ---
let temFoco = false,
  vezFoco = null,
  aberta = null, // {tela: a que o programa em uso abriu, antes: onde o celular estava}
  dedos = 0,
  ultimoToque = 0;
for (const t of ['touchstart', 'touchend', 'touchcancel'])
  document.addEventListener(
    t,
    e => {
      dedos = e.touches.length;
      ultimoToque = Date.now();
    },
    {passive: true}
  );

/** Refazer a tela embaixo do dedo perderia o toque. */
const tocando = () => dedos > 0 && Date.now() - ultimoToque < 3000;

async function lerFoco() {
  let d;
  try {
    d = await api('/api/foco');
  } catch {
    return;
  }
  if (d.vez === vezFoco) return;
  // Trocar a tela embaixo do dedo faria apertar o botão errado: espera parar de tocar.
  if (d.versao !== versao || dedos || Date.now() - ultimoToque < 1500) return;
  vezFoco = d.vez;
  const aqui = secaoAtual()?.dono,
    nova = paginasAtuais[d.tela]?.id,
    antes = aberta?.tela === aqui ? aberta.antes : null; // se a pessoa já foi para outra tela, não há o que desfazer
  aberta = null;
  if (nova == null) {
    if (antes) voltarPara(antes);
  } else if (antes || nova !== aqui) {
    aberta = {tela: nova, antes: antes || ondeEstou()};
    abrirTela(d.tela);
  }
}

// Mantém a tela do celular acesa. O navegador só permite pelo cabo (localhost) ou em https, e
// solta o bloqueio quando a página sai da frente, por isso pede de novo ao voltar.
let acesa = null;

async function manterAcesa() {
  if (document.hidden || acesa || !navigator.wakeLock) return;
  try {
    const w = await navigator.wakeLock.request('screen');
    acesa = w;
    w.onrelease = () => {
      if (acesa === w) acesa = null;
    };
  } catch {}
}

manterAcesa();
setInterval(manterAcesa, 15000);
document.addEventListener('pointerup', manterAcesa);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) {
    manterAcesa();
    lerEstado();
  }
});

let larg = 0,
  parada = 0; // o número da tela à vista, para continuar nela quando o celular gira
main.addEventListener(
  'scroll',
  () => {
    // Ao girar, o navegador mexe na posição antes de o Deck saber da largura nova: essa não vale.
    if (main.clientWidth === larg) parada = telaAtual();
    marcar();
  },
  {passive: true}
);
new ResizeObserver(() => {
  larg = main.clientWidth;
  main.scrollTo({left: parada * larg, behavior: 'instant'});
  marcar();
  arrumarCima();
}).observe(main);
cheia.onclick = async () => {
  try {
    if (document.fullscreenElement) return await document.exitFullscreen();
    await document.documentElement.requestFullscreen();
  } catch {
    return avisar('Este navegador não permite tela cheia');
  }
  try {
    await screen.orientation.lock('landscape');
  } catch {}
  if (!navigator.wakeLock) avisar('Neste endereço a tela pode apagar. Pelo cabo USB ela fica acesa');
};

let versao = '',
  pagina = '';

async function buscarBotoes() {
  try {
    const d = await api('/api/botoes'),
      s = JSON.stringify(d.paginas);
    if (offline) {
      offline = false;
      avisar('');
    }
    if (pagina && pagina !== d.pagina) return location.reload();
    pagina = d.pagina;
    if (s !== ultimo) {
      if (tocando()) return;
      ultimo = s;
      desenhar(d.paginas);
      lerEstado();
    }
    versao = d.versao;
    temFoco = d.foco;
  } catch (x) {
    offline = true;
    avisar(x.message, true);
  }
}

(async () => {
  for (;;) {
    try {
      await entrar();
      break;
    } catch (x) {
      offline = true;
      avisar(x.message, true);
      await dormir(2000);
    }
  }
  for (;;) {
    await buscarBotoes();
    await dormir(4000);
  }
})();

(async () => {
  for (;;) {
    if (temFoco && !document.hidden && !offline) await lerFoco();
    await dormir(700);
  }
})();

(async () => {
  for (;;) {
    if (!document.hidden && !offline && comEstado.length) await lerEstado();
    await dormir(2000);
  }
})();

(async () => {
  for (;;) {
    const tela = secaoAtual();
    if (!document.hidden && !offline) {
      const ler = new Set([...(tela?.ler || []), ...(cima?.s.ler || [])]);
      if (Object.keys(pendente).length) ler.add(lerObs);
      for (const f of ler) await f();
    }
    await dormir(1000);
  }
})();
