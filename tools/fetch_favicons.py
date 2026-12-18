#!/usr/bin/env python3
"""Favicons de los medios (icons/medios/<dominio>.<ext>) para el pie de cada noticia. Se ejecuta en GitHub Actions.
Dominios: los de data/medios.json y los 80 más frecuentes en las URL de las noticias del archivo."""
import collections, json, pathlib, re, sys, time, urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
        return r.read()


class Icons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, a):
        a = dict(a)
        rel = (a.get("rel") or "").lower()
        if tag == "link" and a.get("href") and "icon" in rel:
            m = re.search(r"(\d+)x\d+", a.get("sizes") or "")
            size = int(m.group(1)) if m else (180 if "apple-touch-icon" in rel else 32)
            if a["href"].lower().split("?")[0].endswith(".svg"):
                size = 1000
            self.found.append((size, a["href"]))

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
doms = [x["d"] for x in json.loads((root / "data" / "medios.json").read_text(encoding="utf-8"))["fuentes"]] + [x["dominio"].split("/")[0] for x in json.loads((root / "data" / "fuentes_global.json").read_text(encoding="utf-8"))["fuentes"]] + [h for h, _ in cnt.most_common(80)]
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
