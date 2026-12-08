#!/usr/bin/env python3
"""Adapta los logos al recuadro de la app: quita el fondo (blanco o transparente sobrante), recorta al contenido
y crea una variante clara para el modo oscuro (<clave>-d.png). Ejecutar tras tools/fetch_logos.py."""
import json, pathlib
from PIL import Image

def _cols(im):
    a = im.getchannel("A").load()
    w, h = im.size
    return [sum(1 for y in range(h) if a[x, y] > 20) for x in range(w)]


def _stack(top, bottom, gap_ratio=0.18):
    """Pone una parte encima de la otra, centradas (versión vertical del logotipo)."""
    top = top.crop(top.getchannel("A").getbbox())
    bottom = bottom.crop(bottom.getchannel("A").getbbox())
    gap = int(max(top.size[1], bottom.size[1]) * gap_ratio)
    w = max(top.size[0], bottom.size[0])
    out = Image.new("RGBA", (w, top.size[1] + gap + bottom.size[1]), (0, 0, 0, 0))
    out.paste(top, ((w - top.size[0]) // 2, 0), top)
    out.paste(bottom, ((w - bottom.size[0]) // 2, top.size[1] + gap), bottom)
    return out


def split_word(im):
    """Logotipo de una sola línea muy ancho (Johnson&Johnson): lo parte en dos líneas por el hueco más claro del centro."""
    c = _cols(im)
    w = len(c)
    lo, hi = int(w * 0.45), int(w * 0.62)
    x = min(range(lo, hi), key=lambda i: (c[i], abs(i - w // 2)))
    return _stack(im.crop((0, 0, x, im.size[1])), im.crop((x, 0, w, im.size[1])), 0.25)


def symbol_over_word(im):
    """Símbolo a la izquierda + nombre (Novartis): símbolo más grande encima del nombre."""
    c = _cols(im)
    x = next(i for i in range(len(c)) if c[i] == 0 and any(c[:i]))
    sym = im.crop((0, 0, x, im.size[1]))
    sym = sym.crop(sym.getchannel("A").getbbox())
    sym = sym.resize((int(sym.size[0] * 1.6), int(sym.size[1] * 1.6)), Image.LANCZOS)
    return _stack(sym, im.crop((x, 0, im.size[0], im.size[1])), 0.12)


STACK = {"jnj": split_word, "novartis": symbol_over_word}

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
    if key in STACK and im.size[0] / im.size[1] > 4:
        im = STACK[key](im)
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
    meta["r"] = round(im.size[0] / im.size[1], 2)
    meta["file"] = f"{key}.png"
    meta["dark"] = f"{key}-d.png"
    print(key, im.size)
(d / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
