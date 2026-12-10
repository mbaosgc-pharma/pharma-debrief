// Envía avisos al móvil (Web Push).
//   node tools/send_push.js payload.json  -> uno o varios avisos al dispositivo del propietario (secreto PUSH_CONFIG)
//   node tools/send_push.js envios.json   -> avisos por destinatario [{sub, payloads, id}] (registrados + propietario)
// La clave VAPID es la del secreto PUSH_CONFIG ({k: clave privada, s: suscripción}); la app usa su clave pública.
const fs = require('fs');
const crypto = require('crypto');
const webpush = require('web-push');
const raw = process.env.PUSH_CONFIG;
if (!raw) { console.log('Sin PUSH_CONFIG: no hay clave para enviar avisos.'); process.exit(0); }
const cfg = JSON.parse(raw);
const ecdh = crypto.createECDH('prime256v1');
ecdh.setPrivateKey(Buffer.from(cfg.k, 'base64url'));
const pub = ecdh.getPublicKey().toString('base64url');
webpush.setVapidDetails('https://mbaosgc-pharma.github.io/pharma-debrief/', pub, cfg.k);
const file = process.argv[2] || 'payload.json';
if (!fs.existsSync(file)) { console.log('Nada que enviar.'); process.exit(0); }
let data = JSON.parse(fs.readFileSync(file, 'utf8'));
let envios;
if (file.includes('envios')) envios = data;
else envios = [{ sub: cfg.s, payloads: Array.isArray(data) ? data : [data], id: 'propietario' }];
(async () => {
  let ok = 0, ko = 0;
  for (const e of envios) {
    for (const [i, p] of (e.payloads || []).entries()) {
      if (i) await new Promise(r => setTimeout(r, 2500));
      try { const r = await webpush.sendNotification(e.sub, JSON.stringify(p), { TTL: 43200 }); ok++; console.log('Aviso enviado:', r.statusCode, e.id || '', p.title); }
      catch (err) {
        ko++;
        console.error('Fallo al enviar a', e.id || '', err.statusCode, err.statusCode === 404 || err.statusCode === 410 ? '(suscripción caducada: ese móvil debe volver a activar los avisos)' : err.body);
        if (e.id === 'propietario' || envios.length === 1) process.exitCode = 1;
      }
    }
  }
  console.log(`Enviados: ${ok} · fallidos: ${ko}`);
})();
