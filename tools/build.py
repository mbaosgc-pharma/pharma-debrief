#!/usr/bin/env python3
"""Convierte el HTML del Pharma Debrief en la web app (index.html) de GitHub Pages.
Uso: python3 tools/build.py <ruta-al-html-de-la-edicion>
Añade: modo app a pantalla completa en iPhone, manifest, icono, márgenes de zona segura
y recarga automática al volver a abrir la app si la edición tiene más de 30 minutos."""
import re, sys, pathlib
src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
root = pathlib.Path(__file__).resolve().parent.parent
HEAD = """<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Pharma Debrief">
<meta name="theme-color" content="#0e7c86">
<meta http-equiv="Cache-Control" content="no-cache">
<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">
<link rel="icon" type="image/png" sizes="192x192" href="icons/icon-192.png">
<style>
.top{padding-top:calc(26px + env(safe-area-inset-top,0px))!important}
.wrap{padding-left:max(5vw,16px,env(safe-area-inset-left,0px));padding-right:max(5vw,16px,env(safe-area-inset-right,0px))}
body{padding-bottom:env(safe-area-inset-bottom,0px)}
</style>"""
SCRIPT = """<script>
{
  const loaded=Date.now();
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState==='visible'&&Date.now()-loaded>30*60*1000){location.reload();}
  });
}
</script>
</body>"""
out, n = re.subn(r'<meta name="viewport"[^>]*>', HEAD, src, count=1)
if n != 1:
    sys.exit("no viewport meta found: is this the debrief page?")
out, n = re.subn(r'</body>(?![\s\S]*</body>)', SCRIPT, out, count=1)
if n != 1:
    sys.exit("no </body> found")
(root / "index.html").write_text(out, encoding="utf-8")
print("index.html written,", len(out), "bytes")
