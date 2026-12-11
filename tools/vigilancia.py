#!/usr/bin/env python3
"""Vigilancia automática del Pharma Debrief.

Comprueba que la web publicada tiene la edición de hoy (y, por la noche, la actualización de cierre)
y que las cotizaciones están al día. Si algo falla, escribe payload.json con el aviso para el iPhone
y sale con código 1 (el workflow envía el aviso y GitHub marca la ejecución como fallida).
Uso: python3 tools/vigilancia.py manana|noche"""
import datetime, json, pathlib, re, sys, urllib.request
from zoneinfo import ZoneInfo

root = pathlib.Path(__file__).resolve().parent.parent
WEB = "https://mbaosgc-pharma.github.io/pharma-debrief/"
modo = (sys.argv[1:] or ["manana"])[0]
ahora = datetime.datetime.now(ZoneInfo("Europe/Madrid"))
dia = ahora.date()
# GitHub retrasa a veces la ejecución nocturna (23:45) más allá de medianoche: si la de "noche"
# arranca de madrugada, revisa la edición del día anterior, que es la que corresponde.
if modo == "noche" and ahora.hour < 12:
    dia -= datetime.timedelta(days=1)
hoy = dia.isoformat()
problemas = []

# 1. Web publicada (lo que ve el iPhone)
try:
    html = urllib.request.urlopen(urllib.request.Request(WEB + "?chk=" + str(ahora.timestamp()), headers={"Cache-Control": "no-cache"}), timeout=30).read().decode("utf-8", "replace")
    m = re.search(r'"fecha":\s*"(\d{4}-\d{2}-\d{2})"', html)
    fecha_web = m.group(1) if m else None
    if fecha_web != hoy:
        problemas.append(f"la web muestra la edición del {fecha_web or 'desconocido'}, no la de hoy")
    elif modo == "noche" and not re.search(r'"tipo":\s*"[^"]*cierre', html, re.I):
        problemas.append("no se ha publicado la actualización de cierre")
except Exception as e:  # noqa: BLE001
    problemas.append(f"la web no responde ({e.__class__.__name__})")

# 2. Edición archivada en el repositorio
if not (root / "archivo" / f"{hoy}.json").exists():
    problemas.append("no hay edición de hoy en el archivo")

# 3. Cotizaciones (las actualiza GitHub Actions)
try:
    mk = json.loads((root / "data" / "mercados.json").read_text(encoding="utf-8"))
    act = datetime.datetime.fromisoformat(mk["actualizado"].replace("Z", "+00:00"))
    horas = (datetime.datetime.now(datetime.timezone.utc) - act).total_seconds() / 3600
    limite = 62 if dia.weekday() == 0 else 26  # los lunes, el último dato es el cierre del viernes
    if horas > limite:
        problemas.append(f"cotizaciones sin actualizar desde hace {int(horas)} h")
except Exception as e:  # noqa: BLE001
    problemas.append(f"no se pueden leer las cotizaciones ({e.__class__.__name__})")

# 4. Ensayos de ClinicalTrials.gov (los actualiza GitHub Actions cada día)
try:
    ct = json.loads((root / "data" / "ensayos_ct.json").read_text(encoding="utf-8"))
    act = datetime.datetime.fromisoformat(ct["actualizado"].replace("Z", "+00:00"))
    horas = (datetime.datetime.now(datetime.timezone.utc) - act).total_seconds() / 3600
    if horas > 30:
        problemas.append(f"ensayos clínicos sin actualizar desde hace {int(horas)} h")
except Exception as e:  # noqa: BLE001
    problemas.append(f"no se pueden leer los ensayos clínicos ({e.__class__.__name__})")

if not problemas:
    print(f"OK {hoy} ({modo}): web, archivo y cotizaciones al día")
    sys.exit(0)
txt = "; ".join(problemas)
print("PROBLEMA:", txt)
(root / "payload.json").write_text(json.dumps({
    "title": "Pharma Debrief · aviso de vigilancia",
    "body": ("Hoy " + txt + ". Revisa las tareas programadas en Claude.")[:180],
    "url": WEB + "#hoy"}, ensure_ascii=False), encoding="utf-8")
sys.exit(1)
