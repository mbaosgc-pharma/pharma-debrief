#!/usr/bin/env python3
"""Resultados trimestrales (earnings) de las compañías de Mercados -> data/resultados.json. Se ejecuta en GitHub Actions.
Fuentes: Yahoo Finance (BPA real frente al consenso, ingresos por trimestre y próxima fecha), Nasdaq (fecha prevista si Yahoo
no la da) y SEC EDGAR (enlace al comunicado de resultados: 8-K con el punto 2.02 o 6-K de los emisores extranjeros)."""
import datetime, http.cookiejar, json, pathlib, time, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
wl = json.loads((root / "data" / "watchlist.json").read_text(encoding="utf-8"))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
SEC_UA = "Pharma Debrief contacto@pharma-debrief.app"
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def get(url, ua=UA, extra=None):
    h = {"User-Agent": ua, "Accept": "application/json,text/plain,*/*"}
    h.update(extra or {})
    with op.open(urllib.request.Request(url, headers=h), timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def crumb():
    for u in ("https://fc.yahoo.com", "https://finance.yahoo.com/quote/LLY"):
        try:
            get(u)
        except Exception:  # noqa: BLE001 (fc.yahoo.com responde 404 pero deja la cookie)
            pass
    for host in ("query1", "query2"):
        try:
            c = get(f"https://{host}.finance.yahoo.com/v1/test/getcrumb").strip()
            if c and "<" not in c:
                return c
        except Exception:  # noqa: BLE001
            time.sleep(1)
    return None


def yahoo(sym, cr):
    mods = "earnings,calendarEvents,earningsHistory,price"
    for host in ("query2", "query1"):
        try:
            j = json.loads(get(f"https://{host}.finance.yahoo.com/v10/finance/quoteSummary/{sym}?modules={mods}" + (f"&crumb={cr}" if cr else "")))
            return j["quoteSummary"]["result"][0]
        except Exception:  # noqa: BLE001
            time.sleep(1.5)
    return None


def nasdaq_date(sym):
    try:
        j = json.loads(get(f"https://api.nasdaq.com/api/analyst/{sym}/earnings-date", extra={"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}))
        txt = (j.get("data") or {}).get("announcement") or ""
        return txt.split(":", 1)[-1].strip() or None
    except Exception:  # noqa: BLE001
        return None


def raw(x):
    return x.get("raw") if isinstance(x, dict) else x


CIKS = None


def sec_release(sym, fecha):
    """Comunicado de resultados en EDGAR más cercano a la fecha de presentación."""
    global CIKS
    try:
        if CIKS is None:
            CIKS = {v["ticker"]: str(v["cik_str"]).zfill(10) for v in json.loads(get("https://www.sec.gov/files/company_tickers.json", SEC_UA)).values()}
        cik = CIKS.get(sym)
        if not cik:
            return None
        sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik}.json", SEC_UA))["filings"]["recent"]
        best = None
        for i, form in enumerate(sub["form"]):
            if form not in ("8-K", "6-K"):
                continue
            fd = sub["filingDate"][i]
            if form == "8-K" and "2.02" not in (sub.get("items") or [""] * len(sub["form"]))[i]:
                continue
            if fecha and abs((datetime.date.fromisoformat(fd) - datetime.date.fromisoformat(fecha)).days) > 4:
                continue
            best = (fd, sub["accessionNumber"][i], sub["primaryDocument"][i])
            break
        if not best:
            return None
        acc = best[1].replace("-", "")
        return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{best[2]}"
    except Exception:  # noqa: BLE001
        return None


cr = crumb()
print("crumb:", bool(cr))
out = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "fuentes": "Yahoo Finance, Nasdaq y SEC EDGAR", "companias": []}
prev = {}
pf = root / "data" / "resultados.json"
if pf.exists():
    prev = {c["ticker"]: c for c in json.loads(pf.read_text(encoding="utf-8")).get("companias", [])}
for grupo in ("pharma", "biotech"):
    for c in wl[grupo]:
        sym = c.get("yahoo") or c["ticker"]
        row = {"ticker": c["ticker"], "nombre": c["nombre"], "grupo": grupo, "logo": c.get("logo", "")}
        y = yahoo(sym, cr)
        if y:
            ea = y.get("earnings") or {}
            q = ((ea.get("earningsChart") or {}).get("quarterly") or [])
            fin = ((ea.get("financialsChart") or {}).get("quarterly") or [])
            hist = ((y.get("earningsHistory") or {}).get("history") or [])
            if q:
                last = q[-1]
                row["ultimo"] = {"periodo": last.get("date"), "bpa": raw(last.get("actual")), "bpa_est": raw(last.get("estimate"))}
                if hist:
                    h = hist[-1]
                    row["ultimo"]["sorpresa_pct"] = round(raw(h.get("surprisePercent")) * 100, 1) if raw(h.get("surprisePercent")) is not None else None
                    q_date = raw(h.get("quarter"))
                    if q_date:
                        row["ultimo"]["cierre_trimestre"] = datetime.datetime.utcfromtimestamp(q_date).date().isoformat()
            if fin:
                row["ingresos"] = [{"periodo": f.get("date"), "ingresos": raw(f.get("revenue")), "beneficio": raw(f.get("earnings"))} for f in fin[-5:]]
            ce = ((y.get("calendarEvents") or {}).get("earnings") or {})
            ed = [raw(x) for x in (ce.get("earningsDate") or []) if raw(x)]
            if ed:
                row["proximo"] = {"fecha": datetime.datetime.utcfromtimestamp(ed[0]).date().isoformat(), "estimada": bool(ce.get("isEarningsDateEstimate"))}
                est = raw(ce.get("earningsAverage"))
                if est is not None:
                    row["proximo"]["bpa_est"] = est
                rv = raw(ce.get("revenueAverage"))
                if rv is not None:
                    row["proximo"]["ingresos_est"] = rv
            row["moneda"] = ((y.get("price") or {}).get("financialCurrency")) or ((y.get("price") or {}).get("currency"))
        if "proximo" not in row:
            nd = nasdaq_date(c["ticker"])
            if nd:
                row["proximo"] = {"texto": nd, "estimada": True}
        # fecha de la última presentación: la del cierre del trimestre + publicación (Yahoo no la da: se busca el comunicado en EDGAR)
        old = prev.get(c["ticker"], {})
        if row.get("ultimo") and old.get("ultimo", {}).get("periodo") == row["ultimo"]["periodo"] and old.get("ultimo", {}).get("url"):
            row["ultimo"]["url"], row["ultimo"]["fecha"] = old["ultimo"]["url"], old["ultimo"].get("fecha")
        elif row.get("ultimo") and row["ultimo"].get("cierre_trimestre"):
            ct = datetime.date.fromisoformat(row["ultimo"]["cierre_trimestre"])
            for k in range(14, 75):
                d = (ct + datetime.timedelta(days=k)).isoformat()
                u = sec_release(c["ticker"], d) if k in (21, 28, 35, 42, 49, 56, 63, 70) else None
                if u:
                    row["ultimo"]["url"] = u
                    break
            time.sleep(0.3)
        if not y and old:
            row = old
        out["companias"].append(row)
        print(c["ticker"], "ok" if y else "sin Yahoo", row.get("proximo"), (row.get("ultimo") or {}).get("periodo"))
        time.sleep(0.6)
pf.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
