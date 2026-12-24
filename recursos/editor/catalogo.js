// O que um botão pode fazer, com os nomes, ícones e cores que o editor mostra.
class Erro extends Error {}

const ACOES = ['app', 'navegador', 'abrir', 'comando', 'teclas', 'midia', 'volume', 'janela', 'captura', 'spotify',
  'obs', 'saida', 'som_app', 'tela', 'passos', 'painel'];
// painel: [símbolo, nome na lista, nome em frases]
const PAINEIS = {
  spotify: ['nota', 'Player: capa, música e volume', 'O player do Spotify'],
  obs: ['live', 'Painel da live: tempo, cena e gravação', 'O painel da live'],
  volumes: ['mais', 'Volume de todos os programas', 'A lista de volumes'],
  volume: ['mais', 'Volume geral', 'O volume'],
  saidas: ['saida', 'Escolha da saída de som', 'A escolha de saída'],
  cpu: ['sistema', 'Processador', 'O medidor de processador'],
  memoria: ['memoria', 'Memória', 'O medidor de memória'],
  temperatura: ['termometro', 'Temperatura', 'O medidor de temperatura'],
  video: ['video', 'Placa de vídeo', 'O medidor da placa de vídeo'],
  disco: ['disco', 'Disco', 'O medidor de disco'],
  rede: ['rede', 'Rede: download e upload', 'O medidor de rede'],
  relogio: ['relogio', 'Relógio', 'O relógio'],
  clima: ['nuvem', 'Clima', 'O clima'],
  jogos: ['controle', 'Jogos da Steam', 'A lista de jogos'],
};
const NOTAS = {
  spotify: 'Baixo, ele mostra capa, música e andamento. Com mais altura, mostra também o tempo e o volume.',
  obs: 'Baixo, ele mostra só o tempo no ar. Com mais altura, mostra também a cena e a gravação.',
  volumes: 'Se houver muitos programas, a lista rola com o dedo.',
  volume: 'Aparecem aqui os programas que estão com som agora. Se faltar um, deixe-o tocando algo e clique na peça '
    + 'de novo.',
  memoria: 'Com 4 de largura e 3 de altura, mostra RAM, VRAM e disco em barras. Menor, mostra um gráfico.',
  video: 'Temperatura, watts e VRAM só aparecem se a sua placa informar.',
  relogio: 'Usa a hora do celular.',
  clima: 'Com mais altura, mostra as próximas horas e os próximos dias.',
  jogos: 'Mostra os jogos instalados neste PC, os últimos jogados primeiro. Um toque abre o jogo, e a lista rola para '
    + 'cima.',
  cenas: 'Os nomes vêm direto do OBS. Se houver mais cenas do que espaço, o celular cria outra tela com todas.',
};
const AZUL = '#1d5fbf', VERDE = '#1c7a35', ROXO = '#5145cd', LARANJA = '#c2410c', PETROLEO = '#0e7490',
  VERMELHO = '#b4232f';
const CORES_BOTAO = [['', 'Cinza-escuro'], [AZUL, 'Azul'], [PETROLEO, 'Verde-azulado'], [VERDE, 'Verde'],
  [ROXO, 'Roxo'], [LARANJA, 'Laranja'], [VERMELHO, 'Vermelho']];

const opcao = (nome, icone, acao, cor = '', sugestao = '', grupo = '') =>
  ({nome, icone, acao, cor, sugestao: sugestao || nome, grupo});
const paineis = (...nomes) => nomes.map(n =>
  opcao(PAINEIS[n][1], PAINEIS[n][0], n === 'volume' ? {painel: n, alvo: ''} : {painel: n}));

const LISTAS = {
  painel: [
    ...paineis('volumes', 'volume', 'saidas', 'cpu', 'memoria', 'temperatura', 'video', 'disco', 'rede'),
    opcao('Relógio digital', 'relogio', {painel: 'relogio', estilo: 'digital'}),
    opcao('Relógio de ponteiro', 'relogio', {painel: 'relogio', estilo: 'ponteiro'}),
    opcao('Clima da sua cidade', 'nuvem', {painel: 'clima'}),
    ...paineis('jogos'),
    opcao('Player do Spotify', 'nota', {painel: 'spotify'}),
    opcao('Painel da live', 'live', {painel: 'obs'})],
  som: [
    opcao('Aumentar volume', 'mais', {volume: 'aumentar', repetir: true}, LARANJA, 'Vol +', 'Som do PC'),
    opcao('Diminuir volume', 'menos', {volume: 'diminuir', repetir: true}, LARANJA, 'Vol −', 'Som do PC'),
    opcao('Silenciar o som', 'mudo', {volume: 'mudo'}, LARANJA, 'Mudo', 'Som do PC'),
    opcao('Trocar para a próxima saída de som', 'saida', {saida: 'proxima'}, LARANJA, 'Trocar saída', 'Som do PC'),
    opcao('Silenciar o microfone', 'microfone', {volume: 'microfone'}, PETROLEO, 'Microfone', 'Microfone')],
  midia: [
    opcao('Tocar ou pausar', 'tocar', {midia: 'tocar'}, VERDE, 'Play'),
    opcao('Próxima', 'proxima', {midia: 'proxima'}, ROXO),
    opcao('Anterior', 'anterior', {midia: 'anterior'}, ROXO)],
  janela: [
    opcao('Minimizar', 'minimizar', {janela: 'minimizar'}, AZUL),
    opcao('Minimizar tudo', 'mintudo', {janela: 'minimizar_tudo'}, AZUL),
    opcao('Maximizar', 'maximizar', {janela: 'maximizar'}, AZUL),
    opcao('Tela cheia', 'expandir', {teclas: 'f11'}, AZUL),
    opcao('Trocar janela', 'janelas', {teclas: 'alt+tab'}, AZUL),
    opcao('Fechar janela', 'fechar', {janela: 'fechar'}, VERMELHO),
    opcao('Captura de tela', 'captura', {captura: 'tela'}, ROXO),
    // O comando certo para cada sistema vem do servidor, em prepararCatalogo.
    opcao('Bloquear o computador', 'cadeado', {comando: ''}, '#5b6577', 'Bloquear')],
  spotify: [
    ...paineis('spotify'),
    opcao('Tocar ou pausar', 'tocar', {spotify: 'tocar'}, VERDE, 'Play'),
    opcao('Próxima', 'proxima', {spotify: 'proxima'}),
    opcao('Anterior', 'anterior', {spotify: 'anterior'}),
    opcao('Aleatório', 'aleatorio', {spotify: 'aleatorio'}),
    opcao('Repetir', 'repetir', {spotify: 'repetir'}),
    opcao('Músicas curtidas', 'coracao', {abrir: 'spotify:collection:tracks'}, '', 'Curtidas'),
    opcao('Aumentar volume do Spotify', 'mais', {spotify: 'aumentar', repetir: true}, '', 'Vol +'),
    opcao('Diminuir volume do Spotify', 'menos', {spotify: 'diminuir', repetir: true}, '', 'Vol −'),
    opcao('Abrir o Spotify', 'spotify', {spotify: 'abrir'}, '', 'Abrir')],
  obs: [
    ...paineis('obs').map(o => ({...o, grupo: 'Transmissão'})),
    opcao('Iniciar e encerrar a live', 'live', {obs: 'live', segurar: true}, '', 'Iniciar live', 'Transmissão'),
    opcao('Gravar', 'gravar', {obs: 'gravar'}, '', '', 'Transmissão'),
    opcao('Lista de cenas', 'cena', {obs: 'cenas'}, '', 'Cenas', 'Transmissão'),
    opcao('Microfone da live', 'microfone', {obs: 'mic'}, PETROLEO, 'Mic da live', 'Microfone'),
    opcao('Som do PC na live', 'mais', {obs: 'som'}, LARANJA, 'Som do PC', 'Som do PC'),
    opcao('Câmera', 'camera', {obs: 'camera'}, PETROLEO, '', 'Câmera')],
};
// Dentro de uma sequência nada inverte: cada ação diz se é para ligar ou desligar.
const EM_SEQUENCIA = {
  som: [...LISTAS.som.filter(o => !['mudo', 'microfone'].includes(o.acao.volume)),
    opcao('Silenciar o som', 'mudo', {volume: 'mudo', modo: 'desligar'}, '', '', 'Som do PC'),
    opcao('Ligar o som', 'mais', {volume: 'mudo', modo: 'ligar'}, '', '', 'Som do PC'),
    opcao('Silenciar o microfone', 'micmudo', {volume: 'microfone', modo: 'desligar'}, '', '', 'Microfone'),
    opcao('Ligar o microfone', 'microfone', {volume: 'microfone', modo: 'ligar'}, '', '', 'Microfone')],
  midia: LISTAS.midia,
  janela: LISTAS.janela,
  spotify: LISTAS.spotify.filter(o => !('painel' in o.acao)),
  obs: [
    ['Iniciar a live', 'live', 'live', 'ligar', 'Transmissão'],
    ['Encerrar a live', 'live', 'live', 'desligar', 'Transmissão'],
    ['Começar a gravar', 'gravar', 'gravar', 'ligar', 'Transmissão'],
    ['Parar de gravar', 'gravar', 'gravar', 'desligar', 'Transmissão'],
    ['Silenciar o microfone da live', 'micmudo', 'mic', 'desligar', 'Microfone'],
    ['Ligar o microfone da live', 'microfone', 'mic', 'ligar', 'Microfone'],
    ['Silenciar o som do PC na live', 'mudo', 'som', 'desligar', 'Som do PC'],
    ['Ligar o som do PC na live', 'mais', 'som', 'ligar', 'Som do PC'],
    ['Mostrar a câmera', 'camera', 'camera', 'ligar', 'Câmera'],
    ['Esconder a câmera', 'camera', 'camera', 'desligar', 'Câmera'],
  ].map(([nome, icone, obs, modo, grupo]) => opcao(nome, icone, {obs, modo}, '', '', grupo)),
};
const CATEGORIAS = [
  ['tela', 'Abrir tela ou pasta', 'pasta'], ['passos', 'Várias ações', 'raio'], ['painel', 'Painéis', 'sistema'],
  ['app', 'Aplicativo', 'abrir'], ['jogo', 'Jogo da Steam', 'controle'], ['navegador', 'Site', 'globo'], ['teclas', 'Atalho de teclado', 'janelas'],
  ['som', 'Som e microfone', 'mais'], ['midia', 'Mídia', 'tocar'], ['janela', 'Janelas e sistema', 'maximizar'],
  ['spotify', 'Spotify', 'nota'], ['obs', 'OBS', 'live'], ['abrir', 'Arquivo ou pasta', 'pasta'],
  ['comando', 'Comando', 'cena']];
// Ações do OBS em que se escolhe a fonte: [pergunta, nome curto, símbolo, plural]
const FONTES = {
  mic: ['Qual microfone?', 'Microfone', 'microfone', 'os microfones'],
  som: ['Qual som do PC?', 'Som do PC', 'mais', 'os sons do PC'],
  camera: ['Qual câmera?', 'Câmera', 'camera', 'as câmeras'],
};
const TITULOS = {spotify: 'Spotify', discord: 'Discord', whatsapp: 'WhatsApp', vscode: 'VS Code', steam: 'Steam',
  obs: 'OBS Studio'};
const SIMBOLOS = {
  nuvem: 'Nuvem', rede: 'Rede', anterior: 'Anterior', proxima: 'Próxima', tocar: 'Tocar', pausar: 'Pausar',
  menos: 'Volume baixo', mais: 'Volume alto', mudo: 'Mudo', microfone: 'Microfone', micmudo: 'Microfone mudo',
  live: 'Transmissão', globo: 'Globo', video: 'Vídeo', pasta: 'Pasta', cadeado: 'Cadeado', copiar: 'Copiar',
  colar: 'Colar', desfazer: 'Desfazer', aleatorio: 'Aleatório', repetir: 'Repetir', coracao: 'Coração',
  gravar: 'Gravar', cena: 'Monitor', camera: 'Câmera', abrir: 'Abrir', nota: 'Música', expandir: 'Tela cheia',
  maximizar: 'Maximizar', minimizar: 'Minimizar', mintudo: 'Minimizar tudo', fechar: 'Fechar', captura: 'Captura',
  janelas: 'Janelas', saida: 'Fone de ouvido', sistema: 'Processador', memoria: 'Memória', termometro: 'Termômetro',
  disco: 'Disco', raio: 'Raio', espera: 'Espera', relogio: 'Relógio', controle: 'Controle'};
const EMOJIS = ('🎮 🎧 🎵 🎬 🎤 🎙 📷 📸 🔴 🟢 ⭐ ❤ 🔥 💡 🔔 🔕 💬 📞 📧 📅 📌 📎 📝 📚 📁 💾 💻 🖥 🖨 🖱 🏠 🏫 💼 🛒 💰 📈 🔍 🔒 '
  + '🔑 🛠 🧪 🚀 🤖 👾 🕹 🏆 ⚽ ☕ 🍕 😀 😎 😂 👍 👎 👏 🙏 🎉 ✅ ❌ ⏰ ⏳ 🌙 🌐 🔋').split(' ');
const POPULARES = ('spotify discord steam obsstudio brave whatsapp youtube telegram twitch instagram netflix firefox '
  + 'googlechrome github figma blender gimp notion epicgames riotgames reddit tiktok gmail googledrive '
  + 'vlcmediaplayer androidstudio intellijidea docker python linux krita audacity inkscape kdenlive lutris '
  + 'heroicgameslauncher x facebook googlemeet zoom claude trello crunchyroll ubisoft roblox').split(' ');

// --- teclas ---
const MODIFICADORES = ['ctrl', 'shift', 'alt', 'super'];
const NOMES_TECLAS = {
  ctrl: 'Ctrl', shift: 'Shift', alt: 'Alt', super: 'Super', esc: 'Esc', backspace: 'Backspace', tab: 'Tab',
  enter: 'Enter', espaco: 'Espaço', print: 'Print Screen', home: 'Home', end: 'End', pageup: 'Page Up',
  pagedown: 'Page Down', insert: 'Insert', delete: 'Delete', cima: '↑', baixo: '↓', esquerda: '←', direita: '→',
  menos: '-', igual: '=', abrecolchete: '[ (posição)', fechacolchete: '] (posição)', pontoevirgula: '; (posição)',
  apostrofo: "' (posição)", crase: '` (posição)', contrabarra: '\\ (posição)', virgula: ',', ponto: '.',
  barra: '/ (posição)', intl1: 'Tecla extra 1', intl2: 'Tecla extra 2', numvezes: 'Num *', nummenos: 'Num -',
  nummais: 'Num +', numponto: 'Num .', numenter: 'Num Enter', numdividir: 'Num /'};
// O navegador informa a posição física da tecla, que é o que o Deck aciona.
const DO_NAVEGADOR = {
  Escape: 'esc', Backspace: 'backspace', Tab: 'tab', Enter: 'enter', Space: 'espaco', PrintScreen: 'print',
  Home: 'home', End: 'end', PageUp: 'pageup', PageDown: 'pagedown', Insert: 'insert', Delete: 'delete',
  ArrowUp: 'cima', ArrowDown: 'baixo', ArrowLeft: 'esquerda', ArrowRight: 'direita', Minus: 'menos', Equal: 'igual',
  BracketLeft: 'abrecolchete', BracketRight: 'fechacolchete', Semicolon: 'pontoevirgula', Quote: 'apostrofo',
  Backquote: 'crase', Backslash: 'contrabarra', Comma: 'virgula', Period: 'ponto', Slash: 'barra', IntlRo: 'intl1',
  IntlBackslash: 'intl2', NumpadMultiply: 'numvezes', NumpadSubtract: 'nummenos', NumpadAdd: 'nummais',
  NumpadDecimal: 'numponto', NumpadEnter: 'numenter', NumpadDivide: 'numdividir',
  ControlLeft: 'ctrl', ControlRight: 'ctrl', ShiftLeft: 'shift', ShiftRight: 'shift', AltLeft: 'alt',
  MetaLeft: 'super', MetaRight: 'super'};

function teclaDoCodigo(codigo) {
  if (tem(DO_NAVEGADOR, codigo)) return DO_NAVEGADOR[codigo];
  const m = /^(?:Key([A-Z])|Digit(\d)|Numpad(\d)|(F\d{1,2}))$/.exec(codigo);
  return m ? (m[1] || m[2] || (m[3] ? 'num' + m[3] : m[4])).toLowerCase() : null;
}
const nomeTecla = t => tem(NOMES_TECLAS, t) ? NOMES_TECLAS[t] : /^num\d$/.test(t) ? 'Num ' + t[3] : t.toUpperCase();
const verTeclas = v => v.split('+').map(t => nomeTecla(t.trim().toLowerCase())).join(' + ');

// --- o que vem do servidor ---
const PC = {windows: false, teclas: []};
let LOGOS = {}, logosPorNome = new Map();

function prepararCatalogo({windows, bloquear, teclas}, logos) {
  Object.assign(PC, {windows, teclas});
  NOMES_TECLAS.super = windows ? 'Windows' : 'Super';
  LISTAS.janela.find(o => o.icone === 'cadeado').acao = {comando: bloquear};
  if (logos) {
    LOGOS = logos;
    logosPorNome = new Map(Object.entries(logos).reverse().map(([k, v]) => [norma(v[0]), k]));
  }
}

// --- nomes e ícones ---
/** Só letras sem acento e números, para comparar e buscar nomes. */
const norma = texto => (texto || '').normalize('NFD').toLowerCase().replace(/[^a-z0-9]/g, '');

/** Logo com o nome de um aplicativo ou site, ou "". */
function logoDe(nome) {
  const n = norma(nome);
  if (!n) return '';
  for (const k of [n, n.replace(/(web|desktop|browser|studio)$/, ''), n + 'studio'])
    if (k && tem(LOGOS, k)) return 'logo:' + k;
  return logosPorNome.has(n) ? 'logo:' + logosPorNome.get(n) : '';
}

const capitalizar = t => t.charAt(0).toUpperCase() + t.slice(1).toLowerCase();

function nomeIcone(i) {
  if (i.startsWith('img:')) return 'Imagem';
  if (i.startsWith('logo:')) return tem(LOGOS, i.slice(5)) ? LOGOS[i.slice(5)][0] : 'Logo';
  return tem(SIMBOLOS, i) ? SIMBOLOS[i] : tem(TITULOS, i) ? TITULOS[i] : tem(L, i) ? capitalizar(i) : i;
}

/** Um botão de jogo abre o endereço dele na Steam. jogoDe diz o número do jogo, ou undefined. */
const abrirJogo = id => ({abrir: 'steam://rungameid/' + id});
const jogoDe = b => /^steam:\/\/rungameid\/(\d+)$/.exec(b.abrir)?.[1];

const chaveAcao = b => ACOES.find(k => k in b);

function mesma(b, a) {
  const k = chaveAcao(a);
  return chaveAcao(b) === k && b[k] === a[k]
    && ['alvo', 'modo', 'estilo'].every(c => (b[c] || '') === (a[c] || ''));
}

/** {categoria, opcao} de uma ação que está nas listas prontas, ou {}. */
function daLista(b) {
  for (const listas of b.modo ? [EM_SEQUENCIA, LISTAS] : [LISTAS])
    for (const [categoria, opcoes] of Object.entries(listas)) {
      const o = opcoes.find(o => mesma(b, o.acao));
      if (o) return {categoria, opcao: o};
    }
  return {};
}

/** Nome da fonte do OBS, se couber no botão. Os nomes automáticos do OBS são compridos demais. */
const nomeDaFonte = b => b.fonte && b.fonte.length <= 16 ? b.fonte : '';

/** Nomes que dependem do PC: aplicativos instalados, saídas de som e as telas do usuário. */
class Catalogo {
  constructor() {
    Object.assign(this, {apps: [], jogos: [], apelidos: {}, saidas: [], sons: [], cfg: {paginas: []}, navegadores: {lista: [],
      padrao: {nome: '', botao: {nome: 'Navegador', icone: 'globo'}}, automaticos: {nomes: [], icones: []}}});
  }

  app(ident) {
    ident = String(ident || '');
    const apelidos = tem(this.apelidos, ident.toLowerCase()) ? this.apelidos[ident.toLowerCase()] : null;
    const ids = apelidos?.length ? apelidos : [ident];
    return this.apps.find(a => ids.includes(a.id))
      || (apelidos?.length ? this.apps.find(a => norma(a.nome).startsWith(norma(ident))) : undefined);
  }

  nomePrograma(ident) {
    const curto = ident.toLowerCase();
    return tem(TITULOS, curto) ? TITULOS[curto] : this.app(ident)?.nome || ident;
  }

  /** Nome do jogo que o botão abre, ou '' se ele não está mais instalado. */
  nomeJogo(b) {
    return this.jogos.find(j => j.id === jogoDe(b))?.nome || '';
  }

  /** Nome do navegador que o botão escolheu, ou '' se ele usa o da aba Conexão. */
  nomeNavegador(b) {
    return this.navegadores.lista.find(n => n.id === b.em?.id)?.nome || '';
  }

  /** {nome, icone} do navegador que o botão abre: o dele, o da aba Conexão ou o padrão do sistema. */
  navegadorDe(b) {
    const {lista, padrao, atual} = this.navegadores, {cfg} = this, achar = e => e && lista.find(n => n.id === e.id);
    // Sem escolha feita aqui, pode valer o Brave, de uma versão anterior.
    return (achar(b.em) || achar(cfg.navegador || 'perfil_brave' in cfg && atual) || padrao).botao;
  }

  /** [texto, símbolo] do que o botão faz. */
  descrever(b) {
    const k = chaveAcao(b), o = k && daLista(b).opcao, v = b[k];
    if (!k) return ['Escolha uma ação', ''];
    if (o) return [o.nome + (b.fonte ? ': ' + b.fonte : ''), o.icone];
    switch (k) {
      case 'tela': {
        const p = this.cfg.paginas.find(p => p.id === v);
        if (!p) return ['Tela que não existe', 'pasta'];
        return [(b.por_cima ? 'Abrir por cima: ' : p.pasta ? 'Abrir pasta: ' : 'Abrir tela: ') + p.nome, p.pasta ? 'pasta' : 'cena'];
      }
      case 'passos': return [`Várias ações (${v.length})`, 'raio'];
      case 'som_app': {
        const texto = {ligar: 'Ligar o som: ', desligar: 'Silenciar: '}[b.modo] || 'Silenciar ou ligar: ';
        return [texto + (b.programa || v), b.modo === 'ligar' ? 'mais' : 'mudo'];
      }
      case 'painel': {
        const [simbolo, nome] = tem(PAINEIS, v) ? PAINEIS[v] : ['', v];
        return [b.alvo ? 'Volume: ' + (b.nome || b.alvo) : nome, simbolo];
      }
      case 'saida': return ['Usar saída: ' + (this.saidas.find(s => s.id === v)?.nome || v), 'saida'];
      case 'app': return ['Abrir ' + this.nomePrograma(v), 'abrir'];
      case 'navegador': {
        const nome = this.nomeNavegador(b);
        return [v ? 'Abrir site' + (nome && ` (${nome})`) : 'Abrir o ' + (nome || 'navegador'), 'globo'];
      }
      case 'teclas': return ['Atalho ' + verTeclas(v), 'janelas'];
      case 'abrir': if (jogoDe(b)) return ['Abrir jogo' + (this.nomeJogo(b) && ': ' + this.nomeJogo(b)), 'controle'];
        return ['Abrir arquivo ou pasta', 'pasta'];
    }
    return ['Executar comando', 'cena'];
  }

  /** Nome, ícone e cor que combinam com a ação, para quem não quer escolher. */
  sugestao(b) {
    const k = chaveAcao(b), v = b[k], o = daLista(b).opcao;
    if (o) return {nome: nomeDaFonte(b) || o.sugestao, icone: o.icone, cor: o.cor};
    const s = {nome: '', icone: '', cor: ''};
    if (k === 'saida') {
      Object.assign(s, {nome: this.saidas.find(x => x.id === v)?.nome || 'Saída', icone: 'saida', cor: LARANJA});
    } else if (k === 'tela') {
      const p = this.cfg.paginas.find(p => p.id === v);
      Object.assign(s, {nome: p?.nome || '', icone: p && !p.pasta ? 'cena' : 'pasta'});
    } else if (k === 'passos') {
      Object.assign(s, {nome: 'Várias ações', icone: 'raio', cor: ROXO});
    } else if (k === 'som_app') {
      Object.assign(s, {nome: 'Mudo ' + (b.programa || v), icone: logoDe(b.programa) || 'mudo'});
    } else if (k === 'app') {
      const nome = tem(TITULOS, v.toLowerCase()) || this.app(v) ? this.nomePrograma(v) : '';
      Object.assign(s, {nome, icone: tem(L, v) ? v : logoDe(nome), app: this.app(v)});
    } else if (k === 'navegador' && !v) {
      Object.assign(s, this.navegadorDe(b));
    } else if (k === 'navegador') {
      let host = '';
      try { host = new URL(v).hostname.replace(/^www\./, '') } catch { /* endereço ainda incompleto */ }
      const partes = host.split('.'), parte = partes.at(-2) || '', logo = logoDe(partes[0]) || logoDe(parte);
      Object.assign(s, {nome: logo ? LOGOS[logo.slice(5)][0] : parte ? capitalizar(parte) : '', icone: logo || 'globo'});
    } else if (k === 'teclas') {
      Object.assign(s, {nome: verTeclas(v).replaceAll(' (posição)', ''), icone: 'janelas'});
    } else if (jogoDe(b)) {
      Object.assign(s, {nome: this.nomeJogo(b), app: true});  // a capa vira o ícone, como nos aplicativos
    } else if (k === 'abrir') {
      const nome = v.replace(/[\\/]+$/, '').split(/[\\/]/).at(-1).replace('~', 'Arquivos');
      Object.assign(s, {nome, icone: 'pasta'});
    } else s.icone = 'cena';
    s.nome = s.nome.slice(0, 60);
    return s;
  }
}
