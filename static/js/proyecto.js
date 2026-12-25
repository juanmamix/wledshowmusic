// Vista de un proyecto: escenario, transporte y línea de tiempo.
import { api, canal } from './conexion.js';
import { Escenario } from './lienzo.js';
import { Linea, NOMBRES } from './linea.js';
import { reproductor as r } from './reproductor.js';
import { h, hora } from './util.js';

const guardado = (k, d) => Number(localStorage.getItem(k) ?? d);

export async function proyecto(id, estado) {
  const c = await api('songs/' + id);
  const lienzo = h('canvas', { role: 'img', 'aria-label': 'Vista previa de las luces en las pantallas' });
  const escenario = new Escenario(lienzo);
  const linea = new Linea(t => { repetir = repetir && seccion(t); r.ir(t); });
  let repetir = null, vivo = true;
  const seccion = t => c.sections.findLast(s => s.start <= t) || c.sections[0];

  const play = h('button', { class: 'play principal', onclick: () => r.alternar() });
  const reloj = h('div', { class: 'reloj' });
  const bRepetir = h('button', { onclick: () => { repetir = repetir ? null : seccion(r.t); pintar(); } });
  const velocidad = h('select', { onchange: e => { r.audio.playbackRate = Number(e.target.value); } },
    [[0.5, 'Mitad'], [0.75, '¾'], [1, 'Normal']].map(([v, n]) => h('option', { value: v, selected: v === 1 }, n)));
  const volumen = h('input', { type: 'range', min: '0', max: '1', step: '0.02', value: guardado('volumen', 1),
    oninput: e => { r.audio.volume = e.target.value; localStorage.setItem('volumen', e.target.value); } });
  const bCuadro = h('button', { onclick: () => { r.poner({ cuadro: !r.cuadro }); pintar(); }, title: 'En pausa, dejar encendido en las tiras el momento que estás mirando' }, 'Luz en pausa');
  const bTiras = h('button', { onclick: () => { r.poner({ tiras: !r.tiras }); pintar(); } });

  function pintar() {
    play.textContent = r.sonando ? 'Pausa' : 'Reproducir';
    bRepetir.textContent = repetir ? `Repitiendo ${NOMBRES[repetir.type].toLowerCase()}` : 'Repetir sección';
    bRepetir.setAttribute('aria-pressed', !!repetir);
    bTiras.textContent = r.tiras ? 'Enviando a las tiras' : 'Tiras sin usar';
    bTiras.setAttribute('aria-pressed', r.tiras);
    bCuadro.setAttribute('aria-pressed', r.cuadro); bCuadro.disabled = !r.tiras;
  }
  let escrito = '';
  function latir() {
    if (!vivo) return;
    if (r.song === id) {
      if (repetir && r.sonando && r.t >= repetir.end - 0.03) r.ir(repetir.start);
      linea.mover(r.t);
      const ahora = hora(r.t, true);
      if (ahora !== escrito) reloj.replaceChildren(escrito = ahora, h('span', {}, ' de ' + hora(c.duration)));
    }
    requestAnimationFrame(latir);
  }
  function tecla(e) {
    if (e.ctrlKey || e.altKey || e.metaKey || document.querySelector('dialog[open]') || e.target.matches('input, select')) return;
    if (e.key === ' ') { if (!e.repeat) r.alternar(); }
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      const der = e.key === 'ArrowRight', t = r.t;
      r.ir((der ? c.beats.find(b => b > t + 0.03) : c.beats.findLast(b => b < t - 0.03)) ?? (der ? c.duration : 0));
      repetir = repetir && seccion(r.t);
    } else return;
    e.preventDefault();
  }
  const soltar = e => { if (e.key === ' ' && e.target.tagName === 'BUTTON' && !document.querySelector('dialog[open]')) e.preventDefault(); };
  const cuadro = e => escenario.cuadro(e.detail);
  const volver = () => api('songs/' + id).then(() => r.avisar()).catch(() => {}); // la app se reinició: que cargue la canción
  const config = () => escenario.poner(estado.layout.tiras);

  canal.addEventListener('cuadro', cuadro); canal.addEventListener('conectado', volver);
  estado.addEventListener('cambio', config); r.addEventListener('cambio', pintar);
  addEventListener('keydown', tecla); addEventListener('keyup', soltar);
  r.audio.volume = guardado('volumen', 1);
  config(); linea.poner(c); pintar();
  r.poner({ tiras: true, cuadro: false, solo: null });
  r.cargar(id); r.audio.playbackRate = 1;
  requestAnimationFrame(latir);

  return {
    titulo: c.title,
    nodo: h('div', { class: 'proyecto' },
      h('div', { class: 'escenario' }, lienzo),
      h('div', { class: 'transporte' }, play, reloj, bRepetir, h('label', {}, 'Velocidad', velocidad), h('label', {}, 'Volumen', volumen),
        h('span', { class: 'empuja' }), bCuadro, bTiras),
      linea.nodo),
    cerrar() {
      vivo = false;
      canal.removeEventListener('cuadro', cuadro); canal.removeEventListener('conectado', volver);
      estado.removeEventListener('cambio', config); r.removeEventListener('cambio', pintar);
      removeEventListener('keydown', tecla); removeEventListener('keyup', soltar);
      escenario.cerrar(); linea.cerrar(); r.cargar(null);
    },
  };
}
