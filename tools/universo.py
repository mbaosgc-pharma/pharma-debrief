#!/usr/bin/env python3
"""Universo de compañías farmacéuticas y biotecnológicas (GitHub Actions).

Fuente compartida para el buscador, M&A y Mercados. Une, sin duplicados y con un identificador único por compañía:
  1. Wikidata (consulta SPARQL): todas las compañías cuyo sector es la industria farmacéutica o la biotecnología, o que son
     instancia de «compañía farmacéutica» / «compañía biotecnológica»; cotizadas y privadas, de cualquier país. Aporta nombre,
     nombres alternativos, denominación oficial, país, web, LEI, CIK de la SEC y tickers con su bolsa.
  2. SEC EDGAR: todas las sociedades registradas con códigos SIC 2833-2836 (medicamentos, biológicos, diagnóstico in vitro)
     y 8731 (investigación biológica comercial) que tienen ticker en company_tickers_exchange.json: cubre las cotizadas en
     EE. UU. de cualquier tamaño, también microcapitalizaciones y OTC.
  3. data/companias.json: las fichas que ya tenía la app (operaciones, watchlist, blockbusters).
  3b. data/patentcliff.json: titulares de autorizaciones de medicamentos innovadores en la FDA y la EMA (también privadas).
  4. data/altas.json: compañías que los usuarios encontraron en la búsqueda dinámica y abrieron o añadieron a Mercados.
Cotizaciones: Yahoo Finance (chart/spark, último mes) para todos los tickers; capitalización en dólares de
companiesmarketcap.com cuando la publica. Lo que no tiene datos queda marcado como tal, sin inventar nada.

Identificador: wd:Q… (Wikidata) si existe; si no, sec:CIK; si no, co:slug. Se fusiona por CIK, ticker y nombre normalizado.
Salida: data/universo.json (índice para buscar) y data/universo_bolsa.json (cotización por identificador).
Uso: python3 tools/universo.py [--solo-altas]"""
import csv, datetime as dt, io, json, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request, http.cookiejar
import xml.etree.ElementTree as ET

root = pathlib.Path(__file__).resolve().parent.parent
D = root / "data"
NOW = dt.datetime.now(dt.timezone.utc)
UA_WD = "PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; contacto@pharma-debrief.app)"
UA_SEC = "Pharma Debrief contacto@pharma-debrief.app"
UA_WEB = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def get(url, ua=UA_WEB, accept="application/json,*/*", timeout=90, tries=3):
    for k in range(tries):
        try:
            with OP.open(urllib.request.Request(url, headers={"User-Agent": ua, "Accept": accept}), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):
                raise
            time.sleep(3 * (k + 1))
        except Exception:  # noqa: BLE001
            time.sleep(3 * (k + 1))
    raise RuntimeError("sin respuesta: " + url[:120])


def load(p, d):
    try:
        return json.loads((D / p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return d


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


SUF = r"\b(therapeutics|sciences?|life|pharmaceuticals?|pharma|biosciences?|biotechnology|biologics|biopharmaceuticals?|biopharma|medicines|holdings|group|inc|plc|ltd|llc|co|corp|corporation|sa|ag|se|nv|kgaa|a/s|ab|s\.?p\.?a|limited|company|laboratories|laboratorios|laboratoires|labs?|farmaceuticos?|farmaceutica|gmbh|bv|oy|asa|spa|srl|kk|k\.k\.)\b\.?"


def slug(n):
    s = fold(re.sub(r"\s*\(.*?\)", "", str(n or ""))).replace(".", "")
    s2 = re.sub(r"[^a-z0-9]", "", re.sub(SUF, " ", s.replace("merck kgaa", "merckkgaa")))
    return s2 or re.sub(r"[^a-z0-9]", "", s)


# ---------- 1. Wikidata ----------
def sparql(q):
    for k in range(4):  # a veces la respuesta llega cortada: se reintenta
        try:
            b = get("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), UA_WD, "application/sparql-results+json", 150)
            return json.loads(b)["results"]["bindings"]
        except (json.JSONDecodeError, KeyError) as e:
            print("SPARQL incompleto, reintento", k + 1, e)
            time.sleep(10 * (k + 1))
    raise RuntimeError("Wikidata SPARQL no responde")


def v(r, k):
    return (r.get(k) or {}).get("value")


def qid(u):
    return u.rsplit("/", 1)[-1] if u else None


def wikidata():
    # clases y sectores por etiqueta (se registran en el log para poder auditarlos)
    lab = sparql("""SELECT ?x ?l WHERE { VALUES ?l { "pharmaceutical industry"@en "biotechnology"@en "biopharmaceutical industry"@en
        "pharmaceutical company"@en "biotechnology company"@en "biopharmaceutical company"@en "drug manufacturer"@en "pharmaceutical manufacturer"@en }
        ?x rdfs:label ?l . ?x wdt:P31|wdt:P279 [] . }""")
    Q = {}
    for r in lab:
        Q.setdefault(v(r, "l"), []).append(qid(v(r, "x")))
    print("Wikidata clases:", Q)
    ind = sorted(set([q for k in ("pharmaceutical industry", "biotechnology", "biopharmaceutical industry") for q in Q.get(k, [])] + ["Q12303494", "Q679692", "Q222046"]))  # + biotechnology industry, biopharmaceutical, genomics
    cls = sorted(set(q for k in ("pharmaceutical company", "biotechnology company", "biopharmaceutical company", "drug manufacturer", "pharmaceutical manufacturer") for q in Q.get(k, [])))
    vals_i = " ".join("wd:" + q for q in ind)
    vals_c = " ".join("wd:" + q for q in cls)
    base = f"""{{ VALUES ?ind {{ {vals_i} }} ?c wdt:P452 ?ind }} UNION {{ VALUES ?cl {{ {vals_c} }} ?c wdt:P31 ?cl }}
        FILTER NOT EXISTS {{ ?c wdt:P31 wd:Q5 }}"""
    rows = sparql(f"""SELECT DISTINCT ?c ?en ?es ?off ?pais ?web ?lei ?cik ?fin ?par WHERE {{ {base} OPTIONAL {{ ?c wdt:P749 ?par }}
        OPTIONAL {{ ?c rdfs:label ?en FILTER(lang(?en)="en") }} OPTIONAL {{ ?c rdfs:label ?es FILTER(lang(?es)="es") }}
        OPTIONAL {{ ?c wdt:P1448 ?off }} OPTIONAL {{ ?c wdt:P17 ?p . ?p rdfs:label ?pais FILTER(lang(?pais)="es") }}
        OPTIONAL {{ ?c wdt:P856 ?web }} OPTIONAL {{ ?c wdt:P1278 ?lei }} OPTIONAL {{ ?c wdt:P5531 ?cik }} OPTIONAL {{ ?c wdt:P576 ?fin }} }}""")
    time.sleep(2)
    tk = sparql(f"""SELECT DISTINCT ?c ?t ?ex ?exl WHERE {{ {base} ?c p:P414 ?s . ?s ps:P414 ?ex . ?s pq:P249 ?t .
        FILTER NOT EXISTS {{ ?s pq:P582 [] }} OPTIONAL {{ ?ex rdfs:label ?exl FILTER(lang(?exl)="en") }} }}""")
    time.sleep(2)
    try:
        al = sparql(f"""SELECT ?c ?a WHERE {{ {base} ?c skos:altLabel ?a FILTER(lang(?a) IN ("en","es")) }}""")
    except Exception as e:  # noqa: BLE001
        print("alias Wikidata:", e)
        al = []
    W = {}
    for r in rows:
        q = qid(v(r, "c"))
        n = v(r, "es") or v(r, "en")
        if not n or re.fullmatch(r"Q\d+", n):
            continue
        w = W.setdefault(q, {"q": q, "n": n, "a": set(), "src": ["Wikidata"]})
        for k in ("en", "off"):
            if v(r, k) and v(r, k) != w["n"]:
                w["a"].add(v(r, k))
        for k, kk in (("pais", "p"), ("web", "w"), ("lei", "lei"), ("cik", "cik"), ("off", "o")):
            if v(r, k) and not w.get(kk):
                w[kk] = v(r, k)
        if v(r, "fin"):
            w["fin"] = v(r, "fin")[:10]
        if v(r, "par") and not w.get("par"):
            w["par"] = qid(v(r, "par"))
    for r in al:
        q = qid(v(r, "c"))
        if q in W and len(W[q]["a"]) < 8:
            W[q]["a"].add(v(r, "a"))
    for r in tk:
        q = qid(v(r, "c"))
        if q in W:
            W[q].setdefault("tk", []).append((v(r, "t"), v(r, "exl") or qid(v(r, "ex"))))
    # complemento: muchas compañías no tienen sector en Wikidata (Celltrion, Samsung Biologics…). Se buscan empresas cuya descripción
    # las define como farmacéuticas o biotecnológicas (búsqueda de Wikidata, por clase de empresa) y se comprueba la descripción.
    n0 = len(W)
    try:
        wd_desc(W)
    except Exception as e:  # noqa: BLE001
        print("Wikidata por descripción:", e)
    print("Wikidata por descripción: +", len(W) - n0)
    W["__clases__"] = {"ind": ind, "cls": cls, "biz": BIZ, "desc": DESC_RX.pattern}
    print(f"Wikidata: {len(W) - 1} compañías · {sum(1 for w in W.values() if w.get('tk'))} con ticker · {sum(1 for w in W.values() if w.get('fin'))} extinguidas")
    return W


BIZ = ["Q4830453", "Q6881511", "Q891723", "Q783794", "Q167037", "Q43229", "Q1589009", "Q658255"]  # empresa, compañía, sociedad cotizada, corporación…
DESC_RX = re.compile(r"pharmac|biotech|biotecnol|biopharm|farmac[eé]ut|biofarm|pharmazeut|pharmaceutique|genomics company|drug (company|maker|manufacturer|developer)|vaccine|vacuna|laboratorio farmac|generic drug|medicamento|biolog(ic|ics) (company|manufacturer)|biosimilar|cdmo|contract (development|manufacturing)", re.I)


def wd_api(params):
    return json.loads(get("https://www.wikidata.org/w/api.php?format=json&" + urllib.parse.urlencode(params), UA_WD, timeout=60))


def wd_desc(W):
    found = set()
    for term in ("pharmaceutical", "biopharmaceutical", "biotechnology", "farmacéutica", "biotecnología", "pharmaceutique", "pharmazeutisch", "laboratorio farmacéutico", "generic drugs", "vaccine manufacturer"):
        for c in BIZ[:4]:
            off = 0
            while off < 5000:
                j = wd_api({"action": "query", "list": "search", "srsearch": f"haswbstatement:P31={c} {term}", "srlimit": 500, "sroffset": off, "srnamespace": 0, "srprop": ""})
                R = [x["title"] for x in j.get("query", {}).get("search", [])]
                found.update(q for q in R if q not in W)
                if "continue" not in j or not R:
                    break
                off = j["continue"]["sroffset"]
                time.sleep(0.3)
    print("candidatas por descripción:", len(found))
    wd_entities(sorted(found), W)


def wd_entities(F, W, check_desc=True):
    need, rows = set(), []
    for i in range(0, len(F), 50):
        j = wd_api({"action": "wbgetentities", "ids": "|".join(F[i:i + 50]), "props": "labels|aliases|descriptions|claims", "languages": "es|en"})
        for q, E in (j.get("entities") or {}).items():
            d = " ".join(((E.get("descriptions") or {}).get(l) or {}).get("value", "") for l in ("en", "es"))
            if check_desc and not DESC_RX.search(d):
                continue
            C = E.get("claims") or {}
            val = lambda p: [((x.get("mainsnak") or {}).get("datavalue") or {}).get("value") for x in C.get(p, [])]
            if any(isinstance(x, dict) and x.get("id") == "Q5" for x in val("P31")):
                continue
            lab = ((E.get("labels") or {}).get("es") or (E.get("labels") or {}).get("en") or {}).get("value")
            if not lab:
                continue
            tk = []
            for x in C.get("P414", []):
                if (x.get("qualifiers") or {}).get("P582"):
                    continue
                ex = (((x.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}).get("id")
                t = ((((x.get("qualifiers") or {}).get("P249") or [{}])[0].get("datavalue")) or {}).get("value")
                if ex and t:
                    tk.append((t, ex))
                    need.add(ex)
            pais = (val("P17")[0] or {}).get("id") if val("P17") and isinstance(val("P17")[0], dict) else None
            if pais:
                need.add(pais)
            en = ((E.get("labels") or {}).get("en") or {}).get("value")
            al = {a["value"] for l in ("es", "en") for a in (E.get("aliases") or {}).get(l, [])}
            if en and en != lab:
                al.add(en)
            off = val("P1448")
            fin = val("P576")
            pv = [x.get("id") for x in val("P749") if isinstance(x, dict)]
            rows.append((q, {"q": q, "n": lab, "a": set(list(al)[:8]), "src": ["Wikidata"], "_tk": tk, "_p": pais, "w": (val("P856") or [None])[0], "lei": (val("P1278") or [None])[0],
                             "cik": (val("P5531") or [None])[0], "par": pv[0] if pv else None, "o": off[0].get("text") if off and isinstance(off[0], dict) else None, "fin": fin[0]["time"][1:11] if fin and isinstance(fin[0], dict) and fin[0].get("time") else None}))
        time.sleep(0.3)
    lab = {}
    N = sorted(need)
    for i in range(0, len(N), 50):
        j = wd_api({"action": "wbgetentities", "ids": "|".join(N[i:i + 50]), "props": "labels", "languages": "es|en"})
        for q, E in (j.get("entities") or {}).items():
            L = E.get("labels") or {}
            lab[q] = {"es": (L.get("es") or {}).get("value"), "en": (L.get("en") or {}).get("value")}
    for q, w in rows:
        w["p"] = (lab.get(w.pop("_p")) or {}).get("es") if w.get("_p") else w.pop("_p", None)
        w["tk"] = [(t, (lab.get(ex) or {}).get("en") or ex) for t, ex in w.pop("_tk")]
        W[q] = {k: v for k, v in w.items() if v is not None}


EXSUF = [(r"nasdaq(?! (copenhagen|stockholm|helsinki|iceland|riga|tallinn|vilnius))|new york stock exchange|nyse|otc|american stock exchange", ""),
         (r"london stock exchange", ".L"), (r"euronext paris|paris bourse", ".PA"), (r"frankfurt|xetra|deutsche b", ".DE"), (r"six swiss|swiss exchange", ".SW"),
         (r"tokyo stock exchange|japan exchange", ".T"), (r"hong kong", ".HK"), (r"national stock exchange of india", ".NS"), (r"bombay|bse limited", ".BO"),
         (r"shanghai", ".SS"), (r"shenzhen", ".SZ"), (r"kosdaq", ".KQ"), (r"korean? (stock )?exchange|korea stock|\bkrx\b", ".KS"), (r"toronto", ".TO"), (r"tsx venture", ".V"),
         (r"australian securities", ".AX"), (r"copenhagen", ".CO"), (r"stockholm", ".ST"), (r"oslo", ".OL"), (r"helsinki", ".HE"), (r"borsa italiana|italian stock|milan", ".MI"),
         (r"madrid|bolsas y mercados", ".MC"), (r"euronext amsterdam", ".AS"), (r"euronext brussels", ".BR"), (r"tel aviv", ".TA"), (r"taiwan stock", ".TW"),
         (r"taipei exchange", ".TWO"), (r"singapore", ".SI"), (r"warsaw", ".WA"), (r"vienna", ".VI"), (r"euronext lisbon", ".LS"), (r"euronext dublin|irish stock", ".IR"),
         (r"johannesburg", ".JO"), (r"b3|bm&f|bovespa|são paulo", ".SA"), (r"mexican stock|bolsa mexicana", ".MX"), (r"saudi|tadawul", ".SR"), (r"istanbul|borsa istanbul", ".IS"),
         (r"new zealand", ".NZ"), (r"bursa malaysia", ".KL"), (r"stock exchange of thailand", ".BK"), (r"indonesia stock", ".JK"), (r"philippine stock", ".PS"),
         (r"euronext oslo", ".OL"), (r"athens", ".AT"), (r"budapest", ".BD"), (r"prague", ".PR"), (r"iceland", ".IC")]
EXSUF_RAW = list(EXSUF)
EXSUF = [(re.compile(a, re.I), b) for a, b in EXSUF]


def ysym(t, ex):
    t = str(t or "").strip().upper()
    if not t or len(t) > 15:
        return None
    t = re.sub(r"^(NASDAQ|NYSE|LSE|TYO|HKEX|SEHK|SIX|EPA|ETR|FRA|NSE|BSE|SSE|SZSE|KRX|TSX|ASX)\s*[:：]\s*", "", t)
    for rx, suf in EXSUF:
        if rx.search(ex or ""):
            if suf == ".HK":
                t = t.lstrip("0").zfill(4)
            if suf == "" and "." in t:
                t = t.replace(".", "-")
            return t + suf
    return None


# ---------- 2. SEC EDGAR ----------
def sec():
    tk = json.loads(get("https://www.sec.gov/files/company_tickers_exchange.json", UA_SEC))
    F = tk["fields"]
    T = {}
    for row in tk["data"]:
        r = dict(zip(F, row))
        T.setdefault(int(r["cik"]), []).append(r)
    ciks = {}
    for sic in (2833, 2834, 2835, 2836, 8731):
        start = 0
        while True:
            u = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&SIC={sic}&type=&dateb=&owner=include&count=100&start={start}&output=atom"
            try:
                x = ET.fromstring(get(u, UA_SEC, "application/atom+xml,*/*"))
            except Exception as e:  # noqa: BLE001
                print("SEC SIC", sic, start, e)
                break
            ns = {"a": "http://www.w3.org/2005/Atom"}
            E = x.findall("a:entry", ns)
            for e in E:
                ci = e.find(".//a:cik", ns)
                if ci is not None and ci.text:
                    ciks[int(ci.text)] = sic
            if len(E) < 100 or start > 6000:
                break
            start += 100
            time.sleep(0.15)
    S = {}
    for cik, sic in ciks.items():
        for r in T.get(cik, []):
            S.setdefault(cik, {"cik": str(cik), "n": r["name"], "sic": sic, "tk": []})["tk"].append((r["ticker"], r["exchange"]))
    print(f"SEC: {len(ciks)} registradas con SIC farmacéutico/biotecnológico · {len(S)} con ticker")
    return S


# ---------- 4. Yahoo ----------
def spark(syms):
    out = {}
    syms = sorted(set(s for s in syms if s))
    for i in range(0, len(syms), 20):
        part = syms[i:i + 20]
        for host in ("query1", "query2"):
            try:
                j = json.loads(get(f"https://{host}.finance.yahoo.com/v8/finance/spark?symbols={urllib.parse.quote(','.join(part))}&range=1mo&interval=1d", timeout=40, tries=2))
                for s, r in (j or {}).items():
                    try:
                        cl = [round(x, 4) for x in (r.get("close") or []) if x is not None]
                        if not cl:
                            continue
                        out[s] = {"s": cl[-23:], "px": cl[-1], "prev": r.get("chartPreviousClose"), "c": r.get("dataGranularity") and None}
                    except Exception:  # noqa: BLE001
                        pass
                break
            except Exception as e:  # noqa: BLE001
                if host == "query2":
                    print("spark", part[0], e)
        time.sleep(0.6)
    return out


UA_YF = "Mozilla/5.0 (pharma-debrief; +https://mbaosgc-pharma.github.io/pharma-debrief/)"  # el mismo que usa tools/companias.py: con UA de navegador sin cookies Yahoo responde 429
ERRS = {}


def chart_meta(s):
    for host in ("query1", "query2"):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://{host}.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=1mo&interval=1d", headers={"User-Agent": UA_YF}), timeout=20) as x:
                j = json.loads(x.read())
            r = j["chart"]["result"][0]
            cl = [round(x, 4) for x in r["indicators"]["quote"][0]["close"] if x is not None]
            m = r["meta"]
            return {"s": cl[-23:], "px": m.get("regularMarketPrice") or (cl[-1] if cl else None), "prev": m.get("chartPreviousClose"), "c": m.get("currency"),
                    "x": m.get("fullExchangeName") or m.get("exchangeName"), "nm": m.get("longName") or m.get("shortName")}
        except urllib.error.HTTPError as e:
            ERRS[e.code] = ERRS.get(e.code, 0) + 1
            if e.code == 404:
                return None
            time.sleep(1.5)
        except Exception as e:  # noqa: BLE001
            ERRS[type(e).__name__] = ERRS.get(type(e).__name__, 0) + 1
            time.sleep(0.8)
    return None


CURSUF = {"": "USD", ".L": "GBp", ".PA": "EUR", ".DE": "EUR", ".SW": "CHF", ".T": "JPY", ".HK": "HKD", ".NS": "INR", ".BO": "INR", ".SS": "CNY", ".SZ": "CNY",
          ".KS": "KRW", ".KQ": "KRW", ".TO": "CAD", ".V": "CAD", ".AX": "AUD", ".CO": "DKK", ".ST": "SEK", ".OL": "NOK", ".HE": "EUR", ".MI": "EUR", ".MC": "EUR",
          ".AS": "EUR", ".BR": "EUR", ".TA": "ILA", ".TW": "TWD", ".TWO": "TWD", ".SI": "SGD", ".WA": "PLN", ".VI": "EUR", ".LS": "EUR", ".IR": "EUR", ".JO": "ZAc",
          ".SA": "BRL", ".MX": "MXN", ".SR": "SAR", ".IS": "TRY", ".NZ": "NZD", ".KL": "MYR", ".BK": "THB", ".JK": "IDR", ".PS": "PHP", ".AT": "EUR", ".BD": "HUF", ".PR": "CZK", ".IC": "ISK"}


def cur_of(s):
    m = re.search(r"\.[A-Z]{1,3}$", s or "")
    return CURSUF.get(m.group(0) if m else "", None)


def caps():
    try:
        txt = get("https://companiesmarketcap.com/?download=csv", timeout=60).decode("utf-8", "replace")
        R = {}
        for r in csv.DictReader(io.StringIO(txt)):
            t = (r.get("Symbol") or "").strip().upper()
            try:
                R[t] = round(float(r.get("marketcap") or 0) / 1e6)
            except ValueError:
                pass
        print("companiesmarketcap:", len(R))
        return R
    except Exception as e:  # noqa: BLE001
        print("companiesmarketcap:", e)
        return {}


def main():
    solo_altas = "--solo-altas" in sys.argv
    prev = load("universo.json", {"companias": []})
    prevb = load("universo_bolsa.json", {"cotizaciones": {}})
    altas = load("altas.json", {"altas": []}).get("altas", [])
    if solo_altas:
        U = {c["id"]: c for c in prev.get("companias", [])}
        CLASES = prev.get("clases", {})
    else:
        W, S = wikidata(), sec()
        CLASES = W.pop("__clases__")
        U = {}
        bycik, bytk, cands = {}, {}, {}

        class BySlug(dict):  # el mejor candidato por nombre normalizado: cotizada, nombre propio antes que alias, sin paréntesis, más corto
            def _best(self, k):
                L = cands.get(k) or []
                L = [x for x in L if x[1] in U]
                if not L:
                    return None
                return min(L, key=lambda x: (0 if U[x[1]].get("t") else 1, x[0], 1 if "(" in U[x[1]]["n"] else 0, len(U[x[1]]["n"])))[1]
            def get(self, k, d=None):
                return self._best(k) or d
            def __contains__(self, k):
                return self._best(k) is not None
            def __getitem__(self, k):
                v = self._best(k)
                if v is None:
                    raise KeyError(k)
                return v
            def setdefault(self, k, v, alias=0):
                cands.setdefault(k, []).append((alias, v))
                return v
        byslug = BySlug()

        def put(r):
            U[r["id"]] = r
            if r.get("cik"):
                bycik[str(int(r["cik"]))] = r["id"]
            if r.get("t"):
                bytk[r["t"]] = r["id"]
            byslug.setdefault(slug(r["n"]), r["id"], 0)
            for al in (r.get("a") or []):
                k = slug(al)
                if len(k) > 4:
                    byslug.setdefault(k, r["id"], 1)

        for q, w in W.items():
            T = [ysym(t, ex) for t, ex in w.get("tk", [])]
            T = [t for t in T if t]
            us = [t for t in T if "." not in t or "-" in t]
            r = {"id": "wd:" + q, "q": q, "n": w["n"], "a": sorted(a for a in w["a"] if a and slug(a) != slug(w["n"]))[:8], "p": w.get("p"), "w": w.get("w"), "lei": w.get("lei"),
                 "cik": w.get("cik"), "o": w.get("o"), "par": ("wd:" + w["par"]) if w.get("par") else None, "t": (us or T or [None])[0], "tt": T[:4], "x": None, "fin": w.get("fin"), "src": ["Wikidata"]}
            put(r)
        for cik, s in S.items():
            T = [(t.replace(".", "-"), ex) for t, ex in s["tk"]]
            main_t = sorted(T, key=lambda x: (x[1] == "OTC", len(x[0])))[0]
            hit = bycik.get(str(cik)) or next((bytk[t] for t, _ in T if t in bytk), None) or byslug.get(slug(s["n"]))  # p. ej. ADR OTC de Ipsen (IPSEY) → Ipsen
            if hit:
                r = U[hit]
                r["cik"] = r.get("cik") or str(cik)
                r["tt"] = list(dict.fromkeys(list(r.get("tt") or []) + [t for t, _ in T]))[:6]
                r["t"] = r.get("t") or main_t[0]
                r["x"] = r.get("x") or main_t[1]
                if "SEC EDGAR" not in r["src"]:
                    r["src"].append("SEC EDGAR")
                continue
            n = s["n"].title() if s["n"].isupper() else s["n"]
            put({"id": f"sec:{cik}", "n": n, "a": [], "cik": str(cik), "t": main_t[0], "tt": [t for t, _ in T][:4], "x": main_t[1], "p": "Estados Unidos" if main_t[1] != "OTC" else None, "src": ["SEC EDGAR"]})
        for k, c in load("companias.json", {"companias": {}}).get("companias", {}).items():
            t = c.get("ticker")
            hit = (bytk.get(t) if t else None) or byslug.get(slug(c["nombre"]))
            if hit:
                r = U[hit]
                r["co"] = k
                r["t"] = t or r.get("t")
                if c.get("bolsa"):
                    r["x"] = c["bolsa"]
                if c["nombre"] != r["n"]:  # el nombre que usa la app (M&A, Mercados) manda; el de la fuente queda como alias
                    r["a"] = list(dict.fromkeys([r["n"]] + list(r.get("a") or [])))
                    r["n"] = c["nombre"]
                if "Pharma Debrief" not in r["src"]:
                    r["src"].append("Pharma Debrief")
            else:
                put({"id": "co:" + k, "n": c["nombre"], "a": [], "t": t, "x": c.get("bolsa"), "co": k, "cotiza": c.get("cotiza"), "src": ["Pharma Debrief"]})
        # titulares de autorizaciones de medicamentos innovadores (FDA y EMA): compañías farmacéuticas por definición, también privadas
        n_mah = 0
        for pr in load("patentcliff.json", {"productos": []}).get("productos", []):
            for c in re.split(r"\s*[;/]\s*", pr.get("co") or ""):
                c = c.strip()
                if len(c) < 3:
                    continue
                k = slug(c)
                if k and k not in byslug:  # filial o razón social de una compañía ya presente (p. ej. «Hikma International Pharmaceuticals LLC»)
                    par = next((byslug[k[:j]] for j in range(len(k) - 1, 4, -1) if k[:j] in byslug), None)
                    if par:
                        U[par]["a"] = list(dict.fromkeys(list(U[par].get("a") or []) + [c]))[:12]
                        if "FDA/EMA" not in U[par]["src"]:
                            U[par]["src"].append("FDA/EMA")
                        continue
                if not k or k in byslug:
                    hit = byslug.get(k)
                    if hit and "FDA/EMA" not in U[hit]["src"]:
                        U[hit]["src"].append("FDA/EMA")
                    continue
                put({"id": "mah:" + k, "n": c, "a": [], "src": ["FDA/EMA"], "mah": 1})
                n_mah += 1
        print("titulares FDA/EMA nuevos:", n_mah)
    # filiales y marcas: se integran en su matriz (una sola compañía por grupo). Matriz: Wikidata P749; «X dba Matriz…»; o un nombre
    # que contiene, como palabra propia, el nombre de otra compañía del universo («Sanofi Medley», «Lundbeck Latvia», «Berlin-Chemie Menarini»).
    # Las filiales que cotizan por su cuenta (Chugai, Hanmi…) se mantienen aparte porque tienen su propia cotización.
    if not solo_altas:
        GEN = {"pharma", "pharmaceutical", "pharmaceuticals", "grupo", "group", "groupe", "laboratorios", "laboratories", "laboratoires", "international", "global",
               "health", "healthcare", "medical", "biotech", "sciences", "science", "therapeutics", "chemie", "chemical", "berlin", "consumer", "products", "industries",
               "holding", "holdings", "corporation", "company", "limited", "biologics", "biosciences", "farmaceutica", "farmaceutico", "pharmaceutique", "generics",
               "medicines", "research", "services", "technologies", "technology", "genomics", "diagnostics", "biopharma", "biotherapeutics", "solutions", "systems",
               "partners", "ventures", "capital", "innovations", "bioscience", "therapeutic", "farmaceuticos", "farmaceuticas", "laboratorio", "laboratoire", "labs", "care", "life", "gene", "cell", "cure", "farma", "bios", "chem", "corp", "group", "instituto", "institute", "institut", "alfa", "beta", "omega", "delta", "sigma", "america", "europe", "china", "japan", "india", "latvia", "lietuva", "eesti", "polska", "france", "deutschland",
               "italia", "espana", "iberia", "nordic", "korea", "canada", "brasil", "mexico", "united", "national", "general", "first", "north", "south", "pacific", "asia"}
        AMBIG = {"merck"}
        EQUIV = {"Hoffmann-La Roche": "Roche", "Hoffman-La Roche": "Roche", "F. Hoffmann-La Roche": "Roche", "Glaxo Wellcome": "GSK", "GlaxoSmithKline": "GSK",
                 "Bristol Myers Squibb": "Bristol-Myers Squibb", "Novo Nordisk A/S": "Novo Nordisk", "MSD": "Merck & Co.", "Merck Sharp & Dohme": "Merck & Co."}
        base = {}
        better = lambda i, j: (bool(U[i].get("t")), -len(U[i]["n"])) > (bool(U[j].get("t")), -len(U[j]["n"]))
        for i, r in U.items():  # posibles matrices: por nombre y, si cotiza, también por sus nombres alternativos («Roche»)
            if r.get("fin"):
                continue
            for j, k in enumerate([slug(r["n"])] + ([slug(a) for a in (r.get("a") or [])] if r.get("t") else [])):
                if (len(k) >= 5 or (j == 0 and len(k) == 4)) and k not in GEN and (k not in base or better(i, base[k])):
                    base[k] = i
        EXACT3 = {slug(r["n"]): i for i, r in U.items() if r.get("t") and len(slug(r["n"])) == 3}  # GSK, UCB…
        for k, v in EQUIV.items():  # nombres históricos o de razón social que las fuentes no enlazan (Hoffmann-La Roche → Roche)
            tgt = next((i for i, r in U.items() if r.get("t") and slug(r["n"]) == slug(v)), None)
            if tgt:
                base[slug(k)] = tgt
        par = {}
        for i, r in U.items():
            if r.get("t"):
                continue
            p0 = r.get("par") if r.get("par") in U and r.get("par") != i else None
            if not p0:
                m = re.search(r"\bd/?b/?a\b\s+(.+)$", r["n"], re.I) or re.search(r"\b(?:wholly[- ]owned\s+)?sub(?:sidiary)?\s+of\s+(.+?)(?:\s+inc\.?)?$", r["n"], re.I) or re.search(r"\ba\s+(.+?)\s+company$", r["n"], re.I)
                ws = [re.sub(r"[^a-z0-9]", "", w) for w in re.split(r"[\s\-/,()]+", fold(r["n"]))]
                ws = [w for w in ws if w]
                while ws and (ws[0] in GEN or len(ws[0]) < 2):  # «Grupo Chiesi», «Laboratorios Farmacéuticos Rovi», «A. Menarini»
                    ws = ws[1:]
                # solo el comienzo del nombre (la marca): «Gedeon Richter (China)», «Lundbeck Latvia»; nunca una palabra cualquiera del medio
                toks = ([slug(m.group(1))] if m else []) + ([ws[0] + ws[1]] if len(ws) > 1 else []) + ws[:1]
                own = slug(r["n"])
                if base.get(own) not in (None, i) and own not in AMBIG:  # mismo nombre normalizado: es la misma compañía
                    toks = [own] + toks  # mismo nombre que una cotizada: es la misma compañía
                for t in toks:
                    if len(t) < 3 or t in GEN or t in AMBIG or (t == own and base.get(t) == i):
                        continue
                    hit = base.get(t) or (EXACT3.get(t) if len(t) == 3 else None)
                    if hit and len(t) <= 4 and slug(U[hit]["n"]) != t:
                        continue  # nombres cortos solo hacia la compañía que se llama exactamente así (Teva, KRKA, GSK)
                    if hit and hit != i:
                        p0 = hit
                        break
            if p0:
                par[i] = p0
        def top(i, seen=()):  # matriz última (Genzyme → Sanofi aunque haya niveles intermedios)
            j = par.get(i)
            return top(j, seen + (i,)) if j and j not in seen and j in par else (j or i)
        nf = 0
        for i in list(par):
            P = top(i)
            if P == i or P not in U or i not in U:
                continue
            r, pr = U.pop(i), U[P]
            pr.setdefault("fil", []).append(r["n"])
            pr.setdefault("filr", []).append({k: r[k] for k in ("id", "n", "p", "w", "q", "lei", "cik", "fin", "o") if r.get(k)})  # ficha propia de la filial
            pr["filr"] += r.get("filr", [])
            pr.setdefault("mids", []).append(i)
            pr["mids"] += [m for m in r.get("mids", [])]
            pr["fil"] += r.get("fil", [])
            for k in ("src",):
                pr[k] = list(dict.fromkeys(list(pr.get(k) or []) + list(r.get(k) or [])))
            nf += 1
        for r in U.values():
            r.pop("par", None) if r.get("par") not in U else None
            if r.get("fil"):
                r["fil"] = sorted(set(r["fil"]))
                r["mids"] = sorted(set(r["mids"]))
                seen = set()
                r["filr"] = sorted([x for x in r.get("filr", []) if not (x["id"] in seen or seen.add(x["id"]))], key=lambda x: x["n"].lower())
        print("filiales integradas en su matriz:", nf)
    # altas de usuarios (búsqueda dinámica)
    for a in altas:
        i = a.get("id")
        if not i:
            continue
        if i in U:
            continue
        U[i] = {"id": i, "q": a.get("q"), "n": a.get("n"), "a": a.get("a") or [], "t": a.get("t"), "x": a.get("x"), "p": a.get("p"), "w": a.get("w"), "lei": a.get("lei"), "src": ["Alta desde la búsqueda", a.get("fuente") or ""]}
    # cotizaciones
    B = dict(prevb.get("cotizaciones", {}))
    syms = {r["t"]: i for i, r in U.items() if r.get("t") and not r.get("fin")}
    todo = list(syms) if not solo_altas else [r["t"] for i, r in U.items() if r.get("t") and i not in B]
    print("tickers a cotizar:", len(todo))
    cap = caps() if not solo_altas else {}
    fecha = NOW.date().isoformat()
    # orden: fichas propias, cotizadas en EE. UU., resto; presupuesto de tiempo para no pasar de la hora del workflow
    pri = lambda t: (0 if U[syms[t]].get("co") else 1 if "." not in t else 2, t)
    todo = sorted({t for t in todo if t in syms}, key=pri)
    import concurrent.futures as cf
    t0, BUDGET, got, fail = time.time(), (25 * 60 if not solo_altas else 8 * 60), 0, 0

    def one(sym):
        if time.time() - t0 > BUDGET:
            return sym, "tiempo"
        return sym, chart_meta(sym)

    with cf.ThreadPoolExecutor(5) as ex:
        for sym, q in ex.map(one, todo):
            i = syms.get(sym)
            if not i or q == "tiempo":
                continue
            if not q or q.get("px") is None:
                fail += 1
                if i not in B:
                    U[i]["sd"] = 1  # sin datos bursátiles en Yahoo para ese ticker
                continue
            got += 1
            U[i].pop("sd", None)
            pr = q["s"][-2] if len(q.get("s") or []) > 1 else None  # cierre anterior (chartPreviousClose es el previo al mes, no al día)
            old = B.get(i, {})
            B[i] = {"t": sym, "px": q["px"], "v": round((q["px"] / pr - 1) * 100, 2) if pr else None, "s": q.get("s") or [], "c": q.get("c") or old.get("c") or cur_of(sym),
                    "x": q.get("x") or old.get("x") or U[i].get("x"), "cap": cap.get(sym) or old.get("cap"), "f": fecha}
            if B[i]["x"] and not U[i].get("x"):
                U[i]["x"] = B[i]["x"]
    print("errores Yahoo:", ERRS)
    print(f"cotizaciones: {got} actualizadas · {fail} sin datos · {len(todo) - got - fail} pendientes por tiempo (se conservan las anteriores)")
    L = sorted(U.values(), key=lambda r: (0 if r["id"] in B else 1, fold(r["n"])))
    out = []
    for r in L:
        r = {k: v for k, v in r.items() if v not in (None, [], "", set())}
        if isinstance(r.get("a"), set):
            r["a"] = sorted(r["a"])
        r["src"] = [x for x in r.get("src", []) if x]
        out.append(r)
    res = {"actualizado": NOW.isoformat(timespec="minutes"), "total": len(out), "cotizadas": sum(1 for r in out if r.get("t")), "con_cotizacion": len(B),
           "privadas_o_sin_ticker": sum(1 for r in out if not r.get("t")), "extinguidas": sum(1 for r in out if r.get("fin")),
           "fuentes": {"Wikidata": "Compañías con sector farmacéutico o biotecnológico (cotizadas y privadas, todo el mundo)", "SEC EDGAR": "Registradas con SIC 2833-2836 y 8731 con ticker",
                       "Pharma Debrief": "Fichas existentes (operaciones, watchlist y blockbusters)", "FDA/EMA": "Titulares de autorizaciones de medicamentos innovadores (Drugs@FDA, Purple Book y EPAR)", "Yahoo Finance": "Cotización del último mes, con retraso", "companiesmarketcap.com": "Capitalización en dólares"},
           "clases": CLASES, "sufijos": EXSUF_RAW, "companias": out}
    (D / "universo.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (D / "universo_bolsa.json").write_text(json.dumps({"actualizado": res["actualizado"], "cotizaciones": B}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"universo: {res['total']} compañías · {res['cotizadas']} con ticker · {res['con_cotizacion']} con cotización · {res['privadas_o_sin_ticker']} sin ticker · {res['extinguidas']} extinguidas")
    print("tamaño:", (D / "universo.json").stat().st_size, (D / "universo_bolsa.json").stat().st_size)


if __name__ == "__main__":
    if "--prueba-ids" in sys.argv:
        W = {}
        wd_entities(sys.argv[sys.argv.index("--prueba-ids") + 1].split(","), W, check_desc=False)
        for q, w in W.items():
            print(q, w.get("n"), w.get("tk"), [ysym(t, ex) for t, ex in w.get("tk", [])])
    else:
        main()
