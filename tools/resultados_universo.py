#!/usr/bin/env python3
"""Resultados trimestrales (earnings calls) de las compañías cotizadas del universo -> data/resultados_universo.json.

Por compañía: la próxima presentación de resultados (Nasdaq, indica si es estimada) y las cuatro últimas, cada una con su fecha,
BPA frente al consenso (Nasdaq) y el documento oficial de resultados en SEC EDGAR (8-K con el punto 2.02 o 6-K de los emisores
extranjeros): el PDF si la compañía lo adjunta (presentación o comunicado) y, si no, el comunicado en HTML.
Cubre las compañías con ticker negociable en EE. UU. o registradas en la SEC. Las que solo cotizan fuera (Roche, Hikma…) no
tienen estas fuentes y la app lo indica.
Incremental: refresca primero Mercados y fichas propias y, después, por capitalización; conserva lo anterior si se acaba el tiempo.
Uso: python3 tools/resultados_universo.py [minutos]"""
import datetime as dt, http.cookiejar, json, pathlib, re, sys, time, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
D = root / "data"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
SEC_UA = "Pharma Debrief contacto@pharma-debrief.app"
OP = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
HOY = dt.date.today()
T0 = time.time()
BUDGET = float(sys.argv[1]) * 60 if len(sys.argv) > 1 else 40 * 60


def get(url, ua=UA, extra=None, timeout=30):
    h = {"User-Agent": ua, "Accept": "application/json,text/plain,*/*"}
    h.update(extra or {})
    with OP.open(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def nq(path):
    return json.loads(get("https://api.nasdaq.com/api/" + path, extra={"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}))


def num(v):
    try:
        return float(str(v).replace(",", "").replace("$", ""))
    except Exception:  # noqa: BLE001
        return None


def mdy(t):
    for f in ("%m/%d/%Y", "%b %d, %Y"):
        try:
            return dt.datetime.strptime(str(t).strip(), f).date().isoformat()
        except Exception:  # noqa: BLE001
            pass
    return None


MES = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def qlabel_periodo(p):  # "Sep 2026" -> "Q3 2026" (trimestre natural en que acaba el periodo fiscal)
    m = re.match(r"([A-Za-z]{3})\w*\s+(\d{4})", str(p or ""))
    if not m or m.group(1).lower() not in MES:
        return None
    return f"Q{(MES[m.group(1).lower()] - 1) // 3 + 1} {m.group(2)}"


def qlabel_fecha(f):  # presentado en feb 2026 -> Q4 2025
    d = dt.date.fromisoformat(f)
    q = (d.month - 1) // 3  # 0..3: trimestre anterior al de la presentación
    return f"Q4 {d.year - 1}" if q == 0 else f"Q{q} {d.year}"


def sec_docs(cik, acc, primary):
    """Documento de resultados de un 8-K/6-K: PDF si lo hay; si no, el anexo 99 (comunicado) o el documento principal."""
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/"
    try:
        idx = json.loads(get(base + "index.json", SEC_UA))
        files = [x["name"] for x in idx.get("directory", {}).get("item", [])]
    except Exception:  # noqa: BLE001
        files = []
    pdf = [f for f in files if f.lower().endswith(".pdf")]
    ex99 = [f for f in files if re.search(r"ex-?99|exhibit99|ex99", f, re.I) and f.lower().endswith((".htm", ".html"))]
    pres = sorted(pdf, key=lambda f: (0 if re.search(r"present|slide|deck|earnings|result", f, re.I) else 1, f))
    out = {"indice": base}
    if pres:
        out.update({"url": base + pres[0], "tipo": "PDF"})
    elif ex99:
        out.update({"url": base + sorted(ex99)[0], "tipo": "Comunicado"})
    elif primary:
        out.update({"url": base + primary, "tipo": "Documento"})
    return out


def main():
    U = json.loads((D / "universo.json").read_text(encoding="utf-8"))["companias"]
    B = json.loads((D / "universo_bolsa.json").read_text(encoding="utf-8")).get("cotizaciones", {})
    wl = json.loads((D / "watchlist.json").read_text(encoding="utf-8"))
    mk = {r["ticker"] for g in ("pharma", "biotech", "radar") for r in wl.get(g, [])}
    prevp = D / "resultados_universo.json"
    prev = json.loads(prevp.read_text(encoding="utf-8")).get("companias", {}) if prevp.exists() else {}
    tk = json.loads(get("https://www.sec.gov/files/company_tickers.json", SEC_UA))
    T2C = {v["ticker"].upper(): str(v["cik_str"]) for v in tk.values()}
    cand = []
    for c in U:
        if c.get("fin"):
            continue
        us = [t for t in [c.get("t")] + list(c.get("tt") or []) if t and "." not in t]
        sym = us[0] if us else None
        cik = c.get("cik") or (T2C.get(sym.replace("-", ".")) if sym else None) or (T2C.get(sym) if sym else None)
        if not sym and not cik:
            continue
        pri = 0 if (set(us) & mk) else 1 if c.get("co") else 2
        cap = (B.get(c["id"]) or {}).get("cap") or 0
        cand.append((pri, -cap, c["id"], c["n"], sym, cik))
    cand.sort()
    print("compañías con resultados posibles:", len(cand))
    R = dict(prev)
    hechas = 0
    for pri, _, cid, nombre, sym, cik in cand:
        if time.time() - T0 > BUDGET:
            break
        old = prev.get(cid) or {}
        fresh = old.get("f") and (HOY - dt.date.fromisoformat(old["f"])).days < 6 and not (old.get("prox") and old["prox"].get("fecha", "9999") < HOY.isoformat())
        if fresh and pri > 0:
            continue
        row = {"n": nombre, "t": sym, "cik": cik, "f": HOY.isoformat(), "q": []}
        rows = []
        if sym:
            try:
                d = nq(f"analyst/{sym}/earnings-date")["data"] or {}
                a = d.get("announcement") or ""
                f = mdy(a.split(":", 1)[-1])
                if f and f >= HOY.isoformat():
                    row["prox"] = {"fecha": f, "estimada": "*" in a or "estimat" in json.dumps(d).lower()}
            except Exception:  # noqa: BLE001
                pass
            try:
                rows = ((nq(f"company/{sym}/earnings-surprise")["data"] or {}).get("earningsSurpriseTable") or {}).get("rows") or []
            except Exception:  # noqa: BLE001
                rows = []
            time.sleep(0.4)
        fil = []
        if cik:
            try:
                sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{str(cik).zfill(10)}.json", SEC_UA))["filings"]["recent"]
                items = sub.get("items") or [""] * len(sub["form"])
                for i, form in enumerate(sub["form"]):
                    if form == "8-K" and "2.02" in (items[i] or ""):
                        fil.append((sub["filingDate"][i], form, sub["accessionNumber"][i], sub["primaryDocument"][i], sub.get("primaryDocDescription", [""] * len(sub["form"]))[i]))
                    elif form == "6-K":
                        fil.append((sub["filingDate"][i], form, sub["accessionNumber"][i], sub["primaryDocument"][i], sub.get("primaryDocDescription", [""] * len(sub["form"]))[i]))
            except Exception:  # noqa: BLE001
                fil = []
            time.sleep(0.15)

        def near(f, forms=("8-K", "6-K")):
            best = None
            for x in fil:
                if x[1] not in forms:
                    continue
                dd = abs((dt.date.fromisoformat(x[0]) - dt.date.fromisoformat(f)).days)
                if dd <= 3 and (best is None or dd < best[0] or (dd == best[0] and x[1] == "8-K")):
                    best = (dd, x)
            return best[1] if best else None

        if rows:
            for r in rows[:4]:
                f = mdy(r.get("dateReported") or "")
                e = {"per": qlabel_periodo(r.get("fiscalQtrEnd")) or (qlabel_fecha(f) if f else None), "fiscal": r.get("fiscalQtrEnd"), "fecha": f,
                     "bpa": num(r.get("eps")), "bpa_est": num(r.get("consensusForecast")), "sorpresa": num(r.get("percentageSurprise"))}
                x = near(f) if (f and fil) else None
                if x:
                    oq = next((q for q in old.get("q", []) if q.get("fecha") == f and q.get("doc")), None)
                    e["doc"] = oq["doc"] if oq else sec_docs(cik, x[2], x[3])
                    e["form"] = x[1]
                    time.sleep(0.15)
                row["q"].append(e)
        elif fil:  # sin Nasdaq: los cuatro últimos 8-K de resultados (punto 2.02)
            ks = [x for x in fil if x[1] == "8-K"][:4]
            for x in ks:
                oq = next((q for q in old.get("q", []) if q.get("fecha") == x[0] and q.get("doc")), None)
                row["q"].append({"per": qlabel_fecha(x[0]), "fecha": x[0], "doc": oq["doc"] if oq else sec_docs(cik, x[2], x[3]), "form": x[1]})
                time.sleep(0.15)
        if row["q"] or row.get("prox"):
            R[cid] = row
            hechas += 1
        elif cid in R and pri == 0:
            R[cid]["f"] = HOY.isoformat()
    out = {"actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
           "fuentes": "Nasdaq (fecha de la próxima presentación, BPA y consenso) y SEC EDGAR (8-K punto 2.02 o 6-K: PDF o comunicado de resultados)",
           "companias": R}
    prevp.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"actualizadas: {hechas} · con datos: {len(R)} · con PDF: {sum(1 for r in R.values() if any((q.get('doc') or {}).get('tipo') == 'PDF' for q in r.get('q', [])))} · tiempo {int(time.time() - T0)} s")


if __name__ == "__main__":
    main()
