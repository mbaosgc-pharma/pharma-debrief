# Formato de una edición del Pharma Debrief

Cada edición es un fichero JSON. `tools/build.py` lo valida (con `tools/validate.py`) y genera la web app (`index.html`), la página para Claude (`dist/claude.html`) y la copia del archivo (`archivo/AAAA-MM-DD.json`). El diseño vive en `app/template.html`: **nunca se escribe HTML en la edición**, solo texto plano en estos campos.

Reglas generales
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
      "texto": "Resumen de 40–90 palabras.",
      "porque": "Opcional: impacto para un laboratorio, una frase.",
      "alerta": false,
      "cierre": false,                                 // true si la añade la actualización de cierre
      "enlaces": [ {"t": "Otra fuente", "url": "https://…"} ]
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
    {"titulo": "La FDA aprueba …", "medio": "FDA", "fecha": "2026-12-08", "url": "https://…", "texto": "…", "alerta": true}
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
                     "url": "https://…", "texto": "Fármaco, compañía y diseño.", "resultado": "Variable primaria con cifras.",
                     "significa": "Una frase.", "nct": "NCT01234567", "alerta": false} ],
    "nuevos":     [ {"modalidad": "Edición génica", "titulo": "Candidato · promotor · indicación", "fase": "Fase 1",
                     "promotor": "…", "url": "https://…", "texto": "Diseño y por qué es novedoso.", "nct": "NCT01234567"} ]
  },
  "global": [                                          // pestaña Global: política mundial que mueve mercados (muy alto nivel)
    {"titulo": "…", "region": "EE. UU.", "impacto": "alto", "medio": "Reuters", "fecha": "2026-12-08", "url": "https://…",
     "texto": "Qué ha pasado, 2–3 frases.", "efecto": "Cómo puede afectar a las farmacéuticas en bolsa."}
  ],
  "fuentes": "Fuentes revisadas: … No accesibles: …"
}
```

Mercados
- Top 10 pharma por capitalización (revisar el orden el primer día laborable de cada mes en https://companiesmarketcap.com/pharmaceuticals/largest-pharmaceutical-companies-by-market-cap/): Eli Lilly (LLY), Johnson & Johnson (JNJ), AbbVie (ABBV), Roche (ROG, SIX), Merck & Co (MRK), AstraZeneca (AZN), Novartis (NVS), Novo Nordisk (NVO), Pfizer (PFE), Sanofi (SNY).
- Top 5 biotech: Amgen (AMGN), Gilead (GILD), Vertex (VRTX), Regeneron (REGN), argenx (ARGX).
- Sin valores españoles salvo que tengan interés inversor ese día (va en `otros`, con el motivo en `notas`).
- Datos: WebFetch de `https://stockanalysis.com/stocks/<ticker>/?t=<AAAAMMDDhhmm>` (Roche: `https://stockanalysis.com/quote/swx/ROG/?t=…`). El `?t=` con la hora actual es obligatorio. Comprueba la fecha de la cotización: si no es la última sesión cerrada, deja `apertura`, `cierre` y `var` en `null`. Números siempre como número (punto decimal en el JSON).

Calendario de fármacos (`data/pipeline.json`)
- Fármacos con más potencial de cambiar la práctica clínica y su fecha PDUFA, de T4 2026 a T4 2027 (`trimestres`). Al empezar un trimestre nuevo, quita el pasado y añade el siguiente.
- Cuando haya una aprobación, CRL, retraso o nueva fecha PDUFA de un fármaco relevante, actualiza su entrada (o añádela) y la fecha `actualizado`. Aprobado: `estado: "Aprobado (fecha)"`; rechazado: `estado: "CRL (fecha)"`.
- `ema_est`: aplica el método de `metodo_ema`. Si la compañía anuncia la solicitud en la EMA, cambia `ema_estado` y recalcula.
