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


def wikitext(title):
    j = api("en.wikipedia.org", action="parse", page=title, prop="wikitext", section=0, redirects=1)
    if "parse" in j:
        return j["parse"]["wikitext"]
    # el título no existe: se busca el artículo (p. ej. «Insmed» -> «Insmed Incorporated»)
    first = re.split(r"[ (]", title)[0].lower()
    for r in api("en.wikipedia.org", action="query", list="search", srsearch=title + " company", srlimit=5)["query"]["search"]:
        if first in r["title"].lower():
            j = api("en.wikipedia.org", action="parse", page=r["title"], prop="wikitext", section=0, redirects=1)
            if "parse" in j:
                return j["parse"]["wikitext"]
    return ""


def infobox_logo(title):
    wt = wikitext(title)
    m = re.search(r"\|\s*logo\s*=\s*(?:\[\[)?(?:File:|Image:)?\s*([^|\]\n{}<=]+?\.(?:svg|png|jpe?g|gif))", wt, re.I)
    if not m:  # algunas fichas usan «image» para el logotipo
        m = re.search(r"\|\s*image\s*=\s*(?:\[\[)?(?:File:|Image:)?\s*([^|\]\n{}<=]*logo[^|\]\n{}<=]*?\.(?:svg|png))", wt, re.I)
    return m.group(1).strip() if m else None


def commons_search(brand):
    j = api("commons.wikimedia.org", action="query", list="search", srnamespace=6, srsearch=f"{brand} logo", srlimit=20)
    for r in j["query"]["search"]:
        t = r["title"][5:]
        tl = t.lower()
        if brand.lower() in tl and "logo" in tl and re.search(r"\.(svg|png)$", tl) and not re.search(r"\b(19|20)\d\d\b|old|former|antiguo", tl):
            return t
    return None


from html.parser import HTMLParser


class Icons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, a):
        a = dict(a)
        rel = (a.get("rel") or "").lower()
        if tag == "link" and a.get("href") and "icon" in rel:
            size = 0
            m = re.search(r"(\d+)x\d+", a.get("sizes") or "")
            if m:
                size = int(m.group(1))
            if "apple-touch-icon" in rel and not size:
                size = 180
            if a["href"].lower().split("?")[0].endswith(".svg"):
                size = 1000
            self.found.append((size, a["href"]))


def site_icon(domain):
    """Icono de marca de la web oficial del producto (SVG, apple-touch-icon o el icono más grande)."""
    base = domain if domain.startswith("http") else f"https://www.{domain}/"
    p = Icons()
    p.feed(get(base).decode("utf-8", "replace"))
    if not p.found:
        return None
    size, href = max(p.found)
    return urllib.parse.urljoin(base, href) if size >= 64 else None


def file_info(name):
    for host in ("en.wikipedia.org", "commons.wikimedia.org"):
        pg = api(host, action="query", titles="File:" + name, prop="imageinfo", iiprop="url|mime", iiurlwidth=480)["query"]["pages"][0]
        if pg.get("imageinfo"):
            ii = pg["imageinfo"][0]
            return ii["url"], ii.get("thumburl"), ii.get("descriptionurl")
    return None, None, None


spec = json.loads((root / "data" / "logos.json").read_text(encoding="utf-8"))
idx, fallos = {}, []
jobs = [(k, "compania", t) for k, t in spec["companias"].items()] + [(k, "filial", t) for k, t in spec.get("filiales", {}).items()] + [(p.lower(), "producto", p) for p in spec["productos"]]
dom = spec.get("dominios", {})


def save(key, data, ext, meta):
    for old in out.glob(key + ".*"):
        old.unlink()
    (out / f"{key}.{ext}").write_bytes(data)
    idx[key] = dict(meta, file=f"{key}.{ext}")


for key, kind, name in jobs:
    try:
        if kind == "producto":
            fn = commons_search(name)
            if fn:
                url, thumb, page = file_info(fn)
                if url:
                    save(key, get(thumb or url), "png", {"tipo": kind, "nombre": name, "archivo": fn, "fuente": page})
                    print("OK", key, fn)
                    time.sleep(0.4)
                    continue
            src = site_icon(dom.get(key, key + ".com"))
            path = (src or "").lower().split("?")[0]
            if not src or path.endswith(".ico"):
                fallos.append(f"{key}: sin icono utilizable en la web oficial")
                continue
            save(key, get(src), "svg" if path.endswith(".svg") else "png", {"tipo": kind, "nombre": name, "fuente": src})
            print("OK", key, src)
            time.sleep(0.4)
            continue
        fn = None
        for cand in spec.get("archivos", {}).get(key, []):
            if file_info(cand)[0]:
                fn = cand
                break
        fn = fn or infobox_logo(name)
        if not fn:  # Commons: «<nombre> logo»
            fn = commons_search(re.sub(r"\s*\(.*?\)", "", name).replace(" Pharmaceuticals", "").replace(" Therapeutics", "").strip())
        if not fn and dom.get(key):  # web oficial de la compañía
            src = site_icon(dom[key])
            path = (src or "").lower().split("?")[0]
            if src and not path.endswith(".ico"):
                save(key, get(src), "svg" if path.endswith(".svg") else "png", {"tipo": kind, "nombre": name, "fuente": src})
                print("OK (web)", key, src)
                time.sleep(0.4)
                continue
        if not fn:
            fallos.append(f"{key}: sin logo encontrado")
            continue
        url, thumb, page = file_info(fn)
        if not url:
            fallos.append(f"{key}: sin URL para {fn}")
            continue
        save(key, get(thumb or url), "png", {"tipo": kind, "nombre": name, "archivo": fn, "fuente": page})
        print("OK", key, fn)
    except Exception as e:  # sigue con el resto
        fallos.append(f"{key}: {e}")
    time.sleep(0.4)
# iconos de las webs corporativas (versión compacta del logo), para revisar y usar en recuadros pequeños
for key, domain in spec.get("iconos", {}).items():
    try:
        src = site_icon(domain)
        path = (src or "").lower().split("?")[0]
        if not src or path.endswith(".ico"):
            fallos.append(f"{key}-icon: sin icono utilizable")
            continue
        ext = "svg" if path.endswith(".svg") else "png"
        (out / f"{key}-icon.{ext}").write_bytes(get(src))
        print("OK", key + "-icon", src)
    except Exception as e:
        fallos.append(f"{key}-icon: {e}")
    time.sleep(0.4)
prev = out / "index.json"
if prev.exists():
    for k, v in json.loads(prev.read_text(encoding="utf-8")).items():
        if k not in idx and (out / v["file"]).exists():
            idx[k] = v
(out / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
print("\n".join(fallos) or "sin fallos")
