// Los bloques del show nuevo: lo que arma el director, con lo puesto a mano encima. La misma cuenta que showled/show.py.
import { nombreParte } from './linea.js';

export const MIAS = { mios_a: 'Míos 1', mios_b: 'Míos 2' };
const NOMBRES = { ...MIAS, transicion: 'Transiciones', apagon: 'Apagones', remate: 'Remates', hueco: 'Sin sonido', sub: 'Subgrave', velas: 'Velas', fondo: 'Fondo' };
const ORDEN = ['mios_a', 'mios_b', 'transicion', 'apagon', 'remate', '0', '1', '9', '2', '3', '4', '5', '6', '8', '7', 'hueco', 'sub', 'velas', 'fondo'];
export const DE_GOLPE = { 0: 'bombo', 1: 'redoble', 2: 'platillos', 7: 'agudo', 9: 'snare2' };
export const PARTE_DE = Object.fromEntries(Object.entries(DE_GOLPE).map(([i, g]) => [g, Number(i)]));
const MINIMO = 0.05;
const nuevoId = () => crypto.randomUUID();
const redondo = t => Math.round(t * 1000) / 1000;

function recortar(bloques, desde, hasta, propios) {
  return bloques.flatMap(b => {
    if (b.hasta <= desde || b.desde >= hasta) return [b];
    const entero = propios ? {} : { de: b.de || [b.desde, b.hasta] };
    return [...(desde - b.desde >= MINIMO ? [{ ...b, ...entero, hasta: desde }] : []), ...(b.hasta - hasta >= MINIMO ? [{ ...b, ...entero, desde: hasta, id: propios ? nuevoId() : `${b.id.split('@')[0]}@${hasta}` }] : [])];
  });
}
/** Si en ese pedazo pasa algo: un bloque de un sonido que ahí no suena no se muestra. */
export function suena(c, { cuando, desde, hasta }) {
  if (cuando.golpe) return c.pistas[PARTE_DE[cuando.golpe]].golpes.some(([t]) => t >= desde - 0.05 && t < hasta);
  if (typeof cuando.sonido === 'number') return c.pistas[cuando.sonido].tramos.some(([a, b]) => b > desde && a < hasta);
  return true;
}
/** Las filas de la línea de tiempo, con lo automático y lo propio ({mio: true}) de cada una. */
export function filas(c, e) {
  const auto = new Map((c.auto || []).map(p => [p.id, p]));
  return ORDEN.map(id => {
    const mios = e.bloques.filter(b => b.pista === id), p = auto.get(id), parte = c.pistas[id];
    let quedan = (p?.bloques || []).filter(b => b.fuerza > 0 && suena(c, b));
    for (const b of mios) quedan = recortar(quedan, b.desde, b.hasta, false);
    return { id, nombre: NOMBRES[id] || nombreParte(parte), color: parte?.color || (MIAS[id] ? '#ffcf8a' : '#8b93a5'), usada: !!MIAS[id] || mios.length > 0 || quedan.length > 0 && parte?.usada !== false,
      encendida: parte ? parte.encendida : !e.pistas[id]?.apagada, bloques: [...quedan.map(b => ({ ...b, pista: id })), ...mios.map(b => ({ ...b, mio: true }))].sort((a, b) => a.desde - b.desde) };
  }).filter(f => f.usada);
}
/** Cuándo dispara un efecto nuevo según dónde cae. */
export function cuandoEn(pista, grupo) {
  if (DE_GOLPE[pista]) return { golpe: DE_GOLPE[pista], separa: 0.5 };
  if (/^\d$/.test(pista)) return { sonido: Number(pista) };
  return grupo === 'golpes' ? { cada: 1 } : { una: true };
}

// ---------- cambios: modifican la edición `e` ----------
const limpio = ({ mio, de, trabado, ...b }) => b;
export function poner(e, b) {
  b = { ...limpio(b), desde: redondo(b.desde), hasta: redondo(b.hasta) };
  if (b.hasta - b.desde < MINIMO) return null;
  e.bloques = [...e.bloques.filter(x => x.pista !== b.pista), ...recortar(e.bloques.filter(x => x.pista === b.pista), b.desde, b.hasta, true), b];
  return b.id;
}
/** Deja sin nada ese pedazo. En las pistas propias no hace falta: abajo no hay nada automático. */
export function vaciar(e, pista, desde, hasta) {
  if (!MIAS[pista]) return poner(e, { id: nuevoId(), pista, desde, hasta, vacio: true });
  e.bloques = [...e.bloques.filter(x => x.pista !== pista), ...recortar(e.bloques.filter(x => x.pista === pista), desde, hasta, true)];
}
export const soltar = (e, ids) => { e.bloques = e.bloques.filter(b => !ids.includes(b.id)); };
export const borrar = (e, bloques) => { for (const b of bloques) if (b.vacio) soltar(e, [b.id]); else vaciar(e, b.pista, b.desde, b.hasta); };
/** Pone copias corridas dt segundos, en otra pista si se pide. Devuelve los ids. */
export function copiar(e, bloques, dt, pista, duracion) {
  return bloques.map(b => poner(e, { ...b, id: nuevoId(), pista: pista || b.pista, desde: Math.max(0, b.desde + dt), hasta: Math.min(duracion, b.hasta + dt) })).filter(Boolean);
}
export function mover(e, bloques, dt, pista, duracion) {
  for (const b of bloques) vaciar(e, b.pista, b.desde, b.hasta);
  return copiar(e, bloques, dt, pista, duracion);
}
export function estirar(e, b, desde, hasta) {
  if (desde > b.desde) vaciar(e, b.pista, b.desde, desde);
  if (hasta < b.hasta) vaciar(e, b.pista, hasta, b.hasta);
  return cambiarBloques(e, [{ ...b, desde, hasta }], {});
}
/** Cambia algo de esos bloques; los automáticos quedan trabados. Devuelve los ids nuevos. */
export function cambiarBloques(e, bloques, cambio) {
  return bloques.map(b => {
    if (typeof cambio === 'function') return cambiarBloques(e, [b], cambio(b))[0];
    if (b.vacio) return b.id;
    const id = b.mio ? b.id : nuevoId();
    if (b.mio) soltar(e, [id]);
    return poner(e, { ...b, ...cambio, id });
  });
}
