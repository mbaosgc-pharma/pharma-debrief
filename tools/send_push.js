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
const payload = fs.readFileSync('payload.json', 'utf8');
webpush.sendNotification(cfg.s, payload, { TTL: 43200 })
  .then(r => console.log('Aviso enviado:', r.statusCode))
  .catch(e => { console.error('Fallo al enviar:', e.statusCode, e.body); process.exit(1); });
