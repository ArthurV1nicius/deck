// Usado por test_editor.py: carrega a logica do editor sem navegador e roda o código recebido.
// Entrada: {codigo, dados}. O código usa "dados" e devolve um valor, que sai como JSON.
const fs = require('fs'), path = require('path'), vm = require('vm');
const recursos = path.join(__dirname, '..', 'recursos'), ler = arq => fs.readFileSync(path.join(recursos, arq), 'utf8');
const {codigo, dados} = JSON.parse(fs.readFileSync(0, 'utf8'));
const contexto = vm.createContext({dados, structuredClone, URL, crypto,
  document: {createElement: () => ({}), head: {append() {}}}, logos: JSON.parse(ler('logos.json'))});
const logica = ['icones.js', 'editor/catalogo.js', 'editor/documento.js'].map(ler).join('\n');
const saida = vm.runInContext(`${logica}
prepararCatalogo(dados.pc, logos);
REGRAS = dados.regras;
(() => {${codigo}})()`, contexto);
fs.writeSync(1, JSON.stringify(saida ?? null));
