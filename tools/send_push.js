// Envía el aviso de nueva edición al iPhone. Lee el secreto PUSH_CONFIG ({k: clave privada, s: suscripción}),
// que la propia app genera en el dispositivo al pulsar "Activar avisos".
const fs = require('fs');
const crypto = require('crypto');
const webpush = require('web-push');
const raw = process.env.PUSH_CONFIG;
if (!raw) { console.log('Sin PUSH_CONFIG: no hay dispositivo suscrito todavía.'); process.exit(0); }
const cfg = JSON.parse(raw);
const ecdh = crypto.createECDH('prime256v1');
ecdh.setPrivateKey(Buffer.from(cfg.k, 'base64url'));
const pub = ecdh.getPublicKey().toString('base64url');
webpush.setVapidDetails('https://mbaosgc-pharma.github.io/pharma-debrief/', pub, cfg.k);
// payload.json puede ser un aviso o una lista de avisos (se envían en orden, con una pausa entre ellos)
let list = JSON.parse(fs.readFileSync('payload.json', 'utf8'));
if (!Array.isArray(list)) list = [list];
(async () => {
  for (const [i, p] of list.entries()) {
    if (i) await new Promise(r => setTimeout(r, 2500));
    try { const r = await webpush.sendNotification(cfg.s, JSON.stringify(p), { TTL: 43200 }); console.log('Aviso enviado:', r.statusCode, p.title); }
    catch (e) { console.error('Fallo al enviar:', e.statusCode, e.body); process.exitCode = 1; }
  }
})();
