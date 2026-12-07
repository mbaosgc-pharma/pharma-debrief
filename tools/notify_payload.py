#!/usr/bin/env python3
"""Crea el aviso a partir de la última edición JSON: fecha y titular clave; al tocarlo se abre la app en Hoy."""
import json, os, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
eds = sorted(p for p in (root / "archivo").glob("????-??-??.json"))
ed = json.loads(eds[-1].read_text(encoding="utf-8")) if eds else {}
cierre = "cierre" in str(ed.get("tipo", "")).lower()
res = ed.get("resumen") or []
top = next((r for r in res if r.get("alerta")), res[0] if res else {})
dia = str(ed.get("etiqueta", "")).split(" de ")[0]
body = ((dia + ": ") if dia and top.get("t") else "") + str(top.get("t", ""))
url = "https://mbaosgc-pharma.github.io/pharma-debrief/?n=%s%s#hoy" % (ed.get("fecha", ""), "c" if cierre else "")
if os.environ.get("TITULO"):
    print(json.dumps({"title": os.environ["TITULO"][:80], "body": os.environ.get("TEXTO", "")[:180],
                      "url": "https://mbaosgc-pharma.github.io/pharma-debrief/#hoy"}, ensure_ascii=False))
    raise SystemExit
print(json.dumps({"title": "Pharma Debrief · " + ("actualización de cierre" if cierre else "nueva edición"),
                  "body": body[:180] or "Nueva edición disponible", "url": url}, ensure_ascii=False))

