#!/usr/bin/env python3
"""Presentaciones de resultados (earnings call slides, PDF) de las webs de relación con inversores.
Para cada compañía: parte de su página de resultados (data/ir_fuentes.json) o la descubre desde su web oficial,
recorre hasta 14 páginas del mismo sitio y localiza los PDF de presentación de cada trimestre.
Se verifica que cada enlace elegido devuelve realmente un PDF. Salida: data/presentaciones.json (incremental)."""
import datetime as dt, html, json, pathlib, re, sys, time, urllib.parse, urllib.request, http.cookiejar
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

root = pathlib.Path(__file__).resolve().parent.parent
D = root / "data"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
BUDGET = float(sys.argv[1]) * 60 if len(sys.argv) > 1 else 40 * 60
SOLO = sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[2] else None
T0 = time.time()
DBG = bool(SOLO)
HOY = dt.date.today()


def opener():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def get(op, url, n=2_500_000, timeout=25):
    r = op.open(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8", "Accept-Language": "en,es;q=0.8"}), timeout=timeout)
    return r.geturl(), r.headers.get("Content-Type", ""), r.read(n)


class Links(HTMLParser):
    """enlaces con su contexto: el texto que los precede (encabezados, fechas, títulos de la fila) y el del propio enlace"""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.txt, self.out, self.cur = [], [], None

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "a" and a.get("href"):
            self.cur = [a["href"], len("".join(self.txt)), (a.get("title") or "") + " " + (a.get("aria-label") or "")]
        if tag in ("tr", "li", "h2", "h3", "h4", "div", "p", "td") :
            self.txt.append(" | ")

    def handle_endtag(self, tag):
        if tag == "a" and self.cur:
            full = "".join(self.txt)
            self.out.append((self.cur[0], full[self.cur[1]:].strip() + " " + self.cur[2], full[max(0, self.cur[1] - 260):self.cur[1]]))
            self.cur = None

    def handle_data(self, d):
        self.txt.append(re.sub(r"\s+", " ", d))


def links(base, body):
    p = Links()
    try:
        p.feed(body.decode("utf-8", "replace"))
    except Exception:
        pass
    res = []
    for h, t, pre in p.out:
        h = html.unescape(h.strip())
        if h.startswith(("javascript:", "mailto:", "#", "tel:")):
            continue
        res.append((urllib.parse.urljoin(base, h).split("#")[0], t.strip(), pre))
    return res


ORD = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
YR = r"(20[2-3]\d|[2-3]\d)"


def y4(y):
    y = int(y)
    return y + 2000 if y < 100 else y


def quarters(s, fy_mar):
    """trimestres naturales (año, T) mencionados en un texto o URL"""
    s = s.lower().replace("_", " ").replace("-", " ").replace("/", " ")
    out = []
    fiscal = []
    for m in re.finditer(r"\bfy\s?" + YR + r"\s*q\s?([1-4])\b|\bq([1-4])\s*fy\s?" + YR + r"\b|\bfy\s?" + YR + r"\s*([1-4])q\b", s):
        g = [x for x in m.groups() if x]
        a, b = (g[0], g[1]) if m.group(1) else ((g[1], g[0]) if m.group(3) else (g[0], g[1]))
        fiscal.append((y4(a), int(b)))
    for m in re.finditer(r"\bq\s?([1-4])\s*(?:fy)?\s*'?" + YR + r"\b|\b" + YR + r"\s*q\s?([1-4])\b|\b([1-4])q\s?'?" + YR + r"\b|\b(first|second|third|fourth|1st|2nd|3rd|4th)[ -]quarter(?: (?:and (?:full|nine|first)[\w -]*?)?(?:of |fiscal |results |financial results |earnings )*)?" + YR + r"\b", s):
        g = m.groups()
        if g[0]:
            q, y = int(g[0]), g[1]
        elif g[2]:
            y, q = g[2], int(g[3])
        elif g[4]:
            q, y = int(g[4]), g[5]
        else:
            q, y = ORD[g[6]], g[7]
        out.append((y4(y), q))
    for m in re.finditer(r"\b(?:h1|1h|first half|half[ -]year|interim|semestre)\b[^|]{0,30}?" + YR + r"\b|\b" + YR + r"\s*(?:h1|1h|half[ -]year|interim)\b", s):
        y = [x for x in m.groups() if x][0]
        fiscal.append((y4(y), 2)) if fy_mar else out.append((y4(y), 2))
    for m in re.finditer(r"\b(?:full[ -]year|fy|annual|year[ -]end|q4 and full year|fourth quarter and full year)\s*(?:results\s*)?" + YR + r"\b(?!\s*q)", s):
        y = y4(m.group(1))
        if not re.search(r"\bq\s?[1-3]\b|[1-3]q\b|first|second|third|h1|half", s):
            fiscal.append((y, 4)) if fy_mar else out.append((y, 4))
    if fy_mar:  # ejercicio de abril a marzo: FY2026 T1 = abr-jun 2026
        out += [((fy, q + 1) if q < 4 else (fy + 1, 1)) for fy, q in fiscal]
    else:
        out += fiscal
    return list(dict.fromkeys(out))


PRES = re.compile(r"presentation|slides|slide deck|earnings call|webcast deck|investor presentation|financial results presentation|決算説明", re.I)
NOT = re.compile(r"transcript|tanshin|financial statements|statement|supplement|factsheet|fact sheet|annual report|10-?[kq]\b|form 20|proxy|sustainab|esg|r&d day|capital markets|pipeline chart|press release|news release|consolidated|datasheet|data sheet|q&a|audio|\.mp[34]|\.xls", re.I)
DOC = re.compile(r"\.pdf($|\?)|static-files/|/download|doc_(financials|presentations|downloads|news)|/files/|/media/|/-/media/|/content/dam/|getfile|document", re.I)
NAV = re.compile(r"result|presentation|event|quarter|earning|financial|librar|archive|report|investor|ir\b|materials|webcast|briefing", re.I)


def pdf_ok(op, u):
    try:
        f, ct, b = get(op, u, n=1024, timeout=20)
        return b[:5] == b"%PDF-" or "pdf" in ct.lower(), f
    except Exception:
        return False, u


def crawl(c):
    op = opener()
    fy_mar = c.get("fy") == "mar"
    seeds = list(c.get("ir") or [])
    host0 = None
    if not seeds and c.get("w"):
        w = c["w"] if c["w"].startswith("http") else "https://" + c["w"]
        seeds = [w]
    if not seeds:
        return None
    seen, queue, cand, pages = set(), [(s, 0) for s in seeds], {}, 0
    hosts = {urllib.parse.urlparse(s).hostname.replace("www.", "") for s in seeds if urllib.parse.urlparse(s).hostname}
    base_dom = {".".join(h.split(".")[-2:]) for h in hosts}
    while queue and pages < 14 and time.time() - T0 < BUDGET:
        u, d = queue.pop(0)
        if u in seen:
            continue
        seen.add(u)
        try:
            f, ct, b = get(op, u)
        except Exception as e:
            if DBG:
                print("  ", c.get("n"), u, "->", str(e)[:80])
            continue
        pages += 1
        if DBG:
            print("  ", c.get("n"), u, ct[:30], len(b))
            if "briefing" in u or "presentation" in u:
                for m in list(dict.fromkeys(re.findall(rb"""(?:src|href|data-[a-z-]+)=["']([^"']+\.(?:js|json|xml|pdf)[^"']*)""", b)))[:25]:
                    print("      ref", m[:140].decode("latin-1"))
        if "html" not in ct.lower() and not b.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
            continue
        nav = []
        for h, t, pre in links(f, b):
            hn = (urllib.parse.urlparse(h).hostname or "").replace("www.", "")
            if not any(hn.endswith(x) for x in base_dom) and not re.search(r"q4cdn|q4web|gcs-web|globenewswire|notified|cision|euroland|mzweb|irpass|s2\.q4|edge\.media", hn):
                continue
            ctx = t + " | " + pre[-200:]
            if DBG and DOC.search(h) and re.search(r"202[56]|2[56]\b", t + h + pre[-80:]):
                print("     pdf?", h[:110], "|", t[:60], "|", pre[-80:])
            if DOC.search(h) and not NOT.search(t + " " + h.split("?")[0]):
                Q = quarters(t + " " + urllib.parse.unquote(h), fy_mar) or quarters(ctx, fy_mar)
                pres = bool(PRES.search(t) or PRES.search(urllib.parse.unquote(h)))
                pre_pres = bool(PRES.search(pre[-140:]))
                for q in Q:
                    if q[0] < 2024:
                        continue
                    sc = (3 if pres else 1 if pre_pres else 0) + (1 if re.search(r"\.pdf($|\?)", h, re.I) else 0) + (1 if quarters(t + " " + h, fy_mar) else 0)
                    if sc < 1:
                        continue
                    cand.setdefault(q, []).append((sc, h, re.sub(r"\s+", " ", t)[:140]))
            elif d < 2 and NAV.search(t + " " + h) and not DOC.search(h):
                nav.append((0 if re.search(r"result|presentation|quarter|earning", t + h, re.I) else 1, h))
        nav.sort()
        queue += [(h, d + 1) for _, h in nav[:10] if h not in seen]
    # los cuatro trimestres más recientes con presentación verificada
    res = {}
    for q in sorted(cand, reverse=True):
        if len(res) >= 4 or (q[0], q[1]) >= ((HOY.year, (HOY.month - 1) // 3 + 1)):
            continue
        for sc, h, t in sorted(cand[q], key=lambda x: -x[0])[:3]:
            ok, fin = pdf_ok(op, h)
            if ok:
                res[f"Q{q[1]} {q[0]}"] = {"url": h, "texto": t}
                break
    return {"paginas": pages, "q": res, "ir": seeds[0]}


def main():
    U = {u["id"]: u for u in json.loads((D / "universo.json").read_text(encoding="utf-8"))["companias"]}
    F = json.loads((D / "ir_fuentes.json").read_text(encoding="utf-8"))["companias"]
    B = json.loads((D / "universo_bolsa.json").read_text(encoding="utf-8")).get("cotizaciones", {})
    prev = json.loads((D / "presentaciones.json").read_text(encoding="utf-8")).get("companias", {}) if (D / "presentaciones.json").exists() else {}
    lista = []
    for f in F:  # primero las configuradas, luego el resto del universo con web por capitalización
        u = U.get(f["id"], {})
        lista.append(dict(u, **f))
    vistos = {x["id"] for x in lista}
    resto = [u for u in U.values() if u.get("w") and u["id"] not in vistos and not u.get("par") and u.get("t")]
    resto.sort(key=lambda u: -(B.get(u["id"], {}).get("m") or B.get(u["id"], {}).get("cap") or 0))
    lista += resto
    if SOLO:
        lista = [x for x in lista if x["id"] in SOLO or x.get("n") in SOLO]
    # no repetir en el día las que ya tienen sus cuatro trimestres al día
    hecho = lambda p: not SOLO and p and p.get("fecha") == HOY.isoformat() and len(p.get("q") or {}) >= 4
    lista = [x for x in lista if not hecho(prev.get(x["id"]))]
    out = dict(prev)
    n = ok = 0

    def job(c):
        try:
            return c, crawl(c)
        except Exception as e:
            return c, {"error": str(e)[:200]}

    with ThreadPoolExecutor(6) as ex:
        for c, r in ex.map(job, lista):
            if time.time() - T0 > BUDGET:
                break
            n += 1
            if not r:
                continue
            q = r.get("q") or {}
            if q:
                ok += 1
            old = (prev.get(c["id"]) or {}).get("q") or {}
            out[c["id"]] = {"n": c.get("n"), "ir": r.get("ir"), "fecha": HOY.isoformat(), "q": dict(old, **q)}
            print(f"{c.get('n')}: {len(q)} trimestres {sorted(q)} · {r.get('paginas', 0)} páginas{' · ' + r['error'] if r.get('error') else ''}", flush=True)
    (D / "presentaciones.json").write_text(json.dumps({"actualizado": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "fuente": "Webs de relación con inversores de cada compañía (PDF verificados)", "companias": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"revisadas: {n} · con presentaciones: {ok} · total en fichero: {sum(1 for v in out.values() if v.get('q'))}")


main()
