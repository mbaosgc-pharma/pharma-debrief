const H = { 'User-Agent': 'PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; prueba)' };
const W = 'https://www.wikidata.org/w/api.php?origin=*&format=json&';
const j = u => fetch(u, { headers: H }).then(r => r.json());
const U = JSON.parse(require('fs').readFileSync('data/universo.json', 'utf8'));
console.log('clases', JSON.stringify(U.clases));
(async () => {
  for (const q of ['Medichem', 'Oryzon', 'Samsung Biologics']) {
    const s = await j(W + 'action=wbsearchentities&type=item&limit=20&language=es&uselang=es&search=' + encodeURIComponent(q));
    console.log(q, (s.search || []).map(x => x.id + ' ' + (x.label || '') + ' / ' + (x.description || '')).slice(0, 6).join(' || '));
    const ids = (s.search || []).map(x => x.id).slice(0, 5);
    if (!ids.length) continue;
    const e = await j(W + 'action=wbgetentities&props=claims|descriptions&languages=es|en&ids=' + ids.join('|'));
    for (const id of ids) { const E = e.entities[id], C = E.claims || {}; const g = p => (C[p] || []).map(x => x.mainsnak.datavalue && x.mainsnak.datavalue.value.id);
      console.log('   ', id, 'P31', g('P31').join(','), 'P452', g('P452').join(','), 'desc', JSON.stringify(E.descriptions)); }
  }
})();
