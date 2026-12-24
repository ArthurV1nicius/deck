// O que está sendo editado: telas, peças, seleção e o histórico do Desfazer. Nada aqui mexe na página.

// Menor tamanho e tamanho inicial de cada painel: [w mínimo, h mínimo, w, h]. Vem do servidor (grade.py).
let REGRAS = {};

/** Tamanhos permitidos da peça, ou undefined para um botão comum. */
const regra = b => 'painel' in b ? REGRAS[b.painel] : b.obs === 'cenas' ? REGRAS.cenas : undefined;
const tamanho = b => regra(b) ? [b.w ?? 2, b.h ?? 2] : [2, 2];
const ehBotao = b => !regra(b);
/** De quantos em quantos espaços a peça anda. Só os painéis ficam entre dois botões. */
const passoDe = b => 'painel' in b ? 1 : 2;

function igual(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== 'object' || typeof b !== 'object' || Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a);
  return ka.length === Object.keys(b).length && ka.every(k => tem(b, k) && igual(a[k], b[k]));
}

function cabe(b) {
  const [w, h] = tamanho(b);
  return b.x >= 0 && b.y >= 0 && b.x + w <= COLUNAS && b.y % LINHAS + h <= LINHAS;
}

function batem(a, b) {
  const [la, aa] = tamanho(a), [lb, ab] = tamanho(b);
  return a.x < b.x + lb && b.x < a.x + la && a.y < b.y + ab && b.y < a.y + aa;
}

const livre = (botoes, p) => cabe(p) && !botoes.some(o => batem(o, p));

function lugares(quadro, p) {
  const lista = [], d = passoDe(p);
  for (let y = 0; y < LINHAS; y += d) for (let x = 0; x < COLUNAS; x += d) lista.push({...p, x, y: y + quadro * LINHAS});
  return lista;
}

/** A peça em todos os tamanhos possíveis, do pedido até o menor. */
function tamanhos(b, largura, altura) {
  const r = regra(b), lista = [], d = passoDe(b);
  if (!r) return [b];
  for (let h = altura || r[3]; h >= r[1]; h -= d) for (let w = largura || r[2]; w >= r[0]; w -= d) lista.push({...b, w, h});
  return lista.sort((a, b) => b.w * b.h - a.w * a.h);
}

function primeiroLivre(botoes, b) {
  for (let q = 0; q < quadros(botoes); q++) {
    const p = lugares(q, b).find(p => livre(botoes, p));
    if (p) return p;
  }
  return null;
}

/** O primeiro tamanho, do maior para o menor, que tem lugar. */
function primeiroQueCabe(botoes, todos) {
  for (const t of todos) {
    const p = primeiroLivre(botoes, t);
    if (p) return p;
  }
  return null;
}

/** Troca a peça b (null, se for nova) por nova; o que estiver embaixo sai da frente.
    Devolve a lista nova, ou null se não couber. */
function encaixar(botoes, b, nova) {
  if (!cabe(nova)) return null;
  const lista = b ? botoes.map(o => o === b ? nova : o) : [...botoes, nova];
  const outros = botoes.filter(o => o !== b), saem = outros.filter(o => batem(o, nova));
  if (!saem.length) return lista;
  const trocas = new Map(), final = () => lista.map(o => trocas.get(o) || o);  // {peça: ela na posição nova}
  const area = o => tamanho(o)[0] * tamanho(o)[1];
  // Painel andando para o lado: os botões das mesmas linhas deslizam e mantêm a ordem.
  if (b && !ehBotao(nova) && saem.every(ehBotao) && b.y === nova.y && tamanho(b)[1] === tamanho(nova)[1]) {
    const fixos = outros.filter(o => !ehBotao(o));
    let deu = true;
    for (let y = nova.y - nova.y % 2; y < nova.y + tamanho(nova)[1]; y += 2) {
      const vagas = p => [0, 2, 4, 6, 8].filter(x => ![p, ...fixos].some(o => batem(o, {x, y})));
      const novas = vagas(nova);
      let linha = vagas(b).map(x => outros.find(o => ehBotao(o) && o.x === x && o.y === y));
      if (linha.length > novas.length) linha = linha.filter(Boolean);
      if (linha.length > novas.length) { deu = false; break }
      linha.forEach((o, i) => o && trocas.set(o, {...o, x: novas[i]}));
    }
    const r = final();
    if (deu && !r.some((p, i) => r.slice(i + 1).some(o => batem(o, p)))) return r;
    trocas.clear();
  }
  // Nos outros casos vai para os espaços livres, primeiro os que a própria peça deixou.
  const postos = lista.filter(o => !saem.includes(o));
  for (const o of [...saem].sort((a, b) => area(b) - area(a))) {
    const opcoes = lugares(quadroDe(nova), o).filter(p => livre(postos, p));
    if (!opcoes.length) return null;
    const p = b && opcoes.find(p => batem(p, b)) || opcoes[0];
    trocas.set(o, p);
    postos.push(p);
  }
  return final();
}

const nomePeca = b => 'painel' in b ? PAINEIS[b.painel][2] : regra(b) ? 'A lista de cenas' : 'O botão';
/** Cada tela tem no máximo um painel de cada tipo. */
const repetida = (botoes, b) => !!regra(b) && botoes.some(o => regra(o) && mesma(o, b));
const semEspaco = (b, tela) => new Erro(ehBotao(b) ? `A tela ${tela} está cheia`
  : `${nomePeca(b)} precisa de mais espaço livre na tela ${tela}. Tire ou diminua alguma peça`);
const sem = (o, ...chaves) => Object.fromEntries(Object.entries(o).filter(([k]) => !chaves.includes(k)));

/** As peças sem o que abre uma tela que não fica. fica(identificação da tela) */
const semAbrir = (botoes, fica) => botoes.flatMap(b => {
  if ('tela' in b && !fica(b.tela)) return [];
  if (!b.passos?.length) return [b];
  const passos = b.passos.filter(x => !('tela' in x) || fica(x.tela));
  return passos.length ? [{...b, passos}] : [];
});
const novoIdent = () => Array.from(crypto.getRandomValues(new Uint8Array(4)), n => n.toString(16).padStart(2, '0')).join('');

class Documento {
  /** avisar(completo): chamada depois de cada mudança; completo=false enquanto se escreve num campo. */
  constructor(avisar = () => {}) {
    Object.assign(this, {cfg: {paginas: [{nome: '', botoes: []}]}, versao: null, tela: 0, sel: null, historico: [],
      grupo: '', catalogo: new Catalogo(), mudando: false, avisar});
    this.salvo = this.cfg;
  }

  abrir(cfg, versao) {
    this.cfg = cfg;
    this.marcarSalvo(versao);
    Object.assign(this, {historico: [], sel: null, tela: Math.min(this.tela, cfg.paginas.length - 1)});
    this.catalogo.cfg = cfg;
  }

  /** salvo: o que foi gravado, se mudou algo enquanto salvava. */
  marcarSalvo(versao, salvo = this.cfg) {
    Object.assign(this, {versao, salvo: structuredClone(salvo), grupo: ''});
  }

  get pagina() { return this.cfg.paginas[this.tela] }
  get botao() { return this.sel === null ? null : this.pagina.botoes[this.sel] }
  get sujo() { return !igual(this.cfg, this.salvo) }

  /** Faz uma mudança que o Desfazer volta de uma vez. Se falhar no meio, nada muda.
      grupo: mudanças seguidas no mesmo campo viram um passo só. */
  mudar(fazer, grupo = '') {
    if (this.mudando) return fazer();  // parte de uma mudança maior, que já cuida do resto
    const antes = structuredClone(this.cfg), {tela, sel} = this;
    this.mudando = true;
    try { fazer() } catch (e) {
      this.voltarPara(antes, tela, sel);
      throw e;
    } finally { this.mudando = false }
    if (!igual(this.cfg, antes)) {
      if (!grupo || grupo !== this.grupo) this.historico = [...this.historico.slice(-199), [antes, tela, sel]];
      this.grupo = grupo;
    }
    this.avisar(!grupo);
  }

  voltarPara(cfg, tela, sel) {
    this.cfg = cfg;
    this.catalogo.cfg = cfg;
    this.tela = Math.min(tela, cfg.paginas.length - 1);
    this.sel = sel !== null && sel < this.pagina.botoes.length ? sel : null;
  }

  desfazer() {
    if (!this.historico.length) return;
    this.voltarPara(...this.historico.pop());
    this.grupo = '';
    this.avisar(true);
  }

  selecionar(tela, sel = null) {
    Object.assign(this, {tela, sel, grupo: ''});
    this.avisar(true);
  }

  // --- peças ---
  /** Muda a posição ou o tamanho de uma peça. */
  trocar(i, nova) {
    const lista = encaixar(this.pagina.botoes, this.pagina.botoes[i], nova);
    if (!lista) throw new Erro('Não há espaço para esta mudança. Libere um pouco da tela');
    this.mudar(() => { this.pagina.botoes = lista; this.sel = i });
  }

  /** Põe uma peça no espaço clicado sem tirar nada do lugar, no maior tamanho que couber ali. */
  porNova(b, onde, tirar = null) {
    const botoes = this.pagina.botoes.filter(o => o !== tirar), todos = tamanhos(b), lugar = {x: onde.x, y: onde.y};
    let nova;
    for (const t of todos) {
      nova = [{...t, ...lugar}, ...lugares(quadroDe(onde), t).filter(p => batem(p, lugar))].find(p => livre(botoes, p));
      if (nova) break;
    }
    nova ||= primeiroQueCabe(botoes, todos);
    if (!nova) throw semEspaco(b, this.pagina.nome);
    this.mudar(() => { this.pagina.botoes = [...botoes, nova]; this.sel = botoes.length });
  }

  /** Passa uma peça para outra tela, no maior tamanho que couber lá. */
  levar(i, tela) {
    const b = this.pagina.botoes[i], destino = this.cfg.paginas[tela];
    if (tela === this.tela) return;
    if (repetida(destino.botoes, b)) throw new Erro(`${nomePeca(b)} já está na tela ${destino.nome}`);
    const nova = primeiroQueCabe(destino.botoes, tamanhos(b, ...tamanho(b)));
    if (!nova) throw semEspaco(b, destino.nome);
    this.mudar(() => {
      this.pagina.botoes.splice(i, 1);
      destino.botoes.push(nova);
      Object.assign(this, {tela, sel: destino.botoes.length - 1});
    });
  }

  /** Põe uma cópia de b nesta tela, no lugar livre mais perto de onde ela estava. */
  colar(b) {
    const {botoes, nome} = this.pagina, telas = new Set(this.cfg.paginas.map(p => p.id));
    if (repetida(botoes, b)) throw new Erro(`${nomePeca(b)} já está na tela ${nome}`);
    if ([b, ...(b.passos || [])].some(a => 'tela' in a && !telas.has(a.tela)))
      throw new Erro('A tela que este botão abre não existe mais');
    const longe = p => Math.abs(p.x - b.x) + Math.abs(p.y - b.y);
    let nova;
    for (const t of tamanhos(b, ...tamanho(b))) {
      const livres = Array.from({length: quadros(botoes)}, (_, q) => lugares(q, t)).flat().filter(p => livre(botoes, p));
      if (livres.length) { nova = livres.reduce((a, p) => longe(p) < longe(a) ? p : a); break }
    }
    if (!nova) throw semEspaco(b, nome);
    this.mudar(() => { this.pagina.botoes = [...botoes, structuredClone(nova)]; this.sel = botoes.length });
  }

  remover() {
    this.mudar(() => { this.pagina.botoes.splice(this.sel, 1); this.sel = null });
  }

  /** Botão b com outra ação. Nome, ícone e cor acompanham, se não foram escolhidos à mão.
      imagem: ícone do aplicativo já guardado, para quando não há logo. */
  comAcao(b, acao, imagem = '') {
    if ('painel' in acao) return this.comCidade({...acao});
    if (acao.obs === 'cenas') return {nome: 'Cenas', ...acao};
    const k = chaveAcao(b), antes = k ? this.catalogo.sugestao(b) : {nome: '', icone: '', cor: ''};
    const nova = {...sem(b, k, 'modo', 'programa', 'fonte', 'em', 'repetir', 'segurar', 'por_cima'), ...acao};
    const s = this.catalogo.sugestao(nova), icone = nova.icone || '';
    if (s.nome && ['', antes.nome].includes(nova.nome || '')) nova.nome = s.nome;
    const doPrograma = antes.app && (icone.startsWith('img:') || jogoDe(b) && icone === 'steam');
    if (['', antes.icone].includes(icone) || doPrograma) nova.icone = s.icone || imagem || 'abrir';
    if ((nova.cor || '') === antes.cor) {
      delete nova.cor;
      if (s.cor) nova.cor = s.cor;
    }
    return nova;
  }

  /** Um painel de clima novo já vem com a cidade escolhida em outro. */
  comCidade(b) {
    if (b.painel !== 'clima' || 'cidade' in b) return b;
    const outro = this.cfg.paginas.flatMap(p => p.botoes).find(o => 'cidade' in o);
    return outro ? {...b, cidade: {...outro.cidade}} : b;
  }

  // --- telas ---
  /** Nome que nenhuma tela tem. numerar: já começa em "base 2", como nas cópias. */
  nomeLivre(base, numerar = false) {
    const nomes = new Set(this.cfg.paginas.map(p => p.nome));
    let n = numerar ? 2 : 1;
    // O nome de uma tela tem até 40 letras, contando o número.
    const nome = () => n === 1 ? base : `${Array.from(base).slice(0, 36).join('').trimEnd()} ${n}`;
    while (nomes.has(nome())) n++;
    return nome();
  }

  /** Escolha da aba Conexão, ou null para o padrão do sistema. Os botões que só abrem o navegador acompanham. */
  usarNavegador(escolha) {
    this.mudar(() => {
      delete this.cfg.perfil_brave;
      if (escolha) this.cfg.navegador = escolha; else delete this.cfg.navegador;
      this.rotularNavegador(this.cfg.paginas);
    });
  }

  /** Põe o nome e o logo do navegador em uso, menos no que a pessoa escolheu à mão. É a mesma regra de navegadores.py. */
  rotularNavegador(paginas) {
    const {nomes, icones} = this.catalogo.navegadores.automaticos;
    for (const b of paginas.flatMap(p => p.botoes)) {
      if (b.navegador !== '' || b.em) continue;
      const {nome, icone} = this.catalogo.navegadorDe(b);
      if (nomes.includes(b.nome)) b.nome = nome;
      if (icones.includes(b.icone)) b.icone = icone;
    }
  }

  novaTela(modelo) {
    const p = structuredClone(sem(modelo, 'texto', 'titulo'));
    p.nome = this.nomeLivre(modelo.nome);
    // Cada programa abre uma tela só: se outra já é dele, continua sendo.
    const usados = new Set(this.cfg.paginas.flatMap(q => q.programas || []));
    p.programas = (p.programas || []).filter(x => !usados.has(x));
    if (!p.programas.length) delete p.programas;
    p.botoes = p.botoes.map(b => this.comCidade(b));
    this.rotularNavegador([p]);
    this.mudar(() => { this.cfg.paginas.push(p); this.tela = this.cfg.paginas.length - 1; this.sel = null });
  }

  /** Cópia da tela atual, logo depois dela. Os programas que a abrem continuam só com a original. */
  duplicarTela() {
    const p = structuredClone(sem(this.pagina, 'id', 'programas'));
    p.nome = this.nomeLivre(p.nome.replace(/ \d+$/, '') || p.nome, true);
    this.mudar(() => { this.cfg.paginas.splice(++this.tela, 0, p); this.sel = null });
  }

  moverTela(de, para) {
    this.mudar(() => {
      const {paginas} = this.cfg, atual = this.pagina;
      paginas.splice(para, 0, ...paginas.splice(de, 1));
      this.tela = paginas.indexOf(atual);
    });
  }

  renomearTela(nome) {
    this.mudar(() => {
      const p = this.pagina;
      for (const b of this.cfg.paginas.flatMap(q => q.botoes))
        if (p.id && b.tela === p.id && b.nome === p.nome) b.nome = nome;  // o botão que abre a tela tinha o nome dela
      p.nome = nome;
    }, 'tela' + this.tela);
  }

  /** Quantos botões de outras telas abrem esta. */
  abrem(ident) {
    if (!ident) return 0;
    return this.cfg.paginas.filter(p => p.id !== ident).flatMap(p => p.botoes)
      .filter(b => b.tela === ident || (b.passos || []).some(x => x.tela === ident)).length;
  }

  /** Sempre precisa sobrar uma tela que apareça ao deslizar. */
  podeSair(p) { return !!p.pasta || this.cfg.paginas.filter(q => !q.pasta).length > 1 }

  apagarTela() {
    const ident = this.pagina.id;
    this.mudar(() => {
      for (const q of ident ? this.cfg.paginas : []) q.botoes = semAbrir(q.botoes, x => x !== ident);
      this.cfg.paginas.splice(this.tela, 1);
      Object.assign(this, {tela: Math.max(0, this.tela - 1), sel: null});
    });
  }

  /** Identificação da tela p, criada na hora se faltar; p=null cria uma pasta. Use dentro de mudar(). */
  telaParaAbrir(p) {
    if (!p) {
      p = {nome: this.nomeLivre('Pasta'), pasta: true, botoes: []};
      this.cfg.paginas.push(p);
    }
    return p.id ||= novoIdent();
  }

  // --- exportar e importar ---
  /** O que vai para o arquivo. O navegador da aba Conexão fica: ele é deste PC. Uma tela sozinha precisa funcionar em qualquer Deck: sai o que depende das outras. */
  paraExportar(soEsta) {
    if (!soEsta) return structuredClone({paginas: this.cfg.paginas});
    const p = structuredClone(sem(this.pagina, 'pasta'));
    p.botoes = semAbrir(p.botoes, x => x === p.id);
    return {paginas: [p]};
  }

  /** Usa telas já conferidas pelo servidor, no lugar das atuais ou depois delas. */
  importar(config, trocar) {
    const novas = structuredClone(config.paginas);
    this.rotularNavegador(novas);
    this.mudar(() => {
      if (trocar) {
        this.cfg.paginas = novas;
        Object.assign(this, {tela: 0, sel: null});
        return;
      }
      const {paginas} = this.cfg, primeira = paginas.length;
      const usados = new Set(paginas.flatMap(p => p.programas || [])), nomes = new Map();  // {identificação no arquivo: aqui}
      for (const p of novas) if (p.id) nomes.set(p.id, novoIdent());
      for (const p of novas) {
        if (p.id) p.id = nomes.get(p.id);
        for (const a of p.botoes.flatMap(b => [b, ...(b.passos || [])])) if ('tela' in a) a.tela = nomes.get(a.tela);
        p.programas = (p.programas || []).filter(x => !usados.has(x));
        if (!p.programas.length) delete p.programas;
        p.nome = this.nomeLivre(p.nome);
        paginas.push(p);
      }
      Object.assign(this, {tela: primeira, sel: null});
    });
  }
}
