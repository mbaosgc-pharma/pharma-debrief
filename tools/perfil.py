#!/usr/bin/env python3
"""Perfil personal para los avisos al móvil.

La app genera el perfil en Herramientas > Mi perfil y el usuario lo guarda como secreto PUSH_PERFIL del repositorio
(nunca se publica en la web). Formato:
  {"t": [términos de la cartera con sus alias], "a": [ids de áreas de data/areas.json], "e": [enfermedades],
   "c": "compañía", "x": {"cartera": true, "plazos": true, "acceso": true}}
Sin el secreto, los avisos personalizados de cartera no se envían y los de plazos/acceso van sin filtrar.
"""
import json, os, pathlib, re, unicodedata

root = pathlib.Path(__file__).resolve().parent.parent


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def areas():
    try:
        return json.loads((root / "data" / "areas.json").read_text(encoding="utf-8"))["areas"]
    except Exception:
        return []


AREAS = areas()
AREA_RX = {a["id"]: re.compile(a["rx"]) for a in AREAS}
AREA_N = {a["id"]: a["n"] for a in AREAS}
AREA_TAGS = {a["id"]: set(a.get("tags", [])) for a in AREAS}


def cargar():
    raw = os.environ.get("PUSH_PERFIL", "").strip()
    if not raw:
        return None
    try:
        p = json.loads(raw)
    except Exception:
        return None
    p.setdefault("t", []); p.setdefault("a", []); p.setdefault("e", []); p.setdefault("x", {})
    if p.get("c") and p["c"] not in p["t"]:
        p["t"].append(p["c"])
    return p


def _word(term):
    t = re.escape(norm(term).strip())
    return re.compile(r"(^|[^a-z0-9ñ])" + t + r"(?![a-z0-9ñ])") if t else None


def texto(n):
    return norm(" · ".join(str(x) for x in [n.get("titulo") or n.get("t") or "", n.get("compania", ""), n.get("comprador", ""),
                                            n.get("objetivo", ""), " ".join(n.get("keywords") or []),
                                            " ".join(n.get("puntos") or []), n.get("indicacion", ""), n.get("ticker", "")]))


def cartera(n, p):
    """Términos de la cartera que aparecen en la pieza."""
    if not p:
        return []
    t = texto(n)
    return [x for x in p.get("t", []) if (r := _word(x)) and r.search(t)]


def areas_de(n, solo=None):
    t = texto(n)
    tags = set(n.get("areas") or [])
    out = [a for a, r in AREA_RX.items() if r.search(t) or (AREA_TAGS[a] & tags)]
    return [a for a in out if a in solo] if solo is not None else out


def enfermedades(n, p):
    if not p:
        return []
    t = texto(n)
    out = []
    for e in p.get("e", []):
        k = norm(e).strip()
        if not k:
            continue
        pats = [k]
        m = re.match(r"cancer de (.+)", k)
        if m:
            pats.append(r"(cancer|tumor(es)?|carcinoma|adenocarcinoma) (de |del )?(la )?" + re.escape(m.group(1)))
        if any(re.search(r"(^|[^a-z])" + (q if q != k else re.escape(q)) + r"(?![a-z])", t) for q in pats):
            out.append(e)
    return out


def interes(n, p):
    """Motivos por los que una pieza interesa al perfil: (cartera, enfermedades, áreas)."""
    if not p:
        return [], [], []
    return cartera(n, p), enfermedades(n, p), areas_de(n, set(p.get("a", [])))


def quiere(p, clave):
    return not p or p.get("x", {}).get(clave, True) is not False
