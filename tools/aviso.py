#!/usr/bin/env python3
"""Avisos de problemas al iPhone (notificación push de la app).

Dos usos:
  python3 tools/aviso.py "Origen" "Qué ha fallado"            -> imprime el payload del aviso (lo usan los workflows)
  python3 tools/aviso.py --registrar "Origen" "Qué ha fallado" -> escribe avisos/problema.json; al hacer commit y push
                                                                  de ese fichero, el workflow "Aviso de problema" lo envía.
  python3 tools/aviso.py --desde avisos/problema.json          -> imprime el payload a partir del fichero registrado
"""
import datetime, json, pathlib, sys
from zoneinfo import ZoneInfo

root = pathlib.Path(__file__).resolve().parent.parent
WEB = "https://mbaosgc-pharma.github.io/pharma-debrief/#hoy"


def payload(origen, texto):
    return {"title": f"Pharma Debrief · problema: {origen}"[:80], "body": str(texto)[:180], "url": WEB}


args = sys.argv[1:]
if args[:1] == ["--desde"]:
    d = json.loads(pathlib.Path(args[1]).read_text(encoding="utf-8"))
    print(json.dumps(payload(d.get("origen", "tarea"), d.get("texto", "")), ensure_ascii=False))
elif args[:1] == ["--registrar"] and len(args) >= 3:
    ahora = datetime.datetime.now(ZoneInfo("Europe/Madrid")).isoformat(timespec="minutes")
    f = root / "avisos" / "problema.json"
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps({"fecha": ahora, "origen": args[1], "texto": args[2]}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"registrado en {f.relative_to(root)}: {args[1]} · {args[2]}")
elif len(args) >= 2:
    print(json.dumps(payload(args[0], args[1]), ensure_ascii=False))
else:
    sys.exit(__doc__)
