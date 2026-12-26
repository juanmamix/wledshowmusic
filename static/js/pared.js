// La luz de las tiras rebotada en la pared. La misma cuenta que showled/salida.py.
const LEDS_POR_METRO = 30, ADENTRO = 3; // cm desde el borde de la pantalla hasta la tira
const GAMMA = 2, TONO = 3.4;            // la curva que se manda a los LEDs, y cuánta luz satura el ojo
const LUZ = Float32Array.from({ length: 256 }, (_, i) => (i / 255) ** GAMMA);

export const ALTO_CM = t => t.uv.length / LEDS_POR_METRO * 100 / (2 * (t.aspecto + 1));

/** Cuánto llega de cada LED a cada celda. tiras: {x, y, w, h (px), uv, cm (cm por px)}. */
export function nucleo(tiras, ancho, alto, celda, z) {
  const leds = tiras.flatMap(t => t.uv.map(([u, v]) => {
    const d = ADENTRO / t.cm, x = t.x + d + u * (t.w - 2 * d), y = t.y + d + (1 - v) * (t.h - 2 * d);
    return { x, y, cm: t.cm };
  }));
  const K = new Float32Array(ancho * alto * leds.length), z2 = z * z;
  let mayor = 0;
  for (let c = 0, i = 0; c < ancho * alto; c++) {
    const px = (c % ancho + 0.5) * celda, py = (Math.floor(c / ancho) + 0.5) * celda;
    let suma = 0;
    for (const l of leds) suma += K[i++] = (z2 / (z2 + ((px - l.x) ** 2 + (py - l.y) ** 2) * l.cm ** 2)) ** 2;
    mayor = Math.max(mayor, suma);
  }
  for (let i = 0; i < K.length; i++) K[i] /= mayor || 1;
  return { K, n: leds.length, celdas: ancho * alto };
}
/** Pinta en `foto` (RGBA) lo que se vería con esos colores (bytes RGB por LED). */
export function revelar({ K, n, celdas }, colores, foto) {
  const luz = new Float32Array(3 * n);
  if (colores) for (let i = 0; i < luz.length; i++) luz[i] = LUZ[colores[i]];
  for (let c = 0, i = 0; c < celdas; c++) {
    let r = 0, g = 0, b = 0;
    for (let l = 0; l < 3 * n; l += 3) { const k = K[i++]; r += k * luz[l]; g += k * luz[l + 1]; b += k * luz[l + 2]; }
    const total = [r, g, b];
    for (let k = 0; k < 3; k++) foto[4 * c + k] = 255 * (1 - Math.exp(-TONO * total[k])) ** (1 / 2.2);
    foto[4 * c + 3] = 255;
  }
}
