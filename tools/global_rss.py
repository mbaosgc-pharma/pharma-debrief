#!/usr/bin/env python3
"""Recopilador de Global: lee los RSS oficiales de las fuentes de data/fuentes_global.json (GitHub Actions, cada hora).

- Verifica cada RSS candidato y los que anuncia la portada de la fuente (<link rel="alternate">): solo usa los que
  responden con un feed válido y con piezas de los últimos 14 días. No inventa endpoints: lo que no funciona queda anotado.
- Guarda titular, entradilla corta (≤ 300 caracteres), fecha y enlace del medio original; nunca el artículo.
- Excluye promociones, entretenimiento, deportes y piezas sin valor informativo, y anota el motivo (data/global_descartes.json).
- Preclasifica (9 categorías visibles + subcategorías internas, ámbito y países) para orientar a la redacción, que decide
  la categoría final según el contenido.
- Agrupa la misma noticia publicada en varios sitios (URL canónica, titular casi idéntico, reproducciones de agencia) con un
  identificador de acontecimiento estable (evento). La agrupación entre idiomas la hace la redacción.
- Escribe data/global_feed.json (últimas 72 h), data/global_estado.json (estado y métricas por fuente) y, si hay
  hoja de registros, envía un resumen agregado a la pestaña «Global» de Google Sheets.
Uso: python3 tools/global_rss.py [--sin-hoja]"""
import concurrent.futures as cf, datetime as dt, email.utils, hashlib, html, json, os, pathlib, re, sys, time
import urllib.parse, urllib.request, urllib.error, xml.etree.ElementTree as ET
from html.parser import HTMLParser

root = pathlib.Path(__file__).resolve().parent.parent
D = root / "data"
UA = "Mozilla/5.0 (compatible; PharmaDebrief/1.0; +https://mbaosgc-pharma.github.io/pharma-debrief/)"
NOW = dt.datetime.now(dt.timezone.utc)
VENTANA_H = 72


def load(p, d):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return d


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.geturl(), r.read(6_000_000)


# ---------- lectura de feeds ----------
def strip(t):
    t = re.sub(r"<[^>]+>", " ", html.unescape(t or ""))
    return " ".join(html.unescape(t).split())


def pdate(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:  # noqa: BLE001
        d = None
    if d is None:
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc)


def local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed(b):
    """RSS 2.0, RSS 1.0 (RDF) y Atom. Devuelve [(titulo, enlace, fecha, resumen, secciones)]."""
    b = re.sub(rb"^\s+", b"", b)
    rootx = ET.fromstring(b)
    out = []
    for it in rootx.iter():
        n = local(it.tag)
        if n not in ("item", "entry"):
            continue
        f = {"title": "", "link": "", "date": None, "desc": "", "cats": []}
        for c in it:
            k = local(c.tag)
            if k == "title":
                f["title"] = strip("".join(c.itertext()))
            elif k == "link":
                href = c.attrib.get("href")
                rel = c.attrib.get("rel", "alternate")
                if href and rel == "alternate":
                    f["link"] = href
                elif not href and (c.text or "").strip():
                    f["link"] = c.text.strip()
            elif k in ("guid", "id") and not f["link"] and (c.text or "").startswith("http") and c.attrib.get("isPermaLink", "true") != "false":
                f["link"] = c.text.strip()
            elif k in ("pubdate", "published", "updated", "date", "issued") and not f["date"]:
                f["date"] = pdate(c.text)
            elif k in ("description", "summary", "content", "encoded") and not f["desc"]:
                f["desc"] = strip("".join(c.itertext()))[:300]
            elif k == "category":
                v = (c.text or c.attrib.get("term") or "").strip()
                if v:
                    f["cats"].append(v[:40])
        if f["title"] and f["link"]:
            out.append(f)
    return out


class Alt(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "link" and "alternate" in (a.get("rel") or "").lower() and re.search(r"rss|atom", a.get("type") or "") and a.get("href"):
            self.found.append(a["href"])


def autodiscover(home):
    try:
        _, final, b = get(home, 20)
        p = Alt()
        p.feed(b.decode("utf-8", "replace")[:600_000])
        return [urllib.parse.urljoin(final, h) for h in p.found][:6]
    except Exception:  # noqa: BLE001
        return []


def check_feed(url):
    t0 = time.time()
    try:
        st, final, b = get(url)
        items = parse_feed(b)
        if not items:
            return {"url": url, "ok": False, "error": "sin piezas o no es un feed", "items": []}
        newest = max([i["date"] for i in items if i["date"]], default=None)
        if newest and (NOW - newest).days > 14:
            return {"url": url, "ok": False, "error": f"feed sin novedades desde {newest.date()}", "items": []}
        return {"url": url, "ok": True, "items": items, "ms": int((time.time() - t0) * 1000)}
    except urllib.error.HTTPError as e:
        return {"url": url, "ok": False, "error": f"HTTP {e.code}", "items": []}
    except ET.ParseError:
        return {"url": url, "ok": False, "error": "respuesta que no es XML válido", "items": []}
    except Exception as e:  # noqa: BLE001
        return {"url": url, "ok": False, "error": type(e).__name__ + ": " + str(e)[:120], "items": []}


# ---------- reglas editoriales ----------
NORM = lambda s: re.sub(r"[\u0300-\u036f]", "", __import__("unicodedata").normalize("NFD", (s or "").lower()))
EXCL = [
    ("Contenido promocional", r"\b(patrocinad|sponsored|partner content|paid post|publirreportaje|branded content|coupon|cupon|promo code|codigo descuento|best deals?|deal of the day|black friday deals?|ofertas? (de|del) dia|shop now|affiliate)\b"),
    ("Entretenimiento o deportes", r"\b(horoscop|loteria|lottery|quiniela|euromillones|primitiva|celebrit|famos[oa]s|reality show|netflix series|box office|taquilla|futbol|football|soccer|nba|nfl|liga|champions league|tenis|tennis|formula 1|golf|motogp|olympic|olimpic|recipe|receta|crucigrama|crossword|wordle|sudoku)\b"),
    ("Guía de consumo o reseña de producto", r"^(review|reseña|analisis)[:\s]|\b(best .{0,30} (to buy|of 202\d)|gift guide|guia de regalos|how to watch|donde ver)\b"),
    ("Pieza de servicio sin valor informativo", r"\b(live updates?|minuto a minuto|en directo|newsletter|podcast|watch:|video:|vídeo:|en imagenes|in pictures|quiz|test:)\b"),
]
EXCL = [(m, re.compile(r)) for m, r in EXCL]
PROMO_DESC = re.compile(r"\b(sponsored by|patrocinado por|publirreportaje|paid post|partner content|contenido patrocinado)\b")
SECT_EXCL = re.compile(r"/(sport|sports|deportes|entertainment|cultura|culture|lifestyle|estilo|gastronomia|food|travel|viajes|motor|television|tv|famosos|gente|style|horoscopo|shopping|escaparate|compras|crosswords|games|juegos)/", re.I)

CAT = {  # subcategoría interna -> (categoría visible, patrón)
    "inflacion": ("Economía", r"inflaci|inflation|\bipc\b|\bcpi\b|precios al consumo|consumer prices"),
    "tipos": ("Economía", r"tipos de interes|interest rates?|rate (cut|hike)|subida de tipos|bajada de tipos|politica monetaria|monetary policy|\bbce\b|\becb\b|federal reserve|\bfed\b|banco de inglaterra|bank of england|boj\b"),
    "crecimiento": ("Economía", r"\bpib\b|\bgdp\b|recesi|recession|crecimiento economico|economic growth|desempleo|unemployment|paro\b|empleo\b|jobs report|payrolls"),
    "fiscalidad": ("Economía", r"impuesto|tax(es|ation)?\b|fiscal|presupuesto|budget|deficit|deuda publica|public debt|gasto publico|public spending"),
    "renta_variable": ("Mercados", r"bolsa|ibex|stoxx|s&p 500|nasdaq|dow jones|wall street|acciones|shares|stocks?\b|equities|nikkei|ftse|dax\b"),
    "renta_fija": ("Mercados", r"bonos?|bonds?|treasur|rentabilidad del|yields?\b|prima de riesgo"),
    "divisas": ("Mercados", r"divisa|currency|currencies|dolar|dollar|euro\b|yen\b|yuan|libra esterlina|sterling|bitcoin|cripto|crypto"),
    "capital_riesgo": ("Mercados", r"capital riesgo|venture capital|private equity|\bipo\b|salida a bolsa|ronda de financiacion|funding round|series [abcd]\b"),
    "conflictos": ("Geopolítica", r"guerra|war\b|ataque|attack|militar|military|ejercito|troops|misil|missile|alto el fuego|ceasefire|ucrania|ukraine|rusia|russia|gaza|israel|iran|taiwan|otan|nato"),
    "sanciones_aranceles": ("Geopolítica", r"sancion|sanction|arancel|tariff|guerra comercial|trade war|embargo"),
    "elecciones": ("Geopolítica", r"elecciones|election|votaci|vote\b|campaign|campana electoral|primer ministro|prime minister|presidente electo|president-elect"),
    "fusiones": ("Empresas", r"fusion|merger|adquisici|acquisition|acquire|compra de|takeover|\bopa\b|deal\b"),
    "resultados": ("Empresas", r"resultados|beneficio|earnings|profit|revenue|ingresos|facturaci|quarterly|trimestr"),
    "reestructuracion": ("Empresas", r"despidos|layoffs|job cuts|ere\b|reestructuraci|restructur|cierre de (planta|fabrica)"),
    "fabricacion": ("Empresas", r"fabrica|factory|plant\b|planta de|manufactur|industrial|produccion industrial|deslocaliz|reshoring|nearshoring"),
    "ia": ("Tecnología", r"inteligencia artificial|\bia\b|\bai\b|openai|chatgpt|anthropic|gemini|llm|machine learning|aprendizaje automatico"),
    "ciberseguridad": ("Tecnología", r"ciberataque|cyberattack|ciberseguridad|cybersecurity|ransomware|hackers?|brecha de datos|data breach|vulnerabilidad"),
    "semiconductores": ("Tecnología", r"semiconductor|chips?\b|nvidia|tsmc|intel\b|asml|microchip"),
    "software_infra": ("Tecnología", r"software|cloud|nube|data cent|centros? de datos|5g|robot|automatizaci|automation|quantum|cuantic"),
    "petroleo_gas": ("Energía y materias primas", r"petroleo|\boil\b|crude|brent|\bwti\b|\bgas\b|\blng\b|\bgnl\b|opep|opec|refiner"),
    "electricidad": ("Energía y materias primas", r"electricidad|electricity|power grid|red electrica|renovable|renewable|solar|eolic|wind power|nuclear|energia|energy"),
    "materias_primas": ("Energía y materias primas", r"materias primas|commodit|cobre|copper|litio|lithium|aluminio|aluminium|niquel|nickel|tierras raras|rare earth|quimic|chemical"),
    "suministro": ("Comercio y logística", r"cadena de suministro|supply chain|logistic|transporte maritimo|shipping|fletes|freight|contenedor|container|puerto|port\b|canal de suez|suez|panama canal|mar rojo|red sea|air cargo|carga aerea"),
    "comercio_exterior": ("Comercio y logística", r"exportaci|export|importaci|import\b|comercio exterior|trade (deal|agreement|deficit|surplus)|acuerdo comercial|\bomc\b|\bwto\b"),
    "legislacion": ("Política y sociedad", r"\bley\b|law\b|legislaci|parlamento|parliament|congreso|congress|senado|senate|decreto|regulation|reglamento|tribunal|court"),
    "empleo_social": ("Política y sociedad", r"salario|wages?|pensiones|pension|vivienda|housing|huelga|strike|sindicat|union\b|demograf|natalidad|migraci|immigra|educaci|education"),
    "salud_global": ("Salud y ciencia", r"\boms\b|\bwho\b|pandemi|epidemi|brote|outbreak|vacun|vaccin|salud publica|public health|virus|gripe aviar|bird flu|mpox"),
    "ciencia": ("Salud y ciencia", r"cientific|scientist|estudio publicado|study (finds|shows)|investigadores|researchers|descubr|discover|nature\b|clima|climate|espacio|space|nasa|esa\b"),
}
CAT = {k: (c, re.compile(r)) for k, (c, r) in CAT.items()}
CCAA = r"andaluc|aragon|asturias|baleares|canari|cantabria|castilla|cataluna|catalunya|generalitat|extremadura|galicia|xunta|la rioja|comunidad de madrid|ayuso|murcia|navarra|pais vasco|euskadi|comunitat valenciana|comunidad valenciana|ceuta|melilla"
ES = r"espana|spain|spanish|gobierno de (pedro )?sanchez|moncloa|ibex|\bboe\b|\bine\b|banco de espana|cnmv|congreso de los diputados|madrid|barcelona"
EU = r"\bue\b|\beu\b|union europea|european union|comision europea|european commission|bruselas|brussels|eurozona|eurozone|zona euro|\bbce\b|\becb\b|parlamento europeo|european parliament|eurostat|von der leyen"
PAISES = {"EE. UU.": r"ee\.? ?uu|estados unidos|united states|\bu\.?s\.?\b|washington|trump|white house|casa blanca", "China": r"china|chino|beijing|pekin|xi jinping", "Japón": r"japon|japan|tokio|tokyo",
          "India": r"\bindia\b", "Reino Unido": r"reino unido|\buk\b|britain|british|londres|london", "Alemania": r"alemania|germany|german|berlin", "Francia": r"francia|france|french|paris",
          "Italia": r"italia|italy|italian|roma\b|rome", "Rusia": r"rusia|russia|moscu|moscow|putin", "Ucrania": r"ucrania|ukraine|kiev|kyiv", "Oriente Medio": r"israel|gaza|iran|arabia saudi|saudi|emiratos|uae|qatar|catar|siria|syria|libano|lebanon|yemen",
          "América Latina": r"mexic|brasil|brazil|argentin|chile|colombia|peru\b|venezuel|latinoameric|latin america", "África": r"africa|nigeria|egipto|egypt|kenia|kenya|etiopia|ethiopia|sudafrica|south africa|marruecos|morocco",
          "Asia-Pacífico": r"corea|korea|taiwan|singapur|singapore|indonesia|vietnam|filipinas|philippines|australia|tailandia|thailand|malasia|malaysia", "Canadá": r"canada|canadian|ottawa"}
PAISES = {k: re.compile(v) for k, v in PAISES.items()}
AGENCIAS = [("EFE", r"\(efe\)|\befe\b ?[-–—]|agencia efe"), ("Europa Press", r"\(europa press\)|europa press ?[-–—]"), ("Reuters", r"\(reuters\)|reuters ?[-–—]"), ("AP", r"\(ap\)|associated press"), ("AFP", r"\(afp\)|\bafp ?[-–—]")]
AGENCIAS = [(n, re.compile(r)) for n, r in AGENCIAS]
STOP = set("el la los las de del y o a en un una por para con que se su sus al lo es the of and to in for on with as at by from is are be after its it this that over new nuevo nueva mas more".split())


def classify(t):
    tn = NORM(t)
    subs = [k for k, (_, r) in CAT.items() if r.search(tn)]
    cats = []
    for k in subs:
        c = CAT[k][0]
        if c not in cats:
            cats.append(c)
    paises = [k for k, r in PAISES.items() if r.search(tn)]
    if re.search(CCAA, tn):
        amb = "ccaa"
    elif re.search(ES, tn) and not paises:
        amb = "estatal"
    elif re.search(EU, tn) and not [p for p in paises if p not in ("Alemania", "Francia", "Italia")]:
        amb = "europeo"
    elif re.search(ES, tn):
        amb = "estatal"
    else:
        amb = "internacional"
    return cats, subs, amb, paises


def motivo_de(title, desc, link):
    if SECT_EXCL.search(urllib.parse.urlsplit(link).path + "/"):
        return "Sección fuera de alcance (deportes, ocio, estilo…)"
    for m, rx in EXCL:  # sobre el titular: las entradillas traen texto genérico que daba falsos descartes
        if rx.search(NORM(title)):
            return m
    if PROMO_DESC.search(NORM(desc)):
        return "Contenido promocional"
    if re.search(r"dataset: updated data", title, re.I) or re.match(r"[A-Z0-9]+_[A-Z0-9_]+ - ", title):
        return "Actualización técnica de una base de datos"
    return None


def canon(u):
    try:
        p = urllib.parse.urlsplit(u.strip())
        q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not re.match(r"utm_|ref$|cmpid|ito|smid|mod$|taid|fbclid|gclid|ocid|traffic_source", k, re.I)]
        path = re.sub(r"/(amp|amp\.html)$", "", p.path.rstrip("/")) or "/"
        return urllib.parse.urlunsplit(("https", p.netloc.lower().replace("www.", ""), path, urllib.parse.urlencode(q), ""))
    except Exception:  # noqa: BLE001
        return u


def toks(t):
    return {w for w in re.findall(r"[a-z0-9]{3,}", NORM(t)) if w not in STOP}


def main():
    reg = load(D / "fuentes_global.json", {"fuentes": []})
    est = load(D / "global_estado.json", {"fuentes": {}})
    feed = load(D / "global_feed.json", {"piezas": []})
    desc = load(D / "global_descartes.json", {"piezas": []})
    hoy = NOW.date().isoformat()
    E = est.setdefault("fuentes", {})
    # 1) feeds por fuente: candidatos + autodescubrimiento si ninguno funciona
    plan = {s["id"]: list(dict.fromkeys(s.get("candidatos") or [])) for s in reg["fuentes"]}
    with cf.ThreadPoolExecutor(16) as ex:
        res = {}
        futs = {ex.submit(check_feed, u): (sid, u) for sid, L in plan.items() for u in L}
        for f in cf.as_completed(futs):
            sid, u = futs[f]
            res.setdefault(sid, []).append(f.result())
        need = [s for s in reg["fuentes"] if not any(r["ok"] for r in res.get(s["id"], [])) and s.get("home") and (E.get(s["id"], {}).get("autodesc") != hoy)]
        disc = dict(zip([s["id"] for s in need], ex.map(lambda s: autodiscover(s["home"]), need)))
        futs = {ex.submit(check_feed, u): (sid, u) for sid, L in disc.items() for u in L if u not in plan.get(sid, [])}
        for f in cf.as_completed(futs):
            sid, u = futs[f]
            r = f.result()
            r["autodescubierto"] = True
            res.setdefault(sid, []).append(r)
    # 2) piezas
    old = {p["url_c"]: p for p in feed.get("piezas", []) if p.get("url_c")}
    seen = set()
    nuevas, todas, descartes = [], [], []
    for s in reg["fuentes"]:
        sid = s["id"]
        st = E.setdefault(sid, {})
        rs = res.get(sid, [])
        ok = [r for r in rs if r["ok"]]
        if sid in disc:
            st["autodesc"] = hoy
        st["feeds_ok"] = [r["url"] for r in ok]
        st["feeds_error"] = [{"url": r["url"], "error": r["error"]} for r in rs if not r["ok"]][:8]
        if s.get("nota") == "Requiere licencia" and not ok:
            st["estado"] = "Requiere licencia"
        elif ok and len(ok) == len(rs):
            st["estado"] = "Operativa"
        elif ok:
            st["estado"] = "Operativa con incidencias"
        elif rs:
            st["estado"] = "Con incidencias"
        else:
            st["estado"] = "Pendiente de integración"
        if ok:
            st["ultima_ok"] = NOW.isoformat(timespec="minutes")
        if rs and not ok:
            st["ultimo_error"] = {"fecha": NOW.isoformat(timespec="minutes"), "error": st["feeds_error"][0]["error"] if st["feeds_error"] else "sin feed"}
        dia = st.setdefault("dia", {})
        if dia.get("fecha") != hoy:
            dia.clear()
            dia.update({"fecha": hoy, "descubiertas": 0, "recopiladas": 0, "descartadas": 0, "eventos_unicos": 0, "duplicidades": 0, "procesadas": 0, "retraso_min": []})
        for r in ok:
            sect = re.sub(r"^https?://[^/]+", "", r["url"])
            for i in r["items"]:
                uc = canon(i["link"])
                if uc in seen:
                    continue
                seen.add(uc)
                if uc in old:
                    p = old[uc]
                    m2 = motivo_de(i["title"], i["desc"], i["link"])
                    if m2:  # reglas nuevas también sobre lo ya recopilado
                        descartes.append({"fecha": NOW.isoformat(timespec="minutes"), "fuente": s["nombre"], "titulo": i["title"][:200], "url": i["link"], "motivo": m2})
                        continue
                    c2, s2, a2, p2 = classify(i["title"] + " · " + i["desc"] + " " + " ".join(i["cats"]))
                    if a2 == "internacional" and not p2 and s["pais"] == "España":
                        a2 = "estatal"
                    p.update({"pre_categorias": c2[:3], "subcategorias": s2[:6], "pre_ambito": a2, "paises": p2})
                    if p.get("titulo") != i["title"]:  # actualización material del titular en la misma URL
                        p["titulo_anterior"] = p.get("titulo")
                        p["titulo"] = i["title"]
                        p["actualizada"] = NOW.isoformat(timespec="minutes")
                    todas.append(p)
                    continue
                d = i["date"] or NOW
                if (NOW - d).total_seconds() > VENTANA_H * 3600:
                    continue  # anterior a la ventana: no es una publicación nueva
                dia["descubiertas"] += 1
                txt = i["title"] + " · " + i["desc"]
                motivo = motivo_de(i["title"], i["desc"], i["link"])
                if motivo:
                    dia["descartadas"] += 1
                    descartes.append({"fecha": NOW.isoformat(timespec="minutes"), "fuente": s["nombre"], "titulo": i["title"][:200], "url": i["link"], "motivo": motivo})
                    continue
                cats, subs, amb, paises = classify(txt + " " + " ".join(i["cats"]))
                if amb == "internacional" and not paises and s["pais"] == "España":
                    amb = "estatal"  # preclasificación: medio español sin otro país ni UE en el texto; la redacción decide
                ag = next((n for n, rx in AGENCIAS if rx.search(NORM(txt))), None)
                p = {"id": "p-" + hashlib.sha1(uc.encode()).hexdigest()[:12], "fuente": sid, "medio": s["nombre"], "idioma": s["idioma"], "tipo_fuente": s["tipo"],
                     "titulo": i["title"][:300], "resumen": i["desc"], "url": i["link"], "url_c": uc, "fecha": d.isoformat(timespec="minutes"),
                     "visto": NOW.isoformat(timespec="minutes"), "seccion": sect[:80], "pre_categorias": cats[:3], "subcategorias": subs[:6], "pre_ambito": amb, "paises": paises,
                     "agencia": ag, "analisis": s["tipo"] in ("Análisis", "Consultora · informes") or bool(re.search(r"\b(opinion|opinión|analysis|análisis|tribuna|editorial|column)\b", NORM(sect + " " + i["title"])))}
                if i["date"]:
                    dia["retraso_min"].append(max(0, int((NOW - d).total_seconds() // 60)))
                dia["recopiladas"] += 1
                nuevas.append(p)
                todas.append(p)
    todas += [p for uc, p in old.items() if uc not in seen and not motivo_de(p["titulo"], p.get("resumen", ""), p["url"])]  # siguen en la ventana aunque el RSS ya no las muestre
    # 3) ventana y agrupación (técnica y textual, mismo idioma; entre idiomas la decide la redacción)
    lim = NOW - dt.timedelta(hours=VENTANA_H)
    todas = [p for p in todas if pdate(p["fecha"]) and pdate(p["fecha"]) >= lim]
    todas.sort(key=lambda p: p["fecha"])
    evs = []  # [(evento, tokens, idioma, fecha, [piezas])]
    for p in todas:
        tk = toks(p["titulo"])
        best = None
        for e in evs:
            if e["idioma"] != p["idioma"] or abs((pdate(p["fecha"]) - e["fecha"]).total_seconds()) > 48 * 3600:
                continue
            j = len(tk & e["tk"]) / max(1, len(tk | e["tk"]))
            same_ag = p.get("agencia") and p["agencia"] in e["agencias"] and len(tk & e["tk"]) >= 4
            if (j >= 0.55 and len(tk) >= 4) or same_ag:
                best = e
                break
        if best:
            best["piezas"].append(p)
            best["tk"] |= tk
            if p.get("agencia"):
                best["agencias"].add(p["agencia"])
        else:
            evs.append({"tk": set(tk), "idioma": p["idioma"], "fecha": pdate(p["fecha"]), "piezas": [p], "agencias": {p["agencia"]} if p.get("agencia") else set()})
    for e in evs:
        prev = next((q.get("evento") for q in e["piezas"] if q.get("evento")), None)
        eid = prev or "g-" + hashlib.sha1(e["piezas"][0]["url_c"].encode()).hexdigest()[:10]
        indep = len({q["medio"] for q in e["piezas"] if not q.get("agencia")} | {q["agencia"] for q in e["piezas"] if q.get("agencia")})
        for k, q in enumerate(e["piezas"]):
            new = q in nuevas
            q["evento"] = eid
            q["fuentes_independientes"] = indep
            q["n_evento"] = len(e["piezas"])
            if new:
                st = E[q["fuente"]]["dia"]
                if k == 0:
                    st["eventos_unicos"] += 1
                else:
                    st["duplicidades"] += 1
    # 4) qué ha usado la redacción (última edición)
    usadas, ed_f = set(), None
    eds = sorted(root.glob("archivo/20??-??-??.json"))
    if eds:
        ed = load(eds[-1], {})
        ed_f = ed.get("fecha")
        for n in ed.get("global", []):
            for u in [n.get("url")] + [f.get("url") for f in n.get("fuentes") or []]:
                if u:
                    usadas.add(canon(u))
    ev_usados = {p["evento"] for p in todas if p["url_c"] in usadas}
    for p in todas:
        prev_estado = p.get("estado")
        p["estado"] = "publicada" if p["url_c"] in usadas else "agrupada en una pieza publicada" if p["evento"] in ev_usados else "candidata"
        if p["estado"] != "candidata" and prev_estado in (None, "candidata") and p["fuente"] in E and E[p["fuente"]].get("dia"):
            E[p["fuente"]]["dia"]["procesadas"] = E[p["fuente"]]["dia"].get("procesadas", 0) + 1
    # 5) escribir
    feed = {"actualizado": NOW.isoformat(timespec="minutes"), "ventana_horas": VENTANA_H, "edicion_referencia": ed_f,
            "nota": "Candidatas para Global recopiladas por RSS oficial. Solo titular, entradilla corta y enlace al original. 'evento' agrupa la misma noticia; la redacción decide la selección, la categoría final y la agrupación entre idiomas.",
            "acontecimientos": len({p["evento"] for p in todas}), "piezas": sorted(todas, key=lambda p: p["fecha"], reverse=True)}
    (D / "global_feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # estado de trabajo: se guarda en la caché de Actions, no en git
    # candidatas para la redacción: un registro por acontecimiento de las últimas 30 h, ordenado por señales objetivas
    pr = {f["id"]: f for f in reg["fuentes"]}
    byev = {}
    for p in todas:
        byev.setdefault(p["evento"], []).append(p)
    lim30 = NOW - dt.timedelta(hours=30)
    C = []
    for eid, L in byev.items():
        if all(q["estado"] != "candidata" for q in L) or max(pdate(q["fecha"]) for q in L) < lim30:
            continue
        L.sort(key=lambda q: (pr[q["fuente"]]["prioridad"], q["fecha"]))
        h = L[0]
        inst = any(pr[q["fuente"]]["tipo"] == "Institucional" for q in L)
        score = 3 * h.get("fuentes_independientes", 1) + {1: 2, 2: 1, 3: 0}.get(pr[h["fuente"]]["prioridad"], 0) + (2 if inst else 0) + (1 if h["pre_categorias"] else 0)
        C.append({"evento": eid, "puntuacion": score, "titulo": h["titulo"], "resumen": h["resumen"][:220], "url": h["url"], "medio": h["medio"], "fecha": h["fecha"],
                  "pre_categoria": (h["pre_categorias"] or [None])[0], "pre_ambito": h["pre_ambito"], "paises": h["paises"], "analisis": h["analisis"],
                  "otras": [{"medio": q["medio"], "url": q["url"], "titulo": q["titulo"], "idioma": q["idioma"]} for q in L[1:6]], "fuentes_independientes": h.get("fuentes_independientes", 1)})
    C.sort(key=lambda c: (c["puntuacion"], c["fecha"]), reverse=True)
    (D / "global_candidatas.json").write_text(json.dumps({"actualizado": NOW.isoformat(timespec="minutes"), "total_acontecimientos": len(C),
        "nota": "Para la redacción de Global: los 200 acontecimientos con más señales (fuentes independientes, prioridad e institucionales) de las últimas 30 h que aún no se han publicado. La puntuación NO es la relevancia editorial: la decide la redacción. Cubre todas las regiones, no solo EE. UU. y Europa.",
        "candidatas": C[:200]}, ensure_ascii=False, indent=0), encoding="utf-8")
    keep = [x for x in desc.get("piezas", []) if (pdate(x["fecha"]) or NOW) >= NOW - dt.timedelta(days=3)] + descartes
    (D / "global_descartes.json").write_text(json.dumps({"actualizado": NOW.isoformat(timespec="minutes"), "nota": "Publicaciones excluidas automáticamente y motivo (últimos 3 días). Las candidatas que la redacción no selecciona quedan en global_feed.json con estado 'candidata'.",
                                                         "piezas": keep[-1500:]}, ensure_ascii=False, indent=0), encoding="utf-8")
    est["actualizado"] = NOW.isoformat(timespec="minutes")
    fs = reg["fuentes"]
    cnt = lambda e: sum(1 for s in fs if E.get(s["id"], {}).get("estado") == e)
    cats, ambs = {}, {}
    for p in todas:
        if p["evento"] in cats:
            continue
        c = (p["pre_categorias"] or ["Sin clasificar"])[0]
        cats[p["evento"]] = c
        ambs[p["evento"]] = p["pre_ambito"]
    from collections import Counter
    rt = sorted(x for s in fs for x in E.get(s["id"], {}).get("dia", {}).get("retraso_min", []))
    aud = load(D / "global_auditoria.json", {"registros": []}).get("registros", [])
    aud_h = [a for a in aud if str(a.get("fecha", "")).startswith(hoy)]
    est["resumen"] = {"fecha": hoy, "candidatas": len(fs), "operativas": cnt("Operativa") + cnt("Operativa con incidencias"), "con_incidencias": cnt("Operativa con incidencias") + cnt("Con incidencias"),
                      "pendientes": cnt("Pendiente de integración"), "requieren_licencia": cnt("Requiere licencia"),
                      "descubiertas_hoy": sum(E.get(s["id"], {}).get("dia", {}).get("descubiertas", 0) for s in fs),
                      "recopiladas_hoy": sum(E.get(s["id"], {}).get("dia", {}).get("recopiladas", 0) for s in fs),
                      "descartadas_hoy": sum(E.get(s["id"], {}).get("dia", {}).get("descartadas", 0) for s in fs),
                      "eventos_unicos_hoy": sum(E.get(s["id"], {}).get("dia", {}).get("eventos_unicos", 0) for s in fs),
                      "duplicidades_hoy": sum(E.get(s["id"], {}).get("dia", {}).get("duplicidades", 0) for s in fs),
                      "piezas_ventana": len(todas), "acontecimientos_ventana": feed["acontecimientos"],
                      "por_categoria": dict(Counter(cats.values()).most_common()), "por_ambito": dict(Counter(ambs.values()).most_common()),
                      "retraso_mediano_min": rt[len(rt) // 2] if rt else None,
                      "errores_clasificacion_hoy": sum(1 for a in aud_h if a.get("tipo") == "clasificacion"), "errores_deduplicacion_hoy": sum(1 for a in aud_h if a.get("tipo") == "deduplicacion")}
    for s in fs:  # el retraso solo se guarda agregado
        d = E.get(s["id"], {}).get("dia", {})
        if d.get("retraso_min"):
            r = sorted(d["retraso_min"])
            d["retraso_mediano_min"] = r[len(r) // 2]
            d["retraso_min"] = r[-200:]
    (D / "global_estado.json").write_text(json.dumps(est, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    R = est["resumen"]
    print(f"fuentes: {R['operativas']} operativas de {R['candidatas']} · {R['con_incidencias']} con incidencias · {R['pendientes']} pendientes · {R['requieren_licencia']} con licencia")
    print(f"hoy: {R['descubiertas_hoy']} descubiertas · {R['recopiladas_hoy']} recopiladas · {R['descartadas_hoy']} descartadas · {R['eventos_unicos_hoy']} acontecimientos · {R['duplicidades_hoy']} duplicidades")
    print(f"ventana {VENTANA_H} h: {R['piezas_ventana']} piezas en {R['acontecimientos_ventana']} acontecimientos")
    for s in fs:
        st = E.get(s["id"], {})
        print(f"  {st.get('estado','?'):26} {s['nombre'][:30]:30} ok={len(st.get('feeds_ok', []))} {('· ' + st['feeds_error'][0]['error']) if st.get('feeds_error') and not st.get('feeds_ok') else ''}")
    # 6) hoja de cálculo (agregado; sin datos personales)
    if "--sin-hoja" not in sys.argv:
        url = os.environ.get("REG_URL") or load(D / "registro.json", {}).get("url", "")
        if url:
            body = {"tipo": "global", "resumen": R, "fuentes": [{"id": s["id"], "nombre": s["nombre"], "tipo": s["tipo"], "pais": s["pais"], "prioridad": s["prioridad"], "estado": E.get(s["id"], {}).get("estado"),
                                                                    "ultima_ok": E.get(s["id"], {}).get("ultima_ok"), "ultimo_error": (E.get(s["id"], {}).get("ultimo_error") or {}).get("error"),
                                                                    **{k: v for k, v in E.get(s["id"], {}).get("dia", {}).items() if k != "retraso_min"}, "coste": s.get("coste"), "acceso": s.get("acceso")} for s in fs]}
            try:
                req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "text/plain;charset=utf-8", "User-Agent": UA})
                with urllib.request.urlopen(req, timeout=40) as r:
                    print("hoja:", r.read(300).decode("utf-8", "replace"))
            except Exception as e:  # noqa: BLE001
                print("hoja: no se pudo enviar:", type(e).__name__, str(e)[:120])


if __name__ == "__main__":
    main()
