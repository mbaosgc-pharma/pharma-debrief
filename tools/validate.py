#!/usr/bin/env python3
"""Comprueba que una edición (o data/pipeline.json) sigue el formato de docs/esquema.md.
Uso: python3 tools/validate.py <edicion.json> [--pipeline]"""
import json, re, sys
G9 = ["Economía", "Mercados", "Geopolítica", "Empresas", "Tecnología", "Energía y materias primas", "Comercio y logística", "Política y sociedad", "Salud y ciencia"]

URL = re.compile(r"^https?://\S+$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
AMBITOS = {"ccaa", "estatal", "europeo", "internacional"}


def _req(o, keys, where, errs):
    for k in keys:
        if not o.get(k):
            errs.append(f"{where}: falta '{k}'")


def _url(u, where, errs):
    if u and not URL.match(str(u)):
        errs.append(f"{where}: url no válida ({u})")


def validate(d, kind="edicion"):
    errs = []
    if kind == "pipeline":
        _req(d, ["actualizado", "trimestres", "farmacos"], "pipeline", errs)
        for i, f in enumerate(d.get("farmacos", [])):
            _req(f, ["farmaco", "compania", "indicacion", "pdufa", "ema_est", "url"], f"farmacos[{i}]", errs)
            if not re.match(r"^\d{4}-(\d{2}(-\d{2})?|T[1-4])$", str(f.get("pdufa", ""))):
                errs.append(f"farmacos[{i}]: pdufa debe ser AAAA-MM-DD, AAAA-MM o AAAA-T1..T4")
            _url(f.get("url"), f"farmacos[{i}]", errs)
        return errs
    _req(d, ["fecha", "etiqueta", "tipo"], "edición", errs)
    if d.get("fecha") and not DATE.match(d["fecha"]):
        errs.append("edición: fecha debe ser AAAA-MM-DD")
    if not re.match(r"^\w+ \d{1,2} de \w+ de \d{4}$", str(d.get("etiqueta", ""))):
        errs.append("edición: etiqueta debe ser como 'Martes 8 de diciembre de 2026'")
    for i, r in enumerate(d.get("resumen", [])):
        _req(r, ["t"], f"resumen[{i}]", errs); _url(r.get("url"), f"resumen[{i}]", errs)
    for i, r in enumerate(d.get("semana", [])):
        _req(r, ["t"], f"semana[{i}]", errs); _url(r.get("url"), f"semana[{i}]", errs)
    for sec in ["actualidad", "aprobaciones", "global"]:
        for i, n in enumerate(d.get(sec, [])):
            _req(n, ["titulo", "url", "medio"], f"{sec}[{i}]", errs)
            _url(n.get("url"), f"{sec}[{i}]", errs)
            if sec == "actualidad" and n.get("ambito") not in AMBITOS:
                errs.append(f"actualidad[{i}]: ambito debe ser uno de {sorted(AMBITOS)}")
            if sec == "global" and n.get("impacto") not in {"alto", "medio", "bajo"}:
                errs.append(f"global[{i}]: impacto debe ser alto, medio o bajo")
            if sec == "global" and str(d.get("fecha", "")) >= "2026-12-18":
                w = f"global[{i}]"
                if n.get("categoria") not in G9:
                    errs.append(f"{w}: categoria debe ser una de {G9}")
                if n.get("ambito") not in AMBITOS:
                    errs.append(f"{w}: ambito debe ser uno de {sorted(AMBITOS)}")
                if n.get("tipo_contenido") and n["tipo_contenido"] not in {"noticia", "análisis", "opinión", "informe", "dato oficial"}:
                    errs.append(f"{w}: tipo_contenido no válido")
                for j, f in enumerate(n.get("fuentes") or []):
                    _req(f, ["medio", "url"], f"{w}.fuentes[{j}]", errs); _url(f.get("url"), f"{w}.fuentes[{j}]", errs)
            if sec == "actualidad":
                w = f"actualidad[{i}]"
                if n.get("hora") and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(n["hora"])):
                    errs.append(f"{w}: hora debe ser HH:MM (hora de publicación, Madrid)")
                if n.get("prioridad") not in (None, "alta"):
                    errs.append(f"{w}: prioridad solo admite \"alta\"")
                for k in ["titular", "subtitulo", "contexto", "implicaciones"]:
                    if k in n and not isinstance(n[k], str):
                        errs.append(f"{w}: {k} debe ser texto")
                if n.get("titular") and len(str(n["titular"]).split()) > 18:
                    errs.append(f"{w}: titular supera 18 palabras; acórtalo")
                if "hechos" in n and (not isinstance(n["hechos"], list) or not 1 <= len(n["hechos"]) <= 5):
                    errs.append(f"{w}: hechos debe ser una lista de 1–5 frases")
                for j, f in enumerate(n.get("fuentes") or []):
                    _req(f, ["medio", "url"], f"{w}.fuentes[{j}]", errs); _url(f.get("url"), f"{w}.fuentes[{j}]", errs)
    if str(d.get("fecha", "")) >= "2026-12-08":
        def _pts(n, where):
            p = n.get("puntos")
            if not isinstance(p, list) or not 1 <= len(p) <= 4:
                errs.append(f"{where}: 'puntos' debe ser una lista de 1–4 bullets")
            elif any(len(str(x).split()) > 30 for x in p):
                errs.append(f"{where}: algún bullet supera 30 palabras; acórtalo")
        for sec in ["actualidad", "aprobaciones", "global"]:
            for i, n in enumerate(d.get(sec, [])):
                _pts(n, f"{sec}[{i}]")
        for g in ["resultados", "nuevos"]:
            for i, n in enumerate((d.get("ensayos") or {}).get(g, []) or []):
                _pts(n, f"ensayos.{g}[{i}]")
    m = d.get("mercados") or {}
    for g in ["pharma", "biotech", "otros"]:
        for i, r in enumerate(m.get(g, []) or []):
            _req(r, ["nombre", "ticker"], f"mercados.{g}[{i}]", errs)
            for k in ["apertura", "cierre", "var"]:
                if r.get(k) is not None and not isinstance(r.get(k), (int, float)):
                    errs.append(f"mercados.{g}[{i}].{k}: número o null (nunca texto)")
    e = d.get("ensayos") or {}
    for g in ["resultados", "nuevos"]:
        for i, n in enumerate(e.get(g, []) or []):
            _req(n, ["titulo", "url"], f"ensayos.{g}[{i}]", errs); _url(n.get("url"), f"ensayos.{g}[{i}]", errs)
            if n.get("nct") and not re.match(r"^NCT\d{8}$", n["nct"]):
                errs.append(f"ensayos.{g}[{i}]: nct no válido")
    AREAS = {"obesidad", "oncologia", "inmunologia", "terapia-genica"}
    TEMAS = {"acceso", "regulacion", "seguridad", "corporativo"}
    items = [("actualidad", n) for n in d.get("actualidad", [])] + [("aprobaciones", n) for n in d.get("aprobaciones", [])] \
        + [("ensayos", n) for g in ["resultados", "nuevos"] for n in ((d.get("ensayos") or {}).get(g) or [])] + [("acuerdos", n) for n in d.get("acuerdos", [])] + [("global", n) for n in d.get("global", [])]
    for sec, n in items:
        if n.get("areas") is not None and (not isinstance(n["areas"], list) or not set(n["areas"]) <= AREAS):
            errs.append(f"{sec}: areas solo admite {sorted(AREAS)} ({n.get('titulo', '')[:40]})")
        kw = n.get("keywords")
        if kw is not None and (not isinstance(kw, list) or not all(isinstance(k, str) and 0 < len(k) <= 40 for k in kw) or len(kw) > 8):
            errs.append(f"{sec}: keywords debe ser una lista de 1 a 8 textos cortos ({n.get('titulo', '')[:40]})")
        if n.get("tema") is not None and n["tema"] not in TEMAS:
            errs.append(f"{sec}: tema debe ser uno de {sorted(TEMAS)} ({n.get('titulo', '')[:40]})")
    for i, c in enumerate(d.get("catalizadores", []) or []):
        _req(c, ["fecha", "tipo", "t"], f"catalizadores[{i}]", errs); _url(c.get("url"), f"catalizadores[{i}]", errs)
        if c.get("tipo") not in {"PDUFA", "CHMP", "Congreso", "Lectura", "Resultados"}:
            errs.append(f"catalizadores[{i}]: tipo debe ser PDUFA, CHMP, Congreso, Lectura o Resultados")
        if not re.match(r"^\d{4}-\d{2}(-\d{2})?$", str(c.get("fecha", ""))):
            errs.append(f"catalizadores[{i}]: fecha AAAA-MM-DD o AAAA-MM")
    for i, a in enumerate(d.get("acuerdos", []) or []):
        _req(a, ["fecha", "tipo", "comprador", "objetivo", "titulo", "url"], f"acuerdos[{i}]", errs); _url(a.get("url"), f"acuerdos[{i}]", errs)
        if a.get("tipo") not in {"Adquisición", "Licencia"}:
            errs.append(f"acuerdos[{i}]: tipo debe ser Adquisición o Licencia")
        if a.get("valor_musd") is not None and not isinstance(a["valor_musd"], (int, float)):
            errs.append(f"acuerdos[{i}]: valor_musd número o null")
    p = d.get("pildora")
    if p:
        _req(p, ["pregunta", "bloques", "url"], "pildora", errs)
    for i, c in enumerate(d.get("calendario", [])):
        _req(c, ["fecha", "t"], f"calendario[{i}]", errs)
    return errs


if __name__ == "__main__":
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    errs = validate(data, "pipeline" if "--pipeline" in sys.argv else "edicion")
    print("OK" if not errs else "\n".join(errs))
    sys.exit(1 if errs else 0)
