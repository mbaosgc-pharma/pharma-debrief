#!/usr/bin/env python3
"""Convierte el HTML del Pharma Debrief en la web app de GitHub Pages y guarda la edición en el archivo.

Uso:
  python3 tools/build.py <html-de-la-edicion>                  publica como edición del día y la archiva
  python3 tools/build.py <html-de-la-edicion> --archive-only   solo la archiva (ediciones pasadas)

Genera:
  index.html                   última edición, con modo app de iPhone y enlace al archivo
  archivo/AAAA-MM-DD.html      copia de cada edición, con aviso de "edición archivada"
  archivo/index.html           lista de todas las ediciones, de la más reciente a la más antigua
  archivo/ediciones.json       registro de ediciones (fecha, etiqueta, tipo)
La fecha se lee de la cabecera de la página ("Lunes 7 de diciembre de 2026")."""
import html, json, pathlib, re, sys

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
         "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}

root = pathlib.Path(__file__).resolve().parent.parent
args = [a for a in sys.argv[1:] if not a.startswith("--")]
archive_only = "--archive-only" in sys.argv
if len(args) != 1:
    sys.exit(__doc__)
src = pathlib.Path(args[0]).read_text(encoding="utf-8")
# si la copia trae el envoltorio del visor de Claude (dos documentos anidados), quédate con el documento interior
_docs = [m.start() for m in re.finditer(r"<!doctype html", src, re.I)]
if len(_docs) > 1:
    inner = src[_docs[-1]:]
    end = re.search(r"</html>", inner, re.I)
    src = inner[:end.end()] + "\n" if end else inner

m = re.search(r'<div class="ed"><b>([^<]+)</b>\s*(?:—|-)?\s*([^<]*)</div>', src)
if not m:
    sys.exit("no se encontró la cabecera con la fecha (<div class=\"ed\"><b>…</b>)")
label, kind = m.group(1).strip(), m.group(2).strip()
d = re.search(r"(\d{1,2}) de (\w+) de (\d{4})", label)
if not d or d.group(2).lower() not in MESES:
    sys.exit(f"fecha no reconocida en la cabecera: {label!r}")
date = f"{int(d.group(3)):04d}-{MESES[d.group(2).lower()]:02d}-{int(d.group(1)):02d}"


def head(prefix):
    return f"""<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Pharma Debrief">
<meta name="theme-color" content="#0e7c86">
<meta http-equiv="Cache-Control" content="no-cache">
<link rel="manifest" href="{prefix}manifest.webmanifest">
<link rel="apple-touch-icon" sizes="180x180" href="{prefix}icons/diario-180.png">
<link rel="icon" type="image/png" sizes="192x192" href="{prefix}icons/diario-192.png">
<style>
.top{{padding-top:calc(26px + env(safe-area-inset-top,0px))!important}}
.wrap{{padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}}
body{{padding-bottom:env(safe-area-inset-bottom,0px)}}
.nav a.arc{{background:#fff;color:#0e7c86}}
.old{{background:#fff6e0;color:#6b4a00;font-size:14.5px;padding:10px max(5vw,16px);text-align:center}}
.old a{{color:#0a5e66;font-weight:600}}
</style>"""


PUSH = """<style>
.pushbar{display:none;align-items:center;gap:10px 12px;flex-wrap:wrap;background:#e6f5f2;color:#0a5e66;padding:10px max(5vw,16px);font-size:14.5px}
.pushbar.on{display:flex}
.pushbar button,.pushbar a.gh{font:600 14px Figtree,sans-serif;border:0;border-radius:999px;padding:10px 16px;min-height:40px;background:#0e7c86;color:#fff;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center}
.pushbar textarea{width:100%;min-height:80px;font:12px ui-monospace,monospace;border:1px solid #9fd3cf;border-radius:10px;padding:8px}
.pushbar ol{margin:4px 0;padding-left:20px;width:100%}
</style>
<div class="pushbar" id="pushbar"><span id="pushmsg">Recibe un aviso en el móvil con cada nueva edición.</span><button id="pushbtn" type="button">Activar avisos</button></div>
<script>
{
  const bar=document.getElementById('pushbar'),msg=document.getElementById('pushmsg'),btn=document.getElementById('pushbtn');
  const standalone=matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
  const ls=(k,v)=>{try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(_){return null}};
  const u8=s=>Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-s.length%4)%4)),c=>c.charCodeAt(0));
  if('serviceWorker' in navigator){navigator.serviceWorker.register('sw.js').catch(()=>{});}
  if('serviceWorker' in navigator&&'PushManager' in window&&ls('pd-push')!=='1'&&!(window.Notification&&Notification.permission==='denied')){
    bar.classList.add('on');
    if(!standalone){msg.textContent='Para recibir avisos, abre el Pharma Debrief desde su icono en la pantalla de inicio y pulsa ahí "Activar avisos".';btn.style.display='none';}
  }
  btn.addEventListener('click',async()=>{
    try{
      const perm=await Notification.requestPermission();
      if(perm!=='granted'){msg.textContent='No se han activado. Puedes permitirlos en Ajustes > Notificaciones > Pharma Debrief.';btn.style.display='none';return;}
      msg.textContent='Preparando…';
      const kp=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign']);
      const jwk=await crypto.subtle.exportKey('jwk',kp.privateKey);
      const pub=new Uint8Array([4,...u8(jwk.x),...u8(jwk.y)]);
      const reg=await navigator.serviceWorker.ready;
      const old=await reg.pushManager.getSubscription(); if(old) await old.unsubscribe();
      const sub=await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:pub});
      const code=JSON.stringify({k:jwk.d,s:sub.toJSON()});
      bar.innerHTML='<span>Último paso, solo una vez:</span><ol><li>Pulsa <b>Copiar código</b>.</li><li>Pulsa <b>Abrir GitHub</b>. En <b>Name</b> escribe <b>PUSH_CONFIG</b>, en <b>Secret</b> pega el código y pulsa <b>Add secret</b>.</li></ol><button id="pcopy" type="button">Copiar código</button><a class="gh" href="https://github.com/mbaosgc-pharma/pharma-debrief/settings/secrets/actions/new">Abrir GitHub</a><textarea id="pcode" readonly></textarea>';
      const ta=document.getElementById('pcode'),cp=document.getElementById('pcopy');ta.value=code;
      cp.onclick=async()=>{try{await navigator.clipboard.writeText(code);cp.textContent='Copiado';}catch(_){ta.focus();ta.select();cp.textContent='Selecciona el texto y cópialo';}ls('pd-push','1');};
    }catch(e){msg.textContent='No se pudieron activar los avisos: '+e.message;}
  });
}
</script>"""


RELOAD = """<script>
{
  const loaded=Date.now();
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState==='visible'&&Date.now()-loaded>30*60*1000){location.reload();}
  });
}
</script>
</body>"""


def page(prefix, archive_href, archived):
    out, n = re.subn(r'<meta name="viewport"[^>]*>', head(prefix), src, count=1)
    if n != 1:
        sys.exit("no se encontró el meta viewport: ¿es la página del debrief?")
    out, n = re.subn(r'(<nav class="nav"[^>]*>[\s\S]*?)(</nav>)',
                     lambda x: x.group(1) + f'<a class="arc" href="{archive_href}">Ediciones anteriores</a>' + x.group(2),
                     out, count=1)
    if n != 1:
        sys.exit("no se encontró el menú de secciones (<nav class=\"nav\">)")
    if archived:
        banner = (f'<div class="old">Edición archivada del {html.escape(label.lower())}. '
                  f'<a href="../">Ver la última edición</a></div>')
        out = re.sub(r'(<body[^>]*>)', lambda x: x.group(1) + banner, out, count=1)
    else:
        out = re.sub(r'(</header>)', lambda x: x.group(1) + PUSH, out, count=1)
        out, n = re.subn(r'</body>(?![\s\S]*</body>)', RELOAD, out, count=1)
        if n != 1:
            sys.exit("no se encontró </body>")
    return out


arch = root / "archivo"
arch.mkdir(exist_ok=True)
if not archive_only:
    import datetime
    stamp = "<!-- build-stamp " + datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds") + " -->\n"
    main = page("", "archivo/", False)
    main = re.sub(r"(<!DOCTYPE html>\s*)", lambda x: x.group(1) + stamp, main, count=1, flags=re.I)
    (root / "index.html").write_text(main, encoding="utf-8")
(arch / f"{date}.html").write_text(page("../", "./", True), encoding="utf-8")

reg_path = arch / "ediciones.json"
reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else {}
reg[date] = {"label": label, "kind": kind}
reg_path.write_text(json.dumps(dict(sorted(reg.items(), reverse=True)), ensure_ascii=False, indent=1), encoding="utf-8")

rows = []
for day, e in sorted(reg.items(), reverse=True):
    weekly = "semanal" in e["kind"].lower()
    rows.append(
        f'<a class="ed{" wk" if weekly else ""}" href="{day}.html">'
        f'<span class="lf"><b>{html.escape(e["label"].split()[0][:3].lower())}</b><i>{int(day[8:])}</i></span>'
        f'<span class="tx"><strong>{html.escape(e["label"])}</strong><em>{html.escape(e["kind"] or "Edición diaria")}</em></span></a>')
index = f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
{head("../")}
<title>Pharma Debrief · Archivo</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;600;700&display=swap">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#f7fbfb,#0c1a1d);--card:light-dark(#fff,#132529);--ink:light-dark(#16323a,#e4f1f2);--mut:light-dark(#5b7178,#9db5ba);--line:light-dark(#dcebec,#22393e);--teal:light-dark(#0e7c86,#4fc3c9);--blue:light-dark(#2366b5,#7fb0ef)}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Figtree,"Segoe UI",Helvetica,Arial,sans-serif}}
.top{{background:linear-gradient(135deg,#0e7c86,#2366b5);color:#fff;padding:26px 0 22px}}
.wrap{{max-width:760px;margin:0 auto;padding:0 max(5vw,16px)}}
h1{{font-weight:700;font-size:clamp(30px,6vw,40px);line-height:1.05;margin:0}}
.top p{{margin:8px 0 0;opacity:.9}}
.top a{{color:#fff;font-weight:600}}
.list{{display:grid;gap:10px;padding:20px 0 40px}}
.ed{{display:grid;grid-template-columns:58px minmax(0,1fr);gap:14px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:12px 14px;color:inherit;text-decoration:none}}
.ed:hover,.ed:focus-visible{{outline:2px solid var(--teal)}}
.lf{{border-radius:10px;overflow:hidden;text-align:center;border:1px solid var(--line)}}
.lf b{{display:block;background:var(--teal);color:#fff;font-size:12px;font-weight:600;padding:3px 0}}
.wk .lf b{{background:var(--blue)}}
.lf i{{display:block;font-style:normal;font-size:22px;font-weight:700;line-height:1.35}}
.tx strong{{display:block;font-weight:650;font-size:16.5px}}
.tx em{{font-style:normal;color:var(--mut);font-size:14.5px}}
</style></head>
<body>
<header class="top"><div class="wrap"><h1>Ediciones anteriores</h1><p>{len(reg)} ediciones · <a href="../">Volver a la última</a></p></div></header>
<main class="wrap"><div class="list">
{chr(10).join(rows)}
</div></main>
</body></html>
"""
(arch / "index.html").write_text(index, encoding="utf-8")
# deja preparados para el commit los ficheros nuevos del archivo (la tarea diaria usa "git commit -am")
import subprocess
subprocess.run(["git", "-C", str(root), "add", "index.html", "archivo"], check=False)
print(f"{'archivada' if archive_only else 'publicada y archivada'}: {date} ({label}) · {len(reg)} ediciones en el archivo")
