/**
 * Pharma Debrief · registro de usuarios y avisos al móvil (Google Apps Script)
 *
 * Guarda en esta hoja de cálculo a cada persona que se registra en la app (nombre, apellidos, compañía, intereses)
 * y la suscripción de su móvil a los avisos. GitHub Actions lee la lista con la clave secreta para enviar los avisos.
 *
 * Instalación (una vez):
 *  1. Crea una hoja de cálculo de Google, por ejemplo «Pharma Debrief · Registros».
 *  2. Extensiones > Apps Script. Borra lo que haya, pega este código y guarda.
 *  3. Cambia CLAVE por la clave que te ha dado Claude (la misma que el secreto REG_CLAVE de GitHub).
 *  4. Implementar > Nueva implementación > Tipo: Aplicación web. Ejecutar como: Yo. Quién tiene acceso: Cualquier usuario.
 *     Autoriza el acceso cuando lo pida y copia la URL de la aplicación web (acaba en /exec).
 * La hoja «Registros» se crea sola con el primer registro. Se descarga como Excel desde Archivo > Descargar > .xlsx.
 */
const CLAVE = 'PON_AQUI_LA_CLAVE';
const HOJA = 'Registros';
const COLS = ['Fecha de alta', 'Última actualización', 'Nombre', 'Apellidos', 'Compañía', 'Áreas de interés',
  'Otros intereses', 'Enfermedades de interés', 'Qué consulta', 'Avisos activados', 'Dispositivo', 'ID',
  'Perfil (técnico)', 'Suscripción (técnico)'];

function hoja_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let h = ss.getSheetByName(HOJA);
  if (!h) {
    h = ss.insertSheet(HOJA);
    h.appendRow(COLS);
    h.setFrozenRows(1);
    h.getRange(1, 1, 1, COLS.length).setFontWeight('bold').setBackground('#1c3557').setFontColor('#ffffff');
    h.setColumnWidths(1, COLS.length, 160);
  }
  return h;
}

function salida_(o) {
  return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON);
}

const txt_ = (v, n) => String(v == null ? '' : v).slice(0, n || 300);
const lista_ = v => (Array.isArray(v) ? v : []).map(x => txt_(x, 120)).join(', ');

// La app envía el registro (y la suscripción a los avisos) con POST.
function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    const d = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    if (!d.id || !d.nombre || !d.apellidos) return salida_({ ok: false, error: 'faltan datos' });
    const h = hoja_();
    const n = Math.max(h.getLastRow() - 1, 0);
    const ids = n ? h.getRange(2, 12, n, 1).getValues().map(r => r[0]) : [];
    const i = ids.indexOf(d.id);
    const ahora = new Date();
    const prev = i >= 0 ? h.getRange(i + 2, 1, 1, COLS.length).getValues()[0] : null;
    const perfil = { t: d.t || [], a: d.a || [], e: d.enf || [], o: d.otros || [], c: txt_(d.compania, 120), x: d.x || {} };
    const fila = [
      prev ? prev[0] : ahora, ahora, txt_(d.nombre, 80), txt_(d.apellidos, 120), txt_(d.compania, 120),
      lista_(d.areas), lista_(d.otros), lista_(d.enf), txt_(d.consulta, 60),
      d.sub ? 'Sí' : (prev ? prev[9] : 'No'), txt_(d.dispositivo, 160), txt_(d.id, 60),
      JSON.stringify(perfil), d.sub ? JSON.stringify(d.sub) : (prev ? prev[13] : '')
    ];
    if (i >= 0) h.getRange(i + 2, 1, 1, COLS.length).setValues([fila]);
    else h.appendRow(fila);
    return salida_({ ok: true });
  } finally {
    lock.releaseLock();
  }
}

// GitHub Actions pide la lista de suscripciones con la clave secreta.
function doGet(e) {
  if (!e || !e.parameter || e.parameter.clave !== CLAVE || CLAVE === 'PON_AQUI_LA_CLAVE') return salida_({ ok: false });
  const v = hoja_().getDataRange().getValues();
  v.shift();
  const usuarios = v.filter(r => r[13]).map(r => {
    let perfil = {}, sub = null;
    try { perfil = JSON.parse(r[12] || '{}'); } catch (_) {}
    try { sub = JSON.parse(r[13]); } catch (_) {}
    return { id: r[11], perfil, sub };
  }).filter(u => u.sub && u.sub.endpoint);
  return salida_({ ok: true, usuarios });
}
