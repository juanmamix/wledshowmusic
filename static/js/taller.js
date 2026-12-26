// Taller de efectos: elegir uno, copiarlo y cambiarlo mirando las luces mientras un sonido de una canción se repite.
import { api, canal } from './conexion.js';
import { CLASES } from './correcciones.js';
import { desempacar, empacar } from './dibujo.js';
import { Edicion } from './edicion.js';
import { Escenario } from './lienzo.js';
import { nombreParte, orden } from './linea.js';
import { reproductor as r } from './reproductor.js';
import { avisar, h } from './util.js';

const guardado = (k, d) => Number(localStorage.getItem(k) ?? d);
const opciones = (lista, elegido) => lista.map(([v, n]) => h('option', { value: String(v), selected: v === elegido }, n));
const PULSOS = [[0, 'Todo lo que dure el sonido'], [0.25, '¼ de pulso'], [0.5, '½ pulso'], [0.75, '¾ de pulso'], [1, '1 pulso'], [1.5, '1 pulso y medio'], [2, '2 pulsos'], [4, '1 compás'], [8, '2 compases'], [16, '4 compases'], [32, '8 compases']];
const ESPERA = [[0, 'Nada'], [0.25, '¼ de pulso'], [0.5, '½ pulso'], [0.75, '¾ de pulso'], [1, '1 pulso'], [2, '2 pulsos'], [4, '1 compás']];
const SUAVE = [[0, 'Pegado al sonido'], [0.25, 'Apenas suave'], [0.5, 'Suave'], [0.75, 'Muy suave'], [1, 'Lento']];
const EXPLICA = { llega: 'Viaja antes y termina justo en el golpe', alterna: 'Una vez para cada lado', apaga: 'Se va apagando al final', apura: 'Va cada vez más rápido hacia el final' };
/** Qué controles hacen algo con esa forma y ese movimiento. Los demás no se muestran. */
const sirve = (c, golpe) => {
  const suelta = c.forma === 'chispas' || c.forma === 'bruma' || c.forma === 'velas', onda = c.forma === 'onda', viaja = !suelta && !onda && ['avanza', 'vaiven', 'crece'].includes(c.mov);
  return { forma: true, mov: !suelta && !onda, desde: !suelta, lados: !['bruma', 'velas'].includes(c.forma), curva: viaja, viaje: viaja || c.apaga, borde: !suelta && !onda, estela: viaja, ancho: !['bruma', 'velas'].includes(c.forma),
    retraso: !suelta, pulsos: true, fuerza: true, color: true, alterna: !suelta, apaga: true, llega: (golpe && c.pulsos > 0) || c.llega, apura: (!golpe && c.pulsos > 0 && !suelta) || c.apura };
};
const memoria = { leer() { try { return JSON.parse(localStorage.getItem('taller')) || {}; } catch { return {}; } }, poner(x) { localStorage.setItem('taller', JSON.stringify({ ...this.leer(), ...x })); } };
/** Abre el taller con esa canción y ese sonido ya puestos. */
export function alTaller(efecto, x) { memoria.poner({ lugar: 0, donde: null, tamano: null, ...x }); location.hash = '#/efectos/' + efecto; }
export const recordar = song => { if (memoria.leer().song !== song) memoria.poner({ song, parte: 0, lugar: 0, donde: null, tamano: null }); };

export async function taller(id, estado) {
  const [cat, { songs }] = await Promise.all([api('efectos'), api('state')]);
  const clave = crypto.randomUUID(), antes = memoria.leer();
  const con = { song: null, parte: 0, lugar: 0, donde: null, tamano: null, ...antes }; // con qué se prueba
  if (!songs.some(s => s.id === con.song)) Object.assign(con, { song: songs[0]?.id ?? null, parte: 0, lugar: 0, donde: null, tamano: null });
  let lista = cat.lista, actual = lista[id] ? id : null, ed = null, capa = 0, prueba = null, vivo = true, pintando = false, abierto = null, borrando = false;
  const lienzo = h('canvas', { role: 'img', 'aria-label': 'Vista previa del efecto en las pantallas' }), escenario = new Escenario(lienzo);
  const propio = () => !!lista[actual]?.propio, efecto = () => ed ? ed.e : lista[actual];
  const golpe = () => con.parte in CLASES;
  const cancion = () => songs.find(s => s.id === con.song);
  const sonido = i => { const p = prueba?.sonidos.find(x => x.parte === i); return p ? nombreParte(p) : 'un sonido'; };

  // ---------- probar: el servidor dibuja, acá solo se repite el audio ----------
  let enviando = false, pendiente = false;
  async function probar() {
    pendiente = true;
    if (enviando || !con.song) return;
    enviando = true;
    while (pendiente && vivo) {
      pendiente = false;
      const pedido = { clave, ...con, receta: efecto().receta };
      try { const d = await api('prueba', pedido); if (vivo && !pendiente) recibir(d, pedido.song); }
      catch (e) { if (vivo && !e.red && !pendiente) avisar(e.message); }
    }
    enviando = false;
  }
  function recibir(d, song) {
    const otro = !prueba || prueba.desde !== d.desde || prueba.hasta !== d.hasta || r.song !== song;
    prueba = d;
    const pista = oyeSolo && d.pistas_audio.includes(pistaDe(con.parte)) ? pistaDe(con.parte) : null, sonando = r.sonando || arrancar, t = d.desde + (sonando ? 0 : 0.12); // quieto, que se vea algo
    if (r.song !== song) { r.cargar(song, t, false, pista, 'taller:' + clave); r.audio.playbackRate = velocidad; if (sonando) r.tocar(); }
    else { r.oir(pista); if (otro) r.ir(t); if (arrancar) r.tocar(); }
    arrancar = false;
    pintarPrueba(); refrescar();
  }
  let arrancar = false, oyeSolo = false, velocidad = 1;
  const pistaDe = i => prueba?.sonidos.find(x => x.parte === i)?.pista;
  function probarCon(x) { Object.assign(con, x); memoria.poner(con); probar(); }

  // ---------- la lista ----------
  const columna = h('nav', { class: 'lista-efectos', 'aria-label': 'Efectos' });
  function pintarLista() {
    const fila = ([k, e]) => h('button', { class: 'opcion', 'aria-pressed': String(k === actual), onclick: () => { arrancar = true; elegir(k); } }, h('span', { class: 'crece corta' }, k === actual ? efecto().nombre : e.nombre));
    const grupo = (titulo, cuales, nota) => (cuales.length || nota) && h('section', {}, h('h3', {}, titulo), h('div', { class: 'opciones' }, cuales.map(fila)), !cuales.length && h('p', { class: 'nota' }, nota));
    const todos = Object.entries(lista), arriba = columna.scrollTop;
    columna.replaceChildren(h('button', { class: 'principal', onclick: () => crear({ nombre: 'Efecto nuevo', grupo: 'golpes', receta: { capas: [{ forma: 'horizontal', mov: 'crece', desde: 'medio', ancho: 0.6, viaje: 0.35, curva: 'frena', apaga: true }] } }) }, 'Efecto nuevo'),
      ...[grupo('Míos', todos.filter(([, e]) => e.propio), 'Todavía no hay ninguno. Empezá uno nuevo o copiá uno de los de abajo.'),
        ...Object.entries(cat.grupos).map(([g, n]) => grupo(n, todos.filter(([, e]) => !e.propio && e.grupo === g)))].filter(Boolean));
    columna.scrollTop = arriba;
  }
  function elegir(k) {
    dejarDeDibujar();
    actual = k; capa = 0; abierto = null; borrando = false; ed = null;
    history.replaceState(null, '', '#/efectos/' + k);
    if (propio()) {
      const { nombre, grupo, receta } = lista[k];
      const mio = ed = new Edicion(k, { nombre, grupo, receta }, async e => { await api('efectos/' + k, e); return e; });
      mio.addEventListener('cambio', () => { if (ed !== mio) return; capa = Math.min(capa, mio.e.receta.capas.length - 1); probar(); refrescar(); pintarLista(); });
      mio.addEventListener('guardado', () => { Object.assign(lista[k] || {}, mio.e); });
      mio.addEventListener('estado', () => { if (ed === mio) pintarGuardado(); });
    }
    pintarLista(); mostrar(); pintarGuardado(); probar();
  }
  async function crear(e) {
    try {
      const { id: nuevo } = await api('efectos', e);
      lista = (await api('efectos')).lista;
      arrancar = true; elegir(nuevo);
      const campo = panel.querySelector('input[type=text]'); campo.focus(); campo.select();
    } catch (err) { avisar(err.message); }
  }
  const copiar = () => crear({ nombre: `${efecto().nombre} (copia)`.slice(0, 60), grupo: efecto().grupo, receta: efecto().receta });

  // ---------- el panel ----------
  const panel = h('aside', { class: 'panel', 'aria-label': 'Efecto' });
  let refrescar = () => {};
  const cambiar = (fn, junto) => ed?.cambiar(e => fn(e.receta.capas[capa], e), junto && junto + capa);
  function deslizador(clave, texto, min, tope = 100) {
    const salida = h('output'), rango = h('input', { type: 'range', min: String(min), max: String(tope), step: '1', 'aria-label': texto,
      oninput: () => { cambiar(c => { c[clave] = rango.value / 100; }, clave); } });
    const caja = h('div', { class: 'control ancha' }, h('div', { class: 'fila entre' }, h('span', { class: 'suave' }, texto), salida), rango);
    return { clave, caja, poner(c) { if (document.activeElement !== rango || Math.round(c[clave] * 100) !== Number(rango.value)) rango.value = Math.round(c[clave] * 100); salida.textContent = Math.round(c[clave] * 100) + ' %'; } };
  }
  function elegible(clave, texto, lista, numero = false) {
    const s = h('select', { onchange: () => { dejarDeDibujar(); cambiar(c => { c[clave] = numero ? Number(s.value) : s.value; }); } }), caja = h('label', { class: 'campo' }, texto, s);
    return { clave, caja, texto: caja.firstChild, poner(c) {
      if (numero && !lista.some(([v]) => v === c[clave])) lista = [...lista, [c[clave], `${String(c[clave]).replace('.', ',')} de pulso`]].sort((a, b) => a[0] - b[0]);
      if (s.childElementCount !== lista.length) s.replaceChildren(...opciones(lista));
      s.value = String(c[clave]);
    } };
  }
  function llave(clave) {
    const x = h('input', { type: 'checkbox', onchange: () => cambiar(c => { c[clave] = x.checked; }) });
    return { clave, caja: h('label', { class: 'fila', title: EXPLICA[clave] }, x, cat.llaves[clave]), poner(c) { x.checked = c[clave]; } };
  }
  /** El botón ≈ de un número: qué señal de la música lo mueve, cuánto y qué tan suave. */
  function queLoMueva(clave, nombre) {
    const boton = h('button', { class: 'mueve', title: 'Que lo mueva la música', 'aria-label': `Que la música mueva ${nombre}`, onclick: () => { abierto = abierto === clave ? null : clave; refrescar(); } }, '≈');
    const con = h('select', { 'aria-label': 'Qué lo mueve', onchange: () => cambiar(c => { if (con.value) c.mueve[clave] = { cuanto: 0.4, suave: 0, ...c.mueve[clave], con: con.value }; else delete c.mueve[clave]; }) }, opciones([['', 'Nada'], ...Object.entries(cat.senales)]));
    const salida = h('output'), cuanto = h('input', { type: 'range', min: '-100', max: '100', step: '5', 'aria-label': 'Cuánto lo mueve', oninput: () => cambiar(c => { c.mueve[clave].cuanto = cuanto.value / 100; }, 'mueve' + clave) });
    const suave = h('select', { onchange: () => cambiar(c => { c.mueve[clave].suave = Number(suave.value); }) }, opciones(SUAVE));
    const mas = h('div', { class: 'herramientas' }, h('div', { class: 'control' }, h('div', { class: 'fila entre' }, h('span', { class: 'suave' }, 'Cuánto'), salida), cuanto), h('label', { class: 'campo' }, 'Qué tan suave', suave));
    const caja = h('div', { class: 'senal' }, h('label', { class: 'campo' }, `Que lo mueva (${nombre})`, con), mas);
    return { boton, caja, poner(c) {
      const m = c.mueve[clave];
      boton.setAttribute('aria-pressed', String(!!m)); boton.setAttribute('aria-expanded', String(abierto === clave));
      caja.hidden = abierto !== clave; mas.hidden = !m; con.value = m?.con ?? '';
      if (m) { if (document.activeElement !== cuanto || Math.round(m.cuanto * 100) !== Number(cuanto.value)) cuanto.value = Math.round(m.cuanto * 100); suave.value = String(m.suave); salida.textContent = `${m.cuanto > 0 ? '+' : ''}${Math.round(m.cuanto * 100)} %`; }
    } };
  }

  // ---------- dibujar dónde prende ----------
  const bDibujar = h('button', { onclick: () => pintando ? dejarDeDibujar() : dibujar() });
  const usar = v => { escenario.color = v; for (const b of pinceles.querySelectorAll('[data-v]')) b.setAttribute('aria-pressed', String(b.dataset.v === v)); };
  const pinceles = h('div', { class: 'fila' });
  const cDibujo = h('div', { class: 'herramientas' }, bDibujar, pinceles);
  const pintado = () => escenario.pintura.map(t => Object.values(empacar(t.map(x => x && '#fff')))[0] || '');
  const alPintar = () => { const p = pintado(); cambiar(c => { c.dibujo = p; }); };
  const colorDibujo = () => prueba?.sonidos.find(x => x.parte === con.parte)?.color || '#8a2be2';
  const pintura = (color, c) => estado.layout.tiras.map((t, i) => desempacar(c.dibujo?.[i] ? { [color]: c.dibujo[i] } : {}, t.uv.length));
  function dibujar() {
    pintando = true;
    const color = colorDibujo(), c = efecto().receta.capas[capa];
    const llenar = v => { escenario.dibujarEn(escenario.pintura.map(t => t.fill(v)), alPintar); alPintar(); };
    pinceles.replaceChildren(h('button', { 'data-v': color, onclick: () => usar(color) }, 'Pincel'), h('button', { 'data-v': '', onclick: () => usar('') }, 'Borrador'), h('button', { class: 'plano', onclick: () => llenar(color) }, 'Todo'), h('button', { class: 'plano', onclick: () => llenar('') }, 'Vaciar'));
    escenario.dibujarEn(pintura(color, c), alPintar);
    usar(color); refrescar();
  }
  function dejarDeDibujar() { if (!pintando) return; pintando = false; escenario.dibujarEn(null); refrescar(); }

  function mostrar() {
    if (!actual) { panel.replaceChildren(h('p', { class: 'nota' }, 'Elegí un efecto de la lista para verlo con un sonido de tu canción.')); refrescar = () => {}; return; }
    const pz = cat.piezas, de = k => Object.entries(pz[k]);
    const nombre = h('input', { type: 'text', class: 'crece', maxlength: '60', 'aria-label': 'Nombre', oninput: () => ed.cambiar(e => { e.nombre = nombre.value; }, 'nombre') });
    const grupo = h('select', { onchange: () => ed.cambiar(e => { e.grupo = grupo.value; }) }, opciones(Object.entries(cat.grupos)));
    const usos = h('p', { class: 'nota' }), bUsar = h('button', { class: propio() ? 'principal' : '', onclick: usarlo }), acciones = h('div', { class: 'fila' });
    const medida = h('p', { class: 'nota', role: 'status' }), ojo = h('p', { class: 'mal', role: 'status' });
    const capas = h('div', { class: 'tipos', role: 'group', 'aria-label': 'Capas' }), quitar = h('button', { class: 'plano', onclick: () => { dejarDeDibujar(); ed.cambiar(e => { e.receta.capas.splice(capa, 1); }); } }, 'Quitar esta capa');
    const ancho = deslizador('ancho', 'Ancho', 5), fuerza = deslizador('fuerza', 'Fuerza', 0), mAncho = queLoMueva('ancho', 'el ancho'), mFuerza = queLoMueva('fuerza', 'la fuerza');
    const forma = elegible('forma', 'Forma', de('forma')), desde = elegible('desde', 'Sale desde', de('desde')), lados = elegible('lados', 'Dónde prende', de('lados'));
    lados.caja.lastChild.addEventListener('change', () => { const c = efecto().receta.capas[capa]; if (c.lados === 'dibujo' && !c.dibujo?.some(Boolean)) dibujar(); });
    const mov = elegible('mov', 'Movimiento', de('mov')), curva = elegible('curva', 'Velocidad', de('curva')), pulsos = elegible('pulsos', 'Dura', PULSOS, true), viaje = deslizador('viaje', 'Llega en este tramo de su duración', 5), retraso = elegible('retraso', 'Espera antes de salir', ESPERA, true);
    const borde = elegible('borde', 'Borde', de('borde')), estela = deslizador('estela', 'Estela', 0), color = elegible('color', 'Color', de('color'));
    const llaves = Object.keys(cat.llaves).map(llave), todos = [forma, desde, lados, mov, curva, pulsos, viaje, retraso, borde, estela, color, ancho, fuerza, ...llaves];
    const conMueve = (x, m) => h('div', { class: 'con-mueve' }, x.caja, m.boton), cAncho = conMueve(ancho, mAncho), cFuerza = conMueve(fuerza, mFuerza);
    const controles = h('fieldset', { disabled: !propio() },
      h('section', {}, h('h3', {}, 'Figura'), forma.caja, desde.caja, lados.caja, cDibujo, cAncho, mAncho.caja, borde.caja),
      h('section', {}, h('h3', {}, 'Movimiento'), mov.caja, curva.caja, pulsos.caja, viaje.caja, retraso.caja, h('div', { class: 'herramientas' }, llaves.map(x => x.caja))),
      h('section', {}, h('h3', {}, 'Luz'), color.caja, cFuerza, mFuerza.caja, estela.caja));
    refrescar = () => {
      const e = efecto(), cs = e.receta.capas, c = cs[capa], ve = sirve(c, golpe());
      if (document.activeElement !== nombre) nombre.value = e.nombre;
      grupo.value = e.grupo;
      const u = lista[actual]?.usos || [];
      usos.hidden = !u.length;
      usos.textContent = `Lo usan: ${u.map(x => `${x.title} (${[...x.partes.map(sonido), ...(x.bloques ? [x.bloques === 1 ? 'un bloque' : x.bloques + ' bloques'] : [])].join(', ')})`).join('; ')}.${propio() ? ' Si lo cambiás, cambia ahí también.' : ''}`;
      bUsar.hidden = con.parte === null || !cancion() || !prueba; bUsar.textContent = `Usar en ${sonido(con.parte)} de ${cancion()?.title}`;
      acciones.replaceChildren(...(borrando ? [h('span', { class: 'crece' }, u.length ? '¿Borrarlo? Donde se usa vuelve el automático.' : '¿Borrar este efecto?'), h('button', { class: 'principal', onclick: borrar }, 'Borrar'), h('button', { class: 'plano', onclick: () => { borrando = false; refrescar(); } }, 'Cancelar')]
        : [h('button', { class: propio() ? '' : 'principal', onclick: copiar }, propio() ? 'Hacer una copia' : 'Copiar para cambiarlo'), propio() && h('button', { class: 'plano', onclick: () => { borrando = true; refrescar(); } }, 'Borrar')].filter(Boolean)));
      const importa = !['fondos', 'transiciones'].includes(e.grupo);
      medida.textContent = !prueba ? '' : { bien: importa ? 'En la pared la figura se lee bien.' : '', apenas: importa ? 'En la pared la figura se lee apenas. Probá con menos ancho o borde neto.' : '', poco: importa ? 'En la pared se ve casi parejo, sin figura. Probá con menos ancho o menos lados.' : '', nada: 'Con este sonido no prende nada.' }[prueba.nota];
      medida.hidden = !medida.textContent || actual === 'apagon';
      ojo.hidden = !(prueba?.destellos > 3); ojo.textContent = `Prende casi toda una pantalla ${prueba?.destellos} veces en un segundo: puede cansar y es riesgoso para alguien fotosensible. Hacelo más angosto o usá una sola pantalla.`;
      capas.replaceChildren(...cs.map((_, i) => h('button', { 'aria-pressed': String(i === capa), onclick: () => { dejarDeDibujar(); capa = i; refrescar(); } }, `Capa ${i + 1}`)),
        ...(propio() && cs.length < cat.max_capas ? [h('button', { class: 'plano', onclick: () => { dejarDeDibujar(); capa = cs.length; ed.cambiar(x => { x.receta.capas.push({ ...structuredClone(x.receta.capas.at(-1)), color: 'segundo' }); }); } }, 'Sumar una')] : []));
      if (pintando && c.lados !== 'dibujo') return dejarDeDibujar(); // se deshizo la elección
      if (pintando && pintado().join('|') !== estado.layout.tiras.map((_, i) => c.dibujo?.[i] || '').join('|')) escenario.dibujarEn(pintura(colorDibujo(), c), alPintar); // se deshizo un trazo
      quitar.hidden = !propio() || cs.length < 2;
      for (const x of todos) { x.caja.hidden = !ve[x.clave]; if (ve[x.clave]) x.poner(c); }
      cAncho.hidden = !ve.ancho; mAncho.poner(c); mFuerza.poner(c);
      if (!ve.ancho) mAncho.caja.hidden = true;
      pulsos.texto.textContent = golpe() ? 'Dura' : 'Cada vuelta dura';
      cDibujo.hidden = !ve.lados || c.lados !== 'dibujo'; pinceles.hidden = !pintando;
      bDibujar.textContent = pintando ? 'Listo' : c.dibujo?.some(Boolean) ? 'Cambiar el dibujo' : 'Dibujar sobre las pantallas'; bDibujar.setAttribute('aria-pressed', String(pintando));
    };
    panel.replaceChildren(
      h('section', {}, propio() ? h('div', { class: 'fila ancha' }, nombre) : h('h3', {}, efecto().nombre), propio() && h('label', { class: 'campo' }, 'Aparece en', grupo),
        !propio() && h('p', { class: 'nota' }, 'Viene con la app. Para cambiarlo hacé una copia: la copia es tuya y el original queda como está.'), acciones, usos),
      h('section', {}, bUsar, medida, ojo),
      h('section', {}, capas, quitar), controles);
    panel.scrollTop = 0; refrescar();
  }
  async function borrar() {
    const k = actual;
    try { await api(`efectos/${k}/borrar`, {}); } catch (e) { return avisar(e.message); }
    ed = null; delete lista[k]; borrando = false;
    avisar('Borrado. Quedó en la papelera de efectos, por si te arrepentís.');
    elegir(Object.keys(lista).findLast(x => lista[x].propio) || 'explosion');
  }
  async function usarlo() {
    const { song, parte } = con, k = actual;
    try {
      const d = await api(`efectos/${k}/usar`, { song, parte, donde: prueba.donde, tamano: prueba.tamano });
      lista = (await api('efectos')).lista;
      avisar(`Listo: ${sonido(parte)} de «${d.title}» usa ${efecto().nombre}.` + (d.show === 'nuevo' ? '' : ' Esa canción está en el show Clásico: pasala a Nuevo para verlo.'));
      refrescar();
    } catch (e) { avisar(e.message); }
  }

  // ---------- con qué se prueba ----------
  const play = h('button', { class: 'play principal', onclick: () => r.alternar() });
  const sCancion = h('select', { onchange: () => probarCon({ song: sCancion.value, lugar: 0, donde: null, tamano: null }) }, opciones(songs.map(s => [s.id, s.title]), con.song));
  const sSonido = h('select', { onchange: () => probarCon({ parte: sSonido.value === '' ? null : Number(sSonido.value), lugar: 0, donde: null, tamano: null }) });
  const bPedazo = h('button', { title: 'Repetir otro momento de la canción donde suena', onclick: () => probarCon({ lugar: (prueba.lugar + 1) % prueba.lugares }) });
  const sDonde = h('select', { onchange: () => probarCon({ donde: sDonde.value }) }, opciones(Object.entries(estado.donde)));
  const sTamano = h('select', { onchange: () => probarCon({ tamano: sTamano.value }) }, opciones(Object.entries(cat.tamanos)));
  const bOye = h('button', { onclick: () => { oyeSolo = !oyeSolo; probar(); } });
  const sVel = h('select', { onchange: () => { r.audio.playbackRate = velocidad = Number(sVel.value); } }, opciones([[0.5, 'Mitad'], [0.75, '¾'], [1, 'Normal']], 1));
  const volumen = h('input', { type: 'range', min: '0', max: '1', step: '0.02', value: guardado('volumen', 1), oninput: () => { r.audio.volume = volumen.value; localStorage.setItem('volumen', volumen.value); } });
  let pared = guardado('pared', 0) === 1;
  const bPared = h('button', { title: 'Ver la luz ya mezclada en la pared, en vez de cada LED', onclick: () => { pared = !pared; localStorage.setItem('pared', Number(pared)); pintar(); } }, 'Como en la pared');
  const bTiras = h('button', { onclick: () => { r.poner({ tiras: !r.tiras }); pintar(); } });
  bPedazo.hidden = bOye.hidden = true; // hasta saber qué hay
  function pintarPrueba() {
    sSonido.replaceChildren(...opciones([...orden(prueba.sonidos, con.parte).map(i => [i, nombreParte(prueba.sonidos[i])]), ['', 'Una sola vez, antes del drop']]));
    sSonido.value = con.parte === null ? '' : String(con.parte);
    sDonde.value = prueba.donde; sTamano.value = prueba.tamano;
    bPedazo.hidden = prueba.lugares < 2; bPedazo.textContent = `Otro momento (${prueba.lugar + 1} de ${prueba.lugares})`;
    const pista = pistaDe(con.parte);
    bOye.hidden = !pista || !prueba.pistas_audio.includes(pista); bOye.textContent = { bateria: 'Solo la batería', voz: 'Solo la voz' }[pista] || 'Sin la batería'; bOye.setAttribute('aria-pressed', String(oyeSolo));
  }
  function pintar() {
    play.textContent = r.sonando ? 'Pausa' : 'Reproducir'; play.disabled = !con.song;
    bTiras.textContent = r.tiras ? 'Enviando a las tiras' : 'Tiras sin usar'; bTiras.setAttribute('aria-pressed', String(r.tiras));
    bPared.setAttribute('aria-pressed', String(pared)); escenario.pared(pared ? estado.config.pared_cm : null);
  }
  const cartel = h('span', { class: 'cartel', role: 'status' }), bDeshacer = h('button', { onclick: () => ed?.deshacer(), title: 'Ctrl+Z' }, 'Deshacer'), bRehacer = h('button', { onclick: () => ed?.rehacer(), title: 'Ctrl+Y' }, 'Rehacer');
  function pintarGuardado() {
    for (const x of [bDeshacer, bRehacer, cartel]) x.hidden = !ed;
    if (!ed) return;
    cartel.textContent = { guardado: 'Guardado', guardando: 'Guardando', error: 'Sin guardar: ' + ed.error }[ed.estado]; cartel.classList.toggle('mal', ed.estado === 'error');
    bDeshacer.disabled = !ed.puedeDeshacer; bRehacer.disabled = !ed.puedeRehacer;
  }

  function latir() {
    if (!vivo) return;
    if (prueba && r.song === con.song && r.sonando && (r.t >= prueba.hasta - 0.02 || r.t < prueba.desde - 0.2)) r.ir(prueba.desde);
    requestAnimationFrame(latir);
  }
  function tecla(e) {
    if (document.querySelector('dialog[open]')) return;
    const escribe = e.target.matches('textarea, input[type=text]'), tomado = e.target.matches('input, select, textarea');
    if (e.ctrlKey && !e.altKey && !escribe && 'zy'.includes(e.key.toLowerCase())) { if (e.key.toLowerCase() === 'y' || e.shiftKey) ed?.rehacer(); else ed?.deshacer(); }
    else if (e.ctrlKey || e.altKey || e.metaKey || tomado) return;
    else if (e.key === ' ') { if (!e.repeat) r.alternar(); }
    else if (e.key === 'Escape' && pintando) dejarDeDibujar();
    else return;
    e.preventDefault();
  }
  const soltar = e => { if (e.key === ' ' && e.target.tagName === 'BUTTON' && !document.querySelector('dialog[open]')) e.preventDefault(); };
  const cuadro = e => escenario.cuadro(e.detail);
  const volver = () => { if (actual) probar(); }; // la app se reinició: que tenga de nuevo lo que se está probando
  const config = () => { dejarDeDibujar(); escenario.poner(estado.layout.tiras); };
  const deOtra = async () => { // se cambió algo desde otra pestaña
    try { const x = (await api('efectos')).lista; if (!vivo) return; if (ed && x[actual]) Object.assign(x[actual], ed.e); if (actual && !x[actual]) x[actual] = lista[actual]; lista = x; pintarLista(); refrescar(); } catch { /* se reintenta en el próximo cambio */ }
  };
  const antesDeSalir = e => { if (ed?.sinGuardar) e.preventDefault(); };
  canal.addEventListener('cuadro', cuadro); canal.addEventListener('conectado', volver);
  estado.addEventListener('cambio', config); estado.addEventListener('ajustes', pintar); estado.addEventListener('efectos', deOtra); r.addEventListener('cambio', pintar);
  addEventListener('keydown', tecla); addEventListener('keyup', soltar); addEventListener('beforeunload', antesDeSalir);
  r.audio.volume = guardado('volumen', 1);
  r.poner({ tiras: true, cuadro: false, solo: null, parte: null, callar: null });
  config(); pintar();
  elegir(actual || 'explosion');
  requestAnimationFrame(latir);

  return {
    titulo: 'Efectos', junto: h('div', { class: 'fila' }, bDeshacer, bRehacer, cartel),
    vuelta: antes.song && cancion()?.id === antes.song ? { texto: cancion().title, hash: '#/p/' + antes.song } : null,
    nodo: h('div', { class: 'proyecto' },
      h('div', { class: 'arriba taller' }, columna, h('div', { class: 'escenario' }, lienzo, !con.song && h('p', { class: 'aviso-escenario' }, 'Para ver los efectos hace falta una canción: cargá una en Proyectos.')), panel),
      h('div', { class: 'transporte' }, play, h('label', {}, 'Canción', sCancion), h('label', {}, 'Sonido', sSonido), bPedazo, bOye, h('label', {}, 'Dónde', sDonde), h('label', {}, 'Tamaño', sTamano), h('label', {}, 'Velocidad', sVel), h('label', {}, 'Volumen', volumen),
        h('span', { class: 'empuja' }), bPared, bTiras)),
    cerrar() {
      vivo = false;
      canal.removeEventListener('cuadro', cuadro); canal.removeEventListener('conectado', volver);
      estado.removeEventListener('cambio', config); estado.removeEventListener('ajustes', pintar); estado.removeEventListener('efectos', deOtra); r.removeEventListener('cambio', pintar);
      removeEventListener('keydown', tecla); removeEventListener('keyup', soltar); removeEventListener('beforeunload', antesDeSalir);
      escenario.cerrar(); r.cargar(null);
    },
  };
}
