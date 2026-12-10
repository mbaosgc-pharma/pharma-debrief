// Service worker del Pharma Debrief: solo recibe y muestra avisos (no guarda la página en caché).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Pharma Debrief', {
    body: d.body || 'Nueva edición disponible',
    icon: 'icons/diario-192.png',
    badge: 'icons/diario-192.png',
    tag: d.tag || 'pharma-debrief',
    data: { url: d.url || './' }
  }));
});
// Al tocar el aviso: abre la app (o la trae al frente) y la lleva a la edición nueva.
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || './', self.registration.scope).href;
  e.waitUntil((async () => {
    const ws = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    const w = ws.find(c => c.url.startsWith(self.registration.scope)) || ws[0];
    if (w) {
      try { await w.focus(); } catch (_) {}
      try { await w.navigate(url); } catch (_) { w.postMessage({ go: url }); }
      return;
    }
    if (self.clients.openWindow) return self.clients.openWindow(url);
  })());
});
