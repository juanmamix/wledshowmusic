// Vista de un proyecto: escenario, panel de edición, transporte y línea de tiempo.
import { api, canal, seguir } from './conexion.js';
import { corregirGolpe, corregirTramo, verGolpe, verTramo } from './correcciones.js';
import { Edicion } from './edicion.js';
import { Editor } from './editor.js';
import { Escenario } from './lienzo.js';
import { Linea, NOMBRES, nombreParte } from './linea.js';
import { Panel } from './panel.js';
import { reproductor as r } from './reproductor.js';
import { recordar } from './taller.js';
import { avisar, h, hora } from './util.js';

const guardado = (k, d) => Number(localStorage.getItem(k) ?? d);

export async function proyecto(id, estado) {
  let c = await api('songs/' + id);
  const ed = new Edicion(id, c.edicion);
  recordar(id);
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
  const elegir = que => {
    elegido = que; corrige = null; editor.abierto = false;
    if (solo.parte !== null && ['parte', 'pista'].includes(que.tipo)) solo.poner(que.parte ?? que.id); // el solo sigue al sonido que estás mirando
    panel.mostrar(); linea.dibujar();
  };

  // ---------- solo: las luces de un sonido, y qué se oye ----------
  const LARGA = 15 * 60; // más larga que esto, el servidor no guarda las pistas
  const PISTAS = { bateria: 'La batería', bajo: 'El bajo', voz: 'La voz', resto: 'El resto' };
  let separando = false;
  const solo = {
    parte: null, oye: 'suyo', estado: '',
    opciones(i) {
      const suyo = i < 3 ? 'La batería sola' : { 7: 'La música sin batería', 9: 'La voz sola' }[i] || 'Solo este sonido';
      return [['suyo', suyo], ['todo', 'La canción entera'],
        ...(c.pistas_audio.length ? Object.entries(PISTAS).filter(([k]) => k !== (i < 3 ? 'bateria' : i === 9 && 'voz')) : [])];
    },
    poner(parte) { this.parte = parte; if (parte < 3 && this.oye === 'bateria') this.oye = 'suyo'; this.aplicar(); this.pedir(); },
    oir(que) { this.oye = que; this.aplicar(); this.pedir(); },
    aplicar() {
      const p = c.pistas[this.parte], quiere = !p || this.oye === 'todo' ? null : this.oye === 'suyo' ? p.pista : this.oye;
      // fuera de sus tramos se calla, salvo mientras corregís: ahí hace falta oír lo que falta marcar
      r.callar = p?.tramos && this.oye === 'suyo' ? t => corrige === null && !c.pistas[this.parte]?.tramos.some(([a, b]) => a <= t && t < b) : null;
      r.oir(c.pistas_audio.includes(quiere) ? quiere : null);
      r.silenciar(); r.poner({ parte: this.parte });
      pintar(); panel.refrescar(); linea.dibujar();
    },
    /** Si hace falta una pista que todavía no está, la separa y sigue. */
    async pedir() {
      const falta = typeof this.parte === 'number' && this.oye !== 'todo' && !c.pistas_audio.length;
      if (!falta || separando || !estado.demucs || c.duration > LARGA) return;
      separando = true;
      try {
        await seguir(await api(`songs/${id}/separar`, {}), s => { this.estado = s; if (vivo) panel.refrescar(); });
        if (vivo) c.pistas_audio = (await api('songs/' + id)).pistas_audio;
      } catch (e) { avisar(e.message); }
      separando = false; this.estado = '';
      if (vivo) this.aplicar();
    },
  };

  // ---------- volver a analizar ----------
  /** Hace algo que cambia el análisis y trae el resultado sin moverse de lugar. */
  async function cambiarAnalisis(empieza, hacer, listo) {
    if (analisis.estado) return;
    if (ed.sinGuardar) return avisar('Esperá a que se guarde lo último y probá de nuevo.');
    analisis.estado = empieza; panel.refrescar();
    try {
      await hacer();
      if (!vivo) return;
      while (ed.sinGuardar) await new Promise(x => setTimeout(x, 100)); // lo que cambiaste mientras analizaba
      c = await api('songs/' + id);
      ed.reiniciar(c.edicion); linea.poner(c); ponerModo();
      if (elegido.tipo === 'parte' && !c.pistas[elegido.parte].usada) elegido = { tipo: 'cancion' };
      if (c.pistas[solo.parte]?.usada === false) solo.parte = null;
      avisar(listo);
    } catch (e) { avisar(e.message); }
    analisis.estado = '';
    if (vivo) { solo.aplicar(); panel.mostrar(); }
  }
  const analisis = {
    estado: '',
    rehacer: () => cambiarAnalisis('Empezando', async () => seguir(await api(`songs/${id}/reanalizar`, {}), s => { analisis.estado = s; if (vivo) panel.refrescar(); }),
      'Listo. En este mismo lugar podés volver al análisis anterior.'),
    alternar: () => cambiarAnalisis('Cambiando', () => api(`songs/${id}/alternar`, {}), 'Listo, cambió el análisis.'),
  };
  // ---------- la base rítmica del show nuevo: se mide una sola vez por canción ----------
  const ritmo = {
    estado: '', fallo: false,
    async pedir() {
      if (!c.falta_ritmo || this.estado || this.fallo) return;
      this.estado = 'Midiendo la canción'; panel.refrescar();
      try {
        await seguir(await api(`songs/${id}/ritmo`, {}), s => { this.estado = s; if (vivo) panel.refrescar(); });
        while (vivo && ed.sinGuardar) await new Promise(x => setTimeout(x, 100));
        if (vivo) { c = await api('songs/' + id); linea.poner(c); avisar(c.ritmo_medido ? 'Listo, el show ya sigue el ritmo medido.' : 'Esta canción no tiene un solo tempo parejo: el show sigue el pulso del análisis.'); }
      } catch (e) { this.fallo = true; avisar(e.message); }
      this.estado = '';
      if (vivo) panel.refrescar();
    },
  };
  const linea = new Linea({
    saltar, elegir, secciones, elegido: () => elegido, notas: () => ed.e.notas,
    moverBorde(i, t) {
      const s = secciones();
      t = Math.max(s[i - 1].start + 0.2, Math.min(s[i].end - 0.2, t));
      if (elegido.tipo === 'seccion' && elegido.t >= s[i].start && elegido.t < s[i].end) elegido.t = Math.max(t, elegido.t);
      ed.cambiar(e => { e.secciones = s.map(({ start, type }, k) => ({ start: k === i ? t : start, type })); }, 'borde' + i);
    },
    corrigiendo: () => corrige, solo: () => solo.parte,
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
  const editor = new Editor({ c: () => c, ed, estado, linea, r, elegido: () => elegido, elegir, fijar: que => { elegido = que; }, saltar, solo, refrescar: () => panel.refrescar(),
    repetir: t => { repetir = { ...t, nota: true }; r.ir(t.start); r.tocar(); pintar(); } });
  // ---------- armar (lo automático) o editar (bloque por bloque) ----------
  let editando = guardado('editar', 0) === 1;
  const modos = [[false, 'Armar', 'Estilo, colores y sonidos: el resto lo hace la app'], [true, 'Editar', 'Mover, copiar y cambiar bloque por bloque']].map(([v, n, title]) => h('button', { title, onclick: () => ponerModo(v) }, n));
  const cModos = h('div', { class: 'zoom', role: 'group', 'aria-label': 'Cómo trabajar' }, modos);
  function ponerModo(v = editando) {
    if (v !== editando) { editando = v; localStorage.setItem('editar', Number(v)); }
    const ya = editando && ed.e.show === 'nuevo' && !!c.auto;
    cModos.hidden = ed.e.show !== 'nuevo'; modos.forEach((b, i) => b.setAttribute('aria-pressed', String(!!i === editando)));
    if (ya === !!linea.modo) return;
    linea.modo = ya ? editor.pistas : null; linea.gesto = null; arriba.classList.toggle('taller', ya); editor.biblioteca.hidden = !ya;
    if (ya) { corrige = null; editor.pintarBiblioteca(); }
    if (typeof solo.parte === 'string') solo.poner(null);
    if (['bloques', 'pista'].includes(elegido.tipo)) elegir({ tipo: 'cancion' }); else { panel.mostrar(); linea.dibujar(); }
  }
  // ---------- comparar dos versiones en el mismo punto ----------
  const DEL_SHOW = ['show', 'armado', 'paleta', 'partes', 'partes_nuevo', 'bloques', 'pistas'];
  const comparar = {
    otra: null, letra: 'A',
    guardar() { this.otra = structuredClone(ed.e); this.letra = 'B'; panel.refrescar(); },
    cambiar() {
      const antes = structuredClone(ed.e), va = this.otra;
      this.otra = antes; this.letra = this.letra === 'A' ? 'B' : 'A';
      ed.cambiar(e => { for (const k of DEL_SHOW) e[k] = va[k]; }); panel.refrescar();
    },
    olvidar() { this.otra = null; panel.refrescar(); },
  };
  const panel = new Panel({ ed, editor, comparar, editando: () => !!linea.modo, solo, analisis, ritmo, c: () => c, estado, r, escenario, elegir, elegido: () => elegido, secciones,
    corrigiendo: () => corrige !== null,
    corregir(parte) {
      if (parte !== null) ponerModo(false); // se corrige sobre lo detectado, no sobre los bloques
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
  let pared = guardado('pared', 0) === 1;
  const bPared = h('button', { title: 'Ver la luz ya mezclada en la pared, en vez de cada LED', onclick: () => { pared = !pared; localStorage.setItem('pared', Number(pared)); pintar(); } }, 'Como en la pared');
  const zoom = h('div', { class: 'zoom', role: 'group', 'aria-label': 'Acercar la línea de tiempo' },
    h('button', { onclick: () => linea.acercar(1.6), 'aria-label': 'Alejar' }, '−'), h('button', { onclick: () => linea.acercar(1e9) }, 'Todo'), h('button', { onclick: () => linea.acercar(1 / 1.6), 'aria-label': 'Acercar' }, '+'));
  const bSolo = h('button', { 'aria-pressed': 'true', title: 'Volver a ver todos los sonidos (S)', onclick: () => solo.poner(null) });
  // ---------- guardado, arriba a la derecha del título ----------
  const cartel = h('span', { class: 'cartel', role: 'status' });
  const bDeshacer = h('button', { onclick: () => ed.deshacer(), title: 'Ctrl+Z' }, 'Deshacer'), bRehacer = h('button', { onclick: () => ed.rehacer(), title: 'Ctrl+Y' }, 'Rehacer');

  function pintar() {
    play.textContent = r.sonando ? 'Pausa' : 'Reproducir';
    bRepetir.textContent = repetir ? `Repitiendo ${repetir.nombre}` : 'Repetir sección';
    bRepetir.setAttribute('aria-pressed', !!repetir);
    bSolo.hidden = solo.parte === null;
    if (solo.parte !== null) bSolo.textContent = `Solo ${c.pistas[solo.parte] ? nombreParte(c.pistas[solo.parte]).toLowerCase().replace(/ (.)$/, m => m.toUpperCase()) : editor.nombrePista(solo.parte).toLowerCase()}. Salir`;
    bTiras.textContent = r.tiras ? 'Enviando a las tiras' : 'Tiras sin usar';
    bTiras.setAttribute('aria-pressed', r.tiras);
    bPared.setAttribute('aria-pressed', pared); escenario.pared(pared ? estado.config.pared_cm : null);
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
      linea.mover(r.t, r.sonando); r.silenciar();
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
    } else if (linea.modo && e.ctrlKey && !e.altKey && !escribe && 'cvd'.includes(e.key.toLowerCase()) && (e.key.toLowerCase() === 'v' ? editor.hayCopia : elegido.tipo === 'bloques')) editor[{ c: 'copiar', v: 'pegar', d: 'repetir' }[e.key.toLowerCase()]]();
    else if (e.ctrlKey || e.altKey || e.metaKey || tomado) return;
    else if (e.key === ' ') { if (!e.repeat) r.alternar(); }
    else if (e.key.toLowerCase() === 's' && (solo.parte !== null || editor.pista() !== null)) solo.poner(solo.parte === null ? editor.pista() : null);
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      const der = e.key === 'ArrowRight', t = r.t;
      saltar((der ? c.beats.find(b => b > t + 0.03) : c.beats.findLast(b => b < t - 0.03)) ?? (der ? c.duration : 0));
    } else if ((e.key === 'Delete' || e.key === 'Backspace') && elegido.tipo === 'bloques') editor.borrar();
    else if (e.key === 'Delete' && elegido.tipo === 'nota') ed.cambiar(x => { x.notas = x.notas.filter(n => n.id !== elegido.id); });
    else if (e.key === 'Escape' && corrige !== null) panel.x.corregir(null);
    else if (e.key === 'Escape' && elegido.tipo !== 'cancion') elegir({ tipo: 'cancion' });
    else return;
    e.preventDefault();
  }
  const soltar = e => { if (e.key === ' ' && e.target.tagName === 'BUTTON' && !document.querySelector('dialog[open]')) e.preventDefault(); };
  const cuadro = e => escenario.cuadro(e.detail);
  const volver = () => api('songs/' + id).then(() => r.avisar()).catch(() => {}); // la app se reinició: que cargue la canción
  const config = () => { escenario.poner(estado.layout.tiras); editor.pintarBiblioteca(); panel.mostrar(); };
  const efectos = async () => { // cambió un efecto propio desde otra pestaña
    if (ed.sinGuardar || escenario.pintura) return;
    try { const x = await api('songs/' + id); if (vivo && !ed.sinGuardar) { c = x; linea.poner(c); editor.pintarBiblioteca(); panel.mostrar(); } } catch { /* la próxima */ }
  };
  const antesDeSalir = e => { if (ed.sinGuardar) e.preventDefault(); };
  ed.addEventListener('cambio', () => {
    if (repetir && !repetir.nota) { repetir = tramo(repetir.start); pintar(); }
    ponerModo(); linea.dibujar(); panel.refrescar();
  });
  ed.addEventListener('guardado', e => { c = e.detail; linea.poner(c); ponerModo(); panel.refrescar(); ritmo.pedir(); });
  ed.addEventListener('estado', pintarGuardado);

  canal.addEventListener('cuadro', cuadro); canal.addEventListener('conectado', volver);
  estado.addEventListener('cambio', config); estado.addEventListener('ajustes', pintar); estado.addEventListener('efectos', efectos); r.addEventListener('cambio', pintar);
  addEventListener('keydown', tecla); addEventListener('keyup', soltar); addEventListener('beforeunload', antesDeSalir);
  r.audio.volume = guardado('volumen', 1);
  const arriba = h('div', { class: 'arriba' }, editor.biblioteca, h('div', { class: 'escenario' }, lienzo), panel.nodo);
  editor.biblioteca.hidden = true;
  linea.poner(c); config(); ponerModo(); pintar(); pintarGuardado();
  r.poner({ tiras: true, cuadro: false, solo: null, parte: null, callar: null });
  r.cargar(id); r.audio.playbackRate = 1;
  requestAnimationFrame(latir);
  ritmo.pedir();

  return {
    titulo: c.title,
    junto: h('div', { class: 'fila' }, cModos, bDeshacer, bRehacer, cartel),
    nodo: h('div', { class: 'proyecto' },
      arriba,
      h('div', { class: 'transporte' }, play, reloj, bRepetir, bSolo, h('label', {}, 'Velocidad', velocidad), h('label', {}, 'Volumen', volumen),
        h('span', { class: 'empuja' }), zoom, bPared, bCuadro, bTiras),
      linea.nodo),
    cerrar() {
      vivo = false;
      canal.removeEventListener('cuadro', cuadro); canal.removeEventListener('conectado', volver);
      estado.removeEventListener('cambio', config); estado.removeEventListener('ajustes', pintar); estado.removeEventListener('efectos', efectos); r.removeEventListener('cambio', pintar);
      removeEventListener('keydown', tecla); removeEventListener('keyup', soltar); removeEventListener('beforeunload', antesDeSalir);
      escenario.cerrar(); linea.cerrar(); editor.cerrar();
      r.parte = r.callar = null; r.silenciar(); r.cargar(null);
    },
  };
}
