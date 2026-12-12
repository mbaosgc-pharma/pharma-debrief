#!/usr/bin/env python3
"""Logos de las compañías que la app aún muestra sin logo (data/logos_pendientes.json). Se ejecuta en GitHub Actions.

Orden de búsqueda para cada compañía:
  1. Wikidata: propiedad «logo image» (P154) → fichero de Wikimedia Commons.
  2. Web oficial (dominios indicados o propiedad P856 de Wikidata): logo de schema.org (JSON-LD),
     <img>/<svg> de la cabecera marcado como «logo», og:image con «logo», y en último caso el icono grande de la web.
Cada logo se guarda como icons/logos/<clave>.png y se añade a icons/logos/index.json (tools/fit_logos.py lo recorta
y crea la variante oscura). Lo que no se encuentra queda en data/logos_web_informe.json."""
import io, json, urllib.error, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request
from html.parser import HTMLParser
from PIL import Image

try:
    import cairosvg
except Exception:  # sin cairosvg los SVG se omiten
    cairosvg = None

root = pathlib.Path(__file__).resolve().parent.parent
out = root / "icons" / "logos"
UA = "Mozilla/5.0 (compatible; PharmaDebrief/1.0; +https://github.com/mbaosgc-pharma/pharma-debrief)"
WUA = "PharmaDebrief/1.0 (https://github.com/mbaosgc-pharma/pharma-debrief; logos de identificacion)"
PHARMA = re.compile(r"pharma|biotech|biopharm|drug|medic|health|laborator|life scien|therapeut|vaccin|diagnos|cosmetic|radiopharm|generic|chemical|ophthalm|dermat|biolog", re.I)
COMPANY = re.compile(r"company|compan|manufactur|business|enterprise|corporation|firm|subsidiary|empresa", re.I)
SKIP = re.compile(r"supporter|investor|backer|portfolio|funded|footer|partner|client|award|certif|linkedin|twitter|facebook|youtube|instagram|tiktok|nasdaq|nyse|glassdoor|cookie|onetrust|badge|flag|icon-|sprite|placeholder|spacer|pixel|tracking|apple-app|google-play|app-store", re.I)


def get(url, ua=UA, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "en,es;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.geturl(), r.headers.get("Content-Type", "")


def api(host, **p):
    p.update(format="json")
    for i in range(4):
        try:
            return json.loads(get(f"https://{host}/w/api.php?" + urllib.parse.urlencode(p), WUA)[0])
        except urllib.error.HTTPError as ex:
            if ex.code != 429 or i == 3:
                raise
            time.sleep(6 * (i + 1))


def fold(s):
    s = unicodedata.normalize("NFD", str(s).lower())
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in s if not unicodedata.combining(c))).split()


GEN = {"pharma", "pharmaceutical", "pharmaceuticals", "pharms", "therapeutics", "biosciences", "bioscience", "inc", "llc", "ltd",
       "limited", "sa", "ag", "gmbh", "corp", "corporation", "company", "co", "group", "holdings", "holding", "plc", "the", "us",
       "usa", "laboratories", "laboratoires", "labs", "life", "sciences", "science", "healthcare", "international", "products"}


def core(s):
    return [w for w in fold(s) if w not in GEN]


# ---------- Wikidata ----------
def wikidata(name):
    """Devuelve (fichero P154 o None, web P856 o None) de la entidad que encaja con el nombre."""
    want = core(name)
    if not want:
        return None, None
    for q, strict in ((name, False), (" ".join(want), False), (want[0], True)):
        if len(q) < 3:
            continue
        try:
            hits = api("www.wikidata.org", action="wbsearchentities", search=q, language="en", limit=7, type="item").get("search", [])
        except Exception:
            hits = []
        ids = [h["id"] for h in hits]
        if not ids:
            continue
        ents = api("www.wikidata.org", action="wbgetentities", ids="|".join(ids), props="claims|labels|descriptions|aliases", languages="en")["entities"]
        for h in hits:
            e = ents.get(h["id"], {})
            desc = (e.get("descriptions", {}).get("en") or {}).get("value", "")
            labels = [(e.get("labels", {}).get("en") or {}).get("value", "")] + [a["value"] for a in e.get("aliases", {}).get("en", [])]
            if not any(core(l)[: len(want)] == want or (core(l) and want[: len(core(l))] == core(l) and len(core(l)) >= 1 and len(core(l)[0]) >= 4) for l in labels if l):
                continue
            ok = PHARMA.search(desc) or (not strict and len(want) > 1 and COMPANY.search(desc))
            if not ok:
                continue
            cl = e.get("claims", {})
            logo = next((c["mainsnak"]["datavalue"]["value"] for c in cl.get("P154", []) if c["mainsnak"].get("datavalue")), None)
            if logo and not re.search(r"logo|\.svg$|\.png$", logo, re.I):
                logo = None  # una foto, no un logotipo
            web = next((c["mainsnak"]["datavalue"]["value"] for c in cl.get("P856", []) if c["mainsnak"].get("datavalue")), None)
            if logo or web:
                return logo, web
    return None, None


def wikipedia(name):
    """Ficha de la Wikipedia en inglés: (fichero del logo, web oficial)."""
    want = core(name)
    if not want:
        return None, None
    try:
        hits = api("en.wikipedia.org", action="query", list="search", srsearch=f"{name} pharmaceutical company", srlimit=5)["query"]["search"]
    except Exception:
        return None, None
    for h in hits:
        tc = core(h["title"])
        if not tc or tc[0] != want[0]:
            continue
        j = api("en.wikipedia.org", action="parse", page=h["title"], prop="wikitext", section=0, redirects=1)
        wt = (j.get("parse") or {}).get("wikitext", {})
        wt = wt.get("*", "") if isinstance(wt, dict) else wt
        if not re.search(r"infobox (company|pharmaceutical|organization)", wt, re.I):
            continue
        m = re.search(r"\|\s*logo\s*=\s*(?:\[\[)?(?:File:|Image:)?\s*([^|\]\n{}<=]+?\.(?:svg|png))", wt, re.I)
        w = re.search(r"\|\s*website\s*=\s*(?:\{\{\s*(?:URL|url|Official URL)\s*\|\s*)?(?:https?://)?([a-z0-9.-]+\.[a-z]{2,})", wt)
        return (m.group(1).strip() if m else None), (w.group(1) if w else None)
    return None, None


def commons_search(name):
    """Fichero de Commons llamado «<compañía> logo» (sin versiones antiguas)."""
    w = core(name)
    if not w or len(w[0]) < 4:
        return None
    try:
        hits = api("commons.wikimedia.org", action="query", list="search", srnamespace=6, srsearch=f"{' '.join(w)} logo", srlimit=15)["query"]["search"]
    except Exception:
        return None
    for h in hits:
        t = h["title"][5:]
        tl = "".join(fold(t))
        if "".join(w) in tl and "logo" in tl and re.search(r"\.(svg|png)$", t, re.I) and not re.search(r"\b(19|20)\d\d\b|old|former", t, re.I):
            return t
    return None


def guesses(name):
    w = core(name)
    if not w or len(w[0]) < 4:
        return []
    j = "".join(w)
    out = [f"{j}.com", f"{w[0]}pharma.com", f"{w[0]}pharmaceuticals.com", f"{w[0]}therapeutics.com", f"{w[0]}bio.com", f"{j}pharma.com"]
    if len(w) > 1:
        out.insert(1, f"{w[0]}.com")
    return list(dict.fromkeys(out))


def commons_png(fn):
    for host in ("commons.wikimedia.org", "en.wikipedia.org"):
        pg = api(host, action="query", titles="File:" + fn, prop="imageinfo", iiprop="url", iiurlwidth=600, formatversion="2")["query"]["pages"][0]
        ii = (pg.get("imageinfo") or [None])[0]
        if ii:
            return get(ii.get("thumburl") or ii["url"], WUA)[0], ii.get("descriptionurl")
    return None, None


# ---------- web oficial ----------
class Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []  # (pos, tag, attrs, ancestros con logo/brand/header)
        self.stack = []

    def handle_starttag(self, tag, a):
        a = {k: (v or "") for k, v in a}
        mark = " ".join([a.get("class", ""), a.get("id", ""), a.get("aria-label", ""), a.get("title", "")]).lower()
        ctx = tag in ("header", "nav") or bool(re.search(r"logo|brand|header|navbar|site-title", mark))
        self.tags.append((self.getpos(), tag, a, any(self.stack) or ctx))
        if tag not in ("img", "meta", "link", "br", "input", "source", "use", "path"):
            self.stack.append(ctx)

    def handle_endtag(self, tag):
        if self.stack and tag not in ("img", "meta", "link", "br", "input", "source"):
            self.stack.pop()


def first_src(a):
    for k in ("src", "data-src", "data-lazy-src", "data-original"):
        v = a.get(k, "").strip()
        if v and not v.startswith("data:image/gif") and not v.startswith("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAAB"):
            return v
    ss = a.get("srcset") or a.get("data-srcset") or ""
    if ss:
        return ss.split(",")[-1].strip().split(" ")[0]
    return ""


def svg_blocks(html):
    """SVG en línea dentro de un elemento marcado como logo/brand (o con aria-label/título del logo)."""
    res = []
    for m in re.finditer(r"<svg\b[^>]*>.*?</svg>", html, re.S | re.I):
        before = html[max(0, m.start() - 600): m.start()].lower()
        head = m.group(0)[:400].lower()
        if re.search(r"logo|brand", head) or re.search(r"class=\"[^\"]*(logo|brand)[^\"]*\"[^<]*(<[^>]*>[^<]*){0,3}$", before):
            if "<use" not in m.group(0).lower() and len(m.group(0)) > 300:
                res.append((m.start(), m.group(0)))
    return res


def site_logo(base, name, guessed=False, reject=()):
    html_b, final, ctype = get(base, timeout=12 if guessed else 25)
    html = html_b.decode("utf-8", "replace")
    words = core(name)
    if words and words[0][:5] not in html.lower().replace(" ", ""):
        return None  # no parece la web de la compañía
    if guessed:  # dominio deducido del nombre: el título debe nombrar la compañía y la web ser del sector
        t = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
        if not t or words[0][:5] not in "".join(fold(t.group(1))) or not PHARMA.search(re.sub(r"<[^>]+>", " ", html)[:200000]):
            return None
    cands = []
    # 1) schema.org
    for m in re.finditer(r'"logo"\s*:\s*(?:\{[^{}]*?"(?:url|contentUrl)"\s*:\s*)?"([^"]+\.(?:svg|png|jpe?g|webp)[^"]*)"', html, re.I):
        cands.append(("jsonld", m.group(1).replace("\\/", "/")))
    # 2) <img> de cabecera
    p = Tags()
    try:
        p.feed(html)
    except Exception:
        pass
    imgs = []
    for pos, tag, a, ctx in p.tags:
        if tag != "img":
            continue
        src = first_src(a)
        if not src:
            continue
        mark = " ".join([a.get("class", ""), a.get("id", ""), a.get("alt", ""), src]).lower()
        if SKIP.search(mark):
            continue
        named = bool(words) and words[0][:5] in "".join(fold(" ".join([a.get("alt", ""), a.get("class", ""), src])))
        rank = 0 if named and ("logo" in mark or ctx) else 1 if "logo" in mark and ctx else 2 if "logo" in mark else 9
        if rank < (1 if guessed else 9):
            imgs.append((rank, pos[0], pos[1], src))
    for *_, src in sorted(imgs)[:3]:
        cands.append(("img", src))
    for _, svg in svg_blocks(html)[:2]:
        cands.append(("svg", svg))
    m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]*logo[^"]*)"', html, re.I)
    if m:
        cands.append(("og", m.group(1)))
    # 3) icono grande (último recurso)
    best = None
    for pos, tag, a, ctx in p.tags:
        if tag == "link" and "icon" in a.get("rel", "").lower() and a.get("href"):
            href = a["href"]
            size = 1000 if href.lower().split("?")[0].endswith(".svg") else int((re.search(r"(\d+)x\d+", a.get("sizes", "")) or [0, 180 if "apple" in a.get("rel", "") else 0])[1])
            if size >= 120 and (not best or size > best[0]):
                best = (size, href)
    if best:
        cands.append(("icono", best[1]))
    if guessed:
        cands = [c for c in cands if c[0] in ("jsonld", "img")]
    for kind, c in cands:
        if any(r in c for r in reject):
            continue
        try:
            if kind == "svg":
                data, src = c.encode(), final + "#svg-en-linea"
            elif c.startswith("data:image/svg+xml"):
                body = c.split(",", 1)[1]
                data = __import__("base64").b64decode(body) if ";base64" in c.split(",", 1)[0] else urllib.parse.unquote(body).encode()
                src = final + "#svg-data"
            else:
                src = urllib.parse.urljoin(final, c)
                data = get(src)[0]
            im = to_image(data, src)
            if im is not None:
                return im, src, kind
        except Exception:
            continue
    return None


def to_image(data, src):
    head = data[:600].lstrip().lower()
    if head.startswith(b"<svg") or b"<svg" in head:
        if not cairosvg:
            return None
        if not re.search(rb"viewbox|width=", data[:2000], re.I):
            return None
        data = cairosvg.svg2png(bytestring=data, output_width=600)
    im = Image.open(io.BytesIO(data))
    im.load()
    im = im.convert("RGBA")
    if max(im.size) < 48:
        return None
    if max(im.size) > 1200:
        im.thumbnail((1200, 1200))
    a = im.getchannel("A")
    if a.getbbox() is None:
        return None
    # logotipo blanco (para cabecera oscura) → se oscurece para el tema claro; fit_logos crea luego la variante oscura
    px = list(zip(im.getdata(), a.getdata()))
    vis = [p for p, al in px if al > 128]
    if vis and a.getextrema()[0] < 200:
        lum = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b, _ in vis) / len(vis)
        if lum > 225:
            im.putdata([(30, 42, 58, al) if al > 40 else (0, 0, 0, 0) for _, al in px])
    return im


def main():
    spec = json.loads((root / "data" / "logos_pendientes.json").read_text(encoding="utf-8"))
    ix_path = out / "index.json"
    idx = json.loads(ix_path.read_text(encoding="utf-8"))
    solo = set(sys.argv[1:])
    hechos, fallos = [], []
    for e in spec["companias"]:
        k, name = e["clave"], e["nombre"]
        if (solo and k not in solo) or (k in idx and not solo):
            continue
        q = e.get("buscar") or name
        got = None
        reject = tuple(e.get("rechazar") or ())
        try:
            if e.get("logo_url"):
                try:
                    im = to_image(get(e["logo_url"], timeout=40)[0], e["logo_url"])
                except Exception:
                    im = None
                if im is not None:
                    got = (im, e["logo_url"], "directo")
            fn, web = (None, None) if got or e.get("solo_web") else wikidata(q)
            if fn and any(r in fn for r in reject):
                fn = None
            if not got and not fn and not web and not e.get("solo_web"):
                fn, web = wikipedia(q)
            if not got and not fn and not e.get("solo_web"):
                fn = commons_search(q)
            if fn:
                data, page = commons_png(fn)
                if data:
                    got = (to_image(data, fn), page, "wikidata")
            if not got or got[0] is None:
                got = None
                doms = [(d, False) for d in (e.get("dominios") or []) + ([web] if web else [])]
                if not e.get("solo_web"):
                    doms += [(d, True) for d in guesses(q) if not any(d in x for x, _ in doms)]
                for d, guessed in doms:
                    base = d if d.startswith("http") else f"https://{d}/"
                    for b in (base,) if guessed or "www." in base else (base, base.replace("https://", "https://www.", 1)):
                        try:
                            r = site_logo(b, q, guessed, reject)
                        except Exception:
                            r = None
                        if r:
                            got = (r[0], r[1], r[2] + (" (dominio deducido)" if guessed else ""))
                            break
                    if got:
                        break
        except Exception as ex:
            fallos.append({"clave": k, "nombre": name, "error": str(ex)[:160]})
            continue
        if not got:
            fallos.append({"clave": k, "nombre": name, "error": "sin logo"})
            print("--", k)
            continue
        im, src, kind = got
        for old in out.glob(k + ".*"):
            old.unlink()
        for old in out.glob(k + "-d.*"):
            old.unlink()
        im.save(out / f"{k}.png", optimize=True)
        idx[k] = {"tipo": "compania", "nombre": name, "file": f"{k}.png", "fuente": src, "via": kind}
        hechos.append(k)
        print("OK", k, kind, src[:120])
        ix_path.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(0.3)
    ix_path.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    (root / "data" / "logos_web_informe.json").write_text(json.dumps({"nuevos": hechos, "sin_logo": fallos}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(hechos), "nuevos;", len(fallos), "sin logo")


if __name__ == "__main__":
    main()
