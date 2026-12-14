#!/usr/bin/env python3
"""Titulares de última hora sin IA (lo ejecuta .github/workflows/titulares.yml cada hora, sin gastar tokens).

Lee los RSS/Atom de las fuentes del Pharma Debrief, se queda con las piezas del sector publicadas en las
últimas 36 horas que no estén ya en la edición de hoy y las guarda en data/titulares.json. La app las muestra
como «Última hora» (titular, medio, hora y enlace, sin resumen) y la edición de cierre las analiza.
Uso: python3 tools/titulares.py"""
import datetime, email.utils, html, json, pathlib, re, sys, urllib.request
import xml.etree.ElementTree as ET

root = pathlib.Path(__file__).resolve().parent.parent
OUT = root / "data" / "titulares.json"
UA = "Mozilla/5.0 (compatible; PharmaDebrief/1.0; +https://mbaosgc-pharma.github.io/pharma-debrief/)"
HORAS = 36
MAX = 80

# (medio, idioma, ámbito por defecto, ¿filtrar por palabras del sector?, [URLs a probar en orden])
FUENTES = [
    ("Diariofarma", "es", "estatal", False, ["https://diariofarma.com/feed"]),
    ("Redacción Médica", "es", "estatal", True, ["https://www.redaccionmedica.com/rss/", "https://www.redaccionmedica.com/rss"]),
    ("Gaceta Médica", "es", "estatal", False, ["https://gacetamedica.com/feed/"]),
    ("ConSalud", "es", "estatal", True, ["https://www.consalud.es/rss", "https://www.consalud.es/feed"]),
    ("El Global", "es", "estatal", False, ["https://elglobalfarma.com/feed/", "https://elglobal.es/feed/"]),
    ("Infosalus", "es", "estatal", True, ["https://www.infosalus.com/rss/", "https://www.infosalus.com/rss/farmacia.xml"]),
    ("AEMPS", "es", "estatal", False, ["https://www.aemps.gob.es/feed/"]),
    ("FDA", "en", "internacional", False, ["https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml"]),
    ("EMA", "en", "europeo", False, ["https://www.ema.europa.eu/en/news.xml", "https://www.ema.europa.eu/en/rss.xml"]),
    ("Fierce Pharma", "en", "internacional", False, ["https://www.fiercepharma.com/rss/xml"]),
    ("Fierce Biotech", "en", "internacional", False, ["https://www.fiercebiotech.com/rss/xml"]),
    ("BioPharma Dive", "en", "internacional", False, ["https://www.biopharmadive.com/feeds/news/"]),
    ("Endpoints", "en", "internacional", False, ["https://endpts.com/feed/", "https://endpoints.news/feed/"]),
]

SECTOR = re.compile(r"medicament|farmac|f[aá]rmaco|aemps|\bema\b|\bfda\b|ensayo|biotec|laboratorio|vacuna|oncolog|c[aá]ncer|"
                    r"terapia|tratamiento|biosimilar|gen[eé]rico|cipm|financiaci[oó]n|precio|industria|sanidad|ministerio|"
                    r"hospital|patente|aprobaci|autoriza|retirada|suministro|desabastec|innovaci", re.I)
TEMAS = [("Market Access", r"precio|financiaci|reembols|cipm|ipt|market access|acceso"), ("Regulación", r"\bley\b|real decreto|reglamento|regulat|aemps|\bema\b|\bfda\b|chmp|approv|aprob|autoriz"),
         ("Seguridad", r"retirada|alerta|recall|safety|seguridad|suministro|shortage|desabastec"), ("Ensayos", r"ensayo|trial|phase|fase [123]|topline|resultados"),
         ("M&A", r"adquisici|acquir|acquisition|merger|fusi[oó]n|licencia|licens|deal|compra de"), ("Oncología", r"c[aá]ncer|cancer|oncolog|tumor|tumour|leucemia|leukemia|linfoma|lymphoma|mieloma|myeloma"),
         ("Obesidad", r"obesi|glp-1|semaglut|tirzepat|wegovy|ozempic|mounjaro|zepbound")]


def get(u):
    req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def txt(e, *names):
    for n in names:
        x = e.find(n)
        if x is not None:
            if x.text and x.text.strip():
                return x.text.strip()
            if x.get("href"):
                return x.get("href").strip()
    return ""


def fecha(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:  # noqa: BLE001
        try:
            d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(datetime.timezone.utc)


def limpia(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def leer(xml):
    r = ET.fromstring(xml)
    for el in r.iter():  # quita espacios de nombres para buscar igual en RSS y Atom
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    for it in list(r.iter("item")) + list(r.iter("entry")):
        link = txt(it, "link", "guid")
        if not link.startswith("http"):
            lk = it.find("link")
            link = lk.get("href", "") if lk is not None else link
        yield {"t": limpia(txt(it, "title")), "url": link.strip(), "d": fecha(txt(it, "pubDate", "published", "updated", "date")),
               "cat": " ".join(limpia(c.text or c.get("term", "")) for c in it.findall("category"))}


def urls_edicion():
    eds = sorted((root / "archivo").glob("????-??-??.json"))
    vistas = set()
    for p in eds[-3:]:
        try:
            ed = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        E = ed.get("ensayos") or {}
        for a in (ed.get("actualidad"), ed.get("aprobaciones"), E.get("resultados"), E.get("nuevos"), ed.get("global"), ed.get("acuerdos")):
            for n in a or []:
                for u in [n.get("url")] + [x.get("url") for x in n.get("enlaces") or []]:
                    if u:
                        vistas.add(u.split("?")[0].rstrip("/"))
    return vistas


def main():
    ahora = datetime.datetime.now(datetime.timezone.utc)
    corte = ahora - datetime.timedelta(hours=HORAS)
    prev = {}
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            prev = {}
    vistas = urls_edicion()
    items, estado = {}, {}
    for x in prev.get("items", []):
        d = fecha(x.get("fecha"))
        if d and d >= corte:
            items[x["url"]] = x
    for medio, lang, amb, filtra, urls in FUENTES:
        ok = None
        for u in urls:
            try:
                n = 0
                for it in leer(get(u)):
                    if not it["t"] or not it["url"].startswith("http"):
                        continue
                    d = it["d"]
                    if not d or d < corte or d > ahora + datetime.timedelta(hours=2):
                        continue
                    if filtra and not SECTOR.search(it["t"] + " " + it["cat"]):
                        continue
                    key = it["url"].split("?")[0].rstrip("/")
                    if key in vistas:
                        continue
                    kw = [k for k, rx in TEMAS if re.search(rx, it["t"], re.I)]
                    items.setdefault(it["url"], {"t": it["t"][:220], "url": it["url"], "medio": medio, "lang": lang, "ambito": amb,
                                                 "fecha": d.strftime("%Y-%m-%dT%H:%M:%SZ"), "kw": kw})
                    n += 1
                ok = f"ok ({n} nuevas) · {u}"
                break
            except Exception as e:  # noqa: BLE001
                ok = f"error {e.__class__.__name__}: {str(e)[:80]} · {u}"
        estado[medio] = ok
    # quita las que ya entraron en la edición y ordena de la más reciente a la más antigua
    L = [x for x in items.values() if x["url"].split("?")[0].rstrip("/") not in vistas]
    L.sort(key=lambda x: x["fecha"], reverse=True)
    out = {"actualizado": ahora.strftime("%Y-%m-%dT%H:%M:%SZ"), "nota": "Titulares automáticos de las fuentes (RSS), sin resumen ni análisis; la edición de cierre analiza los relevantes.",
           "fuentes": estado, "items": L[:MAX]}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    bien = sum(1 for v in estado.values() if v and v.startswith("ok"))
    print(f"{len(L[:MAX])} titulares · fuentes que responden: {bien}/{len(FUENTES)}")
    for k, v in estado.items():
        print(f"  {k}: {v}")
    return 0 if bien else 1


if __name__ == "__main__":
    sys.exit(main())
