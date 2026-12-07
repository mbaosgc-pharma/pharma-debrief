#!/usr/bin/env python3
"""Genera la web app del Pharma Debrief a partir de una edición en JSON (formato: docs/esquema.md).

Uso:
  python3 tools/build.py <edicion.json>                 publica la edición y la archiva
  python3 tools/build.py <edicion.json> --archive-only  solo la archiva

Genera:
  index.html              web app de GitHub Pages (modo app de iPhone, avisos, archivo)
  dist/claude.html        la misma app en un solo fichero para publicarla como página de Claude
  archivo/AAAA-MM-DD.json copia de la edición
  archivo/ediciones.json  registro de ediciones
Usa data/pipeline.json para el calendario de fármacos (PDUFA por trimestres)."""
import datetime, json, pathlib, subprocess, sys

root = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root / "tools"))
from validate import validate  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
archive_only = "--archive-only" in sys.argv
if len(args) != 1:
    sys.exit(__doc__)
_raw = pathlib.Path(args[0]).read_text(encoding="utf-8")
if _raw.lstrip().startswith("<"):
    # compatibilidad: una edición en HTML (formato antiguo) se convierte al formato JSON y se publica con el diseño nuevo
    from legacy_convert import convert
    ed = convert(_raw)
    prev_path = root / "archivo" / f"{ed['fecha']}.json"
    if prev_path.exists():
        prev = json.loads(prev_path.read_text(encoding="utf-8"))
        for k in ["global", "aprobaciones", "mercados"]:
            if prev.get(k) and not ed.get(k):
                ed[k] = prev[k]
        seen = {n.get("url") for n in ed.get("aprobaciones", [])}
        ed["actualidad"] = [n for n in ed["actualidad"] if n.get("url") not in seen]
        old_amb = {n.get("url"): n.get("ambito") for n in prev.get("actualidad", [])}
        for n in ed["actualidad"]:
            if n.get("url") in old_amb and old_amb[n["url"]]:
                n["ambito"] = old_amb[n["url"]]
else:
    ed = json.loads(_raw)
pipe = json.loads((root / "data" / "pipeline.json").read_text(encoding="utf-8"))
errs = validate(ed) + validate(pipe, kind="pipeline")
if errs:
    sys.exit("La edición no es válida:\n- " + "\n- ".join(errs))


def js(obj):
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


tpl = (root / "app" / "template.html").read_text(encoding="utf-8")
HEAD = """<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="Pharma Debrief">
<meta name="theme-color" content="#f8faf9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0d1315" media="(prefers-color-scheme: dark)">
<meta http-equiv="Cache-Control" content="no-cache">
<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" sizes="180x180" href="icons/diario-180.png">
<link rel="icon" type="image/png" sizes="192x192" href="icons/diario-192.png">"""
TAIL = """<script>
{
  const loaded=Date.now();
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState==='visible'&&Date.now()-loaded>30*60*1000){location.reload();}
  });
}
</script>"""
PUSH = (root / "app" / "push.html").read_text(encoding="utf-8")


def page(github):
    out = tpl.replace("/*EDICION*/null", js(ed)).replace("/*PIPELINE*/null", js(pipe))
    out = out.replace('/*CONFIG*/{"archivo":false}', js({"archivo": github}))
    if github:
        out = out.replace('<meta name="viewport" content="width=device-width, initial-scale=1">\n<!--HEAD-->', HEAD)
        out = out.replace("<!--PUSH-->", PUSH).replace("<!--TAIL-->", TAIL)
        stamp = "<!-- build-stamp " + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds") + " -->\n"
        out = out.replace("<!DOCTYPE html>\n", "<!DOCTYPE html>\n" + stamp, 1)
    else:
        out = out.replace("<!--HEAD-->\n", "").replace("<!--PUSH-->\n", "").replace("<!--TAIL-->\n", "")
    return out


arch = root / "archivo"
arch.mkdir(exist_ok=True)
date = ed["fecha"]
(arch / f"{date}.json").write_text(json.dumps(ed, ensure_ascii=False, indent=1), encoding="utf-8")
reg_path = arch / "ediciones.json"
reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {}
reg[date] = {"label": ed["etiqueta"], "kind": ed.get("tipo", "")}
reg_path.write_text(json.dumps(dict(sorted(reg.items(), reverse=True)), ensure_ascii=False, indent=1), encoding="utf-8")

if not archive_only:
    (root / "index.html").write_text(page(True), encoding="utf-8")
    (root / "dist").mkdir(exist_ok=True)
    (root / "dist" / "claude.html").write_text(page(False), encoding="utf-8")

subprocess.run(["git", "-C", str(root), "add", "index.html", "archivo", "dist", "data"], check=False)
print(f"{'archivada' if archive_only else 'publicada y archivada'}: {date} ({ed['etiqueta']}) · "
      f"{len(ed.get('actualidad', []))} noticias · {len(reg)} ediciones en el archivo")
