#!/usr/bin/env python3
"""Aviso diario de fechas y plazos (lo usa .github/workflows/plazos.yml): reuniones de la CIPM, decisiones PDUFA,
catalizadores, agenda institucional y congresos de hoy y del próximo día laborable. Con perfil personal (secreto
PUSH_PERFIL) solo entran las fechas de la cartera, la compañía, las áreas o las enfermedades de interés, más la CIPM y
la agenda institucional. Escribe envios.json con, como mucho, un aviso por destinatario."""
import datetime, json, pathlib, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import perfil as PF  # noqa: E402

root = pathlib.Path(__file__).resolve().parent.parent
APP = "https://mbaosgc-pharma.github.io/pharma-debrief/"
hoy = datetime.datetime.now(ZoneInfo("Europe/Madrid")).date()
sig = hoy + datetime.timedelta(days=3 if hoy.weekday() == 4 else 1)
H, S = hoy.isoformat(), sig.isoformat()


def load(rel, default):
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except Exception:
        return default


def dia(f):
    return "Hoy" if f == H else ("Mañana" if sig == hoy + datetime.timedelta(days=1) else "El lunes")


def avisos(p, owner):
    if p and not PF.quiere(p, "plazos"):
        return []

    def mio(n):
        if not p:
            return True
        c, e, a = PF.interes(n, p)
        return bool(c or e or a)

    ev = []  # (fecha, prioridad, texto)
    # CIPM
    cal = (load("data/acceso.json", {}).get("cipm") or {}).get("calendario") or {}
    for f in cal.get(str(hoy.year), []) + cal.get(str(sig.year), []):
        if f in (H, S):
            ev.append((f, 0, "reunión de la CIPM (precio y financiación)"))
    # PDUFA del pipeline (solo fechas exactas)
    for x in load("data/pipeline.json", {}).get("farmacos", []):
        f = str(x.get("pdufa", ""))
        if f in (H, S) and not x.get("pdufa_aprox") and mio({"titulo": x.get("farmaco", ""), "compania": x.get("compania", ""), "puntos": [x.get("indicacion", ""), x.get("area", "")]}):
            ev.append((f, 1, f"PDUFA de {x.get('farmaco', '').split(' (')[0]} ({x.get('compania', '')})"))
    # catalizadores
    for x in load("data/catalizadores.json", {}).get("eventos", []):
        f = str(x.get("fecha", ""))
        if f in (H, S) and mio(x) and (p or x.get("tipo") in ("CHMP", "PDUFA", "Resultados") or x.get("alerta")):
            ev.append((f, 2, x.get("t", "")))
    # agenda institucional de la última edición (Consejo Interterritorial, BOE, Parlamento, EPSCO…)
    eds = sorted((root / "archivo").glob("????-??-??.json"))
    ed = load(eds[-1].relative_to(root).as_posix(), {}) if eds else {}
    for x in ed.get("calendario", []):
        f = str(x.get("fecha", ""))
        if f in (H, S) and x.get("ambito") in ("estatal", "ccaa", "europeo") and not any(x.get("t", "") in e[2] for e in ev):
            ev.append((f, 3, x.get("t", "")))
    # congresos que empiezan
    for x in load("data/congresos.json", {}).get("congresos", []):
        f = str(x.get("fecha", ""))
        if f in (H, S):
            esp = PF.norm(x.get("especialidad", ""))
            if not p or any(PF.norm(PF.AREA_N.get(a, "")).split(" ")[0][:6] in esp for a in p.get("a", [])):
                ev.append((f, 4, f"empieza {x.get('nombre', x.get('t', 'un congreso'))}"))

    ev.sort()
    if not ev:
        return []
    partes, ult = [], None
    for f, _, t in ev:
        t = t[0].upper() + t[1:] if f != ult else t
        partes.append((dia(f) + ": " if f != ult else "") + t)
        ult = f
    body = " · ".join(partes)
    return [{"title": "Fechas y plazos", "body": body[:178] + ("…" if len(body) > 178 else ""), "url": APP + "#catalizadores", "tag": "pd-plazos"}]


PF.escribir(avisos)
