// A imitação da tela do celular, desenhada em SVG.

// Medidas de um quadro, na escala 1. O desenho inteiro aumenta e diminui junto.
const LARGURA = 740, ALTURA = 358, BORDA = 9, INTERVALO = 9, MX = BORDA + 23.7, MY = BORDA + 11.8;
const PASSO_X = (LARGURA - 2 * MX + INTERVALO) / COLUNAS, PASSO_Y = (ALTURA - 2 * MY + INTERVALO) / LINHAS;
const BRANCO = '#eef1f6', CINZA = '#a3acba', FUNDO_BOTAO = '#26282d';

const esc = t => String(t ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const areaPeca = (x, y, w, h) => ({x: MX + x * PASSO_X, y: MY + y % LINHAS * PASSO_Y, w: w * PASSO_X - INTERVALO,
  h: h * PASSO_Y - INTERVALO});
const meioX = r => r.x + r.w / 2, meioY = r => r.y + r.h / 2;
const encolher = (r, e, c, d, b) => ({x: r.x + e, y: r.y + c, w: r.w - e - d, h: r.h - c - b});
const corValida = c => /^#[0-9a-f]{6}$/i.test(c || '') ? c : '';

function areaBotao(x, y) {
  const r = areaPeca(x, y, 2, 2), w = Math.min(104, r.w), h = Math.min(94, r.h);
  return {x: meioX(r) - w / 2, y: meioY(r) - h / 2, w, h};
}

/** Área que uma peça ocupa no quadro. */
const contorno = b => regra(b) || 'painel' in b ? areaPeca(b.x, b.y, ...tamanho(b)) : areaBotao(b.x, b.y);

// --- partes ---
const caixa = (r, fundo, raio = 17, borda = '', grossura = 1) =>
  `<rect x="${r.x}" y="${r.y}" width="${Math.max(0, r.w)}" height="${Math.max(0, r.h)}" rx="${raio}" `
  + `fill="${fundo || 'none'}"${borda ? ` stroke="${borda}" stroke-width="${grossura}"` : ''}/>`;

const FONTE = 'system-ui, sans-serif';
let regua;
function larguraTexto(texto, tamanho, forte) {
  regua ||= document.createElement('canvas').getContext('2d');
  regua.font = `${forte ? 600 : 500} ${tamanho}px ${FONTE}`;
  return regua.measureText(texto).width;
}

/** Uma linha de texto que nunca passa de r: o que não couber vira reticências. onde: start, middle ou end. */
function escrever(r, texto, tamanho, cor = BRANCO, forte = false, onde = 'middle') {
  texto = String(texto ?? '');
  if (larguraTexto(texto, tamanho, forte) > r.w) {
    let letras = [...texto];
    while (letras.length && larguraTexto(letras.join('') + '…', tamanho, forte) > r.w) letras.pop();
    texto = letras.join('').trimEnd() + '…';
  }
  const x = onde === 'start' ? r.x : onde === 'end' ? r.x + r.w : meioX(r);
  return `<text x="${x}" y="${meioY(r)}" dy=".35em" font-size="${tamanho}" font-weight="${forte ? 600 : 500}" `
    + `fill="${cor}" text-anchor="${onde}">${esc(texto)}</text>`;
}

/** Desenha um ícone do deck em r. umaCor: o logo acompanha a cor do texto do botão. */
function desenharIcone(r, nome, cor = BRANCO, umaCor = false) {
  nome = nome || '';
  const lado = Math.min(r.w, r.h), x = meioX(r) - lado / 2, y = meioY(r) - lado / 2;
  if (nome.startsWith('img:')) {
    const url = imagemPronta(nome.slice(4));
    return url ? `<image href="${url}" x="${x}" y="${y}" width="${lado}" height="${lado}"/>` : '';
  }
  const dentro = d => `<g transform="translate(${x} ${y}) scale(${lado / 24})">${d}</g>`;
  const logo = nome.startsWith('logo:') ? tem(LOGOS, nome.slice(5)) ? LOGOS[nome.slice(5)] : [] : null;
  if (logo) return logo.length ? dentro(`<path d="${logo[1]}" fill="${umaCor ? cor : logo[2]}"/>`) : '';
  if (tem(L, nome)) return dentro(L[nome].map(([d, c]) => `<path d="${d}" fill="${c}"/>`).join(''));
  if (tem(I, nome)) return dentro(`<path d="${I[nome]}" fill="none" stroke="${cor}" stroke-width="2" `
    + 'stroke-linecap="round" stroke-linejoin="round"/>');
  return escrever({x: x - lado, y, w: lado * 3, h: lado}, nome, lado * .8, cor);  // emoji ou letras
}

const barra = (x, y, w, valor, cor) =>
  caixa({x, y: y - 2.5, w, h: 5}, '#33363d', 2.5) + caixa({x, y: y - 2.5, w: w * valor, h: 5}, cor, 2.5);

/** n linhas de mesma altura, centralizadas em r. */
const linhasEm = (r, n, altura) =>
  Array.from({length: n}, (_, i) => ({x: r.x, y: meioY(r) - n * altura / 2 + i * altura, w: r.w, h: altura}));

function desenharBotao(r, b) {
  const cor = corValida(b.cor), texto = cor ? corTexto(cor) : '#fff';
  return caixa(r, cor || FUNDO_BOTAO) + desenharIcone({x: r.x, y: meioY(r) - 27, w: r.w, h: 29}, b.icone, texto, !!cor)
    + escrever({x: r.x + 5, y: meioY(r) + 9, w: r.w - 10, h: 18}, b.nome, 11, texto);
}

// --- painéis ---
const FIGURAS = {
  spotify(r) {
    let lado, capa, t, onde = 'start';
    if (r.h < 170 || r.w / r.h >= 1.9) {
      lado = Math.min(110, r.h - 16);
      capa = {x: r.x + 12, y: meioY(r) - lado / 2, w: lado, h: lado};
      t = {x: capa.x + lado + 12, y: r.y, w: r.w - lado - 38, h: r.h};
    } else {
      lado = Math.min(112, r.h - 110);
      capa = {x: meioX(r) - lado / 2, y: meioY(r) - (lado + 84) / 2, w: lado, h: lado};
      const w = Math.min(170, r.w);
      t = {x: meioX(r) - w / 2, y: capa.y + lado + 8, w, h: 76};
      onde = 'middle';
    }
    const alto = r.h >= 115, l = linhasEm(t, alto ? 4 : 3, 18), f = lado * .3;
    return caixa(capa, FUNDO_BOTAO, 10) + desenharIcone(encolher(capa, f, f, f, f), 'nota', CINZA)
      + escrever(l[0], 'Nome da música', 13, BRANCO, true, onde) + escrever(l[1], 'Artista', 11, CINZA, false, onde)
      + barra(t.x, meioY(l[2]), t.w, .4, '#1ed760')
      + (alto ? escrever(l[3], 'Tempo e volume', 11, CINZA, false, onde) : '');
  },
  obs(r) {
    const l = linhasEm(r, r.h >= 115 ? 3 : 2, 32), selo = {x: meioX(r) - 38, y: meioY(l[0]) - 10, w: 76, h: 20};
    return caixa(selo, FUNDO_BOTAO, 10) + escrever(selo, 'Fora do ar', 11, BRANCO, true)
      + escrever(l[1], '00:00:00', 26, BRANCO, true)
      + (l[2] ? escrever(encolher(l[2], 6, 0, 6, 0), 'Cena, gravação e quadros', 11, CINZA) : '');
  },
  volumes(r) {
    return faixas(encolher(r, 0, 0, 0, 20), [['mais', 'Volume geral', .45], ['nota', 'Programa 1', .8],
      ['nota', 'Programa 2', .6]])
      + escrever({x: r.x + 10, y: meioY(r) + 40, w: r.w - 20, h: 18}, 'Mostra os programas que estão com som', 11, CINZA);
  },
  volume(r, b) {
    return faixas(r, [b.alvo ? [logoDe(b.nome) || 'nota', b.nome || b.alvo, .55] : ['mais', 'Volume geral', .55]]);
  },
  saidas(r, b, cat) {
    const lista = (cat.saidas.length ? cat.saidas : [{nome: 'Caixa', atual: true}, {nome: 'Fone'}])
      .slice(0, Math.max(1, Math.floor((r.h - 8) / 34)));
    return linhasEm(encolher(r, 12, 0, 12, 0), lista.length, 34).map((l, i) =>
      caixa(encolher(l, 0, 3, 0, 3), lista[i].atual ? AZUL : FUNDO_BOTAO, 9)
      + escrever(encolher(l, 10, 0, 10, 0), lista[i].nome, 11, BRANCO, false, 'start')).join('');
  },
  relogio(r, b) {
    const [w, h] = tamanho(b), agora = new Date(), segundos = b.segundos !== false, ponteiro = b.estilo === 'ponteiro';
    const data = b.data !== false && (ponteiro ? h >= 4 : h >= 3 || w >= 4), dois = n => String(n).padStart(2, '0');
    const dia = primeiraMaiuscula(agora.toLocaleDateString('pt-BR', {weekday: 'short', day: 'numeric', month: 'short'})
      .replaceAll('.', ''));
    if (!ponteiro) {
      const texto = dois(agora.getHours()) + ':' + dois(agora.getMinutes());
      const t = Math.min(r.w * (segundos ? .245 : .31), r.h * (data ? .48 : .72)), largura = larguraTexto(texto, t, true);
      const y = meioY(r) - (data ? t * .16 : 0), x = meioX(r) - (largura + (segundos ? t * .75 : 0)) / 2;
      return escrever({x, y: y - t, w: largura + 6, h: 2 * t}, texto, t, '#fff', true, 'start')
        + (segundos ? escrever({x: x + largura + t * .12, y: y - t * .8, w: t, h: 2 * t}, dois(agora.getSeconds()),
          t * .38, CINZA, false, 'start') : '')
        + (data ? escrever({x: r.x + 4, y: y + t * .55, w: r.w - 8, h: 20}, dia, 12, CINZA) : '');
    }
    const raio = Math.min(r.w, r.h - (data ? 24 : 0)) / 2 - 7, cx = meioX(r), cy = meioY(r) - (data ? 11 : 0);
    const ponta = (g, d) => `${cx + Math.sin(g * Math.PI / 180) * d * raio} ${cy - Math.cos(g * Math.PI / 180) * d * raio}`;
    const risco = (g, de, ate, cor, l) =>
      `<path d="M${ponta(g, de)}L${ponta(g, ate)}" stroke="${cor}" stroke-width="${l * raio}" stroke-linecap="round"/>`;
    return `<circle cx="${cx}" cy="${cy}" r="${raio}" fill="#1c1f25" stroke="#343840"/>`
      + Array.from({length: 12}, (_, i) => i % 3 ? risco(i * 30, .84, .92, '#a7afbd', .03) : risco(i * 30, .8, .92, '#fff', .03))
        .join('')
      + risco((agora.getHours() % 12 + agora.getMinutes() / 60) * 30, 0, .5, '#fff', .08)
      + risco(agora.getMinutes() * 6, 0, .75, '#fff', .055)
      + (segundos ? risco(agora.getSeconds() * 6, -.16, .8, '#f59e0b', .025) : '')
      + (data ? escrever({x: r.x + 4, y: r.y + r.h - 24, w: r.w - 8, h: 18}, dia, 12, CINZA) : '');
  },
  jogos(r, b, cat) {  // as contas são as do celular, em jogos.js
    const vao = 8, n = Math.max(r.w >= 340 ? 2 : 1, Math.floor((r.w + vao) / (Math.min(r.h * 2 / 3, 270) + vao)));
    const w = (r.w - (n - 1) * vao) / n, h = Math.min(r.h, w * 1.5);
    const lista = cat.jogos.length ? cat.jogos : Array.from({length: 12}, (_, i) => ({id: i, nome: `Jogo ${i + 1}`}));
    return lista.slice(0, n * Math.ceil(r.h / (h + vao))).map((j, i) => {
      const c = {x: r.x + i % n * (w + vao), y: r.y + Math.floor(i / n) * (h + vao), w, h}, url = capaPronta(j), id = novoId();
      const nome = {x: c.x + 10, y: url ? c.y + h - 30 : c.y, w: w - 20, h: url ? 24 : h};
      return caixa(c, CORES_JOGO[j.id % CORES_JOGO.length], 15) + (url ? `<clipPath id="${id}">${caixa(c, '#000', 15)}</clipPath>`
        + `<image href="${url}" x="${c.x}" y="${c.y}" width="${w}" height="${h}" preserveAspectRatio="xMidYMin slice" `
        + `clip-path="url(#${id})"/><linearGradient id="${id}-s" x1="0" y1="0" x2="0" y2="1"><stop stop-opacity="0"/>`
        + `<stop offset="1" stop-opacity=".8"/></linearGradient><g clip-path="url(#${id})">`
        + caixa({...c, y: c.y + h - 48, h: 48}, `url(#${id}-s)`, 0) + '</g>' : '')
        + escrever(nome, j.nome, 12, BRANCO, true, url ? 'start' : 'middle');
    }).join('');
  },
  clima(r, b) {
    const [w, h] = tamanho(b), tempo = (k, x, y, lado) => `<g transform="translate(${x} ${y}) scale(${lado / 24})">${TEMPO[k]}</g>`;
    r = encolher(r, 14, 8, 14, 8);
    if (!b.cidade) return escrever(r, w >= 4 ? 'Escolha a cidade' : 'Sem cidade', 12, CINZA);
    const partes = [h >= 3 && ['titulo', 20], ['agora', 52], h >= 4 && ['horas', 58], h === LINHAS && w >= 4 && ['dias', 78]]
      .filter(Boolean);
    const folga = partes.length > 1 ? Math.max(0, (r.h - partes.reduce((s, p) => s + p[1], 0)) / (partes.length - 1)) : 0;
    let y = partes.length > 1 ? r.y : meioY(r) - 26;
    return partes.map(([nome, altura]) => {
      const l = {x: r.x, y, w: r.w, h: altura};
      y += altura + folga;
      if (nome === 'titulo') return escrever(l, 'Clima', 13, CORES.clima, true, 'start')
        + escrever(encolher(l, 50, 0, 0, 0), String(b.cidade.nome).split(',')[0], 11, CINZA, false, 'end');
      if (nome === 'agora') {
        const lado = w >= 4 ? 44 : 34, x = w >= 4 ? l.x : meioX(l) - 40;
        const t = {x: x + lado + 74, y: meioY(l) - 18, w: l.x + l.w - x - lado - 74, h: 18};
        return tempo('parcial', x, meioY(l) - lado / 2, lado)
          + escrever({x: x + lado + 8, y: l.y, w: 62, h: altura}, '28°', w >= 4 ? 34 : 26, BRANCO, true, 'start')
          + (w >= 4 ? escrever(t, 'Exemplo', 13, BRANCO, false, 'start')
            + escrever({...t, y: t.y + 18}, '30° / 22°', 12, CINZA, false, 'start') : '');
      }
      if (nome === 'horas') return Array.from({length: Math.min(w, 6)}, (_, i, n = Math.min(w, 6)) => {
        const c = {x: l.x + l.w * i / n, y: l.y, w: l.w / n};
        return escrever({...c, h: 16}, `${13 + i}h`, 11, CINZA) + tempo(i % 3 ? 'sol' : 'parcial', meioX(c) - 10, c.y + 17, 20)
          + escrever({...c, y: c.y + 39, h: 18}, `${29 - i}°`, 12);
      }).join('');
      return [['Hoje', 22, 30], ['Amanhã', 21, 31], ['Depois', 22, 29]].map(([dia, min, max], i) => {
        const c = {x: l.x, y: l.y + i * 26, w: l.w, h: 26};
        return escrever(c, dia, 12, BRANCO, false, 'start') + tempo(i % 2 ? 'sol' : 'parcial', c.x + 66, c.y + 4, 18)
          + escrever(c, `${min}°  ${max}°`, 12, CINZA, false, 'end');
      }).join('');
    }).join('');
  },
};

const CORES_JOGO = [AZUL, PETROLEO, VERDE, ROXO, LARANJA, VERMELHO];  // de quem não tem capa

const faixas = (r, lista) => linhasEm(r, lista.length, 30).map((l, i) => {
  const [icone, nome, valor] = lista[i], meio = l.x + 42 + (l.w - 56) * .36;
  return desenharIcone({x: l.x + 14, y: meioY(l) - 10, w: 20, h: 20}, icone, CINZA)
    + escrever({x: l.x + 42, y: l.y, w: meio - l.x - 50, h: 30}, nome, 12, BRANCO, false, 'start')
    + barra(meio, meioY(l), l.x + l.w - 14 - meio, valor, BRANCO);
}).join('');

// Nomes dos recortes e degradês. No celular eles se repetem a cada desenho: assim dá para ver o que mudou.
let desenhando = 'c';
const numeros = {c: 0, m: 0}, novoId = () => `${desenhando}${++numeros[desenhando]}`;
function medidor(r, b) {
  const k = b.painel, [w, h] = tamanho(b), cor = CORES[k] || CINZA, id = novoId();
  const nome = (tem(PAINEIS, k) ? PAINEIS[k][1] : k).split(':')[0];
  const titulo = escrever({x: r.x + 13, y: r.y + 8, w: r.w - 26, h: 18}, nome, 12, cor, true, 'start');
  if (k === 'memoria' && w >= 4 && h >= 3)
    return titulo + linhasEm(encolher(r, 13, 22, 13, 0), 3, 26).map((l, i) => {
      const [n, valor, c] = [['RAM', .58, 'memoria'], ['VRAM', .45, 'video'], ['Disco', .47, 'disco']][i];
      return escrever({...l, w: 42}, n, 11, CINZA, false, 'start') + barra(l.x + 46, meioY(l), l.w - 46, valor, CORES[c]);
    }).join('');
  const [ondas, valor] = {cpu: [[[34, 12, cor]], '34%'], memoria: [[[58, 3, cor]], '58%'],
    temperatura: [[[52, 12, cor]], '52 °C'], video: [[[21, 12, cor]], '21%'], disco: [[[47, 0, cor]], '47%'],
    rede: [[[50, 34, cor], [12, 5, CORES.sobe]], '↓ 5,7 MB/s']}[k] || [[], ''];
  const fim = r.y + r.h, alto = r.h * .46;
  return ondas.map(([meio, amplitude, c], n) => {
    const pontos = Array.from({length: 60}, (_, i) => {
      const v = (meio + amplitude * (Math.sin(i / 7) + .4 * Math.sin(i / 7 * 2.7))) / 100;
      return `${(r.x + r.w * i / 59).toFixed(1)} ${(fim - alto * Math.max(0, Math.min(.97, v))).toFixed(1)}`;
    }).join('L');
    return `<linearGradient id="${id}-${n}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${c}" stop-opacity=".5"/>`
      + `<stop offset="1" stop-color="${c}" stop-opacity=".04"/></linearGradient>`
      + `<path d="M${pontos}L${r.x + r.w} ${fim}L${r.x} ${fim}Z" fill="url(#${id}-${n})"/>`
      + `<path d="M${pontos}" fill="none" stroke="${c}" stroke-width="2"/>`;
  }).join('') + titulo
    + escrever({x: r.x + 13, y: r.y + 25, w: r.w - 26, h: 30}, valor, r.h >= 115 ? 24 : 19, BRANCO, true, 'start');
}

/** O desenho de uma peça, na posição dela dentro do quadro. */
function desenharPeca(b, cat) {
  const r = contorno(b);
  if ('painel' in b) {
    const id = novoId(), figura = tem(FIGURAS, b.painel) ? FIGURAS[b.painel] : medidor;
    return `<clipPath id="${id}">${caixa(r, '#000')}</clipPath>` + caixa(r, '#15171b', 17, '#2a2e36')
      + `<g clip-path="url(#${id})">${figura(r, b, cat)}</g>`;
  }
  if (b.obs !== 'cenas') return desenharBotao(r, b);
  const colunas = Math.floor(tamanho(b)[0] / 2), linhas = Math.floor(tamanho(b)[1] / 2);
  return Array.from({length: colunas * linhas}, (_, i) =>  // nas mesmas colunas dos outros botões, como no celular
    desenharBotao(areaBotao(b.x + i % colunas * 2, b.y + Math.floor(i / colunas) * 2), {icone: 'cena', nome: `Cena ${i + 1}`}))
    .join('');
}

const moldura = () => caixa({x: BORDA / 2, y: BORDA / 2, w: LARGURA - BORDA, h: ALTURA - BORDA}, '#0c0d10', 34, '#30353e', BORDA);
const svgSolto = (r, dentro) => `<svg viewBox="${r.x} ${r.y} ${r.w} ${r.h}" aria-hidden="true">${dentro}</svg>`;

/** Figura de uma tela inteira, para escolher um modelo. */
function miniatura(botoes, cat) {
  const tudo = {x: 0, y: 0, w: LARGURA, h: ALTURA};
  desenhando = 'm';
  const pecas = botoes.filter(b => !quadroDe(b)).map(b => desenharPeca(b, cat)).join('');
  desenhando = 'c';
  return svgSolto(tudo, moldura() + (pecas || escrever(tudo, '+', 90, '#77808f')));
}

/** Ícone sobre o fundo escuro do celular: assim qualquer logo aparece, com tema claro ou escuro. */
const ladrilho = nome => svgSolto({x: 0, y: 0, w: 40, h: 40}, caixa({x: 0, y: 0, w: 40, h: 40}, FUNDO_BOTAO, 9)
  + desenharIcone({x: 8, y: 8, w: 24, h: 24}, nome, '#fff'));
