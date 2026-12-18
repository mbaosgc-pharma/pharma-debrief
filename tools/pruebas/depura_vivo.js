const H = { 'User-Agent': 'PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; prueba)' };
const W = 'https://www.wikidata.org/w/api.php?origin=*&format=json&';
const j = u => fetch(u, { headers: H }).then(r => r.json());
(async () => {
  for (const id of ['Q16767532', 'Q16175734']) {
    const e = await j(W + 'action=wbgetentities&props=claims&ids=' + id);
    console.log(id, JSON.stringify((e.entities[id].claims.P414 || []).map(x => ({ ex: x.mainsnak.datavalue && x.mainsnak.datavalue.value.id, q: x.qualifiers }))).slice(0, 900));
  }
})();
