#!/usr/bin/env python3
"""Adapta los logos al recuadro de la app: quita el fondo (blanco o transparente sobrante), recorta al contenido
y crea una variante clara para el modo oscuro (<clave>-d.png). Ejecutar tras tools/fetch_logos.py."""
import json, pathlib
from PIL import Image

root = pathlib.Path(__file__).resolve().parent.parent
d = root / "icons" / "logos"
idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
for key, meta in idx.items():
    src = d / meta["file"]
    if src.suffix != ".png" or key.endswith("-d"):
        continue
    im = Image.open(src).convert("RGBA")
    px = im.load()
    w, h = im.size
    # fondo blanco opaco -> transparente (solo si las esquinas son blancas)
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    if all(c[3] > 200 and min(c[:3]) > 235 for c in corners):
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                m = min(r, g, b)
                if m > 235:
                    px[x, y] = (r, g, b, 0)
                elif m > 200:
                    px[x, y] = (r, g, b, int(a * (235 - m) / 35))
    box = im.getchannel("A").point(lambda v: 255 if v > 12 else 0).getbbox()
    if box:
        pad = max(2, int(max(box[2] - box[0], box[3] - box[1]) * 0.02))
        im = im.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(w, box[2] + pad), min(h, box[3] + pad)))
    im.save(d / f"{key}.png", optimize=True)
    # variante para modo oscuro: aclara los colores oscuros manteniendo el tono
    dk = im.copy()
    q = dk.load()
    for y in range(dk.size[1]):
        for x in range(dk.size[0]):
            r, g, b, a = q[x, y]
            if a and (0.299 * r + 0.587 * g + 0.114 * b) < 140:
                q[x, y] = (int(r + (255 - r) * .62), int(g + (255 - g) * .62), int(b + (255 - b) * .62), a)
    dk.save(d / f"{key}-d.png", optimize=True)
    meta["file"] = f"{key}.png"
    meta["dark"] = f"{key}-d.png"
    print(key, im.size)
(d / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
