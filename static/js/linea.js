// Línea de tiempo: secciones, energía, lo que hace cada sonido y las notas. Con acercamiento y edición.
import { h, hora } from './util.js';

export const MARGEN = 112;
const ALTO_SEC = 34, ALTO_ENERGIA = 34, ALTO_NOTAS = 34;
// cuánto "enciende" cada tipo de sección
const LUZ = { calma: .10, final: .14, intro: .20, estrofa: .34, coro: .55, subida: .72, drop: 1 };
export const NOMBRES = { intro: 'Intro', estrofa: 'Estrofa', coro: 'Coro', subida: 'Subida', drop: 'Drop', calma: 'Calma', final: 'Final' };
export const nombreParte = p => p.nombre[0] + p.nombre.slice(1).toLowerCase().replace(/ ([a-e])$/, m => m.toUpperCase());

const ALTO_FILA = 24, ALTO_PISTA = 21;
/** Las filas que se muestran, de arriba a abajo: el sonido E va con los otros y el agudo al final. */
export const orden = (pistas, ...tambien) => [0, 1, 9, 2, 3, 4, 5, 6, 8, 7].filter(i => pistas[i]?.usada || tambien.includes(i));

export class Linea {
  /** a: {saltar(t), elegir(que), secciones() -> [{start,end,type}], notas(), moverBorde(i, t), moverNota(id, desde, hasta), crearNota(desde, hasta), elegido(),
   *  corrigiendo() -> parte o null, solo() -> parte o null, corregirGolpe(viejo, t), corregirTramo(desde, hasta, suena)} */
  constructor(a) {
    this.a = a;
    this.canvas = h('canvas'); this.aguja = h('div', { class: 'aguja' }); this.hora = h('div', { class: 'hora', hidden: true });
    this.nodo = h('div', { class: 'linea', role: 'slider', tabindex: '0', 'aria-label': 'Posición en la canción', 'aria-valuemin': '0' },
      this.canvas, h('div', { class: 'pista-aguja' }, this.aguja), this.hora);
    this.nodo.onpointerdown = e => this.apretar(e);
    this.nodo.onpointermove = e => this.mover_puntero(e);
    this.nodo.onpointerup = () => this.soltar();
    this.nodo.onpointercancel = () => { this.gesto = null; this.dibujar(); };
    this.nodo.onpointerleave = () => { this.hora.hidden = true; };
    this.nodo.addEventListener('wheel', e => {
      e.preventDefault();
      if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) this.correr((e.deltaX || e.deltaY) / this.ancho * this.visible);
      else this.acercar(Math.exp(e.deltaY * 0.0015), this.tiempo(e));
    }, { passive: false });
    this.vigia = new ResizeObserver(() => this.dibujar());
    this.vigia.observe(this.nodo);
  }
  modo = null; // las pistas de bloques, mientras se edita (pistas.js)
  cerrar() { this.vigia.disconnect(); }
  poner(c) {
    this.c = c;
    this.visible ??= c.duration; this.desde ??= 0;
    this.nodo.setAttribute('aria-valuemax', c.duration); this.dibujar();
  }
  // ---------- tiempo y píxeles ----------
  get ancho() { return Math.max(1, this.nodo.clientWidth - MARGEN); }
  x(t) { return MARGEN + (t - this.desde) / this.visible * this.ancho; }
  punto(e) { const r = this.nodo.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
  tiempo(e) { return Math.max(0, Math.min(this.c.duration, this.desde + (this.punto(e)[0] - MARGEN) / this.ancho * this.visible)); }
  acercar(factor, centro = this.t ?? 0) {
    const antes = this.visible;
    this.visible = Math.max(4, Math.min(this.c.duration, antes * factor));
    this.desde = centro - (centro - this.desde) * this.visible / antes;
    this.correr(0);
  }
  correr(dt) {
    this.desde = Math.max(0, Math.min(this.c.duration - this.visible, this.desde + dt));
    this.dibujar(); this.mover(this.t ?? 0);
  }
  /** A la división del pulso más cercana (1: pulso, 2: medio, 4: cuarto), salvo con Alt. */
  pegar(t, e, partes = 2) {
    if (e.altKey) return Math.round(t * 1000) / 1000;
    const b = this.c.beats;
    let mejor = t, dist = Infinity;
    for (let i = 0; i < b.length; i++) for (let k = 0; k < (i + 1 < b.length ? partes : 1); k++) {
      const x = k ? b[i] + (b[i + 1] - b[i]) * k / partes : b[i];
      if (Math.abs(x - t) < dist) { dist = Math.abs(x - t); mejor = x; }
    }
    return Math.round((dist < 1 ? mejor : t) * 1000) / 1000;
  }
  /** El momento que está tantos pulsos después de t. */
  sumar(t, pulsos) {
    const b = this.c.beats, i = Math.max(0, b.findLastIndex(x => x <= t + 1e-3)), k = i + pulsos;
    return Math.min(this.c.duration, k < b.length ? b[k] + Math.max(0, t - b[i]) : t + pulsos * (b.at(-1) - b[0]) / Math.max(1, b.length - 1));
  }
  /** El medio pulso [desde, hasta] donde cae t. */
  medioPulso(t) {
    const s = this.c.slots, i = Math.max(0, s.findLastIndex(x => x <= t));
    return [s[i], s[i + 1] ?? this.c.duration];
  }
  // ---------- gestos ----------
  /** Qué hay debajo del puntero. */
  debajo(e) {
    const [px, py] = this.punto(e), H = this.nodo.clientHeight, t = this.tiempo(e);
    if (px < MARGEN) {
      const i = Math.floor((py - this.arriba) / this.fila);
      return this.filas[i] !== undefined ? { que: 'nombre', parte: this.filas[i] } : { que: 'nada' };
    }
    if (py < ALTO_SEC) {
      const s = this.a.secciones(), i = s.findIndex((x, k) => k && Math.abs(this.x(x.start) - px) <= 6);
      return i > 0 ? { que: 'borde', i } : { que: 'seccion', i: s.findLastIndex(x => x.start <= t) };
    }
    if (py > H - ALTO_NOTAS) {
      const cerca = (n, v) => Math.abs(this.x(v) - px) <= 6, notas = this.a.notas().toReversed();
      const punta = notas.find(n => cerca(n, n.desde) || cerca(n, n.hasta));
      const n = notas.find(n => n.desde <= t && t <= n.hasta);
      if (punta && (!n || n === punta)) return { que: 'punta', n: punta, fin: cerca(punta, punta.hasta) };
      return n ? { que: 'nota', n } : { que: 'notas' };
    }
    if (this.modo) return py >= this.arriba ? this.modo.debajo(px, py, t) : { que: 'tiempo' };
    const parte = this.a.corrigiendo(), pista = this.c.pistas[parte];
    if (pista && this.filas[Math.floor((py - this.arriba) / this.fila)] === parte) {
      if (pista.tramos) return { que: 'tramo', suena: !pista.tramos.some(([a, b]) => a <= t && t < b), rango: this.medioPulso(t) };
      const viejo = pista.golpes.reduce((m, g) => Math.abs(this.x(g[0]) - px) < Math.abs((m ? this.x(m[0]) : px + 7) - px) ? g : m, null);
      return { que: 'golpe', viejo };
    }
    return { que: 'tiempo' };
  }
  apretar(e) {
    if (e.button) return;
    const d = this.debajo(e), t = this.tiempo(e);
    if (d.que === 'nada') return;
    if (d.que === 'nombre' && this.modo) return this.modo.a.elegirPista(d.parte.id);
    if (d.que === 'nombre') return this.a.elegir({ tipo: 'parte', parte: d.parte });
    this.nodo.setPointerCapture(e.pointerId);
    if (d.que === 'bloques') { this.gesto = this.modo.apretar(e, d, t); this.dibujar(); }
    else if (d.que === 'seccion') { this.a.elegir({ tipo: 'seccion', t }); this.a.saltar(t); }
    else if (d.que === 'nota') { this.a.elegir({ tipo: 'nota', id: d.n.id }); this.a.saltar(d.n.desde); }
    else if (d.que === 'tiempo') { this.gesto = { que: 'tiempo' }; this.a.saltar(t); }
    else if (d.que === 'tramo') { this.gesto = { ...d, inicio: d.rango }; this.dibujar(); }
    else if (d.que === 'golpe') { this.gesto = { ...d, x0: e.clientX, t: d.viejo ? d.viejo[0] : this.pegar(t, e, 4) }; this.dibujar(); }
    else this.gesto = { ...d, x0: e.clientX, desde: this.pegar(t, e), hasta: null, t0: t };
  }
  mover_puntero(e) {
    const g = this.gesto, t = this.tiempo(e);
    if (!g) {
      const { que: d, cursor } = this.debajo(e);
      this.nodo.style.cursor = cursor || { borde: 'ew-resize', punta: 'ew-resize', notas: 'crosshair', golpe: 'cell', tramo: 'cell', nada: 'default' }[d] || 'pointer';
      this.hora.hidden = d === 'nada' || d === 'nombre';
    } else if (g.bloques) this.modo?.arrastrar(g, e, t);
    else if (g.que === 'tiempo') this.a.saltar(t);
    else if (g.que === 'tramo') {
      const [a, b] = this.medioPulso(t);
      g.rango = [Math.min(g.inicio[0], a), Math.max(g.inicio[1], b)]; this.dibujar();
    }
    else if (Math.abs(e.clientX - g.x0) > 3 || g.movido) {
      g.movido = true;
      if (g.que === 'golpe') { g.t = this.pegar(t, e, 4); this.dibujar(); }
      else if (g.que === 'borde') this.a.moverBorde(g.i, this.pegar(t, e, 1));
      else if (g.que === 'punta') {
        const v = this.pegar(t, e);
        if (g.fin ? v > g.n.desde + 0.05 : v < g.n.hasta - 0.05) this.a.moverNota(g.n.id, g.fin ? { hasta: v } : { desde: v });
      } else { g.hasta = this.pegar(t, e); this.dibujar(); }
    }
    const dice = this.modo?.dice(e);
    this.hora.textContent = hora(t, true) + (dice ? ' ' + dice : '');
    this.hora.style.left = Math.max(MARGEN + 24, Math.min(this.nodo.clientWidth - 30, this.x(t))) + 'px';
  }
  soltar() {
    const g = this.gesto;
    this.gesto = null;
    if (g?.bloques) this.modo?.soltar(g);
    else if (g?.que === 'tramo') this.a.corregirTramo(...g.rango, g.suena);
    else if (g?.que === 'golpe') this.a.corregirGolpe(g.viejo, g.viejo && !g.movido ? null : g.t); // sin arrastrar, un golpe que ya estaba se saca
    else if (g?.que === 'notas') {
      const [a, b] = [g.desde, g.hasta ?? g.desde].sort((x, y) => x - y);
      if (b - a > 0.05) this.a.crearNota(a, b); else if (!g.movido) this.a.saltar(g.t0);
      this.dibujar();
    }
  }
  mover(t, sonando = false) {
    if (!this.c) return;
    this.t = t;
    // con la vista acercada, seguir a la aguja mientras suena
    if (sonando && !this.gesto && this.visible < this.c.duration && (t > this.desde + this.visible * .95 || t < this.desde)) this.correr(t - this.desde - this.visible * .1);
    const x = this.x(t) - MARGEN;
    this.aguja.style.transform = `translateX(${x}px)`; this.aguja.hidden = x < 0 || x > this.ancho;
    const v = Math.round(t);
    if (v !== this.dicho) { this.dicho = v; this.nodo.setAttribute('aria-valuenow', v); this.nodo.setAttribute('aria-valuetext', hora(t)); }
  }
  // ---------- dibujo ----------
  dibujar() {
    if (!this.c) return;
    const quien = this.a.elegido();
    const { modo } = this, altoEnergia = modo ? 0 : ALTO_ENERGIA;
    this.filas = modo ? modo.filas = modo.a.filas() : orden(this.c.pistas, quien.tipo === 'parte' ? quien.parte : null);
    this.nodo.style.height = ALTO_SEC + altoEnergia + ALTO_NOTAS + 16 + this.filas.length * (modo ? ALTO_PISTA : ALTO_FILA) + 'px';
    const { c, canvas } = this, W = canvas.clientWidth, H = canvas.clientHeight, dpr = devicePixelRatio || 1;
    if (!c || !W) return;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const g = canvas.getContext('2d'), elegido = this.a.elegido(), hastaT = this.desde + this.visible;
    g.scale(dpr, dpr); g.textBaseline = 'middle';
    const letra = n => { g.font = `${n}px Bahnschrift, "Segoe UI", sans-serif`; };
    const base = ALTO_SEC + altoEnergia + 4;
    this.arriba = base + 6; this.fila = (H - this.arriba - ALTO_NOTAS - 6) / this.filas.length;
    const yNotas = H - ALTO_NOTAS;

    letra(14);
    g.fillStyle = '#a9aeb9'; g.fillText('Secciones', 12, ALTO_SEC / 2 + 1); if (!modo) g.fillText('Energía', 12, base - ALTO_ENERGIA / 2); g.fillText('Notas', 12, yNotas + ALTO_NOTAS / 2);
    const solo = this.a.solo();
    if (modo) modo.nombres(g, letra);
    else this.filas.forEach((i, k) => {
      const p = c.pistas[i], y = this.arriba + k * this.fila + this.fila / 2, sel = elegido.tipo === 'parte' && elegido.parte === i;
      g.fillStyle = p.encendida ? p.color : '#4a4e57'; g.fillRect(12, y - 5, 10, 10);
      g.fillStyle = sel ? '#ffcf8a' : p.encendida ? '#eceef2' : '#7d828d'; g.fillText(nombreParte(p), 29, y + 1);
      if (solo === i) { g.fillStyle = '#ffcf8a'; g.fillRect(0, y - this.fila / 2 + 2, 4, this.fila - 4); }
    });
    g.save(); g.beginPath(); g.rect(MARGEN, 0, W - MARGEN, H); g.clip();
    for (const s of this.a.secciones()) {
      const a = this.x(s.start), b = this.x(s.end), k = LUZ[s.type];
      if (b < MARGEN || a > W) continue;
      g.fillStyle = `color-mix(in srgb, #ffcf8a ${k * 100}%, #34373e)`;
      g.fillRect(a, 0, Math.max(1, b - a - 1), ALTO_SEC);
      if (elegido.tipo === 'seccion' && elegido.t >= s.start && elegido.t < s.end) { g.strokeStyle = '#fff'; g.lineWidth = 2; g.strokeRect(a + 1, 1, b - a - 3, ALTO_SEC - 2); }
      letra(15);
      const texto = NOMBRES[s.type], izq = Math.max(a, MARGEN);
      if (g.measureText(texto).width + 12 < b - izq) { g.fillStyle = k > .5 ? '#231a0b' : '#eceef2'; g.fillText(texto, izq + 6, ALTO_SEC / 2 + 1); }
    }
    g.fillStyle = '#5b606b';
    const paso = c.duration / c.loud.length;
    if (!modo) c.loud.forEach((v, i) => { if ((i + 1) * paso >= this.desde && i * paso <= hastaT) g.fillRect(this.x(i * paso), base - v * ALTO_ENERGIA, paso / this.visible * this.ancho + .5, v * ALTO_ENERGIA); });
    if (modo) modo.dibujar(g, W, letra);
    else this.filas.forEach((i, k) => {
      const p = c.pistas[i], y = this.arriba + k * this.fila, alto = this.fila - 7;
      g.globalAlpha = 1; g.fillStyle = '#ffffff0a'; g.fillRect(MARGEN, y + 1, this.ancho, this.fila - 3);
      const apagada = (solo === null ? p.encendida : solo === i) ? 1 : .25;
      g.fillStyle = p.color; g.globalAlpha = apagada;
      for (const [a, b] of p.tramos || []) if (b >= this.desde && a <= hastaT) g.fillRect(this.x(a), y + 3, Math.max(1.5, this.x(b) - this.x(a) - .5), alto);
      const g0 = this.gesto, aca = this.a.corrigiendo() === i;
      for (const x of p.golpes || []) {
        const [t, f] = x;
        if (t < this.desde || t > hastaT || aca && g0?.que === 'golpe' && g0.viejo === x) continue;
        g.globalAlpha = apagada * (.45 + .55 * f); g.fillRect(this.x(t), y + 3, Math.max(2, Math.min(5, this.ancho / this.visible * .05)), alto);
      }
      if (!aca) return;
      g.globalAlpha = 1; g.strokeStyle = '#ffcf8a'; g.lineWidth = 1.5; g.strokeRect(MARGEN + 1, y + .5, this.ancho - 2, this.fila - 2);
      if (g0?.que === 'golpe') { g.fillStyle = '#fff'; g.fillRect(this.x(g0.t) - 1, y + 2, 5, alto + 2); }
      if (g0?.que === 'tramo') { g.fillStyle = g0.suena ? '#ffffffb0' : '#24262bd0'; g.fillRect(this.x(g0.rango[0]), y + 2, this.x(g0.rango[1]) - this.x(g0.rango[0]), alto + 2); }
    });
    g.globalAlpha = 1;
    if (this.visible < 40) { // de cerca se ven los pulsos; el 1 de cada compás, más marcado
      c.beats.forEach((t, i) => { if (t >= this.desde && t <= hastaT) { g.fillStyle = (i - c.downbeat) % 4 === 0 ? '#ffffff55' : '#ffffff1c'; g.fillRect(this.x(t), ALTO_SEC, 1, yNotas - ALTO_SEC); } });
    }
    g.fillStyle = '#ffffff0a'; g.fillRect(MARGEN, yNotas, this.ancho, ALTO_NOTAS);
    const notas = this.a.notas();
    if (!notas.length && !this.gesto) { letra(14); g.fillStyle = '#a9aeb9'; g.fillText('Arrastrá acá para marcar un pedazo y contar cómo lo animarías', MARGEN + 10, yNotas + ALTO_NOTAS / 2); }
    const bloque = (a, b, color, texto, sel) => {
      const x = this.x(a), w = Math.max(3, this.x(b) - x);
      g.fillStyle = `color-mix(in srgb, ${color} 45%, #24262b)`; g.fillRect(x, yNotas + 3, w, ALTO_NOTAS - 6);
      g.strokeStyle = sel ? '#fff' : color; g.lineWidth = sel ? 2 : 1; g.strokeRect(x + .5, yNotas + 3.5, w - 1, ALTO_NOTAS - 7);
      if (w > 24) { g.save(); g.beginPath(); g.rect(x, yNotas, w - 5, ALTO_NOTAS); g.clip(); letra(14); g.fillStyle = '#fff'; g.fillText(texto, Math.max(x, MARGEN) + 6, yNotas + ALTO_NOTAS / 2 + 1); g.restore(); }
    };
    for (const n of notas) bloque(n.desde, n.hasta, n.parte === null ? '#a9aeb9' : c.pistas[n.parte].color, n.texto || 'Sin texto', elegido.tipo === 'nota' && elegido.id === n.id);
    if (this.gesto?.que === 'notas' && this.gesto.hasta !== null) bloque(Math.min(this.gesto.desde, this.gesto.hasta), Math.max(this.gesto.desde, this.gesto.hasta), '#ffcf8a', '', true);
    g.restore();
  }
}
