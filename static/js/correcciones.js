// Corregir lo que detectó el análisis: golpes sueltos y qué sonido suena en cada tramo.
// Todas modifican la edición `e` que reciben, en el formato de showled/edicion.py.
export const CLASES = { 0: 'kicks', 1: 'snares', 2: 'hats', 7: 'highs', 9: 'snares2' };
const JUNTOS = 0.02;

/** golpes: los que se ven ahora, [[t, fuerza]]. viejo: el que se saca o se mueve; t: dónde queda, o null si se saca. */
export function corregirGolpe(e, parte, golpes, viejo, t) {
  const c = e.golpes[CLASES[parte]] ||= { agregados: [], borrados: [] };
  if (viejo) {
    const i = c.agregados.findIndex(a => Math.abs(a[0] - viejo[0]) < 0.002);
    if (i >= 0) c.agregados.splice(i, 1); else c.borrados.push(viejo[0]);
  }
  if (t !== null && !golpes.some(g => g !== viejo && Math.abs(g[0] - t) < JUNTOS)) c.agregados.push([t, viejo ? viejo[1] : 1]);
  if (!c.agregados.length && !c.borrados.length) delete e.golpes[CLASES[parte]];
}

/** parte: un sonido (A a E), o null para dejar solo el fondo. Recorta lo que hubiera antes en ese tramo. */
export function corregirTramo(e, desde, hasta, parte) {
  const out = [];
  for (const s of e.sonidos) {
    if (s.hasta <= desde || s.desde >= hasta) { out.push(s); continue; }
    if (s.desde < desde) out.push({ ...s, hasta: desde });
    if (s.hasta > hasta) out.push({ ...s, desde: hasta });
  }
  const ultimo = out.findLast(s => Math.abs(s.hasta - desde) < 0.001 && s.parte === parte);
  if (ultimo) ultimo.hasta = hasta; else out.push({ desde, hasta, parte });
  e.sonidos = out;
}

/** Lo mismo sobre lo que ya está en pantalla, para no esperar la respuesta del servidor. */
export function verGolpe(pista, viejo, t) {
  pista.golpes = pista.golpes.filter(g => g !== viejo);
  if (t !== null && !pista.golpes.some(g => Math.abs(g[0] - t) < JUNTOS)) pista.golpes.push([t, viejo ? viejo[1] : 1]);
}
export function verTramo(pistas, desde, hasta, parte) {
  for (const p of pistas) if (p.tramos) p.tramos = p.tramos.flatMap(([a, b]) => b <= desde || a >= hasta ? [[a, b]] : [[a, desde], [hasta, b]].filter(([x, y]) => y - x > 0.001));
  if (parte !== null) pistas[parte].tramos.push([desde, hasta]);
}
