#!/usr/bin/env python3
"""Favicons de los medios (icons/medios/<dominio>.<ext>) para el pie de cada noticia. Se ejecuta en GitHub Actions.
Dominios: los de data/medios.json y los 80 más frecuentes en las URL de las noticias del archivo."""
import collections, json, pathlib, re, sys, time, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fetch_logos import get, Icons  # noqa: E402

root = pathlib.Path(__file__).resolve().parent.parent
out = root / "icons" / "medios"
out.mkdir(parents=True, exist_ok=True)
host = lambda u: re.sub(r"^www\.", "", urllib.parse.urlparse(u).netloc.lower())
cnt = collections.Counter()
for f in (root / "archivo").glob("????-??-??.json"):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        continue
    for n in d.get("actualidad", []) + d.get("global", []):
        for u in [n.get("url")] + [x.get("url") for x in (n.get("fuentes") or []) + (n.get("enlaces") or [])]:
            if u:
                cnt[host(u)] += 1
doms = [x["d"] for x in json.loads((root / "data" / "medios.json").read_text(encoding="utf-8"))["fuentes"]] + [h for h, _ in cnt.most_common(80)]
idx = json.loads((out / "index.json").read_text(encoding="utf-8")) if (out / "index.json").exists() else {}
for d in dict.fromkeys(doms):
    if not d or d in idx:
        continue
    src = None
    try:
        p = Icons()
        p.feed(get(f"https://www.{d}/" if d.count(".") == 1 else f"https://{d}/").decode("utf-8", "replace"))
        if p.found:
            src = urllib.parse.urljoin(f"https://{d}/", max(p.found)[1])
    except Exception:  # noqa: BLE001
        pass
    for cand in [src, f"https://{d}/favicon.ico", f"https://www.{d}/favicon.ico"]:
        if not cand:
            continue
        try:
            b = get(cand)
            if len(b) < 100:
                continue
            ext = "svg" if cand.lower().split("?")[0].endswith(".svg") else "ico" if b[:4] == b"\x00\x00\x01\x00" else "png" if b[:4] == b"\x89PNG" else "jpg" if b[:2] == b"\xff\xd8" else "gif" if b[:3] == b"GIF" else "svg" if b"<svg" in b[:400] else None
            if not ext:
                continue
            (out / f"{d}.{ext}").write_bytes(b)
            idx[d] = f"{d}.{ext}"
            print("OK", d, cand)
            break
        except Exception:  # noqa: BLE001
            continue
    time.sleep(0.3)
(out / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(idx), "favicons")
