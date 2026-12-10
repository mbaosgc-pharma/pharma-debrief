#!/usr/bin/env python3
"""Acceso al mercado en España para la app: notas informativas y acuerdos de la CIPM (con copia del PDF en pdf/cipm/
para verlos dentro de la app), calendario de reuniones de la CIPM e IPT iniciados por la AEMPS.

Lo ejecuta .github/workflows/acceso.yml. Escribe data/acceso.json; si encuentra documentos nuevos deja el aviso en
acceso_push.json y, si no puede leer las fuentes dos veces seguidas, deja un aviso de problema en aviso.json.
"""
import datetime, html, io, json, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import perfil as PF  # noqa: E402

root = pathlib.Path(__file__).resolve().parent.parent
OUT = root / "data" / "acceso.json"
PDFDIR = root / "pdf" / "cipm"
CIPM_HOME = "https://www.sanidad.gob.es/areas/farmacia/precios/comisionInteministerial/acuerdosNotasInformativas/home.htm"
CAL_HOME = "https://www.sanidad.gob.es/areas/farmacia/precios/comisionInteministerial/calendario/home.htm"
IPT_HOME = "https://www.aemps.gob.es/comunicacion/notas-informativas/notas-informativas-sobre-ipt/"
APP = "https://mbaosgc-pharma.github.io/pharma-debrief/"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MAXDOCS = 24      # documentos de la CIPM que se guardan en la ficha
MAXPDF = 16       # de ellos, cuántos se copian en pdf/cipm
HOY = datetime.datetime.now(ZoneInfo("Europe/Madrid"))


def get(url, binary=False, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "es-ES,es;q=0.9"})
            with urllib.request.urlopen(req, timeout=45) as r:
                b = r.read()
            return b if binary else b.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def strip(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def links(page, base):
    for m in re.finditer(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', page, re.S | re.I):
        yield urllib.parse.urljoin(base, html.unescape(m.group(1))), strip(m.group(2))


def fecha_es(t):
    m = re.search(r"(\d{1,2})\s*de\s*(" + "|".join(MESES) + r")\s*(?:de\s*)?(\d{4})", re.sub(r"\s+", " ", flat(t)))
    return f"{m.group(3)}-{MESES.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}" if m else None


def pdf_text(b):
    try:
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(b))
        return "\n".join((p.extract_text() or "") for p in r.pages), len(r.pages)
    except Exception as e:  # noqa: BLE001
        print("  sin texto del PDF:", e)
        return "", None


def flat(t):
    """Minúsculas sin tildes conservando la longitud (para buscar en el texto y cortar el original)."""
    return "".join((unicodedata.normalize("NFD", c)[0] if c.strip() else c).lower() for c in t)


def items_nota(txt, desde, hasta):
    t = re.sub(r"\s+", " ", re.sub(r"-\s*\d+\s*-", " ", txt))
    f = flat(t)
    m = re.search(desde, f)
    if not m:
        return []
    e = [x.start() for x in (re.search(h, f[m.end():]) for h in hasta) if x]
    blk = t[m.end():m.end() + min(e)] if e else t[m.end():]
    out = []
    for raw in re.split(r"[•\uf0b7\u25cf]", blk)[1:]:
        s = re.sub(r"\s+", " ", raw).strip()
        if len(s) < 8:
            continue
        huer = "H*" in s
        s2 = re.sub(r"\s*\(?H\*\)?", "", s).strip()
        m2 = re.match(r"^([^(:]+?)\s*\(([^)]+)\)\s*:?\s*(.*)$", s2)
        if m2:
            out.append({"nombre": m2.group(1).strip(" .,"), "principio": m2.group(2).strip(), "indicacion": re.sub(r"\s+([.,;])", r"\1", m2.group(3).strip()), "huerfano": huer})
        else:
            out.append({"nombre": s2[:80], "principio": "", "indicacion": s2, "huerfano": huer})
    return out


def analiza(d, b):
    txt, pags = pdf_text(b)
    if pags:
        d["paginas"] = pags
    d["fecha"] = fecha_es(txt[:1500]) or d.get("fecha")
    if d["tipo"] == "nota":
        d["nuevos"] = items_nota(txt, r"nuevos medicamentos para los que[^:]*:", [r"las nuevas indicaciones", r"informacion importante"])
        d["indicaciones"] = items_nota(txt, r"las nuevas indicaciones[^:]*:", [r"informacion importante", r"los nuevos medicamentos para"])
    d["v"] = 2
    print("  analizado", d["pdf"], d.get("fecha"), len(d.get("nuevos", [])), "nuevos,", len(d.get("indicaciones", [])), "indicaciones")


def leer_cipm(prev):
    page = get(CIPM_HOME)
    docs, seen = [], set()
    for u, t in links(page, CIPM_HOME):
        if not u.lower().endswith(".pdf") or "cipm" not in (t + u).lower():
            continue
        tipo = "acuerdos" if re.match(r"acuerdos", t, re.I) else "nota"
        key = (tipo, t.lower())
        if key in seen:
            continue
        seen.add(key)
        d = {"tipo": tipo, "titulo": t, "url": u}
        m = re.search(r"(\d{3})", t) if tipo == "acuerdos" else None
        if m:
            d["n"] = int(m.group(1))
        m = re.search(r"(" + "|".join(MESES) + r")\s*(\d{4})", PF.norm(t))
        if m:
            d["mes"] = f"{m.group(2)}-{MESES.index(m.group(1)) + 1:02d}"
        docs.append(d)
        if len(docs) >= MAXDOCS:
            break
    acu = {d["url"] for d in docs if d["tipo"] == "acuerdos"}
    docs = [d for d in docs if d["tipo"] == "acuerdos" or d["url"] not in acu]
    if not docs:
        raise RuntimeError("la página de la CIPM no tiene enlaces a notas ni acuerdos (¿ha cambiado su formato?)")
    old = {d["url"]: d for d in prev.get("docs", [])}
    PDFDIR.mkdir(parents=True, exist_ok=True)
    for k, d in enumerate(docs):
        o = old.get(d["url"])
        if o and o.get("pdf") and (root / o["pdf"]).exists():
            for f in ("pdf", "fecha", "paginas", "nuevos", "indicaciones", "v"):
                if f in o:
                    d[f] = o[f]
            if d.get("v") != 2:
                analiza(d, (root / o["pdf"]).read_bytes())
            continue
        if k >= MAXPDF:
            continue
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", urllib.parse.unquote(d["url"].rsplit("/", 1)[-1]))
        try:
            b = get(d["url"], binary=True)
        except Exception as e:  # noqa: BLE001
            print("  no se pudo descargar", d["url"], e)
            continue
        if not b.startswith(b"%PDF") or len(b) > 12_000_000:
            print("  no es un PDF válido o es demasiado grande:", d["url"], len(b))
            continue
        (PDFDIR / name).write_bytes(b)
        d["pdf"] = f"pdf/cipm/{name}"
        analiza(d, b)
    # quita del repositorio los PDF que ya no están en la ficha
    keep = {d.get("pdf") for d in docs}
    for f in PDFDIR.glob("*.pdf"):
        if f"pdf/cipm/{f.name}" not in keep:
            f.unlink()
    return docs


def leer_calendario(prev):
    cal = dict(prev.get("calendario") or {})
    page = get(CAL_HOME)
    for u, t in links(page, CAL_HOME):
        m = re.search(r"(20\d\d)", t + u)
        if not u.lower().endswith(".pdf") or not m:
            continue
        y = m.group(1)
        if int(y) < HOY.year or (y in cal and cal[y]):
            continue
        txt, _ = pdf_text(get(u, binary=True))
        ds = []
        for mm in re.finditer(r"(" + "|".join(MESES) + r")\s+(?:lunes|martes|miercoles|jueves|viernes)?\s*(\d{1,2})\b", PF.norm(txt)):
            ds.append(f"{y}-{MESES.index(mm.group(1)) + 1:02d}-{int(mm.group(2)):02d}")
        if ds:
            cal[y] = sorted(set(ds))
            cal[y + "_url"] = u
            print("  calendario", y, cal[y])
    return cal


def ipt_items(body):
    """Lista de medicamentos de un anuncio de IPT: bloques de texto en orden (párrafos, encabezados y viñetas).
    Un bloque «Nombre (principio activo) …» abre un medicamento; las viñetas siguientes son su indicación."""
    blocks = []
    for m in re.finditer(r"<(p|li|h[2-6])\b[^>]*>(.*?)</\1>", body, re.S | re.I):
        t = strip(m.group(2))
        if t:
            blocks.append((m.group(1).lower(), t))
    sec, cur, out, fresh = None, None, {"n": [], "e": []}, False
    for tag, t in blocks:
        f = flat(t)
        if re.search(r"nuevos medicamentos|nuevas autorizaciones|medicamentos nuevos", f) and len(t) < 160:
            sec, cur = "n", None
            continue
        if re.search(r"nuevas indicaciones|extensi(o|on|ones) de indicaci", f) and len(t) < 160:
            sec, cur = "e", None
            continue
        if sec is None:
            continue
        if re.search(r"^(fecha de publicacion|referencia|categorias|etiquetas|compartir)", f):
            break
        head = re.match(r"^[A-ZÁÉÍÓÚÑ0-9][\w®\-'/ ]{1,40}?\s*\([^)]{2,80}\)\s*$", t)
        if head and not re.search(r"\(\s*[A-ZÁÉÍÓÚ0-9\-]{2,9}\s*\)\s*$", t):
            cur = t
            out[sec].append(cur)
            fresh = True
            continue
        if cur is None or not out[sec] or re.match(r"^extension de la indicacion", f):
            continue
        if fresh and t.endswith(":") and len(t) < 90:
            out[sec][-1] += " – " + t.rstrip(": ")
            continue
        if len(out[sec][-1]) < 380:
            sep = ": " if fresh else "; "
            out[sec][-1] = (out[sec][-1] + sep + t)[:400]
        fresh = False
    return out["n"], out["e"]


def leer_ipt(prev):
    page = get(IPT_HOME)
    old = {x["url"]: x for x in prev.get("iniciados", [])}
    out = []
    for u, t in links(page, IPT_HOME):
        if "inicia-los-ipt" not in u or any(x["url"] == u for x in out):
            continue
        if u in old and (old[u].get("nuevos") or old[u].get("extensiones")) and old[u].get("v") == 4:
            out.append(old[u])
        else:
            x = {"titulo": t or "IPT iniciados", "url": u, "v": 4}
            try:
                p = get(u)
                m = re.search(r'article:published_time"\s+content="(\d{4}-\d{2}-\d{2})', p) or re.search(r'datetime="(\d{4}-\d{2}-\d{2})', p)
                if m:
                    x["fecha"] = m.group(1)
                m = re.search(r"celebrada-en-([a-z]+)", PF.norm(u))
                if m:
                    x["chmp"] = m.group(1)
                body = p[p.find("<article"):] if "<article" in p else p
                body = body[:body.find("</article>")] if "</article>" in body else body
                x["nuevos"], x["extensiones"] = ipt_items(body)
                print("  IPT", x.get("chmp"), len(x["nuevos"]), "nuevos,", len(x["extensiones"]), "extensiones")
                if not x["nuevos"] and not x["extensiones"]:
                    print("  bloques del anuncio (para revisar el formato):")
                    for m in list(re.finditer(r"<(p|li|h[2-6])\b[^>]*>(.*?)</\1>", body, re.S | re.I))[:40]:
                        print("   ", m.group(1), strip(m.group(2))[:140])
            except Exception as e:  # noqa: BLE001
                print("  IPT sin detalle:", u, e)
            if not x.get("nuevos") and not x.get("extensiones") and u in old and (old[u].get("nuevos") or old[u].get("extensiones")):
                x = old[u]
            out.append(x)
        if len(out) >= 8:
            break
    return out


def main():
    prev = {}
    if OUT.exists():
        prev = json.loads(OUT.read_text(encoding="utf-8"))
    res = dict(prev)
    res.setdefault("cipm", {}); res.setdefault("ipt", {})
    errores = []
    pc = prev.get("cipm", {})
    try:
        res["cipm"]["docs"] = leer_cipm(pc)
        res["cipm"]["fuente"] = CIPM_HOME
    except Exception as e:  # noqa: BLE001
        errores.append(f"CIPM: {e}")
    try:
        res["cipm"]["calendario"] = leer_calendario(pc)
    except Exception as e:  # noqa: BLE001
        errores.append(f"calendario CIPM: {e}")
    try:
        ipt = leer_ipt(prev.get("ipt", {}))
        if ipt:
            res["ipt"]["iniciados"] = ipt
            res["ipt"]["fuente"] = IPT_HOME
    except Exception as e:  # noqa: BLE001
        errores.append(f"IPT: {e}")
    res["enlaces"] = {
        "BIFIMED": "https://www.sanidad.gob.es/profesionales/medicamentos.do",
        "Nomenclátor de facturación": "https://www.sanidad.gob.es/profesionales/nomenclator.do",
        "Acuerdos y notas de la CIPM": CIPM_HOME,
        "Calendario de la CIPM": CAL_HOME,
        "Notas sobre IPT (AEMPS)": IPT_HOME,
    }
    res["fallos"] = (prev.get("fallos", 0) + 1) if errores else 0
    res["errores"] = errores
    if not errores:
        res["actualizado"] = HOY.isoformat(timespec="minutes")
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for e in errores:
        print("ERROR", e)

    # avisos de documentos nuevos (solo si ya había una ficha anterior, para no avisar de todo la primera vez)
    p = PF.cargar()
    av = []
    if pc.get("docs") and PF.quiere(p, "acceso"):
        viejos = {d["url"] for d in pc["docs"]}
        for d in res["cipm"].get("docs", []):
            if d["url"] in viejos:
                continue
            if d["tipo"] == "nota":
                ns = d.get("nuevos", []) + d.get("indicaciones", [])
                mios = [x["nombre"] for x in ns if p and (PF.interes({"titulo": x["nombre"], "indicacion": x["indicacion"], "keywords": [x["principio"]]}, p) != ([], [], []))]
                cuerpo = (f"Reunión del {d['fecha'][8:10].lstrip('0')}/{d['fecha'][5:7]}: " if d.get("fecha") else "") + \
                         (f"{len(d.get('nuevos', []))} medicamentos y {len(d.get('indicaciones', []))} indicaciones con financiación propuesta" if ns else "nueva nota informativa")
                if mios:
                    cuerpo += ". De tu interés: " + ", ".join(mios[:4])
                elif ns:
                    cuerpo += ": " + ", ".join(x["nombre"] for x in ns[:5])
                av.append({"title": "CIPM · nueva nota informativa", "body": cuerpo[:180], "url": APP + "#acceso", "tag": "pd-acceso"})
            else:
                av.append({"title": f"CIPM · publicados los {d['titulo']}", "body": "Ábrelos en Acceso al mercado para ver el PDF dentro de la app.", "url": APP + "#acceso", "tag": "pd-acceso"})
    if prev.get("ipt", {}).get("iniciados") and PF.quiere(p, "acceso"):
        viejos = {x["url"] for x in prev["ipt"]["iniciados"]}
        for x in res["ipt"].get("iniciados", []):
            if x["url"] not in viejos:
                meds = [re.split(r"[(\-–:]", s)[0].strip() for s in x.get("nuevos", [])][:5]
                av.append({"title": "AEMPS · nuevos IPT iniciados", "body": (f"Tras el CHMP de {x.get('chmp', '')}: " + ", ".join(meds))[:180] if meds else x["titulo"][:180],
                           "url": APP + "#acceso", "tag": "pd-acceso"})
    if av:
        (root / "acceso_push.json").write_text(json.dumps(av[:3], ensure_ascii=False), encoding="utf-8")
    if errores and res["fallos"] >= 2:
        (root / "aviso.json").write_text(json.dumps({"title": "Pharma Debrief · problema: Acceso al mercado", "body": ("No se pudo actualizar: " + "; ".join(errores))[:180],
                                                     "url": APP + "#acceso"}, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
