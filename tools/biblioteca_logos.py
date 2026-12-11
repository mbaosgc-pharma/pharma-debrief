#!/usr/bin/env python3
"""Biblioteca maestra de logos (para el repositorio privado pharma-logos).
Para cada compañía de icons/logos/index.json descarga de Wikimedia el fichero original (SVG o PNG) y versiones PNG
a 128, 256, 512 y 1024 px de ancho; quita el fondo blanco, recorta y crea la variante para modo oscuro.
Salida: biblioteca/<clave>/{original.*, <clave>-<ancho>.png, <clave>-<ancho>-d.png} + biblioteca/index.json + README.md.
Se ejecuta en GitHub Actions (workflow «Biblioteca de logos») y se descarga como artefacto."""
import io, json, pathlib, time, urllib.parse, urllib.request
from PIL import Image

root = pathlib.Path(__file__).resolve().parent.parent
out = root / "biblioteca"
UA = "PharmaDebrief/1.0 (https://github.com/mbaosgc-pharma/pharma-debrief; biblioteca de logos de identificacion)"
ANCHOS = [128, 256, 512, 1024]


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
        return r.read()


def info(name, width):
    for host in ("commons.wikimedia.org", "en.wikipedia.org"):
        q = urllib.parse.urlencode({"action": "query", "titles": "File:" + name, "prop": "imageinfo", "iiprop": "url|mime|extmetadata",
                                    "iiurlwidth": width, "format": "json", "formatversion": "2"})
        pg = json.loads(get(f"https://{host}/w/api.php?{q}"))["query"]["pages"][0]
        if pg.get("imageinfo"):
            return pg["imageinfo"][0]
    return None


def limpiar(im):
    im = im.convert("RGBA")
    px = im.load()
    w, h = im.size
    if all(c[3] > 200 and min(c[:3]) > 235 for c in [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]):
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                m = min(r, g, b)
                if m > 235:
                    px[x, y] = (r, g, b, 0)
                elif m > 200:
                    px[x, y] = (r, g, b, int(a * (235 - m) / 35))
    box = im.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
    return im.crop(box) if box else im


def oscuro(im):
    dk = im.copy()
    q = dk.load()
    for y in range(dk.size[1]):
        for x in range(dk.size[0]):
            r, g, b, a = q[x, y]
            if a and (0.299 * r + 0.587 * g + 0.114 * b) < 140:
                q[x, y] = (int(r + (255 - r) * .62), int(g + (255 - g) * .62), int(b + (255 - b) * .62), a)
    return dk


idx = json.loads((root / "icons" / "logos" / "index.json").read_text(encoding="utf-8"))
lib, fallos = {}, []
for key, meta in sorted(idx.items()):
    if meta.get("tipo") != "compania" or not meta.get("archivo"):
        continue
    try:
        ii = info(meta["archivo"], 1024)
        if not ii:
            fallos.append(f"{key}: sin datos en Commons")
            continue
        d = out / key
        d.mkdir(parents=True, exist_ok=True)
        ext = pathlib.Path(urllib.parse.urlparse(ii["url"]).path).suffix.lower() or ".png"
        (d / f"original{ext}").write_bytes(get(ii["url"]))
        big = limpiar(Image.open(io.BytesIO(get(ii.get("thumburl") or ii["url"]))))
        files = []
        for w in ANCHOS:
            im = big if big.size[0] <= w else big.resize((w, max(1, round(big.size[1] * w / big.size[0]))), Image.LANCZOS)
            im.save(d / f"{key}-{w}.png", optimize=True)
            oscuro(im).save(d / f"{key}-{w}-d.png", optimize=True)
            files.append(w)
        em = ii.get("extmetadata") or {}
        lib[key] = {"nombre": meta.get("nombre"), "fuente": meta.get("fuente"), "original": f"{key}/original{ext}",
                    "anchos": files, "proporcion": round(big.size[0] / big.size[1], 3),
                    "licencia": (em.get("LicenseShortName") or {}).get("value"), "autor": (em.get("Artist") or {}).get("value")}
        print("OK", key)
    except Exception as e:
        fallos.append(f"{key}: {e}")
    time.sleep(0.3)
out.mkdir(exist_ok=True)
(out / "index.json").write_text(json.dumps(lib, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "README.md").write_text(
    "# Biblioteca de logos · Pharma Debrief\n\nLogos de compañías farmacéuticas para identificarlas en la app (uso nominativo).\n"
    "Cada carpeta: `original.*` (fichero de Wikimedia Commons), PNG de 128, 256, 512 y 1024 px de ancho sin fondo y su variante `-d` para modo oscuro.\n"
    "`index.json` recoge la fuente, la licencia y el autor de cada fichero. Las marcas pertenecen a sus titulares.\n\n"
    f"Compañías: {len(lib)}. Sin logo: {len(fallos)}.\n\n" + "\n".join(f"- {f}" for f in fallos) + "\n", encoding="utf-8")
print(f"{len(lib)} logos; fallos: {len(fallos)}")
