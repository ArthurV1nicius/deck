// Exportar e importar: um arquivo só, com as telas e as imagens dos botões.

const imagensUsadas = config => [...new Set(config.paginas.flatMap(p => p.botoes).map(b => b.icone || '')
  .filter(i => i.startsWith('img:')).map(i => i.slice(4)))];

/** Conteúdo de um Blob em base64. */
const emBase64 = blob => new Promise((sim, nao) => {
  const l = new FileReader();
  l.onload = () => sim(l.result.split(',')[1]);
  l.onerror = () => nao(new Erro('Não consegui ler o arquivo'));
  l.readAsDataURL(blob);
});

async function exportar() {
  const {nome} = doc.pagina;
  const r = await perguntar('Exportar telas', 'Cria um arquivo para guardar, levar para outro PC ou passar a alguém. Ele leva '
    + 'os endereços, os comandos e as imagens dos botões.', {tudo: 'Todas as telas', esta: 'Só esta tela'});
  if (!r) return;
  const config = doc.paraExportar(r === 'esta'), icones = {};
  try {
    for (const i of imagensUsadas(config))
      icones[i] = await buscar('/icone/' + i).then(x => x.blob()).then(emBase64, e => { if (!e.codigo) throw e });
  } catch (e) { return avisar(e.message, true) }
  const url = URL.createObjectURL(new Blob([JSON.stringify({deck: 1, config, icones}, null, 1)], {type: 'application/json'}));
  const parte = r === 'esta' ? nome.replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'tela'
    : new Date().toLocaleDateString('sv');  // ano-mês-dia
  el('a', {href: url, download: `deck-${parte}.json`}).click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

const escolherDoPC = () => new Promise(sim => {
  const i = el('input', {type: 'file', accept: '.json,application/json', onchange: () => sim(i.files[0]), oncancel: () => sim(null)});
  i.click();
});

/** {config, icones} de um arquivo exportado, já conferido. Aceita também uma cópia do botoes.json. */
async function lerArquivo(arquivo) {
  let dados;
  if (arquivo.size > 60e6) throw new Erro('Este arquivo é grande demais para ser do Deck');
  try { dados = JSON.parse(await arquivo.text()) } catch { /* cai no erro abaixo */ }
  const config = dados?.config ?? dados;
  if (!Array.isArray(config?.paginas)) throw new Erro('Este arquivo não é do Deck');
  return {config: (await api('/api/conferir', {config}, 20000)).config, icones: dados.icones || {}};
}

/** Botões que agem no PC fora do Deck: quem importa precisa ver antes de aceitar. */
const oQueRoda = config => config.paginas.flatMap(p => p.botoes.flatMap(b => [b, ...(b.passos || [])]
  .filter(a => 'comando' in a || a.abrir).map(a => `${b.nome || 'Sem nome'}: ${a.comando ?? a.abrir}`)));

function perguntarImportacao(config) {
  const nomes = config.paginas.map(p => p.nome), roda = oQueRoda(config);
  return abrirJanela('Importar telas', 'pergunta', (d, fechar) => d.append(
    el('p', {}, `${nomes.length === 1 ? 'O arquivo tem a tela' : `O arquivo tem ${nomes.length} telas:`} ${nomes.join(', ')}.`),
    ...(roda.length ? [nota('Estes botões rodam comandos ou abrem arquivos no PC. Importe só se confia em quem fez o arquivo:', true),
      el('div', {class: 'comandos', tabindex: 0}, ...roda.map(t => el('code', {}, t)))] : []),
    rodape(cancelar(fechar), el('button', {onclick: () => fechar('trocar')}, 'Trocar as minhas'),
      el('button', {class: 'forte', autofocus: true, onclick: () => fechar('juntar')}, 'Juntar às minhas'))));
}

async function importar() {
  const arquivo = await escolherDoPC();
  if (!arquivo) return;
  try {
    const {config, icones} = await lerArquivo(arquivo), r = await perguntarImportacao(config);
    if (!r) return;
    const novos = new Map();
    for (const i of imagensUsadas(config))
      if (tem(icones, i) && icones[i]) novos.set('img:' + i, (await api('/api/icone', {png: icones[i]})).icone);
    for (const b of config.paginas.flatMap(p => p.botoes)) if (novos.has(b.icone)) b.icone = novos.get(b.icone);
    doc.importar(config, r === 'trocar');
    avisar('Telas importadas. Confira e clique em Salvar');
  } catch (e) {
    if (!(e instanceof Erro)) throw e;
    avisar(e.message, true);
  }
}
