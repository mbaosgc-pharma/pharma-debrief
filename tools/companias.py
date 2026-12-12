#!/usr/bin/env python3
"""Fichas de compañía: cotización y capitalización (Yahoo Finance) y cartera en desarrollo (ClinicalTrials.gov).

Compañías: las de data/acuerdos.json (comprador y objetivo), data/watchlist.json y data/blockbusters.json.
Datos de cada una en data/companias_cfg.json (ticker de Yahoo y nombres de patrocinador en ClinicalTrials.gov).

Cartera en desarrollo: ensayos intervencionales de fase 1 a 3 activos (reclutando, activos o por empezar) en los que la
compañía es el patrocinador principal. Cada molécula queda en su fase más avanzada. Se descartan placebos y comparadores
(medicamentos aprobados de otras compañías, según data/patentcliff.json); los aprobados de la propia compañía se cuentan
aparte como ensayos de nuevas indicaciones.

Salida: data/companias.json
"""
import datetime, http.cookiejar, json, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CJ = http.cookiejar.CookieJar()
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CJ))


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/plain,*/*"})
    with OP.open(req, timeout=timeout) as r:
        return r.read()


def load(rel, default):
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except Exception:
        return default


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


SUF = r"\b(therapeutics|sciences?|life|pharmaceuticals?|pharma|biosciences?|biotechnology|biologics|biopharmaceuticals?|biopharma|medicines|holdings|group|inc|plc|ltd|llc|co|corp|corporation|sa|ag|se|nv|kgaa|a/s|ab|s\.?p\.?a)\b\.?"


def slug(name):
    s = fold(re.sub(r"\s*\(.*?\)", "", str(name or "")))
    s2 = re.sub(SUF, " ", s.replace("merck kgaa", "merckkgaa"))
    s2 = re.sub(r"[^a-z0-9]", "", s2)
    return s2 or re.sub(r"[^a-z0-9]", "", s)


def universe():
    U = {}
    def add(n):
        n = re.sub(r"\s*\(.*?\)", "", str(n or "")).strip()
        if not n or re.search(r"\by\b|consorcio", n):
            return
        U.setdefault(slug(n), n)
    for a in load("data/acuerdos.json", {}).get("acuerdos", []):
        add(a.get("comprador"))
        add(a.get("objetivo"))
    wl = load("data/watchlist.json", {})
    for g in ("pharma", "biotech", "radar"):
        for r in wl.get(g, []):
            add(r.get("nombre"))
    for p in load("data/blockbusters.json", {}).get("productos", []):
        for c in re.split(r"\s*;\s*", p.get("company") or ""):
            add(c)
    return U


# ---------- Yahoo Finance ----------
def yahoo_crumb():
    for u in ("https://fc.yahoo.com", "https://finance.yahoo.com/quote/AAPL"):
        try:
            get(u, 15)
        except Exception:
            pass
    for host in ("query1", "query2"):
        try:
            c = get(f"https://{host}.finance.yahoo.com/v1/test/getcrumb", 15).decode().strip()
            if c and "<" not in c:
                return c
        except Exception as e:
            print("crumb", host, e)
    return None


def yahoo_quotes(tickers, crumb):
    out = {}
    if not crumb:
        return out
    T = sorted(set(tickers))
    for i in range(0, len(T), 40):
        q = ",".join(T[i:i + 40])
        for host in ("query1", "query2"):
            try:
                j = json.loads(get(f"https://{host}.finance.yahoo.com/v7/finance/quote?symbols={urllib.parse.quote(q)}&crumb={urllib.parse.quote(crumb)}"))
                for r in j["quoteResponse"]["result"]:
                    out[r["symbol"]] = r
                break
            except Exception as e:
                print("quote", host, e)
        time.sleep(1)
    return out


UA2 = {"User-Agent": "Mozilla/5.0 (pharma-debrief; +https://mbaosgc-pharma.github.io/pharma-debrief/)"}


def get_plain(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA2), timeout=timeout) as r:
        return r.read()


def cmc_caps():
    """Capitalización en dólares de companiesmarketcap.com (CSV público), por ticker y por nombre."""
    for u in ("https://companiesmarketcap.com/?download=csv", "https://companiesmarketcap.com/healthcare/largest-healthcare-companies-by-market-cap/?download=csv"):
        for hdr in (UA2, {"User-Agent": UA}):
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers=hdr), timeout=40) as r:
                    txt = r.read().decode("utf-8", "replace")
                import csv, io
                rows = list(csv.DictReader(io.StringIO(txt)))
                if rows:
                    print("companiesmarketcap:", len(rows), "filas;", list(rows[0].keys()))
                    return rows
            except Exception as e:
                print("companiesmarketcap", u[:60], e)
    return []


def yahoo_chart(t):
    for host in ("query1", "query2", "query1"):
        try:
            j = json.loads(get_plain(f"https://{host}.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(t)}?range=1mo&interval=1d"))
            r = j["chart"]["result"][0]
            c = [x for x in r["indicators"]["quote"][0]["close"] if x is not None]
            return r["meta"], c
        except Exception:
            time.sleep(1.5)
    return None, []


def fx_usd(cur, Q):
    cur = (cur or "USD")
    if cur == "USD":
        return 1.0
    base = "GBP" if cur in ("GBp", "GBX") else cur
    r = Q.get(f"{base}USD=X") or {}
    v = r.get("regularMarketPrice")
    return v


# ---------- ClinicalTrials.gov ----------
CT = "https://clinicaltrials.gov/api/v2/studies"
STOP = re.compile(r"placebo|vehicle|saline|standard of care|soc\b|best supportive|investigator'?s? choice|chemotherapy|physician'?s choice|"
                  r"background therapy|control|sham|usual care|no intervention|matching|dummy|diluent|^sodium chloride|cisplatin|carboplatin|"
                  r"paclitaxel|docetaxel|gemcitabine|pemetrexed|capecitabine|oxaliplatin|fluorouracil|5-fu|irinotecan|cyclophosphamide|doxorubicin|"
                  r"etoposide|dexamethasone|prednis|methotrexate|metformin|rituximab|leucovorin|bendamustine|fludarabine|cytarabine|azacitidine|"
                  r"lenalidomide|pomalidomide|bortezomib|letrozole|anastrozole|fulvestrant|tamoxifen|exemestane|insulin glargine|aspirin|"
                  r"radiation|radiotherapy|surgery|vaccine adjuvant|midazolam|itraconazole|rifampin|caffeine|omeprazole|warfarin|digoxin|"
                  r"rosuvastatin|atorvastatin|ethinyl|levonorgestrel|moxifloxacin|probe|cocktail|rescue|hormone therapy|androgen deprivation|\badt\b|\bardt\b|"
                  r"contrast|cryoprecipitate|\bffp\b|plasma\b|albumin|acetazolamide|nicotine|lhrh agonist|gnrh agonist|^vaccine$|antiemetic|premedication|"
                  r"antihistamine|paracetamol|acetaminophen|ondansetron|^ert$|enzyme replacement", re.I)
PH = {"EARLY_PHASE1": 1, "PHASE1": 1, "PHASE2": 2, "PHASE3": 3}
MOL = lambda s: re.sub(r"\s+", " ", re.sub(r"\b(injection|tablets?|capsules?|oral|subcutaneous|intravenous|iv|sc|solution|infusion|\d+(\.\d+)?\s?(mg|mcg|µg|ml|g)(/kg)?)\b", "", s, flags=re.I)).strip(" -,;")


def ct_company(names, approved_own, approved_other):
    studies = {}
    for n in names:
        tok = None
        params = {"query.lead": n, "filter.overallStatus": "RECRUITING,ACTIVE_NOT_RECRUITING,NOT_YET_RECRUITING,ENROLLING_BY_INVITATION",
                  "fields": "NCTId,Phase,InterventionName,InterventionType,Condition,LeadSponsorName", "pageSize": 1000, "format": "json"}
        core = [w for w in fold(n).replace(",", " ").split() if len(w) > 2][:1]
        for _ in range(4):
            p = dict(params, **({"pageToken": tok} if tok else {}))
            try:
                j = json.loads(get(CT + "?" + urllib.parse.urlencode(p), 60))
            except Exception as e:
                print("  CT", n, e)
                break
            for s in j.get("studies", []):
                ps = s.get("protocolSection", {})
                sp = fold(((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name", ""))
                if core and core[0] not in sp:
                    continue
                studies[(ps.get("identificationModule") or {}).get("nctId")] = ps
            tok = j.get("nextPageToken")
            if not tok:
                break
            time.sleep(0.3)
    mol, amp = {}, {}
    fases = {1: 0, 2: 0, 3: 0}
    for nct, ps in studies.items():
        phs = (ps.get("designModule") or {}).get("phases") or []
        f = max([PH.get(x, 0) for x in phs] or [0])
        if not f:
            continue
        fases[f] += 1
        conds = (ps.get("conditionsModule") or {}).get("conditions") or []
        for it in (ps.get("armsInterventionsModule") or {}).get("interventions") or []:
            if it.get("type") not in ("DRUG", "BIOLOGICAL", "GENETIC", "COMBINATION_PRODUCT"):
                continue
            nm = MOL(it.get("name") or "")
            if len(nm) < 3 or STOP.search(nm):
                continue
            k = fold(re.sub(r"[^A-Za-z0-9]", "", nm))
            words = set(re.findall(r"[a-z0-9]{4,}", fold(nm)))
            if words & approved_other and not words & approved_own:
                continue
            tgt = amp if words & approved_own else mol
            m = tgt.setdefault(k, {"n": nm, "f": 0, "c": {}, "e": 0})
            m["f"] = max(m["f"], f)
            m["e"] += 1
            for c in conds[:3]:
                m["c"][c] = m["c"].get(c, 0) + 1
            if len(nm) < len(m["n"]) and not re.match(r"^[A-Z]{1,5}-?\d", m["n"]):
                m["n"] = nm
    def fin(D, cap):
        L = sorted(D.values(), key=lambda m: (-m["f"], -m["e"], m["n"].lower()))[:cap]
        return [{"n": m["n"][:60], "f": m["f"], "e": m["e"], "c": [c for c, _ in sorted(m["c"].items(), key=lambda x: -x[1])[:2]]} for m in L]
    return {"ensayos": len(studies), "por_fase": {f"F{k}": v for k, v in fases.items()}, "moleculas": fin(mol, 45), "ampliaciones": fin(amp, 20)}


def main():
    cfg = load("data/companias_cfg.json", {}).get("companias", {})
    cfgs = {slug(k): v for k, v in cfg.items()}
    U = universe()
    for k in cfg:
        U.setdefault(slug(k), k)
    prev = load("data/companias.json", {}).get("companias", {})
    PC = load("data/patentcliff.json", {}).get("productos", [])

    # productos aprobados por compañía (palabras del principio activo y de la marca)
    def wordset(p):
        return set(re.findall(r"[a-z0-9]{4,}", fold((p.get("a") or "") + " " + (p.get("n") or "")))) - {"sodium", "hydrochloride", "acid", "extended", "release", "injection", "tablets"}
    pc_by = []
    for p in PC:
        cos = " ".join([p.get("co") or "", (p.get("bb") or {}).get("company") or ""])
        pc_by.append((set(slug(x) for x in re.split(r"[;/]", cos) if x.strip()) | {slug(cos)}, wordset(p), fold(cos)))
    allw = set().union(*[w for _, w, _ in pc_by]) if pc_by else set()

    tickers = [c.get("yahoo") for c in cfgs.values() if c.get("yahoo")]
    crumb = yahoo_crumb()
    print("crumb:", bool(crumb))
    curs = ["EUR", "CHF", "DKK", "GBP", "JPY", "SEK", "CNY", "HKD", "KRW", "INR", "AUD", "TWD", "CAD"]
    Q = yahoo_quotes(tickers + [f"{c}USD=X" for c in curs], crumb)
    print("cotizaciones:", len(Q))
    CMC = {} if len(Q) > 20 else {}
    if len(Q) <= 20:
        for r in cmc_caps():
            sym = (r.get("Symbol") or r.get("symbol") or "").strip().upper()
            try:
                cap = float(r.get("marketcap") or r.get("Marketcap") or r.get("Market Cap") or 0)
            except ValueError:
                cap = 0
            if sym and cap:
                CMC[sym] = (cap, r.get("Name") or r.get("name") or "")
                nmk = "name:" + slug(r.get("Name") or r.get("name") or "")
                if nmk not in CMC or CMC[nmk][0] < cap:
                    CMC[nmk] = (cap, r.get("Name") or "")
    FX = {}
    if not Q:
        for c in curs:
            m, _ = yahoo_chart(f"{c}USD=X")
            if m and m.get("regularMarketPrice"):
                FX[f"{c}USD=X"] = {"regularMarketPrice": m["regularMarketPrice"]}
        Q.update(FX)

    out = {}
    only = set(sys.argv[1:])
    for s, name in sorted(U.items()):
        c = cfgs.get(s, {})
        rec = {"nombre": name, "alias": sorted({s} | {slug(x) for x in c.get("ct", [])})}
        t = c.get("yahoo")
        if t:
            q = Q.get(t, {})
            meta, serie = yahoo_chart(t)
            meta = meta or {}
            cur = q.get("currency") or meta.get("currency")
            px = q.get("regularMarketPrice") or meta.get("regularMarketPrice")
            prev_close = q.get("regularMarketPreviousClose") or (serie[-2] if len(serie) > 1 else None)
            cap = q.get("marketCap")
            cmc = (CMC.get(t.upper()) or CMC.get("name:" + s) or CMC.get("name:" + slug(name))) if not cap else None
            fx = fx_usd(q.get("financialCurrency") if False else cur, Q)
            rec.update({"ticker": t, "bolsa": q.get("fullExchangeName") or meta.get("exchangeName"), "moneda": cur, "precio": px,
                        "var": round((px / prev_close - 1) * 100, 2) if px and prev_close else None,
                        "serie": [round(x, 2) for x in serie[-22:]], "max52": q.get("fiftyTwoWeekHigh"), "min52": q.get("fiftyTwoWeekLow"),
                        "per": q.get("trailingPE"), "nombre_bolsa": q.get("longName") or q.get("shortName") or meta.get("longName"),
                        "cap": cap, "cap_usd": round(cap * fx / (100 if cur in ("GBp", "GBX") else 1) / 1e6) if cap and fx else (round(cmc[0] / 1e6) if cmc else None),
                        "cap_fuente": "Yahoo Finance" if cap else ("companiesmarketcap.com" if cmc else None),
                        "fecha": datetime.datetime.fromtimestamp(q.get("regularMarketTime") or meta.get("regularMarketTime") or time.time(), datetime.timezone.utc).strftime("%Y-%m-%d")})
            if not rec["cap_usd"] and (prev.get(s) or {}).get("cap_usd"):
                rec["cap_usd"], rec["cap_fecha"] = prev[s]["cap_usd"], prev[s].get("cap_fecha") or prev[s].get("fecha")
            time.sleep(0.3)
        else:
            rec["cotiza"] = False
        # cartera en desarrollo
        if not only or s in only:
            names = c.get("ct") or [name]
            core = re.sub(r"[^a-z0-9]", "", fold(re.sub(SUF, " ", fold(name)).split()[0] if re.sub(SUF, " ", fold(name)).split() else name))
            own, other = set(), set()
            for cos, w, raw in pc_by:
                (own if (s in cos or any(slug(x) in cos for x in names) or (len(core) >= 4 and core in raw.replace(" ", ""))) else other).update(w)
            other -= own
            try:
                rec["ct"] = ct_company(names, own, other)
            except Exception as e:
                print("CT error", name, e)
                if (prev.get(s) or {}).get("ct"):
                    rec["ct"] = prev[s]["ct"]
        elif (prev.get(s) or {}).get("ct"):
            rec["ct"] = prev[s]["ct"]
        out[s] = rec
        print(f"{name}: {rec.get('ticker', '-')} cap={rec.get('cap_usd')} ensayos={(rec.get('ct') or {}).get('ensayos')} moleculas={len((rec.get('ct') or {}).get('moleculas', []))}")
    res = {"actualizado": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "fuentes": {"bolsa": "Yahoo Finance (cotización con retraso)", "cartera": "ClinicalTrials.gov: ensayos de fase 1 a 3 activos con la compañía como patrocinador principal"},
           "companias": out}
    (root / "data" / "companias.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("compañías:", len(out), "| con capitalización:", sum(1 for r in out.values() if r.get("cap_usd")))


if __name__ == "__main__":
    main()
