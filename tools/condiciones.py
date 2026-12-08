#!/usr/bin/env python3
"""Lista completa de enfermedades con al menos un ensayo en ClinicalTrials.gov (cualquier estado:
reclutando, activo, completado, terminado, retirado...). Usa los términos MeSH normalizados que
ClinicalTrials.gov asigna a cada ensayo y cuenta cuántos ensayos tiene cada uno.
Recorre todos los ensayos registrados (unos 600 000, en páginas de 1000). Escribe data/condiciones.json.
Se ejecuta en GitHub Actions una vez por semana."""
import collections, datetime, json, pathlib, sys, time, urllib.parse, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
OUT = root / "data" / "condiciones.json"
API = "https://clinicaltrials.gov/api/v2/studies"
UA = {"User-Agent": "pharma-debrief/1.0 (+https://mbaosgc-pharma.github.io/pharma-debrief/)", "Accept": "application/json"}


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"reintento {i + 1}: {e}")
            time.sleep(3 * (i + 1))
    raise RuntimeError("ClinicalTrials.gov no responde")


cnt, tok, total, pags = collections.Counter(), None, None, 0
while True:
    prm = {"fields": "NCTId,ConditionMeshTerm", "pageSize": 1000, "format": "json"}
    if tok:
        prm["pageToken"] = tok
    else:
        prm["countTotal"] = "true"
    j = get(prm)
    total = j.get("totalCount", total)
    for s in j.get("studies", []):
        ms = ((s.get("derivedSection") or {}).get("conditionBrowseModule") or {}).get("meshes") or []
        for t in {m.get("term") for m in ms if m.get("term")}:
            cnt[t] += 1
    pags += 1
    tok = j.get("nextPageToken")
    if not tok:
        break
if len(cnt) < 1000:
    sys.exit(f"Solo {len(cnt)} enfermedades: no se sobrescribe la lista")
out = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
       "fuente": "ClinicalTrials.gov (términos MeSH)", "estudios": total, "n": len(cnt),
       "c": [[t, n] for t, n in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))]}
OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"condiciones.json: {len(cnt)} enfermedades en {total} ensayos ({pags} páginas)")
