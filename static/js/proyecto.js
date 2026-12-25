// Vista de un proyecto: escenario, panel de edición, transporte y línea de tiempo.
import { api, canal } from './conexion.js';
import { corregirGolpe, corregirTramo, verGolpe, verTramo } from './correcciones.js';
import { Edicion } from './edicion.js';
import { Escenario } from './lienzo.js';
import { Linea, NOMBRES } from './linea.js';
import { Panel } from './panel.js';
import { reproductor as r } from './reproductor.js';
import { h, hora } from './util.js';

const guardado = (k, d) => Number(localStorage.getItem(k) ?? d);

export async function proyecto(id, estado) {
  let c = await api('songs/' + id);
  const ed = new Edicion(id, c.edicion);
  const lienzo = h('canvas', { role: 'img', 'aria-label': 'Vista previa de las luces en las pantallas' });
  const escenario = new Escenario(lienzo);
  let repetir = null, vivo = true, corrige = null, elegido = { tipo: 'cancion' };

  /** Las de la edición, o las automáticas que mandó el servidor, con su final. */
  const secciones = () => {
    const s = ed.e.secciones ?? c.sections;
    return s.map((x, i) => ({ start: x.start, type: x.type, end: s[i + 1]?.start ?? c.duration }));
  };
  const tramo = t => { const s = secciones(), x = s.findLast(y => y.start <= t) || s[0]; return { start: x.start, end: x.end, nombre: NOMBRES[x.type].toLowerCase() }; };
  const saltar = t => { if (repetir && (t < repetir.start || t >= repetir.end)) { repetir = repetir.nota ? null : tramo(t); pintar(); } r.ir(t); };
  const elegir = que => { elegido = que; corrige = null; panel.mostrar(); linea.dibujar(); };
  const linea = new Linea({
    saltar, elegir, secciones, elegido: () => elegido, notas: () => ed.e.notas,
    moverBorde(i, t) {
      const s = secciones();
      t = Math.max(s[i - 1].start + 0.2, Math.min(s[i].end - 0.2, t));
      if (elegido.tipo === 'seccion' && elegido.t >= s[i].start && elegido.t < s[i].end) elegido.t = Math.max(t, elegido.t);
      ed.cambiar(e => { e.secciones = s.map(({ start, type }, k) => ({ start: k === i ? t : start, type })); }, 'borde' + i);
    },
    corrigiendo: () => corrige,
    corregirGolpe(viejo, t) {
      const parte = corrige, golpes = c.pistas[parte].golpes;
      verGolpe(c.pistas[parte], viejo, t);
      ed.cambiar(e => corregirGolpe(e, parte, golpes, viejo, t));
      linea.dibujar();
    },
    corregirTramo(desde, hasta, suena) {
      const parte = suena ? corrige : null;
      verTramo(c.pistas, desde, hasta, parte);
      ed.cambiar(e => corregirTramo(e, desde, hasta, parte));
      linea.dibujar();
    },
    moverNota: (nota, cambio) => ed.cambiar(e => { Object.assign(e.notas.find(n => n.id === nota), cambio); }, 'punta' + nota),
    crearNota(desde, hasta) {
      const nota = crypto.randomUUID();
      ed.cambiar(e => { e.notas.push({ id: nota, desde, hasta, parte: null, texto: '', dibujo: null, mostrar: true }); });
      saltar(desde); elegir({ tipo: 'nota', id: nota });
      panel.nodo.querySelector('textarea').focus();
    },
  });
  const panel = new Panel({ ed, c: () => c, estado, r, escenario, elegir, elegido: () => elegido, secciones,
    corrigiendo: () => corrige !== null,
    corregir(parte) {
      corrige = parte;
      if (parte !== null && linea.visible > 20) linea.acercar(12 / linea.visible, r.t); // de lejos no se le acierta a un golpe
      linea.dibujar(); panel.refrescar();
    },
    repetir(t) { repetir = { ...t, nota: true }; r.ir(t.start); r.tocar(); pintar(); } });

  // ---------- transporte ----------
  const play = h('button', { class: 'play principal', onclick: () => r.alternar() });
  const reloj = h('div', { class: 'reloj' });
  const bRepetir = h('button', { onclick: () => { repetir = repetir ? null : tramo(r.t); pintar(); } });
  const velocidad = h('select', { onchange: e => { r.audio.playbackRate = Number(e.target.value); } },
    [[0.5, 'Mitad'], [0.75, '¾'], [1, 'Normal']].map(([v, n]) => h('option', { value: v, selected: v === 1 }, n)));
  const volumen = h('input', { type: 'range', min: '0', max: '1', step: '0.02', value: guardado('volumen', 1),
    oninput: e => { r.audio.volume = e.target.value; localStorage.setItem('volumen', e.target.value); } });
  const bCuadro = h('button', { onclick: () => { r.poner({ cuadro: !r.cuadro }); pintar(); }, title: 'En pausa, dejar encendido en las tiras el momento que estás mirando' }, 'Luz en pausa');
  const bTiras = h('button', { onclick: () => { r.poner({ tiras: !r.tiras }); pintar(); } });
  const zoom = h('div', { class: 'zoom', role: 'group', 'aria-label': 'Acercar la línea de tiempo' },
    h('button', { onclick: () => linea.acercar(1.6), 'aria-label': 'Alejar' }, '−'), h('button', { onclick: () => linea.acercar(1e9) }, 'Todo'), h('button', { onclick: () => linea.acercar(1 / 1.6), 'aria-label': 'Acercar' }, '+'));
  // ---------- guardado, arriba a la derecha del título ----------
  const cartel = h('span', { class: 'cartel', role: 'status' });
  const bDeshacer = h('button', { onclick: () => ed.deshacer(), title: 'Ctrl+Z' }, 'Deshacer'), bRehacer = h('button', { onclick: () => ed.rehacer(), title: 'Ctrl+Y' }, 'Rehacer');

  function pintar() {
    play.textContent = r.sonando ? 'Pausa' : 'Reproducir';
    bRepetir.textContent = repetir ? `Repitiendo ${repetir.nombre}` : 'Repetir sección';
    bRepetir.setAttribute('aria-pressed', !!repetir);
    bTiras.textContent = r.tiras ? 'Enviando a las tiras' : 'Tiras sin usar';
    bTiras.setAttribute('aria-pressed', r.tiras);
    bCuadro.setAttribute('aria-pressed', r.cuadro); bCuadro.disabled = !r.tiras;
  }
  function pintarGuardado() {
    cartel.textContent = { guardado: 'Guardado', guardando: 'Guardando', error: 'Sin guardar: ' + ed.error }[ed.estado];
    cartel.classList.toggle('mal', ed.estado === 'error');
    bDeshacer.disabled = !ed.puedeDeshacer; bRehacer.disabled = !ed.puedeRehacer;
  }
  let escrito = '';
  function latir() {
    if (!vivo) return;
    if (r.song === id) {
      if (repetir && r.sonando && r.t >= repetir.end - 0.03) r.ir(repetir.start);
      linea.mover(r.t, r.sonando);
      const ahora = hora(r.t, true);
      if (ahora !== escrito) reloj.replaceChildren(escrito = ahora, h('span', {}, ' de ' + hora(c.duration)));
    }
    requestAnimationFrame(latir);
  }
  function tecla(e) {
    if (document.querySelector('dialog[open]')) return;
    const escribe = e.target.matches('textarea, input[type=text]'), tomado = e.target.matches('input, select, textarea');
    if (e.ctrlKey && !e.altKey && !escribe && 'zy'.includes(e.key.toLowerCase())) {
      if (e.key.toLowerCase() === 'y' || e.shiftKey) ed.rehacer(); else ed.deshacer();
    } else if (e.ctrlKey || e.altKey || e.metaKey || tomado) return;
    else if (e.key === ' ') { if (!e.repeat) r.alternar(); }
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      const der = e.key === 'ArrowRight', t = r.t;
      saltar((der ? c.beats.find(b => b > t + 0.03) : c.beats.findLast(b => b < t - 0.03)) ?? (der ? c.duration : 0));
    } else if (e.key === 'Delete' && elegido.tipo === 'nota') ed.cambiar(x => { x.notas = x.notas.filter(n => n.id !== elegido.id); });
    else if (e.key === 'Escape' && corrige !== null) panel.x.corregir(null);
    else if (e.key === 'Escape' && elegido.tipo !== 'cancion') elegir({ tipo: 'cancion' });
    else return;
    e.preventDefault();
  }
  const soltar = e => { if (e.key === ' ' && e.target.tagName === 'BUTTON' && !document.querySelector('dialog[open]')) e.preventDefault(); };
  const cuadro = e => escenario.cuadro(e.detail);
  const volver = () => api('songs/' + id).then(() => r.avisar()).catch(() => {}); // la app se reinició: que cargue la canción
  const config = () => { escenario.poner(estado.layout.tiras); panel.mostrar(); };
  const antesDeSalir = e => { if (ed.sinGuardar) e.preventDefault(); };
  ed.addEventListener('cambio', () => {
    if (repetir && !repetir.nota) { repetir = tramo(repetir.start); pintar(); }
    linea.dibujar(); panel.refrescar();
  });
  ed.addEventListener('guardado', e => { c = e.detail; linea.poner(c); panel.refrescar(); });
  ed.addEventListener('estado', pintarGuardado);

  canal.addEventListener('cuadro', cuadro); canal.addEventListener('conectado', volver);
  estado.addEventListener('cambio', config); r.addEventListener('cambio', pintar);
  addEventListener('keydown', tecla); addEventListener('keyup', soltar); addEventListener('beforeunload', antesDeSalir);
  r.audio.volume = guardado('volumen', 1);
  linea.poner(c); config(); pintar(); pintarGuardado();
  r.poner({ tiras: true, cuadro: false, solo: null });
  r.cargar(id); r.audio.playbackRate = 1;
  requestAnimationFrame(latir);

  return {
    titulo: c.title,
    junto: h('div', { class: 'fila' }, bDeshacer, bRehacer, cartel),
    nodo: h('div', { class: 'proyecto' },
      h('div', { class: 'arriba' }, h('div', { class: 'escenario' }, lienzo), panel.nodo),
      h('div', { class: 'transporte' }, play, reloj, bRepetir, h('label', {}, 'Velocidad', velocidad), h('label', {}, 'Volumen', volumen),
        h('span', { class: 'empuja' }), zoom, bCuadro, bTiras),
      linea.nodo),
    cerrar() {
      vivo = false;
      canal.removeEventListener('cuadro', cuadro); canal.removeEventListener('conectado', volver);
      estado.removeEventListener('cambio', config); r.removeEventListener('cambio', pintar);
      removeEventListener('keydown', tecla); removeEventListener('keyup', soltar); removeEventListener('beforeunload', antesDeSalir);
      escenario.cerrar(); linea.cerrar(); r.cargar(null);
    },
  };
}
