#!/usr/bin/env python3
"""Documentos de cada medicamento para su línea de tiempo -> data/fichas/<n>.json (32 trozos que la app carga bajo demanda).

  FDA  (openFDA, descarga masiva de Drugs@FDA): autorización y cada ampliación de eficacia, con la carta de aprobación (PDF)
       y la ficha técnica (PDF) de esa fecha; de la carta se extrae la frase de la indicación nueva ("provides for ...").
  EMA  (página del EPAR): ficha técnica vigente (PDF) y, del documento de pasos posteriores a la autorización (PDF),
       cada "Extension of indication" con su texto y fecha de la Comisión Europea.
  Ensayos publicados (PubMed): ensayos aleatorizados o de fase 3 del principio activo en revistas de referencia
       (NEJM, Lancet, JAMA, JCO, Nature Medicine, BMJ...), con enlace al artículo (DOI).

Se ejecuta en GitHub Actions por tandas: guarda lo ya procesado en data/fichas_cache.json y sigue donde lo dejó.
Prioridad: blockbusters primero, luego por fecha de autorización más reciente."""
import datetime, io, json, os, pathlib, re, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request, zipfile

root = pathlib.Path(__file__).resolve().parent.parent
OUT = root / "data" / "fichas"
OUT.mkdir(parents=True, exist_ok=True)
CACHE = root / "data" / "fichas_cache.json"
BUDGET = float(os.environ.get("MINUTOS", "300")) * 60
T0 = time.time()
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
BAD = {}  # host -> errores 403/404 seguidos (si un servidor bloquea, se deja de insistir en esta tanda)
JOURNALS = ['"N Engl J Med"[ta]', '"Lancet"[ta]', '"Lancet Oncol"[ta]', '"Lancet Neurol"[ta]', '"Lancet Diabetes Endocrinol"[ta]',
            '"Lancet Respir Med"[ta]', '"Lancet Haematol"[ta]', '"Lancet Infect Dis"[ta]', '"JAMA"[ta]', '"JAMA Oncol"[ta]',
            '"J Clin Oncol"[ta]', '"Nat Med"[ta]', '"BMJ"[ta]', '"Ann Oncol"[ta]', '"Blood"[ta]', '"Circulation"[ta]',
            '"Eur Heart J"[ta]', '"Diabetes Care"[ta]', '"Ann Rheum Dis"[ta]', '"Gastroenterology"[ta]', '"J Am Coll Cardiol"[ta]']


def left():
    return BUDGET - (time.time() - T0)


def get(url, binary=False, tries=3, timeout=40):
    err = None
    for i in range(tries):
        try:
            u = urllib.parse.quote(url, safe=":/?&=%#,+;@")
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=timeout) as r:
                b = r.read()
                return b if binary else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                h = urllib.parse.urlparse(url).netloc
                BAD[h] = BAD.get(h, 0) + 1
                raise
            err = e
            time.sleep(1.5 * (i + 1))
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(1.5 * (i + 1))
    raise err


def pdf_text(b):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(b)
        f.flush()
        r = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", "replace")


def clean(t):
    return re.sub(r"\s+", " ", t or "").strip()


def key_of(p):
    ref = (p.get("us") or {}).get("ref") or ""
    if ref:
        return ref.replace(" ", "")
    u = (p.get("eu") or {}).get("url") or ""
    return "EU:" + u.rstrip("/").split("/")[-1] if u else None


def shard(k):
    return sum(ord(c) for c in k) % 32


def ymd(s):
    s = str(s or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if re.fullmatch(r"\d{8}", s) else None


cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
cache.setdefault("letras", {})   # url de la carta -> frase de la indicación
cache.setdefault("ema", {})      # slug -> {pi, pasos, ext:[...], t}
cache.setdefault("pub", {})      # principio activo -> {t, items}
P = json.loads((root / "data" / "patentcliff.json").read_text(encoding="utf-8"))["productos"]


def prio(p):
    return (-(((p.get("bb") or {}).get("sales_2025_musd")) or 0), -int(str((p.get("us") or {}).get("ap") or (p.get("eu") or {}).get("ap") or "0000")[:4]))


P = sorted(P, key=prio)

# ---------------- FDA: descarga masiva de Drugs@FDA (openFDA) ----------------
fda = {}
try:
    z = zipfile.ZipFile(io.BytesIO(get("https://download.open.fda.gov/drug/drugsfda/drug-drugsfda-0001-of-0001.json.zip", binary=True, timeout=180)))
    for res in json.loads(z.read(z.namelist()[0]))["results"]:
        fda[res.get("application_number", "")] = res.get("submissions") or []
    print("openFDA:", len(fda), "solicitudes")
except Exception as e:  # noqa: BLE001
    print("openFDA no disponible:", e)


def indication_from_letter(url):
    if url in cache["letras"]:
        return cache["letras"][url]
    if left() < 600 or BAD.get(urllib.parse.urlparse(url).netloc, 0) >= 25:
        return None
    try:
        t = clean(pdf_text(get(url.replace("http://", "https://"), binary=True)))
        m = re.search(r"(?:application|supplement)s?\s+(?:\([^)]*\)\s+)?provides? for (.{20,700}?\.)(?:\s|$)", t, re.I)
        s = m.group(1) if m else ""
        s = re.sub(r"^(?:the use of )", "", s, flags=re.I)
        cache["letras"][url] = s[:600]
        time.sleep(0.4)
        return cache["letras"][url]
    except Exception as e:  # noqa: BLE001
        print("carta", url, e)
        return None


def fda_docs(p):
    ref = ((p.get("us") or {}).get("ref") or "").replace(" ", "")
    subs = fda.get(ref) or []
    out = []
    for s in subs:
        if s.get("submission_status") != "AP":
            continue
        typ, cls = s.get("submission_type"), (s.get("submission_class_code") or "").upper()
        if typ == "SUPPL" and cls != "EFFICACY":
            continue
        docs = s.get("application_docs") or []
        letter = next((d.get("url") for d in docs if (d.get("type") or "").lower().startswith("letter")), None)
        label = next((d.get("url") for d in docs if (d.get("type") or "").lower().startswith("label")), None)
        ev = {"f": ymd(s.get("submission_status_date")), "tipo": "orig" if typ == "ORIG" else "ind", "n": s.get("submission_number")}
        if letter:
            ev["carta"] = letter
        if label:
            ev["ficha"] = label
        if letter and (typ == "SUPPL" or len(out) < 1):
            txt = indication_from_letter(letter)
            if txt:
                ev["txt"] = txt
        if ev["f"]:
            out.append(ev)
    out.sort(key=lambda e: e["f"])
    return out


# ---------------- EMA: EPAR, ficha técnica y ampliaciones de indicación ----------------
DATE = r"(\d{1,2}/\d{1,2}/\d{4})"


def ema_docs(p):
    u = (p.get("eu") or {}).get("url") or ""
    slug = u.rstrip("/").split("/")[-1]
    if not slug:
        return None
    c = cache["ema"].get(slug)
    if c and c.get("t", "") >= (datetime.date.today() - datetime.timedelta(days=30)).isoformat():
        return c
    if left() < 600:
        return c
    c = {"t": datetime.date.today().isoformat(), "ext": []}
    try:
        h = get(u)
        links = re.findall(r'href="([^"]+?\.pdf)"', h)
        pi = next((l for l in links if "epar-product-information" in l and l.endswith("_en.pdf")), None)
        ps = next((l for l in links if "procedural-steps-taken" in l and "after-authorisation" in l and l.endswith("_en.pdf")), None)
        fix = lambda l: l if l.startswith("http") else "https://www.ema.europa.eu" + l
        if pi:
            c["pi"] = fix(pi)
        if ps:
            c["pasos"] = fix(ps)
            t = clean(pdf_text(get(c["pasos"], binary=True)))
            for m in re.finditer(r"Extension of (?:the )?indication", t, re.I):
                seg = t[m.start():m.start() + 900]
                d = re.search(DATE, seg)
                scope = seg[:d.start()] if d else seg[:400]
                dates = re.findall(DATE, seg[(d.start() if d else 0):(d.start() + 60 if d else 0)])
                fecha = None
                if dates:
                    dd = dates[1] if len(dates) > 1 else dates[0]
                    try:
                        fecha = datetime.datetime.strptime(dd, "%d/%m/%Y").date().isoformat()
                    except ValueError:
                        fecha = None
                scope = re.sub(r"\bPage \d+\s*/\s*\d+\s*", "", clean(scope))
                scope = re.split(r"\s(?:As (?:a )?consequence|The (?:Package Leaflet|RMP)|Sections? \d\.\d)", scope)[0]
                scope = re.sub(r"\s*(SmPC|Annex|PL|Labelling).*$", "", scope)[:600]
                if fecha and not any(x["f"] == fecha and x["txt"][:60] == scope[:60] for x in c["ext"]):
                    c["ext"].append({"f": fecha, "txt": scope})
        time.sleep(0.6)
    except Exception as e:  # noqa: BLE001
        print("EMA", slug, e)
    cache["ema"][slug] = c
    return c


# ---------------- PubMed: ensayos publicados en revistas de referencia ----------------
def pubs(active):
    a = re.split(r"[;,/]| and ", (active or "").lower())[0].strip()
    a = re.sub(r"\b(hydrochloride|sodium|potassium|calcium|mesylate|maleate|tartrate|citrate|acetate|besylate|succinate|fumarate|phosphate|sulfate|bromide|chloride|hcl)\b", "", a).strip()
    if len(a) < 5:
        return None
    c = cache["pub"].get(a)
    if c and c.get("v") == 2 and c.get("t", "") >= (datetime.date.today() - datetime.timedelta(days=30)).isoformat():
        return c
    if left() < 600:
        return c
    c = {"t": datetime.date.today().isoformat(), "v": 2, "items": []}
    try:
        term = f'("{a}"[Title]) AND (Randomized Controlled Trial[pt] OR Clinical Trial, Phase III[pt]) AND ({" OR ".join(JOURNALS)})'
        ids = json.loads(get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "term": term, "retmax": 8, "sort": "pub_date", "retmode": "json"})))["esearchresult"]["idlist"]
        time.sleep(0.35)
        if ids:
            sm = json.loads(get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?" + urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "json"})))["result"]
            for i in ids:
                r = sm.get(i) or {}
                doi = next((x.get("value") for x in r.get("articleids", []) if x.get("idtype") == "doi"), None)
                pd = r.get("sortpubdate", "")[:10].replace("/", "-")
                c["items"].append({"f": pd[:7], "t": clean(r.get("title", ""))[:300], "j": r.get("source", ""),
                                   "u": f"https://doi.org/{doi}" if doi else f"https://pubmed.ncbi.nlm.nih.gov/{i}/", "pm": i})
            time.sleep(0.35)
    except Exception as e:  # noqa: BLE001
        print("PubMed", a, e)
    cache["pub"][a] = c
    return c


# ---------------- recorrido ----------------
shards = {i: {} for i in range(32)}
for f in OUT.glob("*.json"):
    try:
        shards[int(f.stem)] = json.loads(f.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
n = 0
for p in P:
    k = key_of(p)
    if not k:
        continue
    rec = {}
    if (p.get("us") or {}).get("ref"):
        ev = fda_docs(p)
        if ev:
            rec["fda"] = ev
    if (p.get("eu") or {}).get("url"):
        e = ema_docs(p)
        if e:
            rec["ema"] = {x: e[x] for x in ("pi", "pasos", "ext") if e.get(x)}
    pb = pubs(p.get("a"))
    if pb and pb.get("items"):
        rec["pub"] = pb["items"]
    if rec:
        shards[shard(k)][k] = rec
    n += 1
    if n % 100 == 0:
        print(n, "medicamentos ·", round((time.time() - T0) / 60), "min")
        CACHE.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if left() < 120:
        print("tiempo agotado: se sigue en la próxima ejecución")
        break
for i, d in shards.items():
    (OUT / f"{i}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
CACHE.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("hecho:", n, "medicamentos;", len(cache["letras"]), "cartas;", len(cache["ema"]), "EPAR;", len(cache["pub"]), "búsquedas en PubMed")
