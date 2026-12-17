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
import datetime, json, pathlib, re, subprocess, sys, unicodedata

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
# Global: nunca repetir piezas ya publicadas en ediciones anteriores (misma URL o mismo titular)
def _gkey(t):
    return " ".join(str(t or "").lower().split())
_prev_u, _prev_t = set(), set()
for _f in sorted((root / "archivo").glob("????-??-??.json"))[-15:]:
    if _f.stem >= str(ed.get("fecha", "")):
        continue
    try:
        for _n in json.loads(_f.read_text(encoding="utf-8")).get("global", []) or []:
            _prev_u.add(_n.get("url"))
            _prev_t.add(_gkey(_n.get("titulo")))
    except Exception:
        pass
if ed.get("global"):
    _antes = len(ed["global"])
    ed["global"] = [n for n in ed["global"] if n.get("url") not in _prev_u and _gkey(n.get("titulo")) not in _prev_t]
    if len(ed["global"]) < _antes:
        print(f"Global: {_antes - len(ed['global'])} piezas ya publicadas en ediciones anteriores, retiradas")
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
<meta name="theme-color" content="#f1f2f4" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#121619" media="(prefers-color-scheme: dark)">
<meta http-equiv="Cache-Control" content="no-cache">
<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" sizes="180x180" href="icons/diario-180.png">
<link rel="icon" type="image/png" sizes="192x192" href="icons/diario-192.png">
<meta name="description" content="Inteligencia farmacéutica diaria para profesionales en España: CIPM e IPT, regulación, ensayos, M&amp;A y bolsa, con avisos personales y la fuente en cada dato.">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Pharma Debrief">
<meta property="og:title" content="Pharma Debrief · Inteligencia farmacéutica diaria">
<meta property="og:description" content="Lo que ha pasado en lo tuyo, qué significa y qué vigilar después. Cada mañana antes de las 08:00, con fuente en cada dato.">
<meta property="og:url" content="https://mbaosgc-pharma.github.io/pharma-debrief/">
<meta property="og:image" content="https://mbaosgc-pharma.github.io/pharma-debrief/icons/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Pharma Debrief · Inteligencia farmacéutica diaria">
<meta name="twitter:card" content="summary_large_image">
<meta property="og:locale" content="es_ES">
<meta name="twitter:card" content="summary">
<script data-goatcounter="https://pharmadebrief.goatcounter.com/count" data-goatcounter-settings='{"no_onload":true}' async src="https://gc.zgo.at/count.js"></script>"""
BUILD = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
TAIL = """<script>
{
  // Si hay una versión nueva publicada, la app se recarga sola (al abrirla o al volver a ella)
  const BUILD="%s";window.PD_BUILD=BUILD;
  const check=()=>fetch('version.json?'+Date.now(),{cache:'no-store'}).then(r=>r.ok?r.json():null).then(v=>{
    if(!v||v.build===BUILD)return;
    let k='';try{k=sessionStorage.getItem('pd-rl')||''}catch(_){}
    if(k===v.build)return;
    try{sessionStorage.setItem('pd-rl',v.build)}catch(_){}
    location.replace(location.pathname+'?v='+encodeURIComponent(v.build)+location.hash);
  }).catch(()=>{});
  check();
  document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')check()});
}
</script>""" % BUILD
PUSH = (root / "app" / "push.html").read_text(encoding="utf-8")


DATA = root / "data"


def _load(name, default):
    f = DATA / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


hoy = ed["fecha"]
# catalizadores: se añaden los de la edición y se quitan los pasados
cat = _load("catalizadores.json", {"eventos": []})
for e in ed.get("catalizadores", []) or []:
    if not any(x.get("fecha") == e.get("fecha") and x.get("t") == e.get("t") for x in cat["eventos"]):
        cat["eventos"].append(e)
cat["eventos"] = sorted([e for e in cat["eventos"] if str(e.get("fin") or e.get("fecha")) >= hoy[:len(str(e.get("fin") or e.get("fecha")))]],
                        key=lambda e: str(e.get("fecha")))
cat["actualizado"] = hoy
# acuerdos: acumulado desde el 1 de enero del año anterior (la app los agrupa por mes)
mna = _load("acuerdos.json", {"acuerdos": []})
_fold = lambda x: "".join(c for c in unicodedata.normalize("NFD", x.lower()) if unicodedata.category(c) != "Mn")
_dk = lambda a: (_fold(re.sub(r"\s*\(.*?\)", "", str(a.get("comprador", "")))).split()[:1], _fold(re.sub(r"\s*\(.*?\)", "", str(a.get("objetivo", "")))).split()[:1], str(a.get("fecha", ""))[:7])
known = {a.get("url") for a in mna["acuerdos"]} | {str(_dk(a)) for a in mna["acuerdos"]}
for a in ed.get("acuerdos", []) or []:
    if a.get("url") not in known and str(_dk(a)) not in known:
        mna["acuerdos"].append(a)
        known |= {a.get("url"), str(_dk(a))}
lim = f"{int(hoy[:4]) - 1}-01-01"
mna["acuerdos"] = sorted([a for a in mna["acuerdos"] if str(a.get("fecha", "")) >= lim[:len(str(a.get("fecha", "")))]], key=lambda a: str(a.get("fecha", "")), reverse=True)
mna["actualizado"] = hoy
pat = _load("patentes.json", {"farmacos": []})
cong = _load("congresos.json", {"congresos": []})
cong["congresos"] = [x for x in cong.get("congresos", []) if str(x.get("fin") or x.get("fecha", "")) >= hoy]
if not archive_only:
    (DATA / "catalizadores.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "acuerdos.json").write_text(json.dumps(mna, ensure_ascii=False, indent=1), encoding="utf-8")

# radar tecnológico: menciones reales en las ediciones de los últimos 30 días
TECH = [
    ("GLP-1 e incretinas", r"GLP-?1|incretin|tirzepatid|semaglutid|retatrutid|orforglipron|cagrisema|amilina"),
    ("ADC (anticuerpo-fármaco)", r"\bADCs?\b|anticuerpo[- ]fármaco|antibody[- ]drug"),
    ("Biespecíficos", r"biespec[ií]fic|bispecific|T-cell engager|triespec|trispec"),
    ("CAR-T y terapia celular", r"CAR-?T|terapia celular|cell therapy"),
    ("Terapia génica", r"terapia g[ée]nica|gene therapy|\bAAV"),
    ("Edición génica (CRISPR)", r"CRISPR|edici[oó]n g[ée]nica|gene editing|base editing"),
    ("Radioligandos", r"radioligand|radiofármac|radiopharm"),
    ("ARN (siARN, ARNm, antisentido)", r"siARN|siRNA|ARNm|mRNA|ARN de interferencia|antisentido|antisense|oligonucle"),
    ("IA en I+D", r"inteligencia artificial|\bIA\b|\bAI\b|machine learning"),
]
import re as _re
win = (datetime.date.fromisoformat(hoy) - datetime.timedelta(days=30)).isoformat()
eds = []
for f in sorted((root / "archivo").glob("*.json")):
    if f.name == "ediciones.json" or not (win <= f.stem <= hoy):
        continue
    eds.append(json.loads(f.read_text(encoding="utf-8")) if f.stem != hoy else ed)
if not any(e.get("fecha") == hoy for e in eds):
    eds.append(ed)
radar = {"dias": 30, "ediciones": len(eds), "desde": min((e.get("fecha", hoy) for e in eds), default=hoy), "tecnologias": []}
_hoy = datetime.date.fromisoformat(hoy)
_d = lambda k: (_hoy - datetime.timedelta(days=k)).isoformat()
_pool = []
for e in sorted(eds, key=lambda x: x.get("fecha", ""), reverse=True):
    en = e.get("ensayos") or {}
    for sec, tipo in (("actualidad", "noticia"), ("aprobaciones", "noticia")):
        _pool += [(n, e.get("fecha", ""), tipo) for n in (e.get(sec) or [])]
    _pool += [(n, e.get("fecha", ""), "ensayo") for n in (en.get("resultados") or []) + (en.get("nuevos") or [])]
_pool += [(a, str(a.get("fecha", "")), "operacion") for a in mna["acuerdos"] if str(a.get("fecha", "")) >= win[:len(str(a.get("fecha", "")))]]
for name, rx in TECH:
    pat_rx = _re.compile(rx, _re.I)
    hits, seen, kw = [], set(), {}
    for n, f, tipo in _pool:
        txt = " ".join([str(n.get("titulo", "")), " ".join(map(str, n.get("puntos") or [])), str(n.get("texto", "")), str(n.get("modalidad", "")), " ".join(n.get("tecnologias") or [])])
        if not ((name in (n.get("tecnologias") or [])) or pat_rx.search(txt)):
            continue
        key = n.get("url") or n.get("titulo")
        if key in seen:
            continue
        seen.add(key)
        hits.append({"t": n.get("titulo", ""), "url": n.get("url", ""), "fecha": f[:10], "tipo": tipo})
        for k in (n.get("keywords") or []) + [x for x in (n.get("compania"), n.get("comprador"), n.get("objetivo")) if x]:
            if not pat_rx.search(str(k)) and len(str(k)) <= 30:
                kw[k] = kw.get(k, 0) + 1
    hits.sort(key=lambda h: h["fecha"], reverse=True)
    sem = [sum(1 for h in hits if _d(7 * (w + 1)) < h["fecha"] <= _d(7 * w)) for w in (3, 2, 1, 0)]
    tipos = {t: sum(1 for h in hits if h["tipo"] == t) for t in ("noticia", "ensayo", "operacion")}
    radar["tecnologias"].append({"nombre": name, "n": len(hits), "n7": sem[3], "p7": sem[2], "semanas": sem, "tipos": tipos,
                                 "kws": [k for k, _ in sorted(kw.items(), key=lambda x: -x[1])[:6]], "ultimas": hits[:5]})
radar["tecnologias"].sort(key=lambda t: -t["n"])


def page(github):
    out = tpl.replace("/*EDICION*/null", js(ed)).replace("/*PIPELINE*/null", js(pipe))
    rf = root / "data" / "resultados.json"
    out = out.replace("/*RESULTADOS*/null", js(json.loads(rf.read_text(encoding="utf-8")) if rf.exists() else None))
    out = out.replace("/*MEDIOS*/null", js(_load("medios.json", {"fuentes": []})))
    ge, gr = _load("global_estado.json", {}), _load("fuentes_global.json", {"fuentes": []})
    gest = None
    if ge.get("resumen"):
        ops = [{"n": f["nombre"], "d": f["dominio"].split("/")[0]} for f in gr["fuentes"] if str((ge.get("fuentes", {}).get(f["id"]) or {}).get("estado", "")).startswith("Operativa")]
        gest = {"resumen": ge["resumen"], "actualizado": ge.get("actualizado"), "ventana": 72, "operativas": ops}
    out = out.replace("/*GESTADO*/null", js(gest))
    fv = root / "icons" / "medios" / "index.json"
    out = out.replace("/*FAVI*/null", js(json.loads(fv.read_text(encoding="utf-8")) if fv.exists() else {}))
    mf = root / "data" / "mercados.json"
    out = out.replace("/*MKT*/null", js(json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else None))
    out = out.replace("/*CATALIZADORES*/null", js(cat)).replace("/*PATENTES*/null", js(pat))
    out = out.replace("/*ACUERDOS*/null", js(mna)).replace("/*RADAR*/null", js(radar))
    out = out.replace("/*CONGRESOS*/null", js(cong))
    out = out.replace("/*EXPLICADORES*/null", js(_load("explicadores.json", {"explicadores": []})))
    out = out.replace("/*ENFLISTA*/null", js(_load("enfermedades_lista.json", {"enfermedades": []}).get("enfermedades", [])))
    out = out.replace("/*LABS*/null", js(_load("laboratorios.json", {"medicamentos": {}}).get("medicamentos", {})))
    out = out.replace('/*REG*/{"url":""}', js({"url": _load("registro.json", {}).get("url", "")}))
    out = out.replace("/*AREAS*/null", js(_load("areas.json", {"areas": []}).get("areas", [])))
    out = out.replace("/*ACCESO*/null", js(_load("acceso.json", {})))
    out = out.replace("/*ENSAYOS_ES*/null", js(_load("ensayos_es.json", {"titulos": {}}).get("titulos", {})))
    out = out.replace('/*CONFIG*/{"archivo":false}', js({"archivo": github, "base": "" if github else "https://mbaosgc-pharma.github.io/pharma-debrief/"}))
    li = root / "icons" / "logos" / "index.json"
    logos = {k: {"file": v["file"], **({"dark": v["dark"]} if v.get("dark") else {}), **({"r": v["r"]} if v.get("r") else {}), **({"tipo": v["tipo"]} if v.get("tipo") else {}), **({"nombre": v["nombre"]} if v.get("nombre") else {})} for k, v in json.loads(li.read_text(encoding="utf-8")).items()} if li.exists() else {}
    out = out.replace("/*LOGOS*/null", js(logos))
    enf = root / "data" / "enfermedades.json"
    out = out.replace("/*ENFERMEDADES*/null", js(json.loads(enf.read_text(encoding="utf-8"))) if enf.exists() else "null")
    cond = root / "data" / "condiciones.json"
    if not github and cond.exists():  # la app de GitHub la descarga; la página de Claude no puede, va incluida
        out = out.replace("/*CONDICIONES*/null", js(json.loads(cond.read_text(encoding="utf-8"))["c"]))
    ctf = root / "data" / "ensayos_ct.json"
    if not github and ctf.exists():  # Clinical Terminal: la página de Claude no puede descargar los ensayos, van incluidos
        out = out.replace("/*ENSAYOSCT*/null", js(json.loads(ctf.read_text(encoding="utf-8"))))
    pcf = root / "data" / "patentcliff.json"
    if not github and pcf.exists():  # la página de Claude no puede descargarla: va incluida
        out = out.replace("/*PATENTCLIFF*/null", js(json.loads(pcf.read_text(encoding="utf-8"))))
    if github:
        out = out.replace('<meta name="viewport" content="width=device-width, initial-scale=1">\n<!--HEAD-->', HEAD)
        out = out.replace("<!--PUSH-->", PUSH).replace("<!--TAIL-->", TAIL)
        stamp = "<!-- build-stamp " + BUILD + " -->\n"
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
    (root / "version.json").write_text(json.dumps({"build": BUILD}), encoding="utf-8")
    (root / "dist").mkdir(exist_ok=True)
    (root / "dist" / "claude.html").write_text(page(False), encoding="utf-8")

subprocess.run(["git", "-C", str(root), "add", "index.html", "archivo", "dist", "data"], check=False)
print(f"{'archivada' if archive_only else 'publicada y archivada'}: {date} ({ed['etiqueta']}) · "
      f"{len(ed.get('actualidad', []))} noticias · {len(reg)} ediciones en el archivo")
