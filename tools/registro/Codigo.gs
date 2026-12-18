/**
 * Pharma Debrief · registro de usuarios e interacciones (Google Apps Script) · versión 5
 *
 * Guarda en esta hoja de cálculo a cada persona que se registra en la app: nombre, apellidos, compañía e intereses.
 * Los datos técnicos (suscripción a los avisos y perfil) llegan cifrados desde la app: solo GitHub Actions puede leerlos,
 * así que la lista que entrega esta aplicación web no necesita clave y no incluye nombres.
 *
 * Instalación: en la hoja, Extensiones > Apps Script, pega este código y guarda. Implementar > Gestionar implementaciones >
 * lápiz > Versión: Nueva versión > Quién tiene acceso: Cualquier usuario > Implementar.
 * La pestaña «Registros» se crea sola.
 * Versión 3: añade la pestaña «Interacciones» (se crea sola), con una fila por visita a una sección (una por sesión) y por cada
 * acción (útil / no útil, compartir, añadir al calendario). Es anónima: no lleva nombre ni identificador de la persona. Se descarga como Excel desde Archivo > Descargar > Microsoft Excel (.xlsx).
 * Versión 4: añade «Global · cobertura» (una fila por día, se actualiza cada hora) y «Global · fuentes» (estado de cada fuente,
 * se reescribe en cada envío). Son métricas agregadas del recopilador de Global: no contienen datos personales.
 * No toca la pestaña «Registros».
 * Versión 5: universo de compañías. GET ?tipo=buscar&q= (búsqueda en Yahoo Finance), GET ?tipo=cotizacion&s= (cotización del
 * último mes en Yahoo Finance), GET ?tipo=altas (compañías incorporadas) y POST {tipo:'alta'} (pestaña «Compañías añadidas»).
 * Hace de intermediario porque el navegador no puede consultar Yahoo Finance directamente. Sin datos personales.
 */
const HOJA = 'Registros';
const COLS = ['Fecha de alta', 'Última actualización', 'Nombre', 'Apellidos', 'Compañía', 'Áreas de interés',
  'Otros intereses', 'Enfermedades de interés', 'Qué consulta', 'Avisos activados', 'Dispositivo', 'ID',
  'Datos cifrados (técnico)', 'País', 'Ámbito', 'Territorios'];

function hoja_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let h = ss.getSheetByName(HOJA);
  if (!h) h = ss.insertSheet(HOJA);
  const cab = h.getLastRow() ? h.getRange(1, 1, 1, h.getLastColumn()).getValues()[0] : [];
  if (cab.join('|') !== COLS.join('|')) {
    h.getRange(1, 1, 1, COLS.length).setValues([COLS]);
    h.setFrozenRows(1);
    h.getRange(1, 1, 1, COLS.length).setFontWeight('bold').setBackground('#1c3557').setFontColor('#ffffff');
  }
  return h;
}

function salida_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

const HOJA_INT = 'Interacciones';
const COLS_INT = ['Fecha', 'Acción', 'Sección', 'Pieza', 'Qué consulta', 'Dispositivo', 'App instalada'];

function hojaInt_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let h = ss.getSheetByName(HOJA_INT);
  if (!h) h = ss.insertSheet(HOJA_INT);
  const cab = h.getLastRow() ? h.getRange(1, 1, 1, h.getLastColumn()).getValues()[0] : [];
  if (cab.slice(0, COLS_INT.length).join('|') !== COLS_INT.join('|')) {
    h.getRange(1, 1, 1, COLS_INT.length).setValues([COLS_INT]);
    h.setFrozenRows(1);
    h.getRange(1, 1, 1, COLS_INT.length).setFontWeight('bold').setBackground('#1c3557').setFontColor('#ffffff');
    h.getRange('A:A').setNumberFormat('dd/mm/yyyy hh:mm');
  }
  return h;
}

// Interacciones anónimas que envía la app en lotes (como mucho 50 por envío).
function interacciones_(d) {
  const ev = (Array.isArray(d.eventos) ? d.eventos : []).slice(0, 50);
  if (!ev.length) return salida_({ ok: false, error: 'sin eventos' });
  const filas = ev.map(x => {
    const f = new Date(x.t);
    return [isNaN(f) ? new Date() : f, txt_(x.tipo, 40), txt_(x.sec, 60), txt_(x.pieza, 200), txt_(x.perfil, 40),
      txt_(x.disp, 20), txt_(x.inst, 4)];
  });
  const h = hojaInt_();
  h.getRange(h.getLastRow() + 1, 1, filas.length, COLS_INT.length).setValues(filas);
  return salida_({ ok: true, n: filas.length });
}

const txt_ = (v, n) => String(v == null ? '' : v).slice(0, n || 300);
const lista_ = v => (Array.isArray(v) ? v : []).map(x => txt_(x, 120)).join(', ');

// ---- Versión 4: métricas agregadas de Global (las envía GitHub Actions) ----
const HOJA_GC = 'Global · cobertura';
const COLS_GC = ['Fecha', 'Actualizado', 'Fuentes candidatas', 'Fuentes activas', 'Fuentes con incidencias', 'Pendientes de integración',
  'Requieren licencia', 'Publicaciones descubiertas', 'Publicaciones recopiladas', 'Descartadas', 'Acontecimientos únicos',
  'Duplicidades agrupadas', 'Cobertura por categoría', 'Cobertura por ámbito', 'Retraso mediano (min)', 'Errores de clasificación', 'Errores de deduplicación'];
const HOJA_GF = 'Global · fuentes';
const COLS_GF = ['Fuente', 'ID', 'Tipo', 'País', 'Prioridad', 'Estado', 'Última recopilación correcta', 'Último error', 'Descubiertas hoy',
  'Recopiladas hoy', 'Procesadas hoy', 'Acontecimientos únicos hoy', 'Duplicidades hoy', 'Retraso mediano (min)', 'Coste', 'Acceso y reutilización'];

function hojaCab_(nombre, cols) {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let h = ss.getSheetByName(nombre);
  if (!h) h = ss.insertSheet(nombre);
  const cab = h.getLastRow() ? h.getRange(1, 1, 1, h.getLastColumn()).getValues()[0] : [];
  if (cab.slice(0, cols.length).join('|') !== cols.join('|')) {
    h.getRange(1, 1, 1, cols.length).setValues([cols]);
    h.setFrozenRows(1);
    h.getRange(1, 1, 1, cols.length).setFontWeight('bold').setBackground('#1c3557').setFontColor('#ffffff');
  }
  return h;
}
const dic_ = o => Object.entries(o || {}).map(([k, v]) => k + ': ' + v).join(' · ');

function global_(d) {
  const r = d.resumen || {};
  if (!r.fecha) return salida_({ ok: false, error: 'sin resumen' });
  const h = hojaCab_(HOJA_GC, COLS_GC);
  const fila = [txt_(r.fecha, 10), new Date(), +r.candidatas || 0, +r.operativas || 0, +r.con_incidencias || 0, +r.pendientes || 0,
    +r.requieren_licencia || 0, +r.descubiertas_hoy || 0, +r.recopiladas_hoy || 0, +r.descartadas_hoy || 0, +r.eventos_unicos_hoy || 0,
    +r.duplicidades_hoy || 0, txt_(dic_(r.por_categoria), 500), txt_(dic_(r.por_ambito), 200), r.retraso_mediano_min == null ? '' : +r.retraso_mediano_min,
    +r.errores_clasificacion_hoy || 0, +r.errores_deduplicacion_hoy || 0];
  const n = Math.max(h.getLastRow() - 1, 0);
  const fechas = n ? h.getRange(2, 1, n, 1).getDisplayValues().map(x => x[0]) : [];
  const i = fechas.indexOf(fila[0]);
  if (i >= 0) h.getRange(i + 2, 1, 1, COLS_GC.length).setValues([fila]);
  else h.getRange(h.getLastRow() + 1, 1, 1, COLS_GC.length).setValues([fila]);
  const F = (Array.isArray(d.fuentes) ? d.fuentes : []).slice(0, 200).map(f => [txt_(f.nombre, 80), txt_(f.id, 40), txt_(f.tipo, 40),
    txt_(f.pais, 40), +f.prioridad || '', txt_(f.estado, 40), txt_(f.ultima_ok, 30), txt_(f.ultimo_error, 200), +f.descubiertas || 0,
    +f.recopiladas || 0, +f.procesadas || 0, +f.eventos_unicos || 0, +f.duplicidades || 0, f.retraso_mediano_min == null ? '' : +f.retraso_mediano_min,
    txt_(f.coste, 60), txt_(f.acceso, 200)]);
  const g = hojaCab_(HOJA_GF, COLS_GF);
  if (g.getLastRow() > 1) g.getRange(2, 1, g.getLastRow() - 1, COLS_GF.length).clearContent();
  if (F.length) g.getRange(2, 1, F.length, COLS_GF.length).setValues(F);
  return salida_({ ok: true, fuentes: F.length });
}

// ---- Versión 5: universo de compañías ----
const HOJA_AL = 'Compañías añadidas';
const COLS_AL = ['Fecha', 'ID', 'Nombre', 'Ticker', 'Bolsa', 'País', 'Wikidata', 'LEI', 'Web', 'Alias', 'Fuente'];
const YH = { 'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36' };

function yget_(url) {
  for (const h of ['query1', 'query2']) {
    try {
      const r = UrlFetchApp.fetch(url.replace('{h}', h), { headers: YH, muteHttpExceptions: true });
      if (r.getResponseCode() === 200) return JSON.parse(r.getContentText());
    } catch (e) {}
  }
  return null;
}

function buscar_(q) {
  q = txt_(q, 60);
  if (q.length < 2) return salida_({ ok: false, error: 'consulta corta' });
  const c = CacheService.getScriptCache(), k = 'b:' + q.toLowerCase();
  const hit = c.get(k);
  if (hit) return salida_(JSON.parse(hit));
  const j = yget_('https://{h}.finance.yahoo.com/v1/finance/search?quotesCount=15&newsCount=0&listsCount=0&q=' + encodeURIComponent(q));
  if (!j) return salida_({ ok: false, error: 'Yahoo Finance no responde' });
  const R = (j.quotes || []).filter(x => x.quoteType === 'EQUITY').map(x => ({ t: x.symbol, n: x.longname || x.shortname, x: x.exchDisp || x.exchange,
    sector: x.sectorDisp || x.sector || '', industria: x.industryDisp || x.industry || '' }));
  const o = { ok: true, fuente: 'Yahoo Finance', resultados: R };
  c.put(k, JSON.stringify(o), 1800);
  return salida_(o);
}

function cotizacion_(s) {
  s = txt_(s, 20).toUpperCase();
  if (!/^[A-Z0-9.\-^=]{1,20}$/.test(s)) return salida_({ ok: false, error: 'ticker no válido' });
  const c = CacheService.getScriptCache(), k = 'q:' + s;
  const hit = c.get(k);
  if (hit) return salida_(JSON.parse(hit));
  const j = yget_('https://{h}.finance.yahoo.com/v8/finance/chart/' + encodeURIComponent(s) + '?range=1mo&interval=1d');
  const r = j && j.chart && j.chart.result && j.chart.result[0];
  if (!r) return salida_({ ok: false, error: 'sin datos en Yahoo Finance' });
  const cl = ((r.indicators.quote[0] || {}).close || []).filter(x => x != null);
  const m = r.meta || {}, px = m.regularMarketPrice != null ? m.regularMarketPrice : cl[cl.length - 1], pr = cl.length > 1 ? cl[cl.length - 2] : null;
  const o = { ok: true, fuente: 'Yahoo Finance', t: s, px: px, v: pr ? Math.round((px / pr - 1) * 10000) / 100 : null, s: cl.slice(-23),
    c: m.currency || '', x: m.fullExchangeName || m.exchangeName || '', nm: m.longName || m.shortName || '', f: Utilities.formatDate(new Date(), 'Europe/Madrid', 'yyyy-MM-dd') };
  c.put(k, JSON.stringify(o), 900);
  return salida_(o);
}

function alta_(d) {
  const id = txt_(d.id, 40), n = txt_(d.n, 120);
  if (!/^(wd:Q\d+|yf:[A-Z0-9.\-]+|sec:\d+)$/.test(id) || !n) return salida_({ ok: false, error: 'alta no válida' });
  const h = hojaCab_(HOJA_AL, COLS_AL);
  const n0 = Math.max(h.getLastRow() - 1, 0);
  const ids = n0 ? h.getRange(2, 2, n0, 1).getValues().map(x => x[0]) : [];
  if (ids.indexOf(id) >= 0) return salida_({ ok: true, ya: true });
  h.appendRow([new Date(), id, n, txt_(d.t, 20), txt_(d.x, 60), txt_(d.p, 60), txt_(d.q, 20), txt_(d.lei, 30), txt_(d.w, 200),
    txt_((d.a || []).join(' | '), 300), txt_(d.fuente, 60)]);
  return salida_({ ok: true });
}

function altas_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet(), h = ss.getSheetByName(HOJA_AL);
  if (!h || h.getLastRow() < 2) return salida_({ ok: true, altas: [] });
  const v = h.getRange(2, 1, h.getLastRow() - 1, COLS_AL.length).getValues();
  return salida_({ ok: true, altas: v.map(r => ({ fecha: r[0], id: r[1], n: r[2], t: r[3] || null, x: r[4] || null, p: r[5] || null, q: r[6] || null,
    lei: r[7] || null, w: r[8] || null, a: r[9] ? String(r[9]).split(' | ') : [], fuente: r[10] || '' })) });
}

// La app envía el registro con POST (se actualiza la fila de ese móvil si ya existía).
function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const d = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (d.tipo === 'interacciones') return interacciones_(d);
    if (d.tipo === 'global') return global_(d);
    if (d.tipo === 'alta') return alta_(d);
    if (!d.id || !d.nombre || !d.apellidos) return salida_({ ok: false, error: 'faltan datos' });
    const h = hoja_();
    const n = Math.max(h.getLastRow() - 1, 0);
    const ids = n ? h.getRange(2, 12, n, 1).getValues().map(r => r[0]) : [];
    const i = ids.indexOf(d.id);
    const ahora = new Date();
    const prev = i >= 0 ? h.getRange(i + 2, 1, 1, COLS.length).getValues()[0] : null;
    const fila = [
      prev ? prev[0] : ahora, ahora, txt_(d.nombre, 80), txt_(d.apellidos, 120), txt_(d.compania, 120),
      lista_(d.areas), lista_(d.otros), lista_(d.enf), txt_(d.consulta, 60), d.avisos ? 'Sí' : 'No',
      txt_(d.dispositivo, 160), txt_(d.id, 60), txt_(d.cifrado, 6000),
      txt_(d.pais, 60), txt_(d.ambito, 20), lista_(d.territorios)
    ];
    if (i >= 0) h.getRange(i + 2, 1, 1, COLS.length).setValues([fila]);
    else h.appendRow(fila);
    return salida_({ ok: true });
  } finally {
    lock.releaseLock();
  }
}

// GitHub Actions pide los datos cifrados para enviar los avisos (sin nombres ni datos legibles).
function doGet(e) {
  const p = (e && e.parameter) || {};
  if (p.tipo === 'buscar') return buscar_(p.q);
  if (p.tipo === 'cotizacion') return cotizacion_(p.s);
  if (p.tipo === 'altas') return altas_();
  if (p.tipo === 'version') return salida_({ ok: true, version: 5 });
  const v = hoja_().getDataRange().getValues();
  v.shift();
  return salida_({ ok: true, datos: v.filter(r => r[12]).map(r => ({ id: r[11], c: r[12] })) });
}
