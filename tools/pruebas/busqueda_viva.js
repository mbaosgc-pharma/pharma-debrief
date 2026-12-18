// Prueba de extremo a extremo del buscador dinámico con el código real de la app (app/template.html):
// carga el universo publicado, busca nombres y comprueba qué compañías encuentra la búsqueda en vivo de Wikidata que no estaban.
const fs = require('fs');
const T = fs.readFileSync('app/template.html', 'utf8');
const a = T.indexOf('/* ---------- universo de compañías'), b = T.indexOf('/* cartera en desarrollo en vivo');
const code = T.slice(a, b);
const _fetch = global.fetch;
global.fetch = (u, o) => _fetch(u, Object.assign({}, o, { headers: Object.assign({ 'User-Agent': 'PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; prueba)' }, (o || {}).headers) }));
const store = {}; global.localStorage = { getItem: k => store[k] || null, setItem: (k, v) => { store[k] = v } };
const norm = x => String(x || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const coBase = n => String(n || '').replace(/\s*\(.*?\)/g, '').trim();
const COSUF = /\b(therapeutics|sciences?|life|pharmaceuticals?|pharma|biosciences?|biotechnology|biologics|biopharmaceuticals?|biopharma|medicines|holdings|group|inc|plc|ltd|llc|co|corp|corporation|sa|ag|se|nv|kgaa|a\/s|ab|s\.?p\.?a)\b\.?/g;
const coSlug = n => { const s = norm(coBase(n)); const s2 = s.replace(COSUF, ' ').replace(/[^a-z0-9]/g, ''); return s2 || s.replace(/[^a-z0-9]/g, '') };
const esc = s => String(s), num = x => x, sg = x => x, ucls = () => '', coLogo = () => '', coKey = () => '';
let route = 'buscar', REG = { url: '' }, CFG = { archivo: true };
const ctx = new Function('norm', 'coBase', 'coSlug', 'esc', 'num', 'sg', 'ucls', 'coLogo', 'coKey', 'route', 'REG', 'CFG', 'fs',
  code + `
  const u = JSON.parse(fs.readFileSync('data/universo.json', 'utf8'));
  const EX = (process.env.EXCLUIR || '').split(',').map(x => norm(x.trim())).filter(Boolean);
  if (EX.length) { const n0 = u.companias.length; u.companias = u.companias.filter(c => !EX.some(x => norm(c.n).includes(x) || (c.a || []).some(a => norm(a).includes(x)))); console.log('Simulación «nunca vista»: quitadas del universo', n0 - u.companias.length, 'compañías:', EX.join(', ')); }
  UNIV = u; UNIVB = JSON.parse(fs.readFileSync('data/universo_bolsa.json', 'utf8')).cotizaciones;
  UXRX = (UNIV.sufijos || []).map(([p, s]) => [new RegExp(p, 'i'), s]); uIndex();
  return { uSearch, uLiveWD, uById, uByT, uSaveExtra, uRec, uIndex };`)(norm, coBase, coSlug, esc, num, sg, ucls, coLogo, coKey, route, REG, CFG, fs);
const Q = process.argv.slice(2).length ? process.argv.slice(2) : ['Kern Pharma', 'Cinfa', 'Esteve', 'Ferrer', 'Medichem', 'Reig Jofre', 'PharmaMar', 'Oryzon', 'Lundbeck', 'Ipsen', 'Recordati', 'Chiesi', 'Menarini', 'Zambon', 'Gedeon Richter', 'Polpharma', 'Krka', 'Shionogi', 'Hansoh', 'Biocon', 'Glenmark', 'Lupin', 'Cipla', 'Aspen Pharmacare', 'Eurofarma', 'Hypera', 'Celltrion', 'Samsung Biologics', 'Hanmi', 'Bial'];
(async () => {
  let nuevas = 0;
  for (const q of Q) {
    const L = ctx.uSearch(q, 3);
    let X = [];
    try { X = await ctx.uLiveWD(q) } catch (e) { console.log('  error en vivo', q, e.message) }
    nuevas += X.length;
    console.log(`${q.padEnd(18)} universo: ${L.map(c => c.n + (c.t ? ' [' + c.t + ']' : '')).join(' | ') || '—'}`);
    if (X.length) console.log(`${''.padEnd(18)} en vivo (nuevas): ${X.map(c => `${c.n} {${c.id}${c.t ? ', ' + c.t + ' · ' + c.x : ', sin ticker'}${c.p ? ', ' + c.p : ''}}`).join(' | ')}`);
    await new Promise(r => setTimeout(r, 400));
  }
  console.log('nuevas en vivo:', nuevas);
  // incorporación: lo encontrado en vivo se guarda y pasa a ser buscable y a tener perfil
  if (process.env.EXCLUIR) {
    for (const q of process.env.EXCLUIR.split(',')) {
      const X = await ctx.uLiveWD(q.trim()); const r = X[0];
      if (!r) { console.log('FALLO: no encontrada en vivo:', q); process.exitCode = 1; continue }
      ctx.uSaveExtra(r); const L = ctx.uSearch(q.trim(), 3); const P = ctx.uRec(r);
      console.log(`OK ${q}: en vivo ${r.id} → tras incorporarla, la búsqueda local devuelve: ${L.map(c => c.n + ' [' + c.id + ']').join(' | ')} · perfil: ${JSON.stringify({ nombre: P.nombre, ticker: P.ticker, bolsa: P.bolsa, cotiza: P.cotiza })}`);
      if (r.t) { try { const y = await (await _fetch('https://query1.finance.yahoo.com/v8/finance/chart/' + encodeURIComponent(r.t) + '?range=1mo&interval=1d', { headers: { 'User-Agent': 'Mozilla/5.0 (pharma-debrief; +https://mbaosgc-pharma.github.io/pharma-debrief/)' } })).json(); const m = y.chart.result[0].meta; console.log(`   Yahoo ${r.t}: ${m.regularMarketPrice} ${m.currency} (${m.fullExchangeName})`) } catch (e) { console.log('   Yahoo sin datos para', r.t) } }
    }
  }
})();
