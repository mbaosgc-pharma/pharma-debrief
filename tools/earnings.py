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


NQ = {"ROP": "RHHBY"}


def nq(path):
    return json.loads(get("https://api.nasdaq.com/api/" + path, extra={"Origin": "https://www.nasdaq.com", "Referer": "https://www.nasdaq.com/"}))


def money(v):
    try:
        v = str(v).replace("$", "").replace(",", "").strip()
        neg = v.startswith("(")
        v = float(v.strip("()")) * 1000  # Nasdaq da miles
        return -v if neg else v
    except Exception:  # noqa: BLE001
        return None


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except Exception:  # noqa: BLE001
        return None


def mdy(t):
    try:
        return datetime.datetime.strptime(t.strip(), "%m/%d/%Y").date().isoformat()
    except Exception:  # noqa: BLE001
        try:
            return datetime.datetime.strptime(t.strip(), "%b %d, %Y").date().isoformat()
        except Exception:  # noqa: BLE001
            return None


out = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "fuentes": "Nasdaq (fechas, BPA y consenso, ingresos) y SEC EDGAR (comunicados)", "companias": []}
prev = {}
pf = root / "data" / "resultados.json"
if pf.exists():
    prev = {c["ticker"]: c for c in json.loads(pf.read_text(encoding="utf-8")).get("companias", [])}
for grupo in ("pharma", "biotech"):
    for c in wl[grupo]:
        sym = NQ.get(c["ticker"], c["ticker"])
        row = {"ticker": c["ticker"], "nombre": c["nombre"], "grupo": grupo, "logo": c.get("logo", "")}
        old = prev.get(c["ticker"], {})
        try:
            d = nq(f"analyst/{sym}/earnings-date")["data"] or {}
            txt = (d.get("announcement") or "").split(":", 1)[-1].strip()
            f = mdy(txt)
            if f:
                row["proximo"] = {"fecha": f, "estimada": "*" in (d.get("announcement") or "") or "estimat" in json.dumps(d).lower()}
        except Exception as e:  # noqa: BLE001
            print(sym, "fecha:", e)
        try:
            rows = ((nq(f"company/{sym}/earnings-surprise")["data"] or {}).get("earningsSurpriseTable") or {}).get("rows") or []
            if rows:
                r = rows[0]
                row["ultimo"] = {"periodo": r.get("fiscalQtrEnd"), "fecha": mdy(r.get("dateReported") or ""), "bpa": num(r.get("eps")), "bpa_est": num(r.get("consensusForecast")), "sorpresa_pct": num(r.get("percentageSurprise"))}
                row["historico"] = [{"periodo": x.get("fiscalQtrEnd"), "bpa": num(x.get("eps")), "bpa_est": num(x.get("consensusForecast")), "sorpresa_pct": num(x.get("percentageSurprise"))} for x in rows[:4]]
        except Exception as e:  # noqa: BLE001
            print(sym, "sorpresa:", e)
        try:
            fc = ((nq(f"analyst/{sym}/earnings-forecast")["data"] or {}).get("quarterlyForecast") or {}).get("rows") or []
            if fc and row.get("proximo"):
                row["proximo"]["bpa_est"] = num(fc[0].get("consensusEPSForecast"))
                row["proximo"]["periodo"] = fc[0].get("fiscalEnd")
        except Exception as e:  # noqa: BLE001
            print(sym, "previsión:", e)
        try:
            t = ((nq(f"company/{sym}/financials?frequency=2")["data"] or {}).get("incomeStatementTable") or {})
            hd, rr = t.get("headers") or {}, t.get("rows") or []
            rev = next((x for x in rr if (x.get("value1") or "").lower().startswith("total revenue")), None)
            if rev:
                cols = [k for k in ("value2", "value3", "value4", "value5") if hd.get(k)]
                row["ingresos"] = [{"periodo": hd[k], "ingresos": money(rev.get(k))} for k in reversed(cols)]
        except Exception as e:  # noqa: BLE001
            print(sym, "ingresos:", e)
        u = row.get("ultimo") or {}
        if u.get("periodo") and old.get("ultimo", {}).get("periodo") == u["periodo"] and old["ultimo"].get("url"):
            u["url"] = old["ultimo"]["url"]
        elif u.get("fecha"):
            u["url"] = sec_release(c["ticker"], u["fecha"])
        if not row.get("ultimo") and not row.get("proximo") and old and "texto" not in (old.get("proximo") or {}):
            row = old
        row["moneda"] = "USD"
        out["companias"].append(row)
        print(c["ticker"], row.get("proximo"), json.dumps(row.get("ultimo"))[:150], len(row.get("ingresos") or []))
        time.sleep(0.8)
pf.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
