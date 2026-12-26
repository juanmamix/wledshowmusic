// Panel lateral: muestra lo que se está editando (la canción, un sonido, una sección o una nota).
import { api } from './conexion.js';
import { CLASES } from './correcciones.js';
import { desempacar, empacar } from './dibujo.js';
import { NOMBRES, nombreParte, orden } from './linea.js';
import { alTaller } from './taller.js';
import { avisar, h, hora, segundos } from './util.js';

const PRINCIPALES = [['#8a2be2', 'Violeta'], ['#1f4bff', 'Azul'], ['#00b4ff', 'Celeste'], ['#e01cc8', 'Magenta'], ['#ff1a2e', 'Rojo'], ['#ff5a0a', 'Naranja'], ['#00d060', 'Verde'], ['#ffffff', 'Blanco']];
const EFECTOS = { fijo: 'Quieto', crece: 'Crece desde abajo', gira: 'Gira', parpadea: 'Parpadea' };
const opciones = (lista, elegido) => lista.map(([v, n]) => h('option', { value: v, selected: v === elegido }, n));
const muestra = c => h('i', { class: 'muestra', style: `background:${c}` });

/** x: {ed, c(), estado, r, escenario, elegir(que), elegido(), secciones(), repetir(tramo), corregir(parte|null), corrigiendo(), solo: {parte, oye, estado, poner(parte|null), oir(que)}, analisis: {estado, rehacer(), alternar()}} */
export class Panel {
  constructor(x) { this.x = x; this.nodo = h('aside', { class: 'panel', 'aria-label': 'Edición' }); }
  mostrar() {
    const { x } = this, que = x.elegido();
    x.escenario.dibujarEn(null);
    this.refrescar = () => {};
    const vista = { cancion: () => this.cancion(), parte: () => this.parte(que.parte), seccion: () => this.seccion(que), nota: () => this.nota(que.id), bloques: () => this.deEditor(x.editor.panelBloques()), pista: () => this.deEditor(x.editor.panelPista(que.id)) }[que.tipo]();
    if (!vista) return x.elegir({ tipo: 'cancion' });
    this.nodo.replaceChildren(...(que.tipo === 'cancion' ? [] : [h('button', { class: 'plano volver', onclick: () => x.elegir({ tipo: 'cancion' }) }, '‹ Toda la canción')]), ...vista);
    this.nodo.scrollTop = 0;
    this.refrescar();
  }

  deEditor({ nodos, refrescar }) { this.refrescar = refrescar; return nodos; }

  /** Lo editado de cada sonido en el show que se está usando: cada uno guarda lo suyo. */
  partes(e = this.x.ed.e) { return e.show === 'nuevo' ? e.partes_nuevo : e.partes; }

  /** Herramientas para dibujar sobre los LEDs. leer() da el dibujo guardado o nada; guardar(d) recibe {efecto, tiras}. */
  dibujo({ color, leer, guardar }) {
    const { c, estado, escenario } = this.x;
    let pintando = false;
    const efecto = h('select', { onchange: () => { if (escenario.pintura || leer()) guardar({ efecto: efecto.value, tiras: escenario.pintura?.map(empacar) || leer().tiras }); } }, opciones(Object.entries(EFECTOS)));
    const pintura = () => estado.layout.tiras.map((t, i) => desempacar(leer()?.tiras[i], t.uv.length));
    const alPintar = () => guardar({ efecto: efecto.value, tiras: escenario.pintura.map(empacar) });
    const otro = h('input', { type: 'color', value: color, 'aria-label': 'Otro color', oninput: () => usar(otro.value) });
    const pinceles = h('div', { class: 'muestras' });
    const usar = v => { color = escenario.color = v; for (const b of pinceles.children) b.setAttribute('aria-pressed', b.dataset.color === v); };
    const herramientas = h('div', { class: 'herramientas', hidden: true }, h('p', { class: 'nota' }, 'Pasá el mouse apretado sobre los LEDs, alrededor de las pantallas.'), pinceles,
      h('div', { class: 'fila' }, h('label', { class: 'fila' }, 'Otro color', otro), h('button', { onclick: () => { escenario.dibujarEn(pintura().map(t => t.fill('')), alPintar); alPintar(); } }, 'Vaciar')));
    const boton = h('button', { onclick: () => {
      pintando = !pintando; herramientas.hidden = !pintando;
      escenario.dibujarEn(pintando ? pintura() : null, alPintar);
      refrescar();
      if (!pintando) return;
      pinceles.replaceChildren(...[...new Set([...c().pistas.map(p => p.color), '#ffffff'])].map(v => h('button', { class: 'redondo', 'data-color': v, style: `background:${v}`, 'aria-label': 'Color ' + v, onclick: () => usar(v) })),
        h('button', { class: 'redondo borrador', 'data-color': '', 'aria-label': 'Borrador', title: 'Borrador', onclick: () => usar('') }));
      usar(color);
    } });
    const refrescar = () => {
      const d = leer();
      boton.textContent = pintando ? 'Terminar el dibujo' : d ? 'Cambiar el dibujo' : 'Dibujar en las pantallas';
      boton.setAttribute('aria-pressed', pintando);
      if (d) efecto.value = d.efecto;
      if (pintando && JSON.stringify(escenario.pintura.map(empacar)) !== JSON.stringify(pintura().map(empacar))) escenario.dibujarEn(pintura(), alPintar);
    };
    return { nodos: [boton, herramientas, h('label', { class: 'campo' }, 'Movimiento', efecto)], refrescar };
  }

  // ---------- la canción ----------
  cancion() {
    const { ed, c } = this.x;
    const principal = h('input', { type: 'color', 'aria-label': 'Color principal', value: ed.e.paleta?.principal || '#8a2be2', oninput: () => pintar(principal.value) });
    const rapidos = h('div', { class: 'muestras' }, PRINCIPALES.map(([v, n]) => h('button', { class: 'redondo', style: `background:${v}`, title: n, 'aria-label': n, onclick: () => { principal.value = v; pintar(v); } })));
    const sugeridas = h('div', { class: 'opciones' }), sonidos = h('div', { class: 'opciones' }), notas = h('div', { class: 'opciones' });
    const originales = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { e.paleta = null; sinColores(e); }) }, 'Volver a los colores de antes');
    const repartir = h('button', { class: 'plano', title: 'Vuelve a elegir qué sonido lleva cada letra según las secciones de ahora', onclick: async () => {
      try {
        const { reparto } = await api(`songs/${ed.id}/reparto`), antes = JSON.stringify(ed.e.reparto_manual);
        ed.cambiar(e => { e.reparto_manual = reparto; });
        avisar(JSON.stringify(reparto) === antes ? 'El reparto ya era ese.' : 'Listo. Si no te gusta, deshacelo con Ctrl+Z.');
      } catch (e) { avisar(e.message); }
    } }, 'Repartir de nuevo los sonidos');
    const { analisis } = this.x;
    const cual = h('p', { class: 'nota' }), trabajando = h('div', { class: 'fila suave', role: 'status' }, h('span', { class: 'girando' }), h('span'));
    const bAnalisis = h('button', { onclick: () => c().otro ? analisis.alternar() : analisis.rehacer() });
    const cAnalisis = h('section', {}, h('h3', {}, 'Análisis'), cual, bAnalisis, trabajando);
    const corrido = h('span', { class: 'suave' });
    const medio = h('input', { type: 'checkbox', onchange: () => ed.cambiar(e => { e.medio_tiempo = medio.checked; }) });
    // una paleta nueva manda sobre los colores puestos a mano; se puede deshacer
    const sinColores = e => { for (const p of [...Object.values(e.partes), ...Object.values(e.partes_nuevo)]) delete p.color; };
    const shows = Object.entries({ clasico: 'Clásico', nuevo: 'Nuevo' }).map(([v, n]) => h('button', { 'data-show': v, onclick: () => ed.cambiar(e => { e.show = v; }) }, n));
    const cShow = h('p', { class: 'nota' });
    const armar = cambio => ed.cambiar(e => { Object.assign(e.armado, cambio); });
    const estilos = Object.entries(this.x.estado.estilos).map(([v, x]) => h('button', { class: 'opcion', 'data-estilo': v, onclick: () => armar({ estilo: v, semilla: 1 }) },
      h('span', { class: 'crece' }, h('b', {}, x.nombre), h('br'), h('span', { class: 'suave' }, x.descripcion))));
    const energias = Object.entries({ suave: 'Suave', normal: 'Normal', fuerte: 'Fuerte' }).map(([v, n]) => h('button', { 'data-energia': v, onclick: () => armar({ energia: v }) }, n));
    const version = h('span', { class: 'suave' });
    const { comparar, editor } = this.x;
    const bComparar = h('button', { onclick: () => comparar.otra ? comparar.cambiar() : comparar.guardar() }), bOlvidar = h('button', { class: 'plano', onclick: () => comparar.olvidar() }, 'Terminar'), cComparar = h('p', { class: 'nota' });
    const sacar = editor.volver(), cBloques = h('section', {}, h('h3', {}, 'Bloques'), h('p', { class: 'nota' }, 'Elegí un bloque para cambiarlo. Arrastralo para moverlo, o de una punta para estirarlo. Con Mayús elegís varios; arrastrando en un hueco, también. Con Alt no se pega al pulso.'), sacar.nodo);
    const midiendo = h('div', { class: 'fila suave', role: 'status' }, h('span', { class: 'girando' }), h('span'));
    const cEstilo = h('section', {}, h('h3', {}, 'Estilo'), h('div', { class: 'opciones' }, estilos),
      h('div', { class: 'fila pareja', role: 'group', 'aria-label': 'Cuánta energía' }, energias),
      h('div', { class: 'fila' }, h('button', { title: 'Reparte otros efectos con el mismo estilo. Lo que elegiste a mano se queda. Ctrl+Z vuelve a la de antes.', onclick: () => armar({ semilla: ed.e.armado.semilla % 999 + 1 }) }, 'Otra versión'), version), h('div', { class: 'fila' }, bComparar, bOlvidar), cComparar);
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
      for (const b of shows) b.setAttribute('aria-pressed', b.dataset.show === ed.e.show);
      cShow.textContent = ed.e.show === 'nuevo' ? 'Manda la batería y la melodía acompaña; lo más fuerte se guarda para el drop. Lo que editaste en el clásico queda guardado.'
        : 'Las figuras de siempre. El nuevo trae 28 efectos y guarda lo suyo aparte: podés ir y volver.';
      cEstilo.hidden = ed.e.show !== 'nuevo';
      for (const b of estilos) b.setAttribute('aria-pressed', b.dataset.estilo === ed.e.armado.estilo);
      for (const b of energias) b.setAttribute('aria-pressed', b.dataset.energia === ed.e.armado.energia);
      version.textContent = `Versión ${ed.e.armado.semilla}`;
      cBloques.hidden = !this.x.editando(); sacar.refrescar();
      bComparar.textContent = !comparar.otra ? 'Comparar dos versiones' : `Ver la ${comparar.letra === 'A' ? 'B' : 'A'}`; bOlvidar.hidden = cComparar.hidden = !comparar.otra;
      cComparar.textContent = `Estás en la ${comparar.letra}. Lo que cambies queda en esta; la otra espera como estaba.`;
      const { ritmo } = this.x;
      midiendo.hidden = !ritmo.estado; midiendo.lastChild.textContent = ritmo.estado;
      originales.hidden = !ed.e.paleta && !Object.values(this.partes()).some(p => p.color);
      if (!sonidos.contains(document.activeElement) || sonidos.childElementCount === 0) sonidos.replaceChildren(...orden(d.pistas).map(i => [i, d.pistas[i]]).map(([i, p]) => h('button', { class: 'opcion', onclick: () => this.x.elegir({ tipo: 'parte', parte: i }) },
        muestra(p.encendida ? p.color : '#4a4e57'), h('span', { class: 'crece' }, nombreParte(p)), h('span', { class: 'suave' }, p.encendida ? `${p.efecto ? estado.efectos.lista[p.efecto]?.nombre ?? 'Efecto' : estado.figuras[p.figura]}, ${estado.donde[p.donde]}` : 'Apagado'))));
      const nuevo = d.motor > 1;
      cAnalisis.hidden = nuevo && !d.otro;
      cual.textContent = d.otro ? (nuevo ? 'Estás usando el análisis nuevo.' : 'Estás usando el análisis anterior.') + ' Cada uno guarda sus letras, sus colores por sonido y su compás.'
        : 'Hay un motor nuevo: los sonidos ya no cambian por un instante y sigue mejor el pulso. Se conserva lo que corregiste, y podés volver al análisis de ahora.';
      bAnalisis.textContent = !d.otro ? 'Volver a analizar' : nuevo ? 'Usar el análisis anterior' : 'Usar el análisis nuevo';
      bAnalisis.disabled = !!analisis.estado; trabajando.hidden = !analisis.estado; trabajando.lastChild.textContent = analisis.estado;
      corrido.textContent = ed.e.compas ? `Corrido ${ed.e.compas} de 4` : 'Como lo detectó';
      medio.checked = ed.e.medio_tiempo ?? d.medio_tiempo;
      notas.replaceChildren(...ed.e.notas.toSorted((a, b) => a.desde - b.desde).map(n => h('button', { class: 'opcion', onclick: () => this.x.elegir({ tipo: 'nota', id: n.id }) },
        h('span', { class: 'suave' }, hora(n.desde)), h('span', { class: 'crece corta' }, n.texto || 'Sin texto'), n.dibujo && h('span', { class: 'suave' }, 'con dibujo'))));
    };
    return [
      cBloques,
      h('section', {}, h('h3', {}, 'Show'), h('div', { class: 'fila pareja', role: 'group', 'aria-label': 'Qué show se usa' }, shows), cShow, midiendo),
      cEstilo,
      h('section', {}, h('h3', {}, 'Color principal'), h('div', { class: 'fila' }, principal, rapidos), sugeridas, originales),
      h('section', {}, h('h3', {}, 'Sonidos'), sonidos, repartir),
      h('section', {}, h('h3', {}, 'Notas'), h('p', { class: 'nota' }, 'Arrastrá en la fila Notas, abajo de todo, para marcar un pedazo y contar o dibujar cómo lo animarías.'), notas),
      h('section', {}, h('h3', {}, 'Compás'), h('p', { class: 'nota' }, 'Si el bombo y el redoble del drop caen corridos, movelo hasta que coincidan.'),
        h('div', { class: 'fila' }, h('button', { onclick: () => ed.cambiar(e => { e.compas = (e.compas + 1) % 4; }) }, 'Mover un pulso'), corrido),
        h('label', { class: 'fila' }, medio, 'Medio tiempo, como en dubstep')),
      cAnalisis,
    ];
  }

  // ---------- un sonido ----------
  parte(i) {
    const { ed, c, estado, escenario, corregir, corrigiendo } = this.x, k = String(i), clase = CLASES[i];
    const partes = e => this.partes(e), nuevo = ed.e.show === 'nuevo';
    const cambiar = (clave, v, junto) => ed.cambiar(e => { (partes(e)[k] ||= {})[clave] = v; }, junto && clave + k);
    const { solo } = this.x;
    const bSolo = h('button', { title: 'Tecla S', onclick: () => solo.poner(solo.parte === null ? i : null) }, 'Solo');
    const oye = h('select', { 'aria-label': 'Qué se oye', onchange: () => solo.oir(oye.value) }), cOye = h('label', { class: 'fila', style: 'flex-wrap:nowrap; white-space:nowrap; min-width:0' }, 'Se oye', oye);
    const separando = h('div', { class: 'fila suave', role: 'status' }, h('span', { class: 'girando' }), h('span'));
    const encendida = h('input', { type: 'checkbox', onchange: () => cambiar('encendida', encendida.checked) });
    const color = h('input', { type: 'color', 'aria-label': 'Color', oninput: () => cambiar('color', color.value, true) });
    const paleta = h('button', { class: 'plano', onclick: () => cambiar('color', null) }, 'Usar el de la paleta');
    const figura = h('select', { onchange: () => cambiar('figura', figura.value) }, opciones(Object.entries(estado.figuras)));
    const { lista, grupos, tamanos } = estado.efectos;
    const grupo = (n, cuales) => cuales.length && h('optgroup', { label: n }, opciones(cuales.map(([v, x]) => [v, x.nombre]))), efectos = Object.entries(lista);
    const efecto = h('select', { class: 'crece', 'aria-label': 'Efecto', onchange: () => cambiar('efecto', efecto.value) }, [grupo('Míos', efectos.filter(([, x]) => x.propio)),
      ...Object.entries(grupos).map(([g, n]) => grupo(n, efectos.filter(([, x]) => !x.propio && x.grupo === g)))].filter(Boolean));
    const bTaller = h('button', { title: 'Verlo en repetición, copiarlo y cambiarlo', onclick: () => alTaller(efecto.value, { song: ed.id, parte: i }) }, 'Taller');
    const tamano = h('div', { class: 'fila pareja', role: 'group', 'aria-label': 'Tamaño' }, Object.entries(tamanos).map(([v, n]) => h('button', { 'data-v': v, onclick: () => cambiar('tamano', v) }, n)));
    const cColor = h('div', { class: 'fila' }, h('label', { class: 'fila' }, 'Color', color), paleta);
    const dibujo = this.dibujo({ color: c().pistas[i].color, leer: () => nuevo ? null : ed.e.partes[k]?.dibujo, guardar: d => cambiar('dibujo', d) });
    const cDibujo = h('div', { class: 'herramientas' }, dibujo.nodos);
    const bCorregir = h('button', { onclick: () => corregir(corrigiendo() ? null : i) });
    const ayuda = h('p', { class: 'nota' }, clase ? 'En la fila marcada: un clic agrega un golpe o saca el que ya está; arrastrarlo lo mueve. Se pegan al cuarto de pulso, salvo con Alt.'
      : 'En la fila marcada, arrastrá en un hueco para que ahí suene este sonido, o sobre un tramo para borrarlo.');
    const perdidas = h('p', { class: 'nota' });
    const detectado = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { if (clase) delete e.golpes[clase]; else e.sonidos = []; }) }, clase ? 'Volver a los golpes detectados' : 'Volver a lo detectado en todos los sonidos');
    const donde = h('select', { onchange: () => cambiar('donde', donde.value) }, opciones(Object.entries(estado.donde)));
    const cDonde = h('label', { class: 'campo' }, 'Dónde', donde);
    const intensidad = h('input', { type: 'range', min: '0', max: '150', step: '5', oninput: () => { cambiar('intensidad', intensidad.value / 100, true); cuanto.textContent = intensidad.value + ' %'; } }), cuanto = h('output');
    const volver = h('button', { class: 'plano', onclick: () => ed.cambiar(e => { delete partes(e)[k]; }) }, 'Volver a lo automático');
    const mios = this.x.editor.volver(k), cMios = h('p', { class: 'nota' }, 'Tus bloques trabados no cambian con lo de arriba.');
    this.refrescar = () => {
      if ((ed.e.show === 'nuevo') !== nuevo) return this.mostrar(); // se deshizo el cambio de show
      const p = c().pistas[i], e = partes(ed.e)[k] || {}, activo = document.activeElement;
      bSolo.setAttribute('aria-pressed', solo.parte === i); cOye.hidden = solo.parte !== i;
      if (activo !== oye) oye.replaceChildren(...opciones(solo.opciones(i), solo.oye));
      separando.hidden = !solo.estado || solo.parte !== i; separando.lastChild.textContent = solo.estado;
      encendida.checked = e.encendida ?? p.encendida;
      if (activo !== color) color.value = e.color || p.color;
      if (nuevo) {
        efecto.value = lista[e.efecto] ? e.efecto : p.efecto;
        for (const b of tamano.children) b.setAttribute('aria-pressed', b.dataset.v === (e.tamano || p.tamano));
      } else figura.value = e.figura || p.figura;
      donde.value = e.donde || p.donde;
      const propio = !nuevo && figura.value === 'dibujo';
      if (!propio && !cDibujo.hidden && escenario.pintura) return this.mostrar(); // cambió la figura mientras dibujaba
      cDibujo.hidden = !propio; cColor.hidden = cDonde.hidden = propio;
      dibujo.refrescar();
      bCorregir.textContent = corrigiendo() ? 'Terminar de corregir' : clase ? 'Corregir golpes' : 'Corregir dónde suena';
      bCorregir.setAttribute('aria-pressed', corrigiendo()); ayuda.hidden = !corrigiendo();
      perdidas.hidden = !p.perdidas; perdidas.textContent = p.perdidas === 1 ? 'Una corrección ya no encuentra su golpe y no se usa.' : `${p.perdidas} correcciones ya no encuentran su golpe y no se usan.`;
      detectado.hidden = clase ? !ed.e.golpes[clase] : !ed.e.sonidos.length;
      if (activo !== intensidad || ed.estado === 'guardado') intensidad.value = Math.round((e.intensidad ?? 1) * 100);
      cuanto.textContent = intensidad.value + ' %';
      paleta.hidden = !e.color; paleta.textContent = ed.e.paleta ? 'Usar el de la paleta' : 'Usar el original';
      volver.hidden = !Object.keys(e).length; mios.refrescar(); mios.nodo.hidden ||= !nuevo; cMios.hidden = mios.nodo.hidden;
    };
    return [h('section', {}, h('h3', {}, nombreParte(c().pistas[i])),
      h('div', { class: 'fila', style: 'flex-wrap:nowrap' }, bSolo, cOye), separando,
      h('label', { class: 'fila' }, encendida, 'Encendido'),
      cColor,
      nuevo ? h('div', { class: 'campo' }, 'Efecto', h('div', { class: 'fila', style: 'flex-wrap:nowrap' }, efecto, bTaller)) : h('label', { class: 'campo' }, 'Figura', figura), nuevo && h('div', { class: 'campo' }, 'Tamaño', tamano), cDibujo, cDonde,
      h('label', { class: 'campo' }, h('span', { class: 'fila' }, 'Intensidad', cuanto), intensidad), volver, cMios, mios.nodo),
    h('section', {}, h('h3', {}, clase ? 'Golpes' : 'Dónde suena'), bCorregir, ayuda, perdidas, detectado)];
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
    const { ed, c, elegir, repetir } = this.x;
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
    const sonido = h('select', { onchange: () => cambiar('parte', sonido.value === '' ? null : Number(sonido.value)) }, opciones([['', 'Otro, o no sé'], ...orden(c().pistas, buscar().parte).map(i => [String(i), nombreParte(c().pistas[i])])]));
    const texto = h('textarea', { rows: '4', maxlength: '2000', placeholder: 'Por ejemplo: es un láser que sube. Haría una línea violeta que trepa por los costados y explota en blanco.', oninput: () => cambiar('texto', texto.value, true) });
    const mostrar = h('input', { type: 'checkbox', onchange: () => cambiar('mostrar', mostrar.checked) });
    const cMostrar = h('label', { class: 'fila' }, mostrar, 'Mostrar el dibujo en el show');
    const dibujo = this.dibujo({ color: c().pistas[3].color, leer: () => buscar()?.dibujo, guardar: d => cambiar('dibujo', d) });
    this.refrescar = () => {
      const n = buscar(), activo = document.activeElement;
      if (!n) return elegir({ tipo: 'cancion' });
      if (activo !== desde) desde.value = hora(n.desde, true);
      if (activo !== hasta) hasta.value = hora(n.hasta, true);
      sonido.value = n.parte === null ? '' : String(n.parte);
      if (texto.value !== n.texto) texto.value = n.texto;
      mostrar.checked = n.mostrar; cMostrar.hidden = !n.dibujo;
      dibujo.refrescar();
    };
    return [h('section', {}, h('h3', {}, 'Nota'), h('div', { class: 'fila pareja' }, cDesde, cHasta),
      h('button', { onclick: () => { const n = buscar(); repetir({ start: n.desde, end: n.hasta, nombre: 'la nota' }); } }, 'Escuchar en repetición'),
      h('label', { class: 'campo' }, '¿Qué sonido es?', sonido), h('label', { class: 'campo' }, '¿Cómo lo animarías?', texto)),
    h('section', {}, h('h3', {}, 'Dibujo'), ...dibujo.nodos, cMostrar),
    h('section', {}, h('button', { class: 'plano', onclick: () => ed.cambiar(e => { e.notas = e.notas.filter(n => n.id !== id); }) }, 'Borrar la nota'))];
  }
}
