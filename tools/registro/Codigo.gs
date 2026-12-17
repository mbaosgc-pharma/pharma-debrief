/**
 * Pharma Debrief · registro de usuarios e interacciones (Google Apps Script) · versión 4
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

// La app envía el registro con POST (se actualiza la fila de ese móvil si ya existía).
function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const d = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (d.tipo === 'interacciones') return interacciones_(d);
    if (d.tipo === 'global') return global_(d);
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
function doGet() {
  const v = hoja_().getDataRange().getValues();
  v.shift();
  return salida_({ ok: true, datos: v.filter(r => r[12]).map(r => ({ id: r[11], c: r[12] })) });
}
