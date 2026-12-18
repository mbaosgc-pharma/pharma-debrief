#!/usr/bin/env python3
"""Lee de la hoja de Google (script versión 5, ?tipo=altas) las compañías que los usuarios abrieron o añadieron desde la
búsqueda dinámica y las guarda en data/altas.json para que tools/universo.py las incorpore al universo de la app."""
import json, pathlib, urllib.request
root = pathlib.Path(__file__).resolve().parent.parent
url = json.loads((root / "data" / "registro.json").read_text(encoding="utf-8")).get("url", "")
p = root / "data" / "altas.json"
prev = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"altas": []}
if not url:
    raise SystemExit("sin URL de la hoja")
with urllib.request.urlopen(urllib.request.Request(url + "?tipo=altas", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
    j = json.loads(r.read().decode("utf-8", "replace"))
if not j.get("ok") or "altas" not in j:
    raise SystemExit("la hoja aún no devuelve altas (falta desplegar la versión 5 del script)")
seen = {a["id"] for a in prev["altas"] if a.get("id")}
new = [a for a in j["altas"] if a.get("id") and a["id"] not in seen and a.get("n")]
prev["altas"] += new
prev["nota"] = "Compañías incorporadas al universo desde la búsqueda dinámica de la app (vía hoja de Google)."
p.write_text(json.dumps(prev, ensure_ascii=False, indent=1), encoding="utf-8")
print("altas nuevas:", len(new), "· total:", len(prev["altas"]))
