# Formato de una edición del Pharma Debrief

Cada edición es un fichero JSON. `tools/build.py` lo valida (con `tools/validate.py`) y genera la web app (`index.html`), la página para Claude (`dist/claude.html`) y la copia del archivo (`archivo/AAAA-MM-DD.json`). El diseño vive en `app/template.html`: **nunca se escribe HTML en la edición**, solo texto plano en estos campos.

Reglas generales
- Resúmenes SIEMPRE en "puntos": 2–4 bullets cortos (máx. ~20 palabras cada uno) con solo los datos clave: qué, quién, cifras, cuándo. Nada de párrafos: quien quiera más abre el enlace. "porque", "efecto" y "significa": una sola frase corta, y solo si aporta.
- Todo en español, estilo ejecutivo, sin emoticonos. Textos con tus propias palabras (nunca párrafos copiados).
- Fechas `AAAA-MM-DD`. URLs completas `https://…` al artículo (nunca a la portada). Nada inventado: si un dato no está verificado, se omite o va a `null`.
- `alerta: true` (icono de aviso) solo en lo realmente importante: como mucho 3–4 por edición en total.

```jsonc
{
  "fecha": "2026-12-08",
  "etiqueta": "Martes 8 de diciembre de 2026",        // formato exacto
  "tipo": "Edición diaria",                            // o "Edición diaria · actualizada al cierre", "Edición diaria y semanal"
  "actualizado": "07:52",                              // hora de Madrid
  "resumen": [                                         // Lo esencial: 3–5 frases de una línea
    {"t": "La FDA aprueba … y …", "url": "https://…", "alerta": true}
  ],
  "semana": [                                         // SOLO los viernes: balance de la semana, 5 puntos
    {"t": "Titular del hecho de la semana", "x": "2–3 frases de contexto.", "url": "https://…", "alerta": false}
  ],
  "cifras": [ {"v": "180", "u": "días", "t": "Nuevo plazo de autorización nacional (antes 210)"} ],   // 2–4
  "actualidad": [                                      // noticias + normas + jurisprudencia del día
    {
      "id": "n1",
      "ambito": "estatal",                             // ccaa | estatal | europeo | internacional
      "tipo": "noticia",                               // noticia | norma (BOE/DOUE/boletines CCAA) | jurisprudencia
      "titulo": "Titular del medio (traducido si está en inglés)",
      "medio": "Diariofarma", "fecha": "2026-12-08", "url": "https://…",
      "puntos": ["Dato clave 1", "Dato clave 2", "Dato clave 3"],   // 2–4 bullets, solo lo esencial, máx. ~20 palabras cada uno
      "porque": "Opcional: impacto para un laboratorio, una frase.",
      "alerta": false,
      "cierre": false,                                 // true si la añade la actualización de cierre
      "enlaces": [ {"t": "Otra fuente", "url": "https://…"} ],
      // campos editoriales (desde el 18-12-2026; la vista Noticias los usa si existen):
      "titular": "Titular propio de la redacción: el hecho, en ≤ 14 palabras, sin adjetivos",  // "titulo" se queda con el original del medio
      "subtitulo": "Una o dos frases: qué cambia y para quién. Solo hechos.",
      "hora": "09:42",                                 // hora de publicación en la fuente (Madrid), si consta; si no, omítela
      "contexto": "Opcional: 1–2 frases de antecedentes comprobables.",
      "hechos": ["Qué ha sucedido, frase 1", "…"],     // opcional; si falta, la app usa "puntos"
      "implicaciones": "Opcional, solo si una fuente lo respalda: interpretación, separada de los hechos.",
      "prioridad": "alta",                             // solo 1–2 piezas por edición con prioridad editorial real; si no, omítelo
      "fuentes": [ {"medio": "Redacción Médica", "url": "https://…", "titulo": "Titular en ese medio", "hora": "10:05"} ]
                                                       // el MISMO hecho publicado por otros medios: agrúpalo aquí en vez de crear otra pieza
    }
  ],
  "pildora": {                                         // jurisprudencia didáctica (Faus Moliner u otra fuente jurídica)
    "numero": 4, "tema": "Precio y financiación", "ambito": "estatal",
    "pregunta": "¿…?",
    "bloques": [ {"t": "El caso", "x": "…"}, {"t": "Qué dice el tribunal", "x": "…"}, {"t": "La regla", "x": "…"},
                 {"t": "Para la industria", "x": "…"}, {"t": "Concepto clave: …", "x": "…"}, {"t": "Glosario", "x": "…"} ],
    "regla": "Regla para recordar en una frase.",
    "fuente": "Faus Moliner, cápsula nº …", "url": "https://faus-moliner.com/…",
    "publicadas": ["1. Transparencia y sanciones (STS 1198/2026)", "…"]   // lista acumulada
  },
  "calendario": [ {"fecha": "2026-12-15", "t": "Reunión del HTACG", "ambito": "europeo", "url": "https://…"} ],
                                                       // fechas importantes de las próximas semanas (CCAA, Estado, UE, internacional), siempre con ambito:
                                                       // la app las pinta en un calendario mensual (mes en curso y el siguiente si tiene fechas) y en lista
  "aprobaciones": [                                    // aprobaciones y decisiones FDA/EMA/CHMP desde la edición anterior
    {"titulo": "La FDA aprueba …", "medio": "FDA", "fecha": "2026-12-08", "url": "https://…", "puntos": ["…", "…"], "alerta": true}
  ],
  "mercados": {
    "resumen": "Mejor: … (+x %). Peor: … (−y %). Motivo de movimientos > ±5 %.",
    "sesion_us": "2026-12-07", "sesion_eu": "2026-12-07",
    "nota": "Cotizaciones con retraso. Fuente: stockanalysis.com.",
    "pharma":  [ {"nombre": "Eli Lilly", "ticker": "LLY", "producto": "Obesidad", "apertura": 812.4, "cierre": 820.1, "var": 1.25, "moneda": "USD", "alerta": false} ],
    "biotech": [ … ],
    "otros":   [ … ],                                  // solo si una compañía fuera del top merece seguimiento inversor ese día
    "notas":   [ {"titulo": "…", "medio": "…", "url": "https://…", "texto": "…"} ]   // noticias que explican movimientos
  },
  "ensayos": {
    "resultados": [ {"area": "Oncología", "titulo": "…", "fase": "Fase 3", "medio": "Fierce Biotech", "fecha": "2026-12-08",
                     "url": "https://…", "puntos": ["Fármaco, compañía y diseño", "Resultado principal con cifras", "Seguridad"],
                     "significa": "Una frase.", "nct": "NCT01234567", "alerta": false} ],
    "nuevos":     [ {"modalidad": "Edición génica", "titulo": "Candidato · promotor · indicación", "fase": "Fase 1",
                     "promotor": "…", "url": "https://…", "puntos": ["Diseño del estudio", "Por qué es novedoso"], "nct": "NCT01234567"} ]
  },
  "global": [                                          // pestaña Global: actualidad general, económica, política, empresarial, científica y tecnológica (véase «Global» al final)
    {"titulo": "Titular original del medio (traducido)", "titular": "Titular propio, factual, ≤ 14 palabras", "subtitulo": "1–2 frases con lo que ha pasado",
     "categoria": "Economía", "ambito": "europeo", "paises": ["Alemania"], "region": "Europa", "impacto": "medio", "tipo_contenido": "noticia",
     "medio": "Financial Times", "fecha": "2026-12-08", "hora": "09:40", "url": "https://…", "evento": "g-1a2b3c4d5e",
     "puntos": ["Qué ha pasado", "Dato clave"], "efecto": "Opcional: implicación concreta para el sector, solo si existe.",
     "fuentes": [ {"medio": "BCE", "url": "https://…", "titulo": "…"} ], "enlaces": [], "keywords": ["BCE", "Tipos"]}
  ],                                                   // categoria: Economía | Mercados | Geopolítica | Empresas | Tecnología | Energía y materias primas | Comercio y logística | Política y sociedad | Salud y ciencia
                                                       // ambito: ccaa | estatal | europeo | internacional (según dónde ocurre el hecho, no la nacionalidad del medio)
                                                       // SOLO noticias nuevas desde la edición anterior: nunca repitas piezas ya publicadas (tools/build.py retira las de URL o titular repetidos); la app las ordena de la más reciente a la más antigua
  "catalizadores": [                                   // eventos NUEVOS que mueven cotizaciones (se acumulan en data/catalizadores.json)
    {"fecha": "2027-01-15", "fin": null, "tipo": "PDUFA", "t": "Fármaco · indicación", "compania": "…", "ticker": "…", "url": "https://…", "alerta": false}
  ],                                                   // tipo: PDUFA | CHMP | Congreso | Lectura (datos de ensayo anunciados) | Resultados (trimestrales)
  "acuerdos": [                                        // M&A y licencias NUEVAS (se acumulan desde el 1 de enero del año anterior en data/acuerdos.json)
    {"fecha": "2026-12-08", "tipo": "Adquisición", "comprador": "…", "objetivo": "…", "titulo": "…", "importe": "1.200 M$ + hasta 300 M$",
     "valor_musd": 1500, "area": "Oncología", "areas": ["oncologia"], "puntos": ["…", "…"], "url": "https://…", "alerta": false}
  ],                                                   // tipo: Adquisición | Licencia. valor_musd: total anunciado en millones de dólares, o null si no se publica
  "fuentes": "Fuentes revisadas: … No accesibles: …"
}
```

Etiquetas (secciones del menú)
- `keywords` (en TODAS las piezas: actualidad, aprobaciones, ensayos, global y acuerdos): 3–6 palabras clave que identifiquen el tema, para el buscador y las alertas de la app. Usa nombres propios tal cual (compañías: "Eli Lilly", "Novo Nordisk"; fármacos: "Mounjaro", "Tirzepatida"; agencias: "FDA", "EMA", "AEMPS") y temas cortos en español con mayúscula inicial ("Obesidad", "Biosimilares", "Market Access", "Aranceles", "Retirada de lotes", "ADC"). Repite siempre la misma forma para el mismo tema.
- `areas` (en actualidad, aprobaciones, ensayos y acuerdos): lista con `obesidad`, `oncologia`, `inmunologia`, `terapia-genica` si la noticia es de esa área. Alimenta "Pipeline por área".
- `tema` (en actualidad y aprobaciones): `acceso` (precio, financiación, HTA, IPT, CIPM) → Market Access; `regulacion` (normas, reforma, agencias) → Regulación; `seguridad` (alertas AEMPS, PRAC, comunicaciones de seguridad FDA, retiradas de lotes, desabastecimientos) → Safety Watch; `corporativo`.
- Safety Watch: revisa cada día las alertas y problemas de suministro de la AEMPS, el PRAC de la EMA y las comunicaciones de seguridad y retiradas de la FDA; lo relevante va en `actualidad` con `tema: "seguridad"`.
- El Radar tecnológico se calcula solo (cuenta menciones reales en las ediciones de los últimos 30 días): no hay que escribir nada.

Ficheros de datos que mantiene la tarea
- `data/catalizadores.json`: congresos y fechas que no son PDUFA (las PDUFA salen de `data/pipeline.json`). build.py añade los de la edición y borra los pasados.
- Resultados trimestrales: cuando una de las 15 compañías de `data/watchlist.json` publique la fecha de su próxima presentación de resultados (earnings call), añádela a `catalizadores` con tipo "Resultados", `compania` y `ticker`. Las alertas de la app de tipo "Resultados" se basan en esas fechas.
- `data/acuerdos.json`: build.py añade los de la edición (si no están ya por URL ni por comprador + objetivo + mes) y conserva todo desde el 1 de enero del año anterior. La app muestra el top 5 por valor y la lista mes a mes desde enero.
- `data/congresos.json`: congresos médicos y de industria para el calendario de Hoy (nombre, especialidad, fecha, fin, lugar, url). Añade los nuevos cuando se publiquen sus fechas, solo con fuente (web del congreso o fuente fiable); build.py ignora los ya pasados. Campo opcional `web`: página oficial del congreso o de su sociedad organizadora (la app la enlaza como «Web oficial»); `url` sigue siendo la fuente de las fechas. Especialidades: Oncología, Hematología, Cardiología, Neumología, Endocrinología y obesidad, Neurología, Reumatología, Dermatología, Digestivo y hepatología, Nefrología, Infecciosas, Psiquiatría, Farmacia hospitalaria, Industria e inversión. Pendientes de fecha confirmada: SEOM, SEPAR, SEN y SEFH 2027, IDWeek 2027.
- `data/patentes.json` (Patent Cliff): solo datos verificados con su fuente (`url`). Revísalo el primer día laborable de cada mes; añade un fármaco solo si hay fuente sobre la fecha de pérdida de exclusividad y `ventas` solo si las ventas están publicadas.

Mercados
- Las cotizaciones las descarga sola una GitHub Action (`.github/workflows/markets.yml`) en `data/mercados.json` (Top 10 pharma y Top 5 biotech de `data/watchlist.json`), y la app las lee en directo. En la edición: copia `pharma` y `biotech` de `data/mercados.json` (git pull antes) y escribe tú solo `resumen` (mejor, peor y el motivo de movimientos > ±5 %) y `notas`.
- Sin valores españoles salvo que tengan interés inversor ese día (van en `otros`, con el motivo en `notas`). Números siempre como número o `null`, nunca texto.

Calendario de fármacos (`data/pipeline.json`)
- Fármacos con más potencial de cambiar la práctica clínica y su fecha PDUFA, de T4 2026 a T4 2027 (`trimestres`). Al empezar un trimestre nuevo, quita el pasado y añade el siguiente.
- Cuando haya una aprobación, CRL, retraso o nueva fecha PDUFA de un fármaco relevante, actualiza su entrada (o añádela) y la fecha `actualizado`. Aprobado: `estado: "Aprobado (fecha)"`; rechazado: `estado: "CRL (fecha)"`.
- `ema_est`: aplica el método de `metodo_ema`. Si la compañía anuncia la solicitud en la EMA, cambia `ema_estado` y recalcula.

Avisos de problemas (notificación push de la app)
- GitHub Actions avisa al iPhone si falla la descarga de cotizaciones (como mucho un aviso al día) o de ensayos clínicos, y la Vigilancia (09:05 y 23:45, hora de Madrid en invierno) si falta la edición de hoy, la actualización de cierre o hay datos desactualizados.
- Las tareas programadas de Claude avisan de cualquier problema al cargar o publicar información con un único aviso por ejecución:
  `python3 tools/aviso.py --registrar "<tarea>" "<qué ha fallado, en una frase>"`, y después
  `git add avisos/problema.json && git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit -m "Aviso: <tarea>" -- avisos/problema.json && git -c push.negotiate=true push origin HEAD:main`.
  El workflow "Aviso de problema" lo envía al iPhone. Si el push a GitHub no funciona, el aviso se envía con PushNotification de Claude.

Campos y ficheros añadidos (diciembre de 2026)
- `confirmacion` (opcional, en actualidad, aprobaciones, global y acuerdos): "confirmado" si lo confirma la compañía o el organismo; "fuentes" si es una información no confirmada ("según fuentes", "estudia", "podría"). La app marca además como "Confirmado" las piezas de fuentes oficiales y notas de prensa, e indica el tipo de fuente (oficial, nota de prensa, agencia, agregador) a partir de la URL y el medio.
- `manana` (lista, la escribe la actualización de cierre): 3–5 citas clave del día siguiente, `{"tipo": "CHMP (EMA)", "t": "…", "url": "https://…", "hora": "14:30" opcional}`. Si falta, la app la calcula con el calendario, los catalizadores y los congresos.
- `data/ensayos_es.json` (`titulos`: {"NCT…": "título en español"}): cada mañana, traduce al español (titular corto y claro) los ensayos con resultados más recientes de `data/ensayos_ct.json` que aún no tengan traducción (al menos los 12 más recientes). La app muestra el título en español y el original en "Ver detalles".
- `data/explicadores.json` (Temas clave: MFN, BIOSECURE, Ley de los Medicamentos, Reglamento ETS, Patent Cliff): si una noticia cambia el estado de uno de estos temas, actualiza su lista `estado` (frase + medio + url) y `actualizado`. Se pueden añadir temas nuevos con `id`, `corto`, `titulo`, `match` (expresión regular para enlazar noticias), `resumen`, `que`, `estado` y `afecta`.

## Registro personal, Market Access España y avisos personalizados

- **Registro en 3 pasos** al abrir la app: 1) registro (nombre y apellidos obligatorios, compañía opcional, casilla «No trabajo en la industria farmacéutica» que oculta la compañía y la envía a la hoja como «No es de la industria farmacéutica», áreas de interés en un desplegable múltiple con buscador, especialidades médicas, áreas transversales y «Otros», y enfermedades de interés con buscador sobre `data/enfermedades_lista.json` que muestra primero las de las áreas elegidas y, con el campo vacío, una lista de ellas), solo la primera vez; 2) qué quiere consultar (General, Acceso y política sanitaria, Ciencia y regulación, Negocio e inversión), solo hasta que elige una: la elección se guarda en el móvil (`pd-perfil`) y se cambia en Mi perfil («Qué consultas») o en Ajustes › Qué consulto; 3) Hoy. El registro se guarda en el móvil (`pd-yo`) y se envía a la hoja de registros (Google Apps Script, `tools/registro/Codigo.gs`, URL en `data/registro.json`) junto con la suscripción a los avisos. Mi perfil y Notificaciones están en Ajustes.
- **Inteligencia competitiva** (bloque visual en Hoy y página completa desde él): filtra noticias, competidores, fechas, pipeline, acceso, ensayos y operaciones por el foco del registro.
- `data/areas.json`: áreas terapéuticas del registro, con la expresión (`rx`, sobre texto en minúsculas y sin tildes) que usan la app y los avisos. Sus `tags` enlazan con las etiquetas `areas` de la edición.
- `data/acceso.json` (lo mantiene `tools/acceso.py` vía `.github/workflows/acceso.yml`, 3 veces al día laborable): notas informativas y acuerdos de la CIPM con copia del PDF en `pdf/cipm/` (la app los abre en su visor), medicamentos de la última nota, calendario de reuniones de la CIPM e IPT iniciados por la AEMPS. Las reuniones de la CIPM aparecen solas en Catalizadores. No hay que editarlo a mano.
- Avisos: `tools/perfil.py` reúne los destinatarios (personas registradas, leídas de la hoja con la clave secreta `REG_CLAVE`, más el móvil del secreto `PUSH_CONFIG`, cuyo perfil opcional es `PUSH_PERFIL`) y cada script escribe `envios.json` con los avisos de cada uno: `tools/notify_payload.py` (edición nueva para todos; cartera, compañía, enfermedades y otros intereses de cada persona; «app actualizada» solo al propietario), `tools/plazos.py` (fechas y plazos de hoy y mañana, 07:40) y `tools/acceso.py` (nuevas notas de la CIPM e IPT). `node tools/send_push.js envios.json` los envía; los avisos de problemas (`payload.json`) van solo al propietario. La clave pública VAPID de la app es la del secreto `PUSH_CONFIG`.
- `data/enfermedades_lista.json`: enfermedades del registro (n, área principal, x = otras áreas a las que pertenece, r = rara, s = sinónimos para encontrar noticias). Al añadir una enfermedad, pon en `x` todas las áreas en las que encaje (también Terapias avanzadas, Vacunas, Pediatría, Geriatría o Medicina interna). `data/laboratorios.json`: laboratorio y logo de cada medicamento de las notas de la CIPM y los IPT; añade los que falten.
- Commits «Actualización HH:MM del …»: solo avisan si las piezas nuevas tocan el perfil (aviso «Tu cartera») o llevan `alerta: true` (aviso «última hora»).

## Fuentes oficiales por datos abiertos, transparencia y calendario (diciembre de 2026)

- `data/boe.json` (lo mantiene `tools/oficiales.py` vía `.github/workflows/oficiales.yml`, a las 05:50, 10:50 y 15:50 UTC de lunes a viernes): disposiciones del BOE del Ministerio de Sanidad (sin nombramientos ni oposiciones) y de otros departamentos que tratan de medicamentos, productos sanitarios, vacunas o ensayos, de los últimos 14 días, leídas de la API de datos abiertos del sumario. **Las tareas lo usan como fuente del BOE en lugar de leer la web**; la app lo muestra en Regulación («BOE: Sanidad y medicamentos»).
- `data/suministro.json` (mismo workflow): problemas de suministro activos comunicados a la AEMPS (servicio REST de CIMA), con fecha de inicio, fin previsto y observaciones. Úsalo en Safety Watch (los nuevos relevantes, en `actualidad` con `tema: "seguridad"` y la palabra clave «Problemas de suministro»); la app lo muestra en Seguridad y tecnología.
- Si el workflow no puede leer una de las dos fuentes, avisa al iPhone (como mucho un aviso al día).
- `data/erratas.json`: fe de erratas pública, `{"erratas": [{"fecha": "AAAA-MM-DD", "titulo": "…", "correccion": "Decía … ; es …", "url": "https://…"}]}`. Cuando una actualización corrija un dato ya publicado, añade la corrección aquí (más reciente primero). La app la muestra en «Cómo trabajamos».
- La app muestra en Hoy y en el pie de cada sección el aviso de contenido elaborado con IA (Reglamento europeo de IA, art. 50) y los descargos de no asesoramiento; en «Cómo trabajamos» (menú › Ajustes) explica fuentes, horarios, IA y datos.
- Las fechas exactas del calendario y de Catalizadores llevan el botón «Añadir al calendario» (fichero .ics generado en el navegador): por eso conviene que `fecha` (y `fin` si dura varios días) sean exactas y que las aproximadas lleven `aprox: true`.

## M&A: activos de cada operación (diciembre de 2026)
- Cada operación de `acuerdos` lleva, cuando se publica, `activos`: lista de `{"nombre": "Ofirnoflast (HT-6184)", "area": "Hematología (SMD de bajo riesgo)", "fase": "Fase 2a completada"}` con los medicamentos o plataformas que se adquieren o licencian, su área terapéutica y su fase (preclínico, fase 1/2/3, solicitud de autorización, aprobado/comercializado y dónde). La app los muestra en una nube al tocar o mantener pulsada la operación en M&A. Si no se publican, omite el campo.
- Los logos de compañías salen de `data/logos.json` (`companias`: clave → título del artículo de la Wikipedia en inglés). Si aparece una compañía nueva relevante, añádela ahí; el workflow «Logos» los descarga.

## Patent Cliff (diciembre de 2026)
- Pestaña propia «Patent Cliff» (menú › Industria) con buscador por producto (marca o principio activo, todos los innovadores de FDA y EMA), compañía o área terapéutica (estas dos muestran solo blockbusters, > 1.000 M$ de ventas mundiales).
- `data/patentcliff.json` lo genera `tools/patentcliff.py` cada lunes (workflow «Patent Cliff (FDA y EMA)»): Orange Book (patentes y exclusividades), Drugs@FDA (primera aprobación y ampliaciones de eficacia), informe de medicamentos de la EMA (autorización en la UE, área, titular) y `data/blockbusters.json`.
- `data/blockbusters.json` (`productos`: brand, inn, company, area, sales_2025_musd, sales_note, url_sales, loe_us, loe_eu, loe_other, url_loe): ventas mundiales y fechas de pérdida de exclusividad **publicadas por las compañías**, con fuente. Cuando una noticia o un informe anual cambie una fecha o publique ventas nuevas, actualízalo aquí (solo con fuente); las fechas de la compañía prevalecen sobre las calculadas.

## M&A: criterio, nombres y ficha de compañía (diciembre de 2026)
- Criterio de inclusión: compras o fusiones de al menos 500 M$ (pago inicial más contingentes), licencias o colaboraciones de al menos 1.000 M$ (pago inicial más hitos) y compras sin importe revelado de grandes farmacéuticas. Solo biofarmacia (sin tecnología médica, diagnóstico, CDMO ni salud animal).
- `comprador` y `objetivo`: nombre común de la compañía, igual que en las operaciones ya registradas en `data/acuerdos.json` ("Eli Lilly", "Merck & Co.", "Roche", "Gilead", "Bristol Myers Squibb"); sin "Inc." ni "plc". Si hace falta un matiz, va entre paréntesis ("Edgewise Therapeutics (negocio de distrofias musculares)"). La app usa ese nombre para el logo y para la ficha de la compañía.
- `fase` de cada activo: una de "Preclínico", "Fase 1", "Fase 1/2", "Fase 2", "Fase 2/3", "Fase 3", "Registro" o "Comercializado" (la ficha de la compañía la usa para la cartera en desarrollo adquirida).
- `estado` (opcional): "Completada", "Pendiente" o "Cancelada".
- Ficha de compañía (en la nube de la operación, al tocar una compañía): bolsa y capitalización (`data/companias.json`, workflow `companias.yml`, Yahoo Finance), cartera comercial (Patent Cliff: FDA y EMA), cartera en desarrollo (ensayos activos de fase 1 a 3 en ClinicalTrials.gov como patrocinador principal, más los activos adquiridos y las PDUFA de `data/pipeline.json`) y sus operaciones. Los tickers y nombres de patrocinador se mantienen en `data/companias_cfg.json`: si una compañía cotizada nueva entra en una operación, añade su ticker de Yahoo.
- Línea de tiempo del medicamento (desde la ficha, el buscador o BIFIMED en Market Access): autorizaciones FDA y UE, nuevas indicaciones en EE. UU., IPT, CIPM, entrada prevista en el Nomenclátor, PDUFA, operaciones y pérdida de exclusividad. No hay que editar nada: sale de los datos.

## Diseño «Acero claro» y compartir (diciembre de 2026)
- Interfaz: modelo 05 «Acero claro» (fondo #f1f2f4, superficies blancas, tinta #23313c, acento acero #526778, bloque de Hoy #e2e9f1), tipografía Inter, radios moderados y sombras mínimas; modo oscuro equivalente. Vive en el último bloque `<style>` de `app/template.html`.
- Tarjeta-imagen para compartir (WhatsApp y otras redes): horizontal (1600×900) en la misma paleta, con el logotipo oficial (cápsula + PHARMA DEBRIEF + lema), titular (hasta 3 líneas), frase clave (`porque`/`efecto`/`significa`), los `puntos` que quepan y pie con fecha, medio e impacto. Sin etiqueta de sección, keywords ni dirección web.
- Vista previa de enlaces a la app: `icons/og.png` (1200×630, misma paleta). Iconos de la app en `icons/diario-*.png`.

## Territorios (diciembre de 2026)
- Registro y Mi perfil: país principal y ámbito del puesto (local, regional o global). Los territorios (España, Alemania, Francia, Italia, Reino Unido, EE. UU., Japón y China) se deducen de ambos: local = el país; regional = los cinco grandes de Europa (o el país si es de fuera de Europa); global = todos. Se guardan en `pd-yo` (`pais`, `ambito`, `terr`) y se envían a la hoja de registros (columnas País, Ámbito y Territorios de `tools/registro/Codigo.gs`).
- Contenido: cada pieza se asigna a territorios por su `ambito` (ccaa y estatal = España; europeo = países de la UE) y por menciones en titular, keywords, medio y puntos. Las de los territorios de la persona suben; las que solo tocan otros territorios bajan y no entran en «Destacado para ti». Con más de un territorio, Hoy y Noticias muestran un selector («Todos mis territorios» o uno concreto).
- Línea de tiempo del fármaco: bloque «Por territorio» con autorización y protección (FDA y EMA, comunes a la UE), CIPM e IPT en España y, para cada país, el enlace a su fuente oficial de precio y reembolso (G-BA, HAS y BDPM, AIFA, MHRA y NICE, PMDA y MHLW, NMPA y NHSA, CMS). Los enlaces anuales (MHLW, NHSA) hay que actualizarlos cada año en `TSRC` de `app/template.html`.
- Para que las noticias de cada país tengan peso, conviene escribir en titulares o keywords el país o el organismo (G-BA, HAS, AIFA, NICE, PMDA, NMPA).

## Horarios y avisos (diciembre de 2026)
- Tareas programadas (hora de Madrid): edición de apertura de lunes a viernes a las 08:00 (publicada antes de las 09:00), actualizaciones cada 4 horas (09:00, 13:00, 17:00 y 21:00), cierre a las 22:00, resumen semanal el sábado a las 08:00 y resumen del fin de semana el domingo a las 22:00 (solo si hay algo relevante).
- Avisos al iPhone: solo con los commits que empiezan por "Edición" (apertura, cierre y resúmenes del fin de semana). Los commits "Actualización HH:MM" no avisan. Siguen aparte los avisos de problemas, los de fechas y plazos (08:45) y los de CIPM e IPT.
- `tipo` de las ediciones nuevas: "Resumen semanal" (sábado; usa `semana` con 6–8 hechos y `global` vacío) y "Resumen del fin de semana" (domingo).

## Ensayos clínicos · Clinical Terminal (diciembre de 2026)
- La sección Ensayos clínicos es una terminal de consulta sobre ClinicalTrials.gov (API v2), no un feed: buscador universal (enfermedad, medicamento o intervención, promotor y NCT), filtros rápidos de fase y estado, filtros avanzados (fase, estado, resultados, tipo de estudio, enfermedad, intervención, promotor, país y periodo), índice A–Z (`data/condiciones.json`), listado de tres columnas (estudio · fase · datos) en vista compacta, detallada o tabla (la preferencia se guarda en `pd-ct-vista`) y ficha completa «Clinical Dossier» (Resumen, Diseño, Resultados, Seguridad y Documentación). En escritorio ancho (≥ 1240 px) se muestra en tres paneles.
- Vista inicial: últimos resultados publicados de las enfermedades de `data/enfermedades.json` (de `data/ensayos_ct.json`). En la app, cualquier búsqueda o filtro se consulta en directo en la API sobre todo el conjunto de estudios, con paginación; la página de Claude, sin conexión, lleva `ensayos_ct.json` incluido y filtra esa descarga.
- `tools/ctgov.py` guarda, además de los campos de siempre, los códigos originales de la API para la terminal: `acr` (acrónimo), `tipo` (StudyType), `ph` (fases), `st` (estado), `inicio`, `act` (última actualización), `interv` (`[{n, t}]`, nombre y tipo de intervención) y `paises`.
- El nombre breve de cada estudio sale de los datos estructurados (fármacos o biológicos registrados; si no hay, título en español de `data/ensayos_es.json`, las intervenciones registradas o el título original abreviado). El título original se conserva siempre en la ficha. No se generan textos: lo que no figura en el registro aparece como «No consta». La primera publicación de resultados y la última actualización se muestran por separado, y la publicación de resultados no se presenta como eficacia.
- «Destacados de la edición» (`ensayos.resultados` y `ensayos.nuevos` de la edición) sigue en la misma sección, en la pestaña «Edición de hoy».

## Noticias: campos editoriales (desde el 18 de diciembre de 2026)
Obligatorio en cada edición (apertura, actualizaciones, cierre y resúmenes) para TODAS las piezas nuevas de `actualidad`; la vista Noticias es ahora una lista editorial y depende de ellos:
- `titular`: titular propio, factual, ≤ 14 palabras, sin adjetivos ni signos de exclamación. `titulo` conserva SIEMPRE el titular original del medio (traducido si está en inglés): la app lo muestra en el detalle como «titular original».
- `subtitulo`: 1–2 frases (≤ 35 palabras) con lo que cambia y para quién. Solo hechos verificados en la fuente.
- `hora`: hora de publicación en la fuente, en hora de Madrid ("HH:MM"), solo si la fuente la muestra. Si no consta, omite el campo; nunca la inventes.
- `hechos` (opcional): 2–4 frases de «qué ha sucedido»; si no lo pones, la app usa `puntos`.
- `contexto` (opcional): antecedentes comprobables en 1–2 frases.
- `implicaciones` (opcional): interpretación, solo si una fuente o un dato la respalda. La app la rotula como «Análisis de la redacción», separada de los hechos. Si no hay base, omítela (no rellenes).
- `prioridad: "alta"`: como mucho 1–2 piezas por edición con prioridad editorial real (la app les da un titular mayor). No la uses por defecto; `alerta` sigue con su propio criterio para avisos.
- `fuentes`: cuando el MISMO hecho lo publiquen varios medios, crea UNA sola pieza (la fuente principal en `url`/`medio`) y añade los demás aquí con `medio`, `url`, `titulo` y `hora` si consta. La app muestra «N medios» y el detalle los agrupa. No dupliques piezas por medio.
- Medios monitorizados: `data/medios.json` (la app los muestra en la línea de cobertura). Si se añade una fuente habitual nueva, añádela ahí. Los favicons los descarga el workflow `favicons.yml` (lunes) a `icons/medios/`.
- `tools/validate.py` comprueba el formato de `hora`, `prioridad`, `hechos` y `fuentes`, y que `titular` no supere 18 palabras.

## Global: fuentes, cobertura y clasificación (desde el 18 de diciembre de 2026)
Global es actualidad general, económica, financiera, política, empresarial, científica y tecnológica: la visión amplia del entorno del profesional farmacéutico. NO exige conexión con el sector farmacéutico y NO duplica Noticias, Mercados, Catalizadores ni Ensayos (nada de aprobaciones, ensayos, precios de medicamentos o regulación farmacéutica: eso va en sus secciones).
- Recopilación: el workflow `global.yml` lee cada hora los RSS oficiales verificados de `data/fuentes_global.json` (77 fuentes registradas; estado real en `data/global_estado.json`). Para cada edición o actualización, lee `data/global_candidatas.json`: los acontecimientos de las últimas 30 h aún no publicados, con titular, medio, enlace, otras publicaciones del mismo hecho y una preclasificación orientativa. Usa WebSearch/WebFetch solo para completar o verificar (fuente primaria, datos), no como mecanismo principal. Si un medio es de pago, usa solo titular, entradilla y enlace: no eludas muros de pago.
- Volumen: tope orientativo de 20–25 piezas al día entre apertura, actualizaciones y cierre (no un mínimo). Esta regla sustituye a cualquier cifra anterior de piezas de Global (p. ej. «8–14» o «6»). Selecciona por importancia general, alcance económico, novedad y utilidad profesional; la puntuación de las candidatas solo resume señales (nº de fuentes independientes, prioridad, fuente institucional), no es la relevancia.
- Cobertura geográfica: incluye Asia-Pacífico, América Latina, Oriente Medio y África cuando haya hechos relevantes; evita que todo sea EE. UU. y Europa.
- `categoria`: una de las nueve visibles, decidida por el contenido real (no por el medio). Subcategorías internas opcionales en `subcategorias` (p. ej. "inflacion", "aranceles", "ia"): no se muestran.
- `ambito`: ccaa | estatal | europeo | internacional, por el ámbito real del hecho (un periódico español sobre China = internacional). `paises`: países o regiones afectados (se muestran en la pieza).
- `impacto` (escala de relevancia existente): alto | medio | bajo, por la importancia general del acontecimiento para un profesional. No la fuerces hacia lo farmacéutico.
- `efecto`: solo si existe una implicación sectorial concreta (costes industriales, financiación, inversión, suministro, comercio, productividad, digitalización, empleo, gasto público, competitividad, innovación). Si no la hay, omítelo. Sin causalidad no demostrada ni cotizaciones inventadas; la app añade sola la cotización de las compañías cotizadas que sigue cuando aparecen en la pieza.
- `tipo_contenido`: noticia | análisis | opinión | informe | dato oficial. Diferencia expresamente los análisis, estudios y opiniones de las noticias factuales.
- `evento`: copia el identificador de `global_candidatas.json` (estable y compartido con Noticias si el mismo hecho aparece allí). Una pieza por acontecimiento: las demás publicaciones van en `fuentes`. No cuentes como independientes las reproducciones de una misma agencia. Distingue una actualización material (nueva pieza o pieza actualizada con el dato nuevo) de una simple republicación (se ignora). No fusiones hechos distintos por compartir tema o entidades.
- Cuando varios medios informen de una decisión oficial, enlaza también la fuente primaria (BCE, Fed, Comisión, BOE, INE…) en `fuentes` si está disponible.
- `titular`, `subtitulo` y `hora`: mismas reglas que en Noticias (titular propio; `titulo` conserva el original).
- Auditoría: si corriges la preclasificación de una candidata (categoría o ámbito claramente erróneos) o su agrupación (dos hechos distintos agrupados, o el mismo hecho separado), añade una línea a `data/global_auditoria.json` → `registros`: {"fecha": "AAAA-MM-DDTHH:MM", "tipo": "clasificacion" | "deduplicacion", "evento": "g-…", "detalle": "…"}. Cuenta para las métricas de calidad.
- Métricas: el recopilador escribe cada hora el agregado en Google Sheets (pestañas «Global · cobertura» y «Global · fuentes»). No toques la pestaña «Registros».
