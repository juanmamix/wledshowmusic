import { api, canal } from './conexion.js';
import { inicio } from './inicio.js';
import { proyecto } from './proyecto.js';
import { reproductor } from './reproductor.js';
import { taller } from './taller.js';
import { panelTiras } from './tiras.js';
import { $, avisar, h } from './util.js';

/** Lo que comparten las vistas: configuración, forma y conexión de las tiras. */
class Estado extends EventTarget {
  config = null; layout = null; tiras = []; demucs = false;
  poner({ config, layout, tiras, demucs, figuras, donde, efectos, estilos }) {
    const otraForma = JSON.stringify(layout) !== JSON.stringify(this.layout);
    Object.assign(this, { config, layout, demucs, figuras, donde, efectos, estilos });
    if (tiras.length) this.tiras = tiras;
    if (otraForma) this.dispatchEvent(new Event('cambio')); // el retardo y el brillo no cambian lo que se ve
    this.dispatchEvent(new Event('tiras')); this.dispatchEvent(new Event('ajustes'));
  }
  apagar() {
    canal.cerrar(); vista?.cerrar(); vista = null;
    $('.barra-der').hidden = true; $('#caido').hidden = true;
    $('#vista').replaceChildren(h('div', { class: 'centro' }, h('h2', { style: 'font-size:28px' }, 'La app está cerrada'),
      h('p', { class: 'suave' }, 'Ya podés cerrar esta pestaña. Para volver, usá el ícono Show de luces del escritorio.')));
  }
}
const estado = new Estado();
let vista = null, turno = 0;

async function navegar() {
  const mio = ++turno, id = location.hash.match(/^#\/p\/([0-9a-f]{16})$/)?.[1], efecto = location.hash.match(/^#\/efectos(?:\/([a-z0-9_]*))?$/);
  const adentro = id || efecto;
  vista?.cerrar(); vista = null;
  const espera = setTimeout(() => $('#vista').replaceChildren(h('p', { class: 'centro suave' }, 'Abriendo')), 250);
  let nueva;
  try { nueva = await (id ? proyecto(id, estado) : efecto ? taller(efecto[1], estado) : inicio(estado)); }
  catch (e) {
    nueva = { titulo: null, cerrar() {}, nodo: h('div', { class: 'centro' }, h('p', {}, e.message),
      h('button', { onclick: () => { if (location.hash.length > 2) location.hash = '#/'; else navegar(); } }, adentro ? 'Volver a los proyectos' : 'Probar de nuevo')) };
  }
  clearTimeout(espera);
  if (mio !== turno) return nueva.cerrar();
  vista = nueva;
  $('#abrir-efectos').hidden = !!efecto;
  $('#vista').replaceChildren(nueva.nodo);
  document.title = nueva.titulo ? `${nueva.titulo} | Show de luces` : 'Show de luces';
  $('#titulo').replaceChildren(...(adentro ? [h('button', { onclick: () => { location.hash = '#/'; } }, 'Proyectos')] : []),
    ...(nueva.vuelta ? [h('button', { class: 'corta', onclick: () => { location.hash = nueva.vuelta.hash; } }, nueva.vuelta.texto)] : []), h('h1', {}, nueva.titulo || 'Show de luces'), ...(nueva.junto ? [nueva.junto] : []));
}
function pintarTiras() {
  $('#estado-tiras').replaceChildren(...(estado.config?.devices || []).map((d, i) => {
    const t = estado.tiras[i];
    return h('span', { class: 'tira-estado ' + (t ? (t.ok ? 'ok' : 'no') : '') }, d.nombre + (t && !t.ok ? ' no responde' : ''));
  }));
}
estado.addEventListener('tiras', pintarTiras);
canal.addEventListener('estado', e => { estado.tiras = e.detail.tiras; estado.dispatchEvent(new Event('tiras')); });
let espera;
canal.addEventListener('efectos', () => { // cambió un efecto propio, acá o en otra pestaña
  clearTimeout(espera);
  espera = setTimeout(async () => {
    try { estado.efectos = (await api('state')).efectos; estado.dispatchEvent(new Event('efectos')); } catch { /* la próxima */ }
  }, 300);
});
canal.addEventListener('caido', () => { $('#caido').hidden = false; });
canal.addEventListener('conectado', () => { $('#caido').hidden = true; });
canal.addEventListener('pausar', () => avisar('Se pausó acá porque empezó a sonar en otra pestaña.'));
reproductor.addEventListener('error', () => avisar('No se pudo reproducir el audio. Recargá la página.'));

(async () => {
  try { estado.poner(await api('state')); }
  catch (e) { $('#vista').replaceChildren(h('p', { class: 'centro' }, e.message)); return; }
  $('#abrir-tiras').onclick = panelTiras($('#panel-tiras'), estado);
  $('#abrir-efectos').onclick = () => { location.hash = '#/efectos'; };
  canal.abrir();
  addEventListener('hashchange', navegar);
  await navegar();
})();
