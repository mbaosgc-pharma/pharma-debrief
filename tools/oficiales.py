#!/usr/bin/env python3
"""Lee fuentes oficiales por sus datos abiertos (sin leer las webs):
  - BOE: API del sumario diario (https://boe.es/datosabiertos/api/boe/sumario/AAAAMMDD) -> data/boe.json
    Disposiciones del Ministerio de Sanidad y las de otros departamentos que tratan de medicamentos o productos sanitarios.
  - AEMPS: servicio REST de CIMA de problemas de suministro -> data/suministro.json
Uso: python3 tools/oficiales.py [boe|suministro|todo]   (por defecto, todo)
Sale con código 1 si una fuente falla, para que el workflow avise."""
import datetime, json, pathlib, re, sys, time, urllib.request, urllib.error

root = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "PharmaDebrief/1.0 (+https://mbaosgc-pharma.github.io/pharma-debrief/)", "Accept": "application/json"}
RX_MED = re.compile(r"medicament|farmac|aemps|productos? sanitari|vacun|ensayos? cl[ií]nic|estupefacient|psicotr[oó]p", re.I)


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, b""
            err = e
        except Exception as e:  # red
            err = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def boe_items(node, ctx, out):
    """Recorre el JSON del sumario sin depender de su forma exacta: guarda cada disposición con su sección y departamento."""
    if isinstance(node, list):
        for x in node:
            boe_items(x, ctx, out)
        return
    if not isinstance(node, dict):
        return
    if "identificador" in node and "titulo" in node:
        def u(k):
            v = node.get(k)
            return v.get("texto") if isinstance(v, dict) else v
        out.append({"id": node.get("identificador"), "titulo": " ".join(str(node.get("titulo")).split()),
                    "departamento": ctx.get("departamento", ""), "seccion": ctx.get("seccion", ""),
                    "epigrafe": ctx.get("epigrafe", ""), "url_html": u("url_html"), "url_pdf": u("url_pdf")})
        return
    for k, v in node.items():
        if k in ("seccion", "departamento", "epigrafe"):
            for x in (v if isinstance(v, list) else [v]):
                if isinstance(x, dict):
                    boe_items(x, {**ctx, k: x.get("nombre") or ctx.get(k, "")}, out)
        elif isinstance(v, (dict, list)):
            boe_items(v, ctx, out)


def interesa(x):
    if re.search(r"extrav[ií]o|Facultad de|Universidad de", x["titulo"]):
        return False  # anuncios de títulos extraviados y planes de estudios
    if RX_MED.search(x["titulo"]):
        return True
    # del Ministerio de Sanidad, todo salvo nombramientos y oposiciones
    return "SANIDAD" in x["departamento"].upper() and not x["seccion"].startswith("II.")


def boe():
    path = root / "data" / "boe.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"dias": []}
    dias = {d["fecha"]: d for d in old.get("dias", [])}
    hoy = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))).date()
    leidos = 0
    for i in range(7):
        f = hoy - datetime.timedelta(days=i)
        if f.isoformat() in dias and i > 1:
            continue
        st, body = get(f"https://boe.es/datosabiertos/api/boe/sumario/{f:%Y%m%d}")
        if st == 404 or not body:
            continue
        j = json.loads(body)
        todos = []
        boe_items(j.get("data", j), {}, todos)
        sel = [x for x in todos if interesa(x)]
        dias[f.isoformat()] = {"fecha": f.isoformat(), "total": len(todos), "items": sel}
        leidos += 1
        print(f"BOE {f}: {len(todos)} disposiciones, {len(sel)} de sanidad o medicamentos")
    if not leidos:
        raise RuntimeError("BOE: no se ha podido leer ningún sumario de la última semana")
    for d in dias.values():  # la regla de selección puede cambiar: se aplica también a lo ya guardado
        d["items"] = [x for x in d.get("items", []) if interesa(x)]
    keep = sorted(dias.values(), key=lambda d: d["fecha"], reverse=True)[:14]
    path.write_text(json.dumps({"actualizado": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                                "fuente": "BOE · API de datos abiertos (sumario)", "dias": keep}, ensure_ascii=False, indent=1), encoding="utf-8")


def ms(v):
    try:
        return datetime.datetime.fromtimestamp(int(v) / 1000, datetime.timezone.utc).date().isoformat()
    except Exception:
        return v if isinstance(v, str) else None


def suministro():
    path = root / "data" / "suministro.json"
    res, pag, total = [], 1, None
    while pag <= 400:
        st, body = get(f"https://cima.aemps.es/cima/rest/psuministro?pagina={pag}")
        if st != 200:
            break
        j = json.loads(body)
        filas = j.get("resultados") or []
        if pag == 1:
            total = j.get("totalFilas")
            print("CIMA psuministro: totalFilas", total, "campos", sorted(filas[0].keys()) if filas else [])
        res += filas
        if not filas or (total and len(res) >= total):
            break
        pag += 1
        time.sleep(0.3)
    if not res:
        raise RuntimeError("CIMA: sin resultados de problemas de suministro")
    hoy = datetime.date.today().isoformat()
    items = []
    for r in res:
        fin, ffin = ms(r.get("fini")), ms(r.get("ffin"))
        activo = r.get("activo")
        if activo is False or (ffin and ffin < hoy):
            continue
        items.append({"cn": r.get("cn"), "nombre": " ".join(str(r.get("nombre") or "").split()), "inicio": fin, "fin_previsto": ffin,
                      "tipo": r.get("tipoProblemaSuministro"), "observ": " ".join(str(r.get("observ") or "").split()) or None})
    items.sort(key=lambda x: x["inicio"] or "", reverse=True)
    path.write_text(json.dumps({"actualizado": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                                "fuente": "AEMPS · CIMA (problemas de suministro)", "activos": len(items), "items": items[:400]},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"CIMA: {len(res)} filas leídas, {len(items)} problemas activos")


if __name__ == "__main__":
    que = sys.argv[1] if len(sys.argv) > 1 else "todo"
    fallos = []
    for nombre, fn in (("boe", boe), ("suministro", suministro)):
        if que in (nombre, "todo"):
            try:
                fn()
            except Exception as e:
                fallos.append(f"{nombre}: {e}")
                print("ERROR", nombre, e)
    sys.exit(1 if fallos else 0)
