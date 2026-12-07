#!/usr/bin/env python3
"""Crea el texto del aviso a partir de index.html: fecha/tipo de edición y el primer titular clave."""
import html, json, pathlib, re
s = pathlib.Path(__file__).resolve().parent.parent.joinpath("index.html").read_text(encoding="utf-8")
m = re.search(r'<div class="ed"><b>([^<]+)</b>\s*(?:—|-)?\s*([^<]*)</div>', s)
label, kind = (m.group(1).strip(), m.group(2).strip()) if m else ("", "")
cierre = "cierre" in kind.lower()
def first_h3(sec_id):
    sec = re.search(r'id="%s"[\s\S]*?</section>' % sec_id, s)
    h = re.search(r"<h3[^>]*>([\s\S]*?)</h3>", sec.group(0)) if sec else None
    return html.unescape(re.sub(r"<[^>]+>", "", h.group(1))).strip() if h else ""
head = first_h3("cierre") if cierre else ""
if not head:
    head = first_h3("esencial")
title = "Pharma Debrief · " + ("actualización de cierre" if cierre else "nueva edición")
body = (label + (": " if label and head else "") + head)[:180]
print(json.dumps({"title": title, "body": body or "Nueva edición disponible", "url": "./"}, ensure_ascii=False))
