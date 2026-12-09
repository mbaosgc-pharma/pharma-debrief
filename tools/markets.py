#!/usr/bin/env python3
"""Descarga apertura, último precio/cierre y variación de la lista de seguimiento y escribe data/mercados.json.
Se ejecuta en GitHub Actions (tiene acceso a internet). Fuente principal: Yahoo Finance; alternativa: Stooq."""
import csv, datetime, io, json, pathlib, time, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
wl = json.loads((root / "data" / "watchlist.json").read_text(encoding="utf-8"))
UA = {"User-Agent": "Mozilla/5.0 (pharma-debrief; +https://mbaosgc-pharma.github.io/pharma-debrief/)"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        return r.read().decode("utf-8")


def yahoo(sym):
    j = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d"))
    r = j["chart"]["result"][0]
    meta, ts, q = r["meta"], r["timestamp"], r["indicators"]["quote"][0]
    tz = datetime.timezone(datetime.timedelta(seconds=meta.get("gmtoffset", 0)))
    rows = [(datetime.datetime.fromtimestamp(t, tz).date().isoformat(), o, c, h, l) for t, o, c, h, l in zip(ts, q["open"], q["close"], q.get("high") or [None] * len(ts), q.get("low") or [None] * len(ts)) if o is not None and c is not None]
    if not rows:
        raise ValueError("sin datos")
    fecha, op, cl, hi, lo = rows[-1]
    price = meta.get("regularMarketPrice") or cl
    prev = rows[-2][2] if len(rows) > 1 else meta.get("chartPreviousClose")
    per = meta.get("currentTradingPeriod", {}).get("regular", {})
    now = time.time()
    abierto = bool(per) and per.get("start", 0) <= now <= per.get("end", 0)
    return {"fecha": fecha, "apertura": round(op, 2), "cierre": round(price, 2), "prev": round(prev, 2) if prev else None,
            "moneda": meta.get("currency", ""), "estado": "en sesión" if abierto else "cerrado", "fuente": "Yahoo Finance",
            "max": round(hi, 2) if hi else None, "min": round(lo, 2) if lo else None,
            }


def stooq(sym):
    rows = list(csv.DictReader(io.StringIO(get(f"https://stooq.com/q/d/l/?s={sym}&i=d"))))[-2:]
    if len(rows) < 2:
        raise ValueError("sin datos")
    p, last = rows
    return {"fecha": last["Date"], "apertura": round(float(last["Open"]), 2), "cierre": round(float(last["Close"]), 2),
            "prev": round(float(p["Close"]), 2), "moneda": "USD", "estado": "cerrado", "fuente": "Stooq"}


out = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")}
for grupo in ["pharma", "biotech", "radar"]:
    out[grupo] = []
    for c in wl.get(grupo, []):
        d = None
        for fn, sym in [(yahoo, c.get("yahoo")), (stooq, c.get("stooq"))]:
            if not sym:
                continue
            try:
                d = fn(sym); break
            except Exception as e:  # noqa: BLE001
                print(f"{c['ticker']}: {fn.__name__} falló ({e})")
        row = {"nombre": c["nombre"], "ticker": c["ticker"], "logo": c.get("logo", ""), "producto": c.get("producto", "")}
        for k in ("cat", "bolsa"):
            if c.get(k):
                row[k] = c[k]
        if d:
            row.update(d)
            row["var"] = round((d["cierre"] / d["prev"] - 1) * 100, 2) if d.get("prev") else None
        else:
            row.update({"apertura": None, "cierre": None, "var": None})
        out[grupo].append(row)
        time.sleep(0.4)
(root / "data" / "mercados.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
ok = sum(1 for g in ["pharma", "biotech", "radar"] for r in out[g] if r.get("cierre") is not None)
print(f"mercados.json: {ok} de {sum(len(wl.get(g, [])) for g in ['pharma', 'biotech', 'radar'])} valores con dato")
faltan = [r["ticker"] for g in ["pharma", "biotech", "radar"] for r in out[g] if r.get("cierre") is None]
if faltan:  # aviso al iPhone (el workflow lo envía como mucho una vez al día)
    (root / "aviso.json").write_text(json.dumps({
        "title": "Pharma Debrief · problema: cotizaciones",
        "body": (f"Sin cotización para {len(faltan)} valor{'es' if len(faltan) > 1 else ''}: " + ", ".join(faltan))[:180],
        "url": "https://mbaosgc-pharma.github.io/pharma-debrief/#mercados"}, ensure_ascii=False), encoding="utf-8")
