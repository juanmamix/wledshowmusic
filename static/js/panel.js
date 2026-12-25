// Panel lateral: muestra lo que se está editando (la canción, un sonido, una sección o una nota).
import { api } from './conexion.js';
import { desempacar, empacar } from './dibujo.js';
import { NOMBRES, nombreParte } from './linea.js';
import { avisar, h, hora, segundos } from './util.js';

const PRINCIPALES = [['#8a2be2', 'Violeta'], ['#1f4bff', 'Azul'], ['#00b4ff', 'Celeste'], ['#e01cc8', 'Magenta'], ['#ff1a2e', 'Rojo'], ['#ff5a0a', 'Naranja'], ['#00d060', 'Verde'], ['#ffffff', 'Blanco']];
const EFECTOS = { fijo: 'Quieto', crece: 'Crece desde abajo', gira: 'Gira', parpadea: 'Parpadea' };
const opciones = (lista, elegido) => lista.map(([v, n]) => h('option', { value: v, selected: v === elegido }, n));
const muestra = c => h('i', { class: 'muestra', style: `background:${c}` });

/** x: {ed, c(), estado, r, escenario, elegir(que), elegido(), secciones(), repetir(tramo)} */
export class Panel {
  constructor(x) { this.x = x; this.nodo = h('aside', { class: 'panel', 'aria-label': 'Edición' }); }
  mostrar() {
    const { x } = this, que = x.elegido();
    x.escenario.dibujarEn(null);
    this.refrescar = () => {};
    const vista = { cancion: () => this.cancion(), parte: () => this.parte(que.parte), seccion: () => this.seccion(que), nota: () => this.nota(que.id) }[que.tipo]();
    if (!vista) return x.elegir({ tipo: 'cancion' });
    this.nodo.replaceChildren(...(que.tipo === 'cancion' ? [] : [h('button', { class: 'plano volver', onclick: () => x.elegir({ tipo: 'cancion' }) }, '‹ Toda la canción')]), ...vista);
    this.nodo.scrollTop = 0;
    this.refrescar();
  }

  // ---------- la canción ----------
  cancion() {
    const { ed, c } = this.x;
    const principal = h('input', { type: 'color', 'aria-label': 'Color principal', value: ed.e.paleta?.principal || '#8a2be2', oninput: () => pintar(principal.value) });
    const rapidos = h('div', { class: 'muestras' }, PRINCIPALES.map(([v, n]) => h('button', { class: 'redondo', style: `background:${v}`, title: n, 'aria-label': n, onclick: () => { principal.value = v; pintar(v); } })));
    const sugeridas = h('div', { class: 'opciones' }), sonidos = h('div', { class: 'opciones' }), notas = h('div', { class: 'opciones' });
    const originales = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { e.paleta = null; sinColores(e); }) }, 'Volver a los colores de antes');
    const corrido = h('span', { class: 'suave' });
    const medio = h('input', { type: 'checkbox', onchange: () => ed.cambiar(e => { e.medio_tiempo = medio.checked; }) });
    // una paleta nueva manda sobre los colores puestos a mano; se puede deshacer
    const sinColores = e => { for (const p of Object.values(e.partes)) delete p.color; };
    const pintar = (color, tipo) => ed.cambiar(e => { e.paleta = { principal: color, tipo: tipo || e.paleta?.tipo || 'acento' }; sinColores(e); }, tipo ? null : 'principal');
    let pedido = '';
    const sugerir = async () => {
      const color = ed.e.paleta?.principal || principal.value, clave = color + ed.e.paleta?.tipo;
      if (pedido === clave) return;
      pedido = clave;
      try {
        const { paletas } = await api('paletas?color=' + encodeURIComponent(color));
        if (pedido !== clave) return;
        sugeridas.replaceChildren(...paletas.map(p => h('button', { class: 'opcion', 'aria-pressed': String(ed.e.paleta?.tipo === p.tipo), onclick: () => pintar(color, p.tipo) },
          h('span', {}, p.nombre), h('span', { class: 'tira' }, [...new Set(p.partes)].map(muestra)))));
      } catch (e) { pedido = ''; avisar(e.message); }
    };
    this.refrescar = () => {
      const { estado } = this.x, d = c();
      if (ed.e.paleta && document.activeElement !== principal) principal.value = ed.e.paleta.principal;
      sugerir();
      originales.hidden = !ed.e.paleta && !Object.values(ed.e.partes).some(p => p.color);
      if (!sonidos.contains(document.activeElement) || sonidos.childElementCount === 0) sonidos.replaceChildren(...d.pistas.map((p, i) => h('button', { class: 'opcion', onclick: () => this.x.elegir({ tipo: 'parte', parte: i }) },
        muestra(p.encendida ? p.color : '#4a4e57'), h('span', { class: 'crece' }, nombreParte(p)), h('span', { class: 'suave' }, p.encendida ? `${estado.figuras[p.figura]}, ${estado.donde[p.donde]}` : 'Apagado'))));
      corrido.textContent = ed.e.compas ? `Corrido ${ed.e.compas} de 4` : 'Como lo detectó';
      medio.checked = ed.e.medio_tiempo ?? d.medio_tiempo;
      notas.replaceChildren(...ed.e.notas.toSorted((a, b) => a.desde - b.desde).map(n => h('button', { class: 'opcion', onclick: () => this.x.elegir({ tipo: 'nota', id: n.id }) },
        h('span', { class: 'suave' }, hora(n.desde)), h('span', { class: 'crece corta' }, n.texto || 'Sin texto'), n.dibujo && h('span', { class: 'suave' }, 'con dibujo'))));
    };
    return [
      h('section', {}, h('h3', {}, 'Color principal'), h('div', { class: 'fila' }, principal, rapidos), sugeridas, originales),
      h('section', {}, h('h3', {}, 'Sonidos'), sonidos),
      h('section', {}, h('h3', {}, 'Notas'), h('p', { class: 'nota' }, 'Arrastrá en la fila Notas, abajo de todo, para marcar un pedazo y contar o dibujar cómo lo animarías.'), notas),
      h('section', {}, h('h3', {}, 'Compás'), h('p', { class: 'nota' }, 'Si el bombo y el redoble del drop caen corridos, movelo hasta que coincidan.'),
        h('div', { class: 'fila' }, h('button', { onclick: () => ed.cambiar(e => { e.compas = (e.compas + 1) % 4; }) }, 'Mover un pulso'), corrido),
        h('label', { class: 'fila' }, medio, 'Medio tiempo, como en dubstep')),
    ];
  }

  // ---------- un sonido ----------
  parte(i) {
    const { ed, c, estado } = this.x, k = String(i);
    const cambiar = (clave, v, junto) => ed.cambiar(e => { (e.partes[k] ||= {})[clave] = v; }, junto && clave + k);
    const encendida = h('input', { type: 'checkbox', onchange: () => cambiar('encendida', encendida.checked) });
    const color = h('input', { type: 'color', 'aria-label': 'Color', oninput: () => cambiar('color', color.value, true) });
    const paleta = h('button', { class: 'plano', onclick: () => cambiar('color', null) }, 'Usar el de la paleta');
    const figura = h('select', { onchange: () => cambiar('figura', figura.value) }, opciones(Object.entries(estado.figuras)));
    const donde = h('select', { onchange: () => cambiar('donde', donde.value) }, opciones(Object.entries(estado.donde)));
    const intensidad = h('input', { type: 'range', min: '0', max: '150', step: '5', oninput: () => { cambiar('intensidad', intensidad.value / 100, true); cuanto.textContent = intensidad.value + ' %'; } }), cuanto = h('output');
    const volver = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { delete e.partes[k]; }) }, 'Volver a lo automático');
    this.refrescar = () => {
      const p = c().pistas[i], e = ed.e.partes[k] || {}, activo = document.activeElement;
      encendida.checked = e.encendida !== false;
      if (activo !== color) color.value = e.color || p.color;
      figura.value = e.figura || p.figura; donde.value = e.donde || p.donde;
      if (activo !== intensidad || ed.estado === 'guardado') intensidad.value = Math.round((e.intensidad ?? 1) * 100);
      cuanto.textContent = intensidad.value + ' %';
      paleta.hidden = !e.color; paleta.textContent = ed.e.paleta ? 'Usar el de la paleta' : 'Usar el original';
      volver.hidden = !ed.e.partes[k] || !Object.keys(ed.e.partes[k]).length;
    };
    return [h('section', {}, h('h3', {}, nombreParte(c().pistas[i])),
      h('label', { class: 'fila' }, encendida, 'Encendido'),
      h('div', { class: 'fila' }, h('label', { class: 'fila' }, 'Color', color), paleta),
      h('label', { class: 'campo' }, 'Figura', figura), h('label', { class: 'campo' }, 'Dónde', donde),
      h('label', { class: 'campo' }, h('span', { class: 'fila' }, 'Intensidad', cuanto), intensidad), volver)];
  }

  // ---------- una sección ----------
  seccion(que) {
    const { ed, r, secciones, elegir } = this.x;
    const cual = () => secciones().findLastIndex(s => s.start <= que.t + 1e-6);
    const cambiar = fn => ed.cambiar(e => { const l = secciones().map(({ start, type }) => ({ start, type })); fn(l, cual()); e.secciones = l; });
    const tipos = h('div', { class: 'tipos' }, Object.entries(NOMBRES).map(([v, n]) => h('button', { 'data-tipo': v, onclick: () => cambiar((l, i) => { l[i].type = v; }) }, n)));
    const titulo = h('h3'), inicio = h('input', { type: 'text', onchange: () => {
      const t = segundos(inicio.value), i = cual(), s = secciones();
      if (t === null || t <= s[i - 1].start + 0.2 || t >= s[i].end - 0.2) { avisar(`Tiene que quedar entre ${hora(s[i - 1].start, true)} y ${hora(s[i].end, true)}.`); return this.refrescar(); }
      cambiar((l, k) => { l[k].start = t; }); que.t = t; this.refrescar();
    } });
    const campo = h('label', { class: 'campo' }, 'Empieza en', inicio);
    const partir = h('button', { onclick: () => {
      const t = Math.round(r.t * 1000) / 1000, s = secciones(), i = s.findLastIndex(x => x.start <= t);
      if (t < s[i].start + 0.2 || t > s[i].end - 0.2) return avisar('Poné la aguja adentro de una sección, lejos del borde.');
      ed.cambiar(e => { e.secciones = s.map(({ start, type }) => ({ start, type })).toSpliced(i + 1, 0, { start: t, type: s[i].type }); });
      elegir({ tipo: 'seccion', t });
    } }, 'Partir donde está la aguja');
    const unir = h('button', { onclick: () => { const i = cual(), t = secciones()[i - 1].start; cambiar(l => { l.splice(i, 1); }); elegir({ tipo: 'seccion', t }); } }, 'Unir con la anterior');
    const volver = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { e.secciones = null; }) }, 'Volver a las secciones automáticas');
    this.refrescar = () => {
      const s = secciones(), i = cual();
      titulo.textContent = `${NOMBRES[s[i].type]}, de ${hora(s[i].start)} a ${hora(s[i].end)}`;
      for (const b of tipos.children) b.setAttribute('aria-pressed', b.dataset.tipo === s[i].type);
      campo.hidden = unir.hidden = i === 0;
      if (document.activeElement !== inicio) inicio.value = hora(s[i].start, true);
      volver.hidden = !ed.e.secciones;
    };
    return [h('section', {}, titulo, h('p', { class: 'nota' }, 'También podés arrastrar los bordes en la línea de tiempo. Con Alt no se pegan al pulso.'), tipos, campo, h('div', { class: 'fila' }, partir, unir), volver)];
  }

  // ---------- una nota ----------
  nota(id) {
    const { ed, c, estado, escenario, elegir, repetir } = this.x;
    const buscar = (e = ed.e) => e.notas.find(n => n.id === id);
    if (!buscar()) return null;
    const cambiar = (clave, v, junto) => ed.cambiar(e => { buscar(e)[clave] = v; }, junto && clave + id);
    const tiempo = (clave, texto) => {
      const x = h('input', { type: 'text', onchange: () => {
        const t = segundos(x.value), n = buscar();
        if (t === null || t > c().duration || (clave === 'desde' ? t >= n.hasta : t <= n.desde)) { avisar('Ese tiempo no sirve: tiene que empezar antes de terminar.'); return this.refrescar(); }
        cambiar(clave, t);
      } });
      return [x, h('label', { class: 'campo' }, texto, x)];
    };
    const [desde, cDesde] = tiempo('desde', 'Desde'), [hasta, cHasta] = tiempo('hasta', 'Hasta');
    const sonido = h('select', { onchange: () => cambiar('parte', sonido.value === '' ? null : Number(sonido.value)) }, opciones([['', 'Otro, o no sé'], ...c().pistas.map((p, i) => [String(i), nombreParte(p)])]));
    const texto = h('textarea', { rows: '4', maxlength: '2000', placeholder: 'Por ejemplo: es un láser que sube. Haría una línea violeta que trepa por los costados y explota en blanco.', oninput: () => cambiar('texto', texto.value, true) });
    const mostrar = h('input', { type: 'checkbox', onchange: () => cambiar('mostrar', mostrar.checked) });
    const cMostrar = h('label', { class: 'fila' }, mostrar, 'Mostrar el dibujo en el show');
    const efecto = h('select', { onchange: () => guardar() }, opciones(Object.entries(EFECTOS)));

    let pintando = false, color = c().pistas[3].color;
    const pintura = () => estado.layout.tiras.map((t, i) => desempacar(buscar()?.dibujo?.tiras[i], t.uv.length));
    const guardar = () => { if (escenario.pintura) cambiar('dibujo', { efecto: efecto.value, tiras: escenario.pintura.map(empacar) }); else if (buscar().dibujo) cambiar('dibujo', { ...buscar().dibujo, efecto: efecto.value }); };
    const otro = h('input', { type: 'color', value: color, 'aria-label': 'Otro color', oninput: () => usar(otro.value) });
    const pinceles = h('div', { class: 'muestras' });
    const usar = v => { color = escenario.color = v; for (const b of pinceles.children) b.setAttribute('aria-pressed', b.dataset.color === v); };
    const herramientas = h('div', { class: 'herramientas', hidden: true }, h('p', { class: 'nota' }, 'Pasá el mouse apretado sobre los LEDs, alrededor de las pantallas.'), pinceles,
      h('div', { class: 'fila' }, h('label', { class: 'fila' }, 'Otro color', otro), h('button', { onclick: () => { escenario.dibujarEn(pintura().map(t => t.fill('')), guardar); guardar(); } }, 'Vaciar')));
    const bDibujar = h('button', { onclick: () => {
      pintando = !pintando; herramientas.hidden = !pintando;
      bDibujar.textContent = pintando ? 'Terminar el dibujo' : buscar().dibujo ? 'Cambiar el dibujo' : 'Dibujar en las pantallas';
      bDibujar.setAttribute('aria-pressed', pintando);
      escenario.dibujarEn(pintando ? pintura() : null, guardar);
      if (!pintando) return;
      pinceles.replaceChildren(...[...new Set([...c().pistas.map(p => p.color), '#ffffff'])].map(v => h('button', { class: 'redondo', 'data-color': v, style: `background:${v}`, 'aria-label': 'Color ' + v, onclick: () => usar(v) })),
        h('button', { class: 'redondo borrador', 'data-color': '', 'aria-label': 'Borrador', title: 'Borrador', onclick: () => usar('') }));
      usar(color);
    } }, buscar().dibujo ? 'Cambiar el dibujo' : 'Dibujar en las pantallas');
    this.refrescar = () => {
      const n = buscar(), activo = document.activeElement;
      if (!n) return elegir({ tipo: 'cancion' });
      if (activo !== desde) desde.value = hora(n.desde, true);
      if (activo !== hasta) hasta.value = hora(n.hasta, true);
      sonido.value = n.parte === null ? '' : String(n.parte);
      if (texto.value !== n.texto) texto.value = n.texto;
      mostrar.checked = n.mostrar; cMostrar.hidden = !n.dibujo;
      if (n.dibujo) efecto.value = n.dibujo.efecto;
      if (pintando && JSON.stringify(escenario.pintura.map(empacar)) !== JSON.stringify(n.dibujo?.tiras || pintura().map(empacar))) escenario.dibujarEn(pintura(), guardar);
    };
    return [h('section', {}, h('h3', {}, 'Nota'), h('div', { class: 'fila pareja' }, cDesde, cHasta),
      h('button', { onclick: () => { const n = buscar(); repetir({ start: n.desde, end: n.hasta, nombre: 'la nota' }); } }, 'Escuchar en repetición'),
      h('label', { class: 'campo' }, '¿Qué sonido es?', sonido), h('label', { class: 'campo' }, '¿Cómo lo animarías?', texto)),
    h('section', {}, h('h3', {}, 'Dibujo'), bDibujar, herramientas, h('label', { class: 'campo' }, 'Movimiento', efecto), cMostrar),
    h('section', {}, h('button', { class: 'plano', onclick: () => ed.cambiar(e => { e.notas = e.notas.filter(n => n.id !== id); }) }, 'Borrar la nota'))];
  }
}
