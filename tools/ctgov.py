#!/usr/bin/env python3
"""Descarga de ClinicalTrials.gov (API v2) los ensayos de fase 2 a 4 con resultados publicados más recientes
para cada enfermedad de data/enfermedades.json y escribe data/ensayos_ct.json.
Si hay resultados nuevos respecto a la última descarga, escribe payload.json para el aviso al móvil.
Se ejecuta en GitHub Actions (tiene acceso a internet)."""
import datetime, json, pathlib, time, urllib.parse, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent
ENF = json.loads((root / "data" / "enfermedades.json").read_text(encoding="utf-8"))
OUT = root / "data" / "ensayos_ct.json"
API = "https://clinicaltrials.gov/api/v2/studies"
FIELDS = ",".join(["NCTId", "BriefTitle", "Acronym", "Condition", "LeadSponsorName", "Phase", "OverallStatus", "StudyType",
                   "ResultsFirstPostDate", "LastUpdatePostDate", "StartDate", "PrimaryCompletionDate", "EnrollmentCount",
                   "InterventionName", "InterventionType", "LocationCountry"])
UA = {"User-Agent": "pharma-debrief/1.0 (+https://mbaosgc-pharma.github.io/pharma-debrief/)", "Accept": "application/json"}
FASE = {"EARLY_PHASE1": "Fase 1", "PHASE1": "Fase 1", "PHASE2": "Fase 2", "PHASE3": "Fase 3", "PHASE4": "Fase 4", "NA": ""}
ESTADO = {"COMPLETED": "Completado", "ACTIVE_NOT_RECRUITING": "Activo, sin reclutar", "TERMINATED": "Terminado",
          "RECRUITING": "Reclutando", "WITHDRAWN": "Retirado", "SUSPENDED": "Suspendido", "UNKNOWN": "Desconocido"}


def get(params):
    url = API + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def study(s):
    p = s.get("protocolSection", {})
    idm, st, sp = p.get("identificationModule", {}), p.get("statusModule", {}), p.get("sponsorCollaboratorsModule", {})
    dm, cm, am = p.get("designModule", {}), p.get("conditionsModule", {}), p.get("armsInterventionsModule", {})
    fases = [FASE.get(x, x) for x in dm.get("phases", []) if FASE.get(x, x)]
    return {"nct": idm.get("nctId", ""), "titulo": idm.get("briefTitle", ""),
            "fase": " / ".join(dict.fromkeys(fases)), "estado": ESTADO.get(st.get("overallStatus", ""), st.get("overallStatus", "")),
            "patrocinador": (sp.get("leadSponsor") or {}).get("name", ""),
            "n": (dm.get("enrollmentInfo") or {}).get("count"),
            "resultados": (st.get("resultsFirstPostDateStruct") or {}).get("date", ""),
            "fin": (st.get("primaryCompletionDateStruct") or {}).get("date", ""),
            "intervenciones": list(dict.fromkeys(i.get("name", "") for i in am.get("interventions", []) if i.get("name")))[:3],
            "condiciones": cm.get("conditions", [])[:3],
            # Campos estructurados para la terminal de ensayos (códigos originales de la API v2)
            "acr": idm.get("acronym", ""), "tipo": dm.get("studyType", ""), "ph": dm.get("phases", []),
            "st": st.get("overallStatus", ""), "inicio": (st.get("startDateStruct") or {}).get("date", ""),
            "act": (st.get("lastUpdatePostDateStruct") or {}).get("date", ""),
            "interv": [{"n": n, "t": t} for n, t in dict.fromkeys((i.get("name", ""), i.get("type", "")) for i in am.get("interventions", []) if i.get("name"))][:6],
            "paises": sorted({l.get("country") for l in (p.get("contactsLocationsModule") or {}).get("locations", []) if l.get("country")})}


desde = (datetime.date.today() - datetime.timedelta(days=365)).isoformat()
prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"enfermedades": []}
vistos = {e["nct"] for d in prev.get("enfermedades", []) for e in d.get("estudios", [])}
out = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"), "fuente": "ClinicalTrials.gov", "enfermedades": []}
nuevos = []
fallidas = []
for d in ENF:
    base = {"query.cond": d["q"], "fields": FIELDS, "pageSize": 12, "sort": "ResultsFirstPostDate:desc", "format": "json"}
    intentos = [dict(base, **{"filter.advanced": f"AREA[ResultsFirstPostDate]RANGE[{desde},MAX] AND (AREA[Phase]PHASE2 OR AREA[Phase]PHASE3 OR AREA[Phase]PHASE4)"}),
                dict(base, aggFilters="results:with")]
    est = None
    for prm in intentos:
        try:
            est = [study(s) for s in get(prm).get("studies", [])]
            break
        except Exception as e:  # noqa: BLE001
            print(f"{d['id']}: falló ({e})")
    prev_d = next((x for x in prev.get("enfermedades", []) if x.get("id") == d["id"]), None)
    if est is None:
        fallidas.append(d["nombre"])
        est = prev_d.get("estudios", []) if prev_d else []
    else:
        for e in est:
            if e["nct"] and e["nct"] not in vistos and prev.get("enfermedades"):
                nuevos.append((d["nombre"], e))
    out["enfermedades"].append({"id": d["id"], "nombre": d["nombre"], "q": d["q"], "estudios": est})
    time.sleep(0.5)
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"ensayos_ct.json: {sum(len(x['estudios']) for x in out['enfermedades'])} ensayos en {len(out['enfermedades'])} enfermedades · {len(nuevos)} con resultados nuevos")
if nuevos:
    n, e = nuevos[0]
    body = f"{n}: {e['titulo']}" + (f" (y {len(nuevos) - 1} más)" if len(nuevos) > 1 else "")
    (root / "payload.json").write_text(json.dumps({"title": f"Ensayos clínicos · {len(nuevos)} resultado{'s' if len(nuevos) > 1 else ''} nuevo{'s' if len(nuevos) > 1 else ''}",
                                                    "body": body[:180], "url": "https://mbaosgc-pharma.github.io/pharma-debrief/#ensayos"}, ensure_ascii=False), encoding="utf-8")
if fallidas:  # aviso al iPhone: se mantienen los datos anteriores de esas enfermedades
    (root / "aviso.json").write_text(json.dumps({
        "title": "Pharma Debrief · problema: ensayos clínicos",
        "body": (f"ClinicalTrials.gov no respondió para {len(fallidas)} de {len(out['enfermedades'])} enfermedades ({', '.join(fallidas)}); se mantienen los datos anteriores.")[:180],
        "url": "https://mbaosgc-pharma.github.io/pharma-debrief/#ensayos"}, ensure_ascii=False), encoding="utf-8")
