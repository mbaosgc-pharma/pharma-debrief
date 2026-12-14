#!/usr/bin/env python3
"""Avisos al iPhone tras cada cambio de la app (lo usa .github/workflows/notify.yml). Imprime una lista de avisos.

- Commit "Edición del …" (mañana o cierre): aviso de nueva edición con el titular clave y, si hay un perfil personal
  (secreto PUSH_PERFIL), otro aviso con lo que toca a la cartera, la compañía o las enfermedades de interés.
- Commit "Actualización …" (09:00, 13:00, 17:00 y 21:00): no envía avisos. Solo avisan la edición de apertura (08:00-09:00), la de cierre (22:00-23:00)
  y los resúmenes semanal (sábado) y del fin de semana (domingo), cuyos commits empiezan por "Edición".
- Cualquier otro commit que cambie index.html: aviso de app actualizada con el mensaje del commit.
- Lanzado a mano con título y texto: ese aviso (solo al propietario, salvo A_TODOS=si).
Escribe envios.json con los avisos de cada destinatario (ver tools/perfil.py).
"""
import json, os, pathlib, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import perfil as PF  # noqa: E402

root = pathlib.Path(__file__).resolve().parent.parent
APP = "https://mbaosgc-pharma.github.io/pharma-debrief/"


def items(ed):
    E = ed.get("ensayos") or {}
    for k, a in (("actualidad", ed.get("actualidad")), ("aprobaciones", ed.get("aprobaciones")), ("resultados", E.get("resultados")),
                 ("nuevos", E.get("nuevos")), ("global", ed.get("global")), ("acuerdos", ed.get("acuerdos"))):
        for n in a or []:
            yield k, n


def cartera_push(nuevas, url, p):
    if not p or not PF.quiere(p, "cartera"):
        return None
    hits = []
    for _, n in nuevas:
        c, e, _a = PF.interes(n, p)
        if c or e:
            hits.append((c + e, n))
    if not hits:
        return None
    motivos = []
    for m, _ in hits:
        for x in m:
            if x not in motivos:
                motivos.append(x)
    t = hits[0][1].get("titulo", "")
    body = t + (f" · y {len(hits) - 1} más" if len(hits) > 1 else "")
    return {"title": ("Tu cartera · " + ", ".join(motivos[:3]))[:80], "body": body[:180], "url": url, "tag": "pd-cartera"}


eds = sorted(p for p in (root / "archivo").glob("????-??-??.json"))
ed = json.loads(eds[-1].read_text(encoding="utf-8")) if eds else {}
msg = os.environ.get("COMMIT", "")
cierre = "cierre" in str(ed.get("tipo", "")).lower()
url = APP + "?n=%s%s#hoy" % (ed.get("fecha", ""), "c" if cierre else "")

general, nuevas, solo_owner = [], [], False
if os.environ.get("TITULO"):
    general.append({"title": os.environ["TITULO"][:80], "body": os.environ.get("TEXTO", "")[:180], "url": APP + "#hoy"})
    solo_owner = os.environ.get("A_TODOS", "") != "si"
elif msg.startswith("Edición") or (not msg and ed):
    res = ed.get("resumen") or []
    top = next((r for r in res if r.get("alerta")), res[0] if res else {})
    dia = str(ed.get("etiqueta", "")).split(" de ")[0]
    body = ((dia + ": ") if dia and top.get("t") else "") + str(top.get("t", ""))
    tp = str(ed.get("tipo", "")).lower()
    tit = "resumen semanal" if "semanal" in tp and "diaria" not in tp else "resumen del fin de semana" if "fin de semana" in tp else "actualización de cierre" if cierre else "nueva edición"
    general.append({"title": "Pharma Debrief · " + tit,
                    "body": body[:180] or "Nueva edición disponible", "url": url})
    nuevas = list(items(ed))
    if cierre:
        nuevas = [(k, n) for k, n in nuevas if n.get("cierre")]
elif msg.startswith("Actualización"):
    pass  # las actualizaciones de cada hora no avisan: las novedades llegan con la edición de cierre
elif False:
    nuevas = list(items(ed))
    try:
        rel = eds[-1].relative_to(root).as_posix()
        prev = json.loads(subprocess.run(["git", "show", f"HEAD~1:{rel}"], cwd=root, capture_output=True, text=True, check=True).stdout)
        vistas = {n.get("url") for _, n in items(prev)}
        nuevas = [(k, n) for k, n in nuevas if n.get("url") not in vistas]
    except Exception as e:  # noqa: BLE001
        print("sin edición anterior para comparar:", e, file=sys.stderr)
        nuevas = []
    al = [n for _, n in nuevas if n.get("alerta")]
    if al:
        general.append({"title": "Pharma Debrief · última hora", "body": al[0].get("titulo", "")[:180], "url": url, "tag": "pd-hora"})
else:
    first = msg.split("\n")[0].strip()
    general.append({"title": "Pharma Debrief · app actualizada", "body": first[:180] or "Nueva versión de la app", "url": APP + "#hoy"})
    solo_owner = True


def avisos(p, owner):
    if solo_owner and not owner:
        return []
    c = cartera_push(nuevas, url, p)
    if msg.startswith("Actualización") and c:
        return [c]  # la cartera ya cuenta la novedad; no se manda también «última hora»
    return general + ([c] if c else [])


PF.escribir(avisos)
