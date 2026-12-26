// Panel de tiras: conexión, retardo de cada una, calibración y forma.
import { api } from './conexion.js';
import { reproductor as r } from './reproductor.js';
import { avisar, h } from './util.js';

const enPalabras = ms => ms === 0 ? 'Sin ajuste' : `${ms < 0 ? 'Adelantar' : 'Atrasar'} ${Math.abs(ms)} ms`;

export function panelTiras(dialogo, estado) {
  let config, antes = null, espera, notas = [];

  function guardar() {
    clearTimeout(espera);
    espera = setTimeout(async () => {
      try { estado.poner(await api('config', config)); } catch (e) { avisar('No se guardó: ' + e.message); }
    }, 250);
  }
  // ---------- calibrar ----------
  const calibrando = () => r.song === 'calibrar';
  const bCalibrar = h('button', { class: 'principal', onclick: () => calibrando() ? parar() : empezar() });
  const cuales = h('div', { class: 'fila', role: 'radiogroup', 'aria-label': 'Qué tira probar' });
  function empezar() {
    antes = { song: r.song, t: r.t, tiras: r.tiras, cuadro: r.cuadro, solo: null, parte: r.parte, callar: r.callar, pista: r.pista, dibujo: r.dibujo, vel: r.audio.playbackRate };
    r.parte = r.callar = null;
    r.cargar('calibrar', 0, true); r.audio.playbackRate = 1; r.poner({ tiras: true });
    r.tocar(); pintarCalibrar();
  }
  function parar() {
    if (!calibrando()) return;
    const { song, t, vel, pista, dibujo, ...resto } = antes;
    r.cargar(song, t, false, pista, dibujo); r.audio.playbackRate = vel; r.poner(resto);
    pintarCalibrar();
  }
  function pintarCalibrar() { bCalibrar.textContent = calibrando() ? 'Terminar' : 'Empezar'; }

  // ---------- piezas ----------
  function deslizador(d, clave, { min, max, paso, texto, puntas, nombre, factor = 1 }) {
    const salida = h('output', {}, texto(d[clave]));
    const rango = h('input', { type: 'range', min: String(min), max: String(max), step: String(paso), value: d[clave] * factor, 'aria-label': nombre,
      oninput: () => poner(Number(rango.value)) });
    function poner(v) {
      rango.value = v; d[clave] = Number(rango.value) / factor;
      salida.textContent = texto(d[clave]); rango.setAttribute('aria-valuetext', salida.textContent); guardar();
    }
    const boton = (signo, dir) => h('button', { onclick: () => poner(Number(rango.value) + dir * paso), 'aria-label': `${nombre}: ${signo} ${paso}` }, signo);
    return h('div', { class: 'control' }, h('div', { class: 'fila' }, h('span', { class: 'suave' }, nombre), salida),
      h('div', { class: 'deslizador' }, boton('−', -1), rango, boton('+', 1)), puntas && h('div', { class: 'puntas' }, puntas.map(p => h('span', {}, p))));
  }
  function forma(d) {
    const nota = h('p', { class: 'mal' }), numero = (v, min = 0) => h('input', { type: 'number', min: String(min), max: '1500', step: '1', value: v });
    const leds = numero(d.leds, 4), inicio = numero(d.inicio), lados = (d.lados || [0, 0, 0, 0]).map(v => numero(v));
    const sentido = h('select', {}, h('option', { value: 'h' }, 'Horario'), h('option', { value: 'a', selected: d.antihorario }, 'Antihorario'));
    const campo = (n, x) => h('label', {}, n, x);
    const cambiar = () => {
      const ls = lados.map(x => Number(x.value)), n = Number(leds.value), suma = ls.reduce((a, b) => a + b, 0);
      nota.textContent = n < 4 ? 'La tira tiene que tener al menos 4 LEDs.' : suma !== n ? `Los lados suman ${suma} y la tira tiene ${n}. Se guarda cuando coincidan.` : '';
      if (nota.textContent) return;
      Object.assign(d, { leds: n, lados: ls, inicio: Number(inicio.value), antihorario: sentido.value === 'a' });
      guardar();
    };
    [leds, inicio, sentido, ...lados].forEach(x => { x.onchange = cambiar; });
    return h('details', {}, h('summary', {}, 'Conexión y forma de la tira'),
      h('div', { class: 'control', style: 'gap:12px' },
        h('div', { class: 'fila' }, h('input', { type: 'text', class: 'crece', value: d.ip, 'aria-label': 'Dirección IP', onchange: e => { d.ip = e.target.value.trim(); guardar(); } }),
          h('button', { onclick: async e => {
            const b = e.currentTarget; b.disabled = true;
            try { const i = await api('probe', { ip: d.ip }); avisar(`${d.nombre} responde: ${i.nombre}, ${i.leds} LEDs, señal ${i.senal ?? '?'} %.`); }
            catch (err) { avisar(err.message); } finally { b.disabled = false; }
          } }, 'Probar conexión')),
        h('div', { class: 'campos' }, campo('Izquierda', lados[0]), campo('Arriba', lados[1]), campo('Derecha', lados[2]), campo('Abajo', lados[3]),
          campo('LEDs en total', leds), campo('LED inicial', inicio), campo('Sentido', sentido)), nota));
  }
  function bloque(d, i) {
    const nota = h('p', { class: 'nota' }), senal = h('small');
    notas[i] = t => {
      senal.textContent = !t ? 'Consultando' : t.ok ? `Conectada, señal ${t.senal ?? '?'} %` : 'No responde';
      senal.className = t && !t.ok ? 'mal' : '';
      const avisos = [];
      if (t?.ok && t.leds !== d.leds) avisos.push(`WLED tiene configurados ${t.leds} LEDs y acá dice ${d.leds}.`);
      if (t?.ok && t.brillo < 255) avisos.push(`WLED la limita al ${Math.round(t.brillo / 2.55)} % de brillo.`);
      if (t?.ok && t.tope_ma) avisos.push(`WLED le pone un tope de ${t.tope_ma} mA: el show nuevo se acomoda solo para no pasarlo.`);
      if (t?.ahorro) avisos.push('Tiene el ahorro de energía activado: el retardo puede variar un poco.');
      nota.textContent = avisos.join(' '); nota.hidden = !avisos.length;
    };
    notas[i](estado.tiras[i]);
    return h('section', { class: 'bloque' }, h('h3', {}, d.nombre, senal),
      deslizador(d, 'retardo_ms', { nombre: 'Retardo', min: -500, max: 500, paso: 5, texto: enPalabras, puntas: ['Las luces llegan tarde: adelantar', 'Llegan antes: atrasar'] }),
      deslizador(d, 'brillo', { nombre: 'Brillo', min: 0, max: 100, paso: 5, factor: 100, texto: v => Math.round(v * 100) + ' %' }),
      nota, forma(d));
  }
  const encontradas = h('div', { class: 'control' });
  async function buscar(e) {
    const b = e.currentTarget; b.disabled = true; encontradas.replaceChildren(h('p', { class: 'nota' }, 'Buscando en la red'));
    try {
      const { wled } = await api('discover', {});
      encontradas.replaceChildren(...wled.map(w => h('div', { class: 'fila' }, h('span', { class: 'crece' }, `${w.nombre}, ${w.leds} LEDs, ${w.ip}`),
        config.devices.map(d => d.ip === w.ip ? h('span', { class: 'suave' }, `Es ${d.nombre}`) : h('button', { onclick: () => { d.ip = w.ip; guardar(); armar(); } }, `Usar en ${d.nombre}`)))));
      if (!wled.length) encontradas.replaceChildren(h('p', { class: 'nota' }, 'No apareció ninguna. Fijate que estén enchufadas y en la misma red Wi-Fi que la PC.'));
    } catch (err) { encontradas.replaceChildren(h('p', { class: 'mal' }, err.message)); }
    b.disabled = false;
  }
  function armar() {
    notas = [];
    cuales.replaceChildren(...[['Las dos', null], ...config.devices.map((d, i) => ['Solo ' + d.nombre, i])].slice(config.devices.length === 1 ? 1 : 0).map(([n, i]) =>
      h('label', { class: 'fila' }, h('input', { type: 'radio', name: 'cual', checked: i === r.solo, onchange: () => r.poner({ solo: i }) }), n)));
    dialogo.replaceChildren(
      h('div', { class: 'cabeza' }, h('h2', {}, 'Tiras y retardo'), h('button', { onclick: () => dialogo.close() }, 'Listo')),
      h('section', { class: 'bloque calibrar' }, h('h3', {}, 'Calibrar de oído'),
        h('p', { class: 'nota' }, 'Suena un clic por segundo y las tiras destellan. Mové el retardo de cada una hasta que el destello y el clic coincidan.'),
        cuales, h('div', {}, bCalibrar)),
      ...config.devices.map(bloque),
      h('section', { class: 'bloque' }, h('h3', {}, 'Las dos tiras'),
        deslizador(config, 'brillo', { nombre: 'Brillo máximo', min: 0, max: 100, paso: 5, factor: 100, texto: v => Math.round(v * 100) + ' %' }),
        deslizador(config, 'pared_cm', { nombre: 'Distancia a la pared', min: 3, max: 20, paso: 1, texto: v => v + ' cm', puntas: ['Solo cambia la vista «Como en la pared»'] }),
        h('label', { class: 'fila' }, h('input', { type: 'checkbox', checked: config.estrobos, onchange: e => { config.estrobos = e.target.checked; guardar(); } }), 'Destellos fuertes (sacalos si hay alguien fotosensible)'),
        h('div', { class: 'fila' },
          h('button', { onclick: async () => { await api('test', {}); avisar('Patrón por 20 segundos: izquierda amarillo, arriba azul, derecha verde, abajo rojo.', 20); } }, 'Patrón de prueba'),
          h('button', { onclick: buscar }, 'Buscar tiras en la red')), encontradas));
    pintarCalibrar();
  }
  estado.addEventListener('tiras', () => { if (dialogo.open) notas.forEach((f, i) => f(estado.tiras[i])); });
  r.addEventListener('cambio', pintarCalibrar);
  dialogo.addEventListener('close', parar);
  dialogo.addEventListener('click', e => { if (e.target === dialogo && e.offsetX < 0) dialogo.close(); });
  return () => { config = structuredClone(estado.config); encontradas.replaceChildren(); armar(); dialogo.showModal(); };
}
