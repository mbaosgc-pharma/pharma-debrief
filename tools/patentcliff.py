#!/usr/bin/env python3
"""Base de datos del Patent Cliff a partir de fuentes oficiales (se ejecuta en GitHub Actions; ver .github/workflows/patentcliff.yml).

Fuentes:
  - FDA Orange Book (productos, patentes y exclusividades de los medicamentos de síntesis química, NDA)
  - FDA Drugs@FDA (fecha de la primera aprobación de cada NDA y BLA y aprobaciones posteriores de eficacia = nuevas indicaciones)
  - EMA, informe de medicamentos autorizados (fecha de autorización en la UE, área terapéutica, ATC, titular)
  - data/blockbusters.json: ventas mundiales de 2025 (> 1.000 M$) y fechas de pérdida de exclusividad publicadas por las compañías

Salida: data/patentcliff.json  (solo medicamentos innovadores: sin genéricos ni biosimilares)
Uso: python3 tools/patentcliff.py [--dir carpeta_con_descargas]
"""
import csv, datetime, io, json, pathlib, re, sys, time, urllib.request, zipfile

root = pathlib.Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (compatible; PharmaDebrief/1.0; +https://mbaosgc-pharma.github.io/pharma-debrief/)"}
URLS = {
    "orange": "https://www.fda.gov/media/76860/download?attachment",
    "drugsfda": "https://www.fda.gov/media/89850/download?attachment",
    "ema": "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines-report_en.xlsx",
}
MES = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def get(url, tries=3):
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                return r.read()
        except Exception as e:
            err = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def fecha_en(s):
    """'Jun 6, 2030' -> '2030-06-06'"""
    m = re.match(r"\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),\s*(\d{4})", s or "")
    if not m or m.group(1).lower() not in MES:
        return None
    return f"{m.group(3)}-{MES[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"[®™]", "", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9áéíóúüñ\-; ]", " ", s)).strip()


SAL = r"\b(hydrochloride|hcl|sodium|potassium|calcium|magnesium|maleate|mesylate|besylate|tartrate|succinate|citrate|acetate|phosphate|sulfate|fumarate|bromide|chloride|monohydrate|dihydrate|hydrate|anhydrous|disodium|dipotassium|tosylate|malate|hyclate|lactate)\b"


def inn_key(s):
    s = norm(s)
    s = re.sub(SAL, "", s)
    s = re.sub(r"-[a-z]{4}\b", "", s)  # sufijo de 4 letras de los biológicos de la FDA
    parts = sorted(p.strip() for p in re.split(r";|,| and |/|\+", s) if p.strip())
    return "; ".join(parts)


def area_de(texto, atc):
    t = (texto or "").lower()
    R = [("Oncología", r"neoplas|carcinoma|cancer|lymphoma|leukemi|leukaemi|melanoma|myeloma|tumou?r|sarcoma|glioma|blastoma|mesothelioma"),
         ("Vacunas", r"vaccin|immuni[sz]ation"),
         ("Infecciosas", r"hiv|hepatitis|infection|bacteri|viral|virus|covid|influenza|fung|tubercul|malaria|sepsis"),
         ("Endocrinología y obesidad", r"diabet|obesit|overweight|thyroid|growth|acromegal|hypogonad|cushing"),
         ("Cardiología", r"hypertens|heart|cardi|thrombo|embol|atrial|coronary|hyperlipid|hypercholester|stroke|myocard"),
         ("Neurología", r"sclerosis|epilep|seizure|migraine|alzheimer|parkinson|neuropath|myasthenia|spinal muscular|huntington|amyotrophic"),
         ("Psiquiatría", r"schizophren|depress|bipolar|anxiety|attention deficit|adhd|insomnia|substance"),
         ("Respiratorio", r"asthma|pulmonary|copd|bronch|cystic fibrosis|respiratory"),
         ("Hematología", r"anemi|anaemi|hemophil|haemophil|thalass|sickle|thrombocytop|neutropen|hemoglobinuria|haemoglobinuria"),
         ("Oftalmología", r"macular|retin|eye|ocular|glaucoma|uveitis"),
         ("Inmunología", r"arthritis|psoria|colitis|crohn|lupus|dermatitis|spondyl|urticaria|eczema|hidradenitis|inflammatory bowel"),
         ("Nefrología", r"kidney|renal|nephr"),
         ("Digestivo y hepatología", r"liver|hepat|cholang|biliary|gastro|bowel|pancrea"),
         ("Dermatología", r"skin|acne|alopecia|vitiligo")]
    out = [a for a, rx in R if re.search(rx, t)]
    if "Oncología" in out:
        out = ["Oncología"]
    elif "Inmunología" in out:
        out = ["Inmunología"] + [a for a in out if a != "Inmunología"]
    if not out and atc:
        a = atc.upper()
        for pref, ar in (("L01", "Oncología"), ("L04", "Inmunología"), ("L03", "Inmunología"), ("A10", "Endocrinología y obesidad"), ("J07", "Vacunas"), ("J", "Infecciosas"),
                         ("C", "Cardiología"), ("N05", "Psiquiatría"), ("N06", "Psiquiatría"), ("N", "Neurología"), ("R", "Respiratorio"), ("B", "Hematología"),
                         ("S01", "Oftalmología"), ("M", "Reumatología"), ("D", "Dermatología"), ("A", "Digestivo y hepatología"), ("H", "Endocrinología y obesidad")):
            if a.startswith(pref):
                out = [ar]
                break
    return out[:2]


def tabla(raw, sep):
    txt = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    rd = csv.reader(io.StringIO(txt), delimiter=sep)
    cab = [c.strip() for c in next(rd)]
    return [dict(zip(cab, [c.strip() for c in r])) for r in rd if r]


def zip_tablas(raw, sep):
    z = zipfile.ZipFile(io.BytesIO(raw))
    return {pathlib.Path(n).name.lower(): tabla(z.read(n), sep) for n in z.namelist() if n.lower().endswith(".txt")}


def main():
    d = None
    if "--dir" in sys.argv:
        d = pathlib.Path(sys.argv[sys.argv.index("--dir") + 1])
    raw = {k: (d / f"{k}.bin").read_bytes() if d else get(u) for k, u in URLS.items()}
    ob = zip_tablas(raw["orange"], "~")
    df = zip_tablas(raw["drugsfda"], "\t")
    print("Orange Book:", {k: len(v) for k, v in ob.items()}, "| Drugs@FDA:", {k: len(v) for k, v in df.items()})

    # ---- Drugs@FDA: primera aprobación, patrocinador y nuevas indicaciones ----
    apps = {r["ApplNo"].lstrip("0"): r for r in df.get("applications.txt", [])}
    cls = {r["SubmissionClassCodeID"]: r.get("SubmissionClassCode", "") for r in df.get("submissionclass_lookup.txt", [])}
    first, efic, efd = {}, {}, {}
    for s in df.get("submissions.txt", []):
        a = s["ApplNo"].lstrip("0")
        if s.get("SubmissionStatus") != "AP":
            continue
        f = (s.get("SubmissionStatusDate") or "")[:10]
        if s.get("SubmissionType") == "ORIG" and f and (a not in first or f < first[a]):
            first[a] = f
        if s.get("SubmissionType") == "SUPPL" and cls.get(s.get("SubmissionClassCodeID"), "").upper().startswith("EFFICACY"):
            efic[a] = efic.get(a, 0) + 1
            if f:
                efd.setdefault(a, []).append(f[:7])
    prods = {}
    for p in df.get("products.txt", []):
        prods.setdefault(p["ApplNo"].lstrip("0"), []).append(p)

    # ---- Orange Book: patentes y exclusividades (NDA) ----
    pat, exc, ob_prod = {}, {}, {}
    for r in ob.get("patent.txt", []):
        if r.get("Appl_Type") != "N" or r.get("Delist_Flag") == "Y":
            continue
        f = fecha_en(r.get("Patent_Expire_Date_Text"))
        if not f:
            continue
        a = r["Appl_No"].lstrip("0")
        x = pat.setdefault(a, {"max": None, "ds": None})
        x["max"] = max(x["max"] or f, f)
        if r.get("Drug_Substance_Flag") == "Y":
            x["ds"] = max(x["ds"] or f, f)
    for r in ob.get("exclusivity.txt", []):
        if r.get("Appl_Type") != "N":
            continue
        f = fecha_en(r.get("Exclusivity_Date"))
        if f:
            a = r["Appl_No"].lstrip("0")
            exc[a] = max(exc.get(a) or f, f)
    gen_first = {}
    for r in ob.get("products.txt", []):
        if r.get("Appl_Type") == "N":
            ob_prod.setdefault(r["Appl_No"].lstrip("0"), []).append(r)
        elif r.get("Appl_Type") == "A":
            f = fecha_en(r.get("Approval_Date")) or ("1982-01-01" if "prior" in (r.get("Approval_Date") or "").lower() else None)
            k = inn_key(r.get("Ingredient"))
            if f and k and (k not in gen_first or f < gen_first[k]):
                gen_first[k] = f

    us = []
    for a, ap in apps.items():
        tipo = (ap.get("ApplType") or "").upper()
        if tipo not in ("NDA", "BLA") or a not in first:
            continue
        P = prods.get(a, [])
        if not P:
            continue
        obp = ob_prod.get(a, [])
        if tipo == "NDA":
            if not obp or all(r.get("Type") == "DISCN" for r in obp):
                continue  # retirado del mercado
            if not any(r.get("RLD") == "Yes" for r in obp):
                continue  # no es el medicamento de referencia
        marca = P[0].get("DrugName", "").strip()
        ia = P[0].get("ActiveIngredient", "").strip()
        if not marca or not ia:
            continue
        sponsor = (obp[0].get("Applicant_Full_Name") if obp else "") or ap.get("SponsorName", "")
        sponsor = sponsor.title().replace(" Llc", " LLC").replace(" Inc", " Inc") if sponsor.isupper() else sponsor
        us.append({"gen": gen_first.get(inn_key(obp[0].get("Ingredient") if obp else ia)) if tipo == "NDA" else None, "appl": a, "tipo": tipo, "marca": marca, "ia": ia, "co": sponsor.strip(), "ap": first[a], "ind": efic.get(a, 0), "indl": sorted(set(efd.get(a, [])))[-4:],
                   "pat": (pat.get(a) or {}).get("max"), "pat_ds": (pat.get(a) or {}).get("ds"), "exc": exc.get(a)})
    # biosimilares: BLA cuyo principio activo base ya tenía una BLA anterior
    base_first, bios_first = {}, {}
    for u in sorted([u for u in us if u["tipo"] == "BLA"], key=lambda u: u["ap"]):
        k = inn_key(u["ia"])
        if k in base_first and re.search(r"-[a-z]{4}\b", u["ia"].lower()):
            u["biosimilar"] = True
            bios_first.setdefault(k, u["ap"])
        else:
            base_first.setdefault(k, u["ap"])
    us = [u for u in us if not u.get("biosimilar")]
    for u in us:
        if u["tipo"] == "BLA":
            u["gen"] = bios_first.get(inn_key(u["ia"]))
    print("EE. UU.: innovadores", len(us))

    # ---- EMA ----
    eu = []
    try:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw["ema"]), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        cab = None
        for r in rows:
            vals = [str(c or "").strip() for c in r]
            if any(v.lower() in ("name of medicine", "medicine name") for v in vals):
                cab = vals
                break
        if not cab:
            raise RuntimeError("EMA: no encuentro la cabecera")
        def col(*keys):
            for i, c in enumerate(cab):
                if all(k in c.lower() for k in keys):
                    return i
            return None
        C = {"n": col("name of medicine") if col("name of medicine") is not None else col("medicine name"), "cat": col("category"),
             "inn": col("international non-proprietary"), "as": col("active substance"), "st": col("status"),
             "gen": col("generic"), "bios": col("biosimilar"), "orph": col("orphan"), "ta": col("therapeutic area"), "atc": col("atc"),
             "mah": col("holder") if col("holder") is not None else col("applicant"), "date": col("marketing authorisation date"),
             "dec": col("decision date"), "url": col("url")}
        print("EMA columnas:", {k: (cab[v] if v is not None else None) for k, v in C.items()})
        def g(r, k):
            i = C.get(k)
            return r[i] if i is not None and i < len(r) else None
        for r in rows:
            if not r or not g(r, "n"):
                continue
            if g(r, "cat") and str(g(r, "cat")).lower().startswith("vet"):
                continue
            if g(r, "st") and "authorised" not in str(g(r, "st")).lower():
                continue
            if str(g(r, "gen") or "").lower() in ("yes", "true", "y") or str(g(r, "bios") or "").lower() in ("yes", "true", "y"):
                continue
            f = g(r, "date") or g(r, "dec")
            if isinstance(f, (datetime.date, datetime.datetime)):
                f = f.strftime("%Y-%m-%d")
            else:
                m = re.search(r"(\d{2})/(\d{2})/(\d{4})", str(f or "")) or None
                f = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else (str(f)[:10] if re.match(r"\d{4}-\d{2}-\d{2}", str(f or "")) else None)
            eu.append({"marca": str(g(r, "n")).strip(), "ia": str(g(r, "inn") or g(r, "as") or "").strip(), "co": str(g(r, "mah") or "").strip(),
                       "ap": f, "ta": str(g(r, "ta") or ""), "atc": str(g(r, "atc") or ""), "url": str(g(r, "url") or "") or None,
                       "orph": str(g(r, "orph") or "").lower() in ("yes", "true", "y")})
        print("UE: innovadores autorizados", len(eu))
    except Exception as e:
        print("AVISO EMA:", e)

    # ---- unir por marca (y por principio activo para el área) ----
    bb = json.loads((root / "data" / "blockbusters.json").read_text(encoding="utf-8")).get("productos", [])
    area_inn = {}
    for e in eu:
        ar = area_de(e["ta"], e["atc"])
        if ar:
            area_inn.setdefault(inn_key(e["ia"]), ar)
    for b in bb:
        if b.get("area"):
            area_inn.setdefault(inn_key(b.get("inn", "")), [b["area"]])
    P = {}
    def rec(marca):
        k = norm(marca)
        return P.setdefault(k, {"n": marca.strip().title() if marca.isupper() else marca.strip()})
    for u in us:
        r = rec(u["marca"])
        hoy = datetime.date.today().isoformat()
        loe, base = None, None
        if u["tipo"] == "BLA":
            if u["ap"] >= "2010-03-23":
                y, m, dd = u["ap"].split("-")
                loe, base = f"{int(y) + 12}-{m}-{dd}", "exclusividad de producto de referencia (12 años desde la licencia)"
        else:
            cand = [x for x in (u["pat_ds"], u["exc"]) if x]
            if cand:
                loe = max(cand)
                base = "patente del principio activo" if u["pat_ds"] and loe == u["pat_ds"] else "exclusividad regulatoria de la FDA"
        if r.get("us") and r["us"]["ap"] <= u["ap"][:7]:
            continue  # misma marca con varias solicitudes: se queda la primera aprobación
        r.update({"a": r.get("a") or u["ia"].lower(), "co": r.get("co") or u["co"],
                  "us": {"ap": u["ap"][:7], "ref": f"{u['tipo']} {u['appl']}", "ind": u["ind"], "indl": u.get("indl") or None, "pat": u["pat"], "exc": u["exc"], "loe": loe, "base": base, "gen": u.get("gen"),
                         "url": f"https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo={u['appl'].zfill(6)}"}})
    for e in eu:
        r = rec(e["marca"])
        prot = None
        if e["ap"] and e["ap"] >= "2005-11-20":
            y, m, dd = e["ap"].split("-")
            prot = f"{int(y) + 10}-{m}"
        r.update({"a": r.get("a") or e["ia"].lower(), "co": r.get("co") or e["co"],
                  "eu": {"ap": (e["ap"] or "")[:7] or None, "prot": prot, "orph": e["orph"] or None, "url": e["url"], "ta": e["ta"].strip()[:200] or None}})
        if e["orph"] and e["ap"]:
            y, m, dd = e["ap"].split("-")
            r["eu"]["orph_fin"] = f"{int(y) + 10}-{m}"
    # ventas (blockbusters): cada producto de la lista se asigna a un único registro
    first = lambda x: re.split(r"[ /(]", norm(x))[0]
    BBF = lambda b: {k2: b.get(k2) for k2 in ("sales_2025_musd", "sales_note", "url_sales", "loe_us", "loe_eu", "loe_other", "url_loe", "company") if b.get(k2) is not None}
    for b in bb:
        k = norm(b["brand"])
        r = P.get(k)
        if not r:  # «Darzalex / Darzalex Faspro», «Jardiance (familia)»: misma primera palabra; se elige la primera aprobación
            cands = [x for kk, x in P.items() if first(kk) == first(b["brand"]) and "bb" not in x]
            ik = inn_key(b.get("inn", ""))
            cands = [x for x in cands if not ik or not x.get("a") or inn_key(x["a"]) == ik] or cands
            cands.sort(key=lambda x: ((x.get("us") or {}).get("ap") or (x.get("eu") or {}).get("ap") or "9999", len(x["n"])))
            r = cands[0] if cands else None
        if r is None:
            r = P.setdefault(k, {"n": b["brand"], "a": b.get("inn", ""), "co": b.get("company", "")})
        if "bb" in r:
            continue
        r["bb"] = BBF(b)
        if b.get("area"):
            r["ar"] = [b["area"]]
    for r in P.values():
        if "ar" not in r:
            ar = area_inn.get(inn_key(r.get("a", "")))
            if ar:
                r["ar"] = ar
    L = sorted(P.values(), key=lambda r: (-(r.get("bb", {}).get("sales_2025_musd") or 0), r["n"].lower()))
    out = {"actualizado": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "fuentes": {"orange_book": URLS["orange"], "drugs_fda": URLS["drugsfda"], "ema": URLS["ema"], "ventas": "data/blockbusters.json (informes de las compañías)"},
           "nota": "EE. UU.: fecha más tardía entre la patente del principio activo y las exclusividades de la FDA (Orange Book); biológicos: 12 años desde la licencia. "
                   "UE: estimación de 10 años de protección regulatoria desde la autorización (8 + 2), que las patentes y los certificados complementarios pueden alargar. "
                   "Las fechas publicadas por las compañías prevalecen cuando existen. Pueden cambiar por litigios, acuerdos y extensiones.",
           "productos": L}
    (root / "data" / "patentcliff.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("productos:", len(L), "| con ventas:", sum(1 for r in L if "bb" in r), "| con UE:", sum(1 for r in L if "eu" in r), "| con EE. UU.:", sum(1 for r in L if "us" in r))


if __name__ == "__main__":
    main()
