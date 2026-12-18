import json, urllib.request, urllib.parse, sys
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
def get(u, h=None, data=None):
    r = urllib.request.Request(u, headers=dict({"User-Agent": UA, "Accept": "application/json,*/*"}, **(h or {})), data=data)
    with urllib.request.urlopen(r, timeout=150) as x:
        return x.status, dict(x.headers), x.read()
def t(name, f):
    try:
        print("==", name); f()
    except Exception as e:
        print("   ERROR", type(e).__name__, str(e)[:200])
NH = {"Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9", "Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}
def nasdaq():
    st, h, b = get("https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&offset=0&sector=health_care&download=true", NH)
    j = json.loads(b); rows = j["data"]["rows"]; print("   filas", len(rows), list(rows[0].keys()))
    import collections
    hc = [r for r in rows if r.get("sector") == "Health Care"]
    print("   health care", len(hc)); print("  ", collections.Counter(r["industry"] for r in hc).most_common(25))
    print("   ejemplo", hc[0])
def wd():
    q = """SELECT (COUNT(DISTINCT ?c) AS ?n) (COUNT(DISTINCT ?t) AS ?nt) WHERE { VALUES ?ind { wd:Q507443 wd:Q2088357 wd:Q16917 wd:Q7108 wd:Q1347290 wd:Q4382945 }
      { ?c wdt:P452 ?ind } UNION { ?c wdt:P31/wdt:P279* wd:Q507443 } UNION { ?c wdt:P31 wd:Q2088357 }
      OPTIONAL { ?c p:P414 ?s . ?s pq:P249 ?t } }"""
    st, h, b = get("https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(q), {"User-Agent": "PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; contacto@pharma-debrief.app)", "Accept": "application/sparql-results+json"})
    print("  ", json.loads(b)["results"]["bindings"])
def wdcors():
    st, h, b = get("https://www.wikidata.org/w/api.php?action=wbsearchentities&search=Hikma&language=es&uselang=es&type=item&limit=5&format=json&origin=*", {"User-Agent": "PharmaDebrief/1.0 (https://mbaosgc-pharma.github.io/pharma-debrief/; contacto@pharma-debrief.app)", "Origin": "https://mbaosgc-pharma.github.io"})
    print("   ACAO", h.get("Access-Control-Allow-Origin") or h.get("access-control-allow-origin")); print("  ", b[:300])
def yahoo():
    st, h, b = get("https://query2.finance.yahoo.com/v1/finance/search?q=hikma&quotesCount=6&newsCount=0", {"Origin": "https://mbaosgc-pharma.github.io"})
    print("   ACAO", h.get("Access-Control-Allow-Origin")); print("  ", b[:600])
    st, h, b = get("https://query1.finance.yahoo.com/v8/finance/chart/HIK.L?range=1mo&interval=1d", {"Origin": "https://mbaosgc-pharma.github.io"})
    print("   chart ACAO", h.get("Access-Control-Allow-Origin")); print("  ", b[:300])
def stooq():
    st, h, b = get("https://stooq.com/q/l/?s=hik.uk&f=sd2t2ohlcv&h&e=csv"); print("  ", b[:300])
def gleif():
    st, h, b = get("https://api.gleif.org/api/v1/fuzzycompletions?field=entity.legalName&q=hikma", {"Origin": "https://mbaosgc-pharma.github.io"})
    print("   ACAO", h.get("Access-Control-Allow-Origin") or h.get("access-control-allow-origin")); print("  ", b[:300])
def sec():
    st, h, b = get("https://www.sec.gov/files/company_tickers.json", {"User-Agent": "pharma-debrief contacto@example.com"}); print("   sec", len(json.loads(b)))
def apps():
    u = json.load(open("data/registro.json"))["url"]
    st, h, b = get(u + "?tipo=version"); print("  ", st, b[:200])
for n, f in [("nasdaq", nasdaq), ("wikidata", wd), ("wd cors", wdcors)]:
    t(n, f)

def secsic():
    st, h, b = get("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&SIC=2834&type=10-K&dateb=&owner=include&count=100&output=atom", {"User-Agent": "Pharma Debrief contacto@pharma-debrief.app", "Accept": "application/atom+xml,*/*"})
    print("  ", st, len(b), b[:900])
t("sec sic", secsic)
