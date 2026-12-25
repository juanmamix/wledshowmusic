// Ayudas chicas de la página.
export const $ = s => document.querySelector(s);

/** h('button', {onclick, class}, 'texto', otroNodo): el texto nunca se interpreta como HTML. */
export function h(tag, props = {}, ...hijos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k in e && typeof v !== 'string' || k === 'value' && tag !== 'option') e[k] = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...hijos.flat().filter(x => x !== null && x !== undefined && x !== false));
  return e;
}

export function hora(s, decimas = false) {
  const d = Math.max(0, Math.floor(s * 10 + 1e-6)), m = Math.floor(d / 600), seg = Math.floor(d / 10) % 60;
  return `${m}:${String(seg).padStart(2, '0')}` + (decimas ? `.${d % 10}` : '');
}

/** "1:10.5" o "70.5" -> 70.5; null si no se entiende. */
export function segundos(texto) {
  const p = texto.trim().replace(',', '.').split(':').map(x => x.trim() === '' ? NaN : Number(x));
  return p.length <= 3 && p.every(n => n >= 0) ? p.reduce((a, n) => a * 60 + n, 0) : null;
}

export function fecha(ts) {
  const d = new Date(ts * 1000), dia = x => new Date(x).setHours(0, 0, 0, 0);
  const dias = Math.round((dia(Date.now()) - dia(d)) / 864e5);
  if (dias === 0) return 'hoy ' + d.toLocaleTimeString('es-AR', { hour: '2-digit', minute: '2-digit' });
  return dias === 1 ? 'ayer' : d.toLocaleDateString('es-AR');
}

let reloj;
export function avisar(texto, segundos = 6) {
  const p = $('#aviso');
  p.textContent = texto; p.hidden = !texto;
  clearTimeout(reloj);
  reloj = setTimeout(() => { p.hidden = true; }, segundos * 1000);
}
