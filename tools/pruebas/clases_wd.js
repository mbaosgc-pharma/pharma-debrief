// Qué sector (P452) y clase (P31) tienen en Wikidata compañías farmacéuticas que la búsqueda no reconoce
const H = { 'User-Agent': 'PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; prueba)' };
const W = 'https://www.wikidata.org/w/api.php?origin=*&format=json&';
const j = u => fetch(u, { headers: H }).then(r => r.json());
(async () => {
  const C = {};
  for (const q of ['PharmaMar', 'Oryzon Genomics', 'Celltrion', 'Samsung Biologics', 'Medichem', 'Grifols', 'Moderna', 'BioNTech', 'Laboratorios Rovi', 'Almirall', 'Faes Farma', 'Teva Pharmaceutical Industries', 'Daiichi Sankyo', 'Novo Nordisk', 'Vertex Pharmaceuticals', 'Insud Pharma', 'Atrys Health', 'Ascendis Pharma', 'argenx', 'Genmab']) {
    const s = await j(W + 'action=wbsearchentities&type=item&limit=3&language=en&search=' + encodeURIComponent(q));
    const id = (s.search || [])[0] && s.search[0].id; if (!id) { console.log(q, '— sin resultados'); continue }
    const e = await j(W + 'action=wbgetentities&props=claims|labels&languages=en&ids=' + id);
    const Cl = e.entities[id].claims || {}; const g = p => (Cl[p] || []).map(x => x.mainsnak.datavalue && x.mainsnak.datavalue.value.id).filter(Boolean);
    const p452 = g('P452'), p31 = g('P31'); [...p452, ...p31].forEach(x => C[x] = (C[x] || 0) + 1);
    console.log(q.padEnd(30), id, 'P452:', p452.join(','), '| P31:', p31.join(','));
  }
  const ids = Object.keys(C); const L = await j(W + 'action=wbgetentities&props=labels&languages=en|es&ids=' + ids.slice(0, 50).join('|'));
  console.log('\n' + ids.sort((a, b) => C[b] - C[a]).map(i => `${i} ${C[i]} ${((L.entities[i].labels || {}).en || {}).value}`).join('\n'));
})();
