// Editar el show por bloques: la biblioteca de efectos, lo que se puede hacer con un bloque y su panel.
import { borrar, cambiarBloques, copiar, cuandoEn, DE_GOLPE, estirar, filas, MIAS, mover, PARTE_DE, poner, soltar, suena } from './bloques.js';
import { nombreParte, orden } from './linea.js';
import { Pistas } from './pistas.js';
import { alTaller } from './taller.js';
import { avisar, h, hora, segundos } from './util.js';

const opciones = (lista, elegido) => lista.map(([v, n]) => h('option', { value: String(v), selected: v === elegido }, n));
const CADA = [[0.25, 'Cada ¼ de pulso'], [0.5, 'Cada ½ pulso'], [1, 'En cada pulso'], [2, 'Cada 2 pulsos'], [4, 'Cada compás'], [8, 'Cada 2 compases'], [16, 'Cada 4 compases']];
const SEPARA = [[0, 'Todos'], [0.5, 'Uno cada ½ pulso'], [1, 'Uno por pulso'], [2, 'Uno cada 2 pulsos'], [4, 'Uno por compás']];
const LARGO = 8; // pulsos de un bloque nuevo

export class Editor {
  #memo = {}; #copia = [];
  /** x: {c(), ed, estado, linea, r, elegido(), elegir(que), fijar(que), saltar(t), repetir(tramo), solo} */
  constructor(x) {
    this.x = x;
    this.pistas = new Pistas(x.linea, { song: x.ed.id, tiras: () => x.estado.layout.tiras.length, filas: () => this.filas(), elegidos: () => this.ids(), saltar: x.saltar,
      elegir: ids => x.elegir(ids.length ? { tipo: 'bloques', ids } : { tipo: 'cancion' }), elegirPista: id => x.elegir(/^\d$/.test(id) ? { tipo: 'parte', parte: Number(id) } : { tipo: 'pista', id }),
      marcada: () => { const e = x.elegido(); return e.tipo === 'pista' ? e.id : e.tipo === 'parte' ? String(e.parte) : null; }, nombre: k => this.nombre(k), solo: () => x.solo.parte === null ? null : String(x.solo.parte),
      mover: (ids, dt, pista) => this.#hacer(e => mover(e, this.#de(ids), dt, pista, x.c().duration)),
      estirar: (id, desde, hasta) => this.#hacer(e => estirar(e, this.#de([id])[0], desde, hasta)) });
    this.biblioteca = h('nav', { class: 'lista-efectos', 'aria-label': 'Efectos para arrastrar' });
  }
  cerrar() { this.pistas.cerrar(); this.etiqueta?.remove(); }
  nombre(k) { return this.x.estado.efectos.lista[k]?.nombre ?? 'Efecto borrado'; }
  filas() {
    const { c, ed } = this.x, m = this.#memo;
    if (m.c !== c() || m.e !== ed.e) this.#memo = { c: c(), e: ed.e, f: filas(c(), ed.e) };
    return this.#memo.f;
  }
  ids() { const e = this.x.elegido(); return e.tipo === 'bloques' ? e.ids : []; }
  #de(ids) { const s = new Set(ids); return this.filas().flatMap(f => f.bloques.filter(b => s.has(b.id))); }
  elegidos() { return this.#de(this.ids()); }
  /** La pista de lo elegido, para el solo. */
  pista() { const e = this.x.elegido(), id = e.tipo === 'pista' ? e.id : e.tipo === 'parte' ? String(e.parte) : this.elegidos()[0]?.pista; return id === undefined ? null : /^\d$/.test(id) ? Number(id) : id; }
  nombrePista(id) { return this.filas().find(f => f.id === String(id))?.nombre ?? ''; }

  // ---------- acciones ----------
  /** fn cambia la edición y devuelve los bloques que quedan elegidos. */
  #hacer(fn, junto) {
    let ids;
    this.x.ed.cambiar(e => { ids = fn(e); if (ids) this.x.fijar({ tipo: 'bloques', ids }); }, junto);
    if (ids && !ids.length) this.x.elegir({ tipo: 'cancion' });
    else if (ids && this.x.elegido().tipo === 'bloques' && !this.abierto) this.x.elegir(this.x.elegido());
  }
  cambiar(cambio, junto) { this.#hacer(e => cambiarBloques(e, this.elegidos(), cambio), junto); }
  copiar() {
    this.#copia = this.elegidos().filter(b => !b.vacio);
    if (this.#copia.length) avisar('Copiado. Poné la aguja donde lo quieras y pegalo con Ctrl+V.', 3);
    this.x.refrescar();
  }
  get hayCopia() { return this.#copia.length > 0; }
  pegar() {
    if (!this.hayCopia) return;
    const { linea, r, c } = this.x, a = linea.pegar(r.t, {}, 1), dt = a - Math.min(...this.#copia.map(b => b.desde));
    this.#hacer(e => copiar(e, this.#copia, dt, null, c().duration));
  }
  /** Otra vez lo mismo, justo después. */
  repetir() {
    const van = this.elegidos().filter(b => !b.vacio);
    if (!van.length) return;
    const largo = Math.max(...van.map(b => b.hasta)) - Math.min(...van.map(b => b.desde));
    if (Math.max(...van.map(b => b.hasta)) > this.x.c().duration - 0.1) return avisar('Ya llega al final de la canción.');
    this.#hacer(e => copiar(e, van, largo, null, this.x.c().duration));
  }
  partir() {
    const { linea, r } = this.x, t = linea.pegar(r.t, {}, 2), van = this.elegidos().filter(b => !b.vacio && b.desde + 0.1 < t && t < b.hasta - 0.1);
    if (!van.length) return avisar('Poné la aguja adentro del bloque, lejos del borde.');
    this.#hacer(e => van.flatMap(b => { const [id] = cambiarBloques(e, [b], { hasta: t }); return [id, poner(e, { ...b, id: crypto.randomUUID(), desde: t })]; }));
  }
  borrar() {
    const van = this.elegidos();
    if (van.length) this.#hacer(e => { borrar(e, van); return []; });
  }
  /** Otro efecto para un bloque. Un golpe sobre algo que dura no tendría qué lo dispare: va en cada pulso. */
  #conEfecto(efecto) {
    const golpe = this.x.estado.efectos.lista[efecto]?.grupo === 'golpes';
    return b => golpe && !b.cuando.golpe && !b.cuando.cada ? { efecto, cuando: { cada: 1 } } : { efecto };
  }
  trabar() { this.cambiar({}); }
  soltar() { const ids = this.elegidos().filter(b => b.mio).map(b => b.id); this.#hacer(e => { soltar(e, ids); return []; }); }
  /** Un efecto de la biblioteca, sobre un bloque o en un hueco. */
  #poner(efecto, d) {
    const { c, estado } = this.x;
    if (d.id) return this.#hacer(e => cambiarBloques(e, this.#de([d.id]), this.#conEfecto(efecto)));
    const suyo = /^\d$/.test(d.pista), fondo = d.pista === 'fondo';
    this.#hacer(e => [poner(e, { id: crypto.randomUUID(), pista: d.pista, desde: d.desde, hasta: Math.min(d.hasta, c().duration), efecto, cuando: cuandoEn(d.pista, estado.efectos.lista[efecto].grupo), donde: 'las dos',
      color: suyo ? 'parte:' + d.pista : fondo ? 'segundo' : 'principal', fuerza: fondo ? 0.5 : 1, tamano: 'normal', sentido: 1 })].filter(Boolean));
  }

  // ---------- la biblioteca ----------
  pintarBiblioteca() {
    const { lista, grupos } = this.x.estado.efectos, todos = Object.entries(lista), arriba = this.biblioteca.scrollTop;
    const grupo = (titulo, cuales) => cuales.length > 0 && h('section', {}, h('h3', {}, titulo), h('div', { class: 'opciones' }, cuales.map(([k, e]) => this.#efecto(k, e.nombre))));
    this.biblioteca.replaceChildren(...[h('p', { class: 'nota' }, 'Arrastrá un efecto a una pista. Con un clic va a Míos 1, donde está la aguja.'), grupo('Míos', todos.filter(([, e]) => e.propio)),
      ...Object.entries(grupos).map(([g, n]) => grupo(n, todos.filter(([, e]) => !e.propio && e.grupo === g)))].filter(Boolean));
    this.biblioteca.scrollTop = arriba;
  }
  #efecto(k, nombre) {
    let inicio = null, lleva = null;
    const fin = () => { inicio = null; lleva?.remove(); lleva = this.etiqueta = null; this.pistas.caer({ clientX: -1, clientY: -1 }); };
    const b = h('button', { class: 'opcion arrastra',
      onclick: () => {
        if (b.llevado) { b.llevado = false; return; }
        const { linea, r } = this.x, desde = linea.pegar(r.t, {}, 1);
        this.#poner(k, { pista: 'mios_a', desde, hasta: linea.sumar(desde, LARGO) });
      },
      onpointerdown: e => { if (!e.button) { inicio = [e.clientX, e.clientY]; b.llevado = false; b.setPointerCapture(e.pointerId); } },
      onpointermove: e => {
        if (!inicio || !lleva && Math.hypot(e.clientX - inicio[0], e.clientY - inicio[1]) < 6) return;
        if (!lleva) { b.llevado = true; document.body.append(lleva = this.etiqueta = h('div', { class: 'llevando' }, nombre)); }
        lleva.style.transform = `translate(${e.clientX + 12}px, ${e.clientY + 10}px)`;
        this.pistas.caer(e);
      },
      onpointerup: e => { const d = lleva && this.pistas.caer(e); if (inicio) fin(); if (d) this.#poner(k, d); },
      onpointercancel: fin }, h('span', { class: 'crece corta' }, nombre));
    return b;
  }

  // ---------- los paneles: devuelven {nodos, refrescar} ----------
  panelBloques() {
    const { c, ed, estado, elegir, repetir, r } = this.x, uno = () => this.elegidos().find(b => !b.vacio), { lista, grupos, tamanos } = estado.efectos;
    this.abierto = true;
    const titulo = h('h3'), nota = h('p', { class: 'nota' }), todos = Object.entries(lista);
    const grupo = (n, cuales) => cuales.length > 0 && h('optgroup', { label: n }, opciones(cuales.map(([v, x]) => [v, x.nombre])));
    const efecto = h('select', { class: 'crece', 'aria-label': 'Efecto', onchange: () => this.cambiar(this.#conEfecto(efecto.value)) }, [grupo('Míos', todos.filter(([, x]) => x.propio)), ...Object.entries(grupos).map(([g, n]) => grupo(n, todos.filter(([, x]) => !x.propio && x.grupo === g)))].filter(Boolean));
    const bTaller = h('button', { title: 'Copiarlo y cambiarlo', onclick: () => { const b = uno(); alTaller(efecto.value, { song: ed.id, parte: PARTE_DE[b.cuando.golpe] ?? b.cuando.sonido ?? 0 }); } }, 'Taller');
    const suenan = orden(c().pistas).map(i => [i, nombreParte(c().pistas[i])]);
    const cuando = h('select', { onchange: () => { const [que, v] = cuando.value.split(':'); this.cambiar(b => ({ cuando: { una: { una: true }, cada: { cada: Number(v) }, golpe: { golpe: v, separa: b.cuando.separa ?? 0 }, sonido: { sonido: v === '' ? null : Number(v) } }[que] })); } },
      [h('option', { value: 'una' }, 'Una vez, a lo largo del bloque'), h('optgroup', { label: 'Al ritmo' }, opciones(CADA.map(([v, n]) => ['cada:' + v, n]))), h('optgroup', { label: 'Con cada golpe' }, opciones(suenan.filter(([i]) => DE_GOLPE[i]).map(([i, n]) => ['golpe:' + DE_GOLPE[i], n]))),
        h('optgroup', { label: 'Mientras suena' }, opciones([...suenan.filter(([i]) => !DE_GOLPE[i]).map(([i, n]) => ['sonido:' + i, n]), ['sonido:', 'Ninguno en particular']]))]);
    const separa = h('select', { onchange: () => this.cambiar(b => ({ cuando: { ...b.cuando, separa: Number(separa.value) } })) }, opciones(SEPARA)), cSepara = h('label', { class: 'campo' }, 'Qué golpes', separa);
    const donde = h('select', { onchange: () => this.cambiar({ donde: donde.value }) }, opciones(Object.entries(estado.donde)));
    const tamano = h('div', { class: 'fila pareja', role: 'group', 'aria-label': 'Tamaño' }, Object.entries(tamanos).map(([v, n]) => h('button', { 'data-v': v, onclick: () => this.cambiar({ tamano: v }) }, n)));
    const color = h('select', { class: 'crece', 'aria-label': 'Color', onchange: () => this.cambiar({ color: color.value === 'otro' ? otro.value : color.value }) }, opciones([['principal', 'El principal'], ['segundo', 'El segundo de la paleta'], ['blanco', 'Blanco'], ...suenan.map(([i, n]) => ['parte:' + i, 'El de ' + n]), ['otro', 'Otro']]));
    const otro = h('input', { type: 'color', 'aria-label': 'Otro color', oninput: () => this.cambiar({ color: otro.value }, 'color') });
    const cuanta = h('output'), fuerza = h('input', { type: 'range', min: '5', max: '150', step: '5', oninput: () => this.cambiar({ fuerza: fuerza.value / 100 }, 'fuerza') });
    const alReves = h('input', { type: 'checkbox', onchange: () => this.cambiar({ sentido: alReves.checked ? -1 : 1 }) });
    const tiempo = clave => { const x = h('input', { type: 'text', onchange: () => {
      const t = segundos(x.value), b = uno(), [desde, hasta] = clave === 'desde' ? [t, b.hasta] : [b.desde, t];
      if (t === null || hasta > c().duration + 0.05 || hasta - desde < 0.1) { avisar('Ese tiempo no sirve: tiene que empezar antes de terminar.'); return this.x.refrescar(); }
      this.#hacer(e => estirar(e, b, desde, Math.min(hasta, c().duration)));
    } }); return x; };
    const desde = tiempo('desde'), hasta = tiempo('hasta'), tiempos = h('div', { class: 'fila pareja' }, h('label', { class: 'campo' }, 'Desde', desde), h('label', { class: 'campo' }, 'Hasta', hasta));
    const boton = (texto, title, onclick) => h('button', { title, onclick }, texto);
    const bPegar = boton('Pegar', 'Ctrl+V: donde está la aguja', () => this.pegar());
    const bTrabar = boton('Trabar', 'Que «Otra versión» no lo toque', () => this.trabar()), bSoltar = boton('Volver a lo automático', 'Saca lo tuyo y deja lo que arma la app', () => this.soltar());
    const bBorrar = boton('Borrar', 'Supr', () => this.borrar());
    const ver = boton('Ver en repetición', '', () => { const v = this.elegidos(); repetir({ start: Math.min(...v.map(b => b.desde)), end: Math.max(...v.map(b => b.hasta)), nombre: v.length > 1 ? 'los bloques' : 'el bloque' }); });
    const mudo = h('p', { class: 'nota mal' }, 'Acá no se ve: en este pedazo no suena lo que lo dispara. Elegí otro «Cuándo», por ejemplo «En cada pulso».');
    const seguido = h('p', { class: 'nota' }, 'Va muy seguido. Para no hacerle mal a alguien con epilepsia, si llena una pantalla la app le baja la luz.');
    const campos = h('section', {}, h('div', { class: 'campo' }, 'Efecto', h('div', { class: 'fila', style: 'flex-wrap:nowrap' }, efecto, bTaller)), h('label', { class: 'campo' }, 'Cuándo', cuando), mudo, seguido, cSepara, h('label', { class: 'campo' }, 'Dónde', donde),
      h('div', { class: 'campo' }, 'Tamaño', tamano), h('div', { class: 'campo' }, 'Color', h('div', { class: 'fila', style: 'flex-wrap:nowrap' }, color, otro)), h('label', { class: 'campo' }, h('span', { class: 'fila' }, 'Fuerza', cuanta), fuerza), h('label', { class: 'fila' }, alReves, 'Al revés'), tiempos);
    const acciones = h('div', { class: 'fila' }, boton('Copiar', 'Ctrl+C', () => this.copiar()), bPegar, boton('Repetir', 'Ctrl+D: otra vez, justo después', () => this.repetir()), boton('Partir', 'Donde está la aguja', () => this.partir()), bBorrar);
    const refrescar = () => {
      const v = this.elegidos(), b = uno(), activo = document.activeElement;
      if (!v.length) return elegir({ tipo: 'cancion' });
      const mios = v.filter(x => x.mio).length;
      titulo.textContent = !b ? 'Sin luz' : v.length > 1 ? `${v.length} bloques` : `${this.nombre(b.efecto)}, ${this.nombrePista(b.pista)}`;
      nota.textContent = !b ? 'Acá sacaste lo que ponía la app.' : v.length > 1 && mios && mios < v.length ? 'Algunos son tuyos y otros automáticos. Lo que cambies vale para todos.' : mios ? 'Trabado: «Otra versión» no lo toca.' : 'Automático. Si le cambiás algo, queda trabado.';
      campos.hidden = acciones.hidden = !b; bTrabar.hidden = mios === v.length; bSoltar.hidden = !mios; bPegar.disabled = !this.hayCopia;
      bSoltar.textContent = b && v.every(x => MIAS[x.pista]) ? 'Sacarlo' : 'Volver a lo automático'; bSoltar.hidden ||= !!b && v.every(x => MIAS[x.pista]);
      seguido.hidden = !b?.cuando.cada || b.cuando.cada * (this.x.linea.sumar(b.desde, 1) - b.desde) > 0.32;
      mudo.hidden = !b || v.some(x => !x.vacio && suena(c(), x));
      if (!b) return;
      const son = v.filter(x => !x.vacio), comun = f => { const y = f(b); return son.every(x => f(x) === y) ? y : null; }; // distintos: sin marcar ninguno
      const ponerEn = (campo, valor) => { if (valor === null) campo.selectedIndex = -1; else campo.value = valor; };
      ponerEn(efecto, comun(x => x.efecto)); bTaller.disabled = !lista[efecto.value];
      const cual = x => { const [que, y] = Object.entries(x.cuando).find(([k]) => k !== 'separa'); return que === 'una' ? 'una' : `${que}:${y ?? ''}`; };
      ponerEn(cuando, comun(cual)); cSepara.hidden = !son.every(x => x.cuando.golpe); ponerEn(separa, comun(x => String(x.cuando.separa ?? 0)));
      ponerEn(donde, comun(x => x.donde)); alReves.checked = b.sentido === -1;
      for (const y of tamano.children) y.setAttribute('aria-pressed', y.dataset.v === comun(x => x.tamano));
      const fijo = b.color.startsWith('#'); ponerEn(color, comun(x => x.color.startsWith('#') ? 'otro' : x.color)); otro.hidden = !fijo; if (fijo && activo !== otro) otro.value = b.color;
      if (activo !== fuerza) fuerza.value = Math.round(b.fuerza * 100); cuanta.textContent = Math.round(b.fuerza * 100) + ' %';
      tiempos.hidden = v.length > 1; if (activo !== desde) desde.value = hora(b.desde, true); if (activo !== hasta) hasta.value = hora(b.hasta, true);
    };
    return { nodos: [h('section', {}, titulo, nota, h('div', { class: 'fila' }, ver, bTrabar, bSoltar)), h('section', {}, acciones), campos], refrescar };
  }
  panelPista(id) {
    const { ed, solo } = this.x, titulo = h('h3', {}, this.nombrePista(id)), bSolo = h('button', { title: 'Tecla S', onclick: () => solo.poner(solo.parte === null ? id : null) }, 'Solo');
    const encendida = h('input', { type: 'checkbox', onchange: () => ed.cambiar(e => { if (encendida.checked) delete e.pistas[id]; else e.pistas[id] = { apagada: true }; }) });
    const nota = { mios_a: 'Para lo que agregues encima del show. Lo que pongas acá baja un poco lo de atrás para que se vea.', hueco: 'Lo que se ve cuando no suena ningún sonido con letra.', fondo: 'La luz más suave, detrás de todo.', velas: 'Una luz tenue y lenta para las partes calmas.', sub: 'Lo más grave. Se corre un instante antes de cada bombo.', remate: 'Un corte breve cada 8 compases.' };
    const volver = this.volver(id);
    return { nodos: [h('section', {}, titulo, h('p', { class: 'nota' }, nota[id === 'mios_b' ? 'mios_a' : id] || 'Lo que marca los cambios de sección.'), bSolo, h('label', { class: 'fila' }, encendida, 'Encendida'), volver.nodo)],
      refrescar: () => { encendida.checked = !ed.e.pistas[id]?.apagada; bSolo.setAttribute('aria-pressed', solo.parte === id); volver.refrescar(); } };
  }
  /** Saca lo puesto a mano en una pista, o en todas. Se puede deshacer. */
  volver(id = null) {
    const { ed } = this.x, suyos = e => e.bloques.filter(b => id === null || b.pista === id);
    const nodo = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { soltar(e, suyos(e).map(b => b.id)); }) });
    return { nodo, refrescar() { const n = suyos(ed.e).length; nodo.hidden = !n; nodo.textContent = `Sacar ${n === 1 ? 'el bloque tuyo' : `los ${n} bloques tuyos`}${id === null ? '' : ' de esta pista'}`; } };
  }
}
