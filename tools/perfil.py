#!/usr/bin/env python3
"""Perfiles y destinatarios de los avisos al móvil.

Destinatarios:
- Las personas registradas en la app (pantalla de registro). Su ficha se guarda en la hoja de cálculo de registros
  (Google Sheets, vía Google Apps Script, URL en data/registro.json). Su suscripción y su perfil van cifrados con la clave
  pública de los avisos: solo los workflows, con la clave privada del secreto PUSH_CONFIG, pueden leerlos.
- El dispositivo del propietario guardado en el secreto PUSH_CONFIG ({k: clave privada VAPID, s: suscripción}), con el
  perfil opcional del secreto PUSH_PERFIL. Si ese dispositivo también está registrado, manda su ficha de registro.

Perfil: {"t": [cartera y alias], "a": [ids de data/areas.json], "e": [enfermedades], "o": [otros intereses],
         "c": "compañía", "x": {"cartera": bool, "plazos": bool, "acceso": bool}}
"""
import json, os, pathlib, re, unicodedata, urllib.parse, urllib.request

root = pathlib.Path(__file__).resolve().parent.parent


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _load(rel, default):
    try:
        return json.loads((root / rel).read_text(encoding="utf-8"))
    except Exception:
        return default


AREAS = _load("data/areas.json", {}).get("areas", [])
AREA_RX = {a["id"]: re.compile(a["rx"]) for a in AREAS}
AREA_N = {a["id"]: a["n"] for a in AREAS}
AREA_TAGS = {a["id"]: set(a.get("tags", [])) for a in AREAS}
ENF_SYN = {norm(e["n"]): e.get("s", []) for e in _load("data/enfermedades_lista.json", {}).get("enfermedades", [])}


def limpiar(p):
    if not isinstance(p, dict):
        return None
    for k in ("t", "a", "e", "o"):
        p[k] = [x for x in (p.get(k) or []) if isinstance(x, str) and x.strip()]
    p.setdefault("x", {})
    if p.get("c") and p["c"] not in p["t"]:
        p["t"].append(p["c"])
    return p


def cargar():
    """Perfil del propietario (secreto PUSH_PERFIL)."""
    try:
        return limpiar(json.loads(os.environ.get("PUSH_PERFIL", "").strip() or "null"))
    except Exception:
        return None


def reg_url():
    return os.environ.get("REG_URL") or _load("data/registro.json", {}).get("url", "")


def abrir(cifrado, k):
    """Descifra los datos que la app cifra para el servidor con la clave pública VAPID (ECDH P-256 + HKDF + AES-GCM)."""
    import base64
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    b64 = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
    raw = b64(cifrado)
    priv = ec.derive_private_key(int.from_bytes(b64(k), "big"), ec.SECP256R1())
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw[:65])
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"pharma-debrief-registro").derive(priv.exchange(ec.ECDH(), pub))
    return json.loads(AESGCM(key).decrypt(raw[65:77], raw[77:], None).decode("utf-8"))


def registrados(k):
    """Personas registradas en la hoja (sus datos técnicos van cifrados: la hoja no necesita clave)."""
    url = reg_url()
    if not url or not k:
        return []
    req = urllib.request.Request(url, headers={"User-Agent": "pharma-debrief"})
    with urllib.request.urlopen(req, timeout=40) as r:
        d = json.loads(r.read().decode("utf-8"))
    out = []
    for x in d.get("datos", []):
        try:
            o = abrir(x.get("c", ""), k)
        except Exception as e:  # noqa: BLE001
            print("registro ilegible", x.get("id", ""), type(e).__name__)
            continue
        out.append({"id": x.get("id", ""), "sub": o.get("sub"), "perfil": o.get("perfil") or {}})
    return out


def destinatarios():
    """[{sub, perfil, owner}] sin repetir dispositivos: primero los registrados, después el propietario."""
    out, seen = [], set()
    try:
        cfg = json.loads(os.environ.get("PUSH_CONFIG", "") or "null")
    except Exception:
        cfg = None
    try:
        for u in registrados((cfg or {}).get("k")):
            s = u.get("sub") or {}
            ep = s.get("endpoint")
            if ep and ep not in seen:
                seen.add(ep)
                out.append({"sub": s, "perfil": limpiar(u.get("perfil") or {}), "owner": False, "id": u.get("id", "")})
    except Exception as e:  # noqa: BLE001
        print("No se pudo leer la lista de registrados:", e)
    if cfg and cfg.get("s"):
        ep = cfg["s"].get("endpoint")
        if ep in seen:
            for o in out:
                if o["sub"].get("endpoint") == ep:
                    o["owner"] = True
        else:
            out.append({"sub": cfg["s"], "perfil": cargar(), "owner": True, "id": "propietario"})
    return out


def escribir(fn):
    """Calcula los avisos de cada destinatario con fn(perfil, owner) -> [avisos] y los deja en envios.json."""
    env = []
    for d in destinatarios():
        try:
            pl = [p for p in (fn(d["perfil"], d["owner"]) or []) if p]
        except Exception as e:  # noqa: BLE001
            print("aviso no calculado para", d.get("id"), e)
            pl = []
        if pl:
            env.append({"sub": d["sub"], "payloads": pl, "id": d.get("id", "")})
    (root / "envios.json").write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")
    print(json.dumps([{"id": e["id"], "avisos": [p.get("title") for p in e["payloads"]]} for e in env], ensure_ascii=False))
    return env


def _word(term):
    t = re.escape(norm(term).strip())
    return re.compile(r"(^|[^a-z0-9ñ])" + t + r"(?![a-z0-9ñ])") if t else None


def texto(n):
    return norm(" · ".join(str(x) for x in [n.get("titulo") or n.get("t") or "", n.get("compania", ""), n.get("comprador", ""),
                                            n.get("objetivo", ""), " ".join(n.get("keywords") or []),
                                            " ".join(n.get("puntos") or []), n.get("indicacion", ""), n.get("ticker", "")]))


def cartera(n, p):
    if not p:
        return []
    t = texto(n)
    return [x for x in p.get("t", []) + p.get("o", []) if (r := _word(x)) and r.search(t)]


def areas_de(n, solo=None):
    t = texto(n)
    tags = set(n.get("areas") or [])
    out = [a for a, r in AREA_RX.items() if r.search(t) or (AREA_TAGS[a] & tags)]
    return [a for a in out if a in solo] if solo is not None else out


def enfermedades(n, p):
    if not p:
        return []
    t = texto(n)
    out = []
    for e in p.get("e", []):
        k = norm(e).strip()
        if not k:
            continue
        pats = [re.escape(k)] + [re.escape(norm(s)) for s in ENF_SYN.get(k, []) if len(s) > 2]
        m = re.match(r"cancer de (.+)", k)
        if m:
            pats.append(r"(cancer|tumor(es)?|carcinoma|adenocarcinoma) (de |del )?(la )?" + re.escape(m.group(1)))
        if any(re.search(r"(^|[^a-z0-9])(" + q + r")(?![a-z0-9])", t) for q in pats):
            out.append(e)
    return out


def interes(n, p):
    """Motivos por los que una pieza interesa al perfil: (cartera u otros intereses, enfermedades, áreas)."""
    if not p:
        return [], [], []
    return cartera(n, p), enfermedades(n, p), areas_de(n, set(p.get("a", [])))


def quiere(p, clave):
    return not p or (p.get("x") or {}).get(clave, True) is not False
