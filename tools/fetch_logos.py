#!/usr/bin/env python3
"""Descarga los logos de data/logos.json desde Wikipedia/Wikimedia Commons a icons/logos/ (se ejecuta en GitHub Actions).
Compañías: el logo de la ficha (infobox) de su artículo en la Wikipedia en inglés.
Productos: un fichero de Commons cuyo nombre contenga la marca y la palabra "logo"; si no hay, la app usa el logo de la compañía."""
import json, pathlib, re, time, urllib.parse, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
out = root / "icons" / "logos"
out.mkdir(parents=True, exist_ok=True)
UA = "PharmaDebrief/1.0 (https://github.com/mbaosgc-pharma/pharma-debrief; logos de identificacion)"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def api(host, **p):
    p.update(format="json", formatversion="2")
    return json.loads(get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(p)))


def infobox_logo(title):
    wt = api("en.wikipedia.org", action="parse", page=title, prop="wikitext", section=0, redirects=1)["parse"]["wikitext"]
    m = re.search(r"\|\s*logo\s*=\s*(?:\[\[)?(?:File:|Image:)?\s*([^|\]\n{}<=]+?\.(?:svg|png|jpe?g|gif))", wt, re.I)
    return m.group(1).strip() if m else None


def commons_search(brand):
    j = api("commons.wikimedia.org", action="query", list="search", srnamespace=6, srsearch=f"{brand} logo", srlimit=20)
    for r in j["query"]["search"]:
        t = r["title"][5:]
        tl = t.lower()
        if brand.lower() in tl and "logo" in tl and re.search(r"\.(svg|png)$", tl) and not re.search(r"\b(19|20)\d\d\b|old|former|antiguo", tl):
            return t
    return None


def file_info(name):
    for host in ("en.wikipedia.org", "commons.wikimedia.org"):
        pg = api(host, action="query", titles="File:" + name, prop="imageinfo", iiprop="url|mime", iiurlwidth=480)["query"]["pages"][0]
        if pg.get("imageinfo"):
            ii = pg["imageinfo"][0]
            return ii["url"], ii.get("thumburl"), ii.get("descriptionurl")
    return None, None, None


spec = json.loads((root / "data" / "logos.json").read_text(encoding="utf-8"))
idx, fallos = {}, []
jobs = [(k, "compania", t) for k, t in spec["companias"].items()] + [(p.lower(), "producto", p) for p in spec["productos"]]
for key, kind, name in jobs:
    try:
        fn = infobox_logo(name) if kind == "compania" else commons_search(name)
        if not fn:
            fallos.append(f"{key}: sin logo encontrado")
            continue
        url, thumb, page = file_info(fn)
        if not url:
            fallos.append(f"{key}: sin URL para {fn}")
            continue
        svg = url.lower().endswith(".svg")
        data = get(url if svg else (thumb or url))
        ext = "svg" if svg else "png"
        for old in out.glob(key + ".*"):
            old.unlink()
        (out / f"{key}.{ext}").write_bytes(data)
        idx[key] = {"file": f"{key}.{ext}", "tipo": kind, "nombre": name, "archivo": fn, "fuente": page}
        print("OK", key, fn)
    except Exception as e:  # sigue con el resto
        fallos.append(f"{key}: {e}")
    time.sleep(0.4)
(out / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n".join(fallos) or "sin fallos")
