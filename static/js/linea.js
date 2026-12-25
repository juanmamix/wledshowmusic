// Línea de tiempo: secciones, energía y lo que hace cada sonido. En esta etapa solo se mira y se salta.
import { h, hora } from './util.js';

const MARGEN = 112, ALTO_SEC = 34, ALTO_ENERGIA = 38;
// cuánto "enciende" cada tipo de sección
const LUZ = { calma: .10, final: .14, intro: .20, estrofa: .34, coro: .55, subida: .72, drop: 1 };
export const NOMBRES = { intro: 'Intro', estrofa: 'Estrofa', coro: 'Coro', subida: 'Subida', drop: 'Drop', calma: 'Calma', final: 'Final' };

export class Linea {
  constructor(alSaltar) {
    this.canvas = h('canvas'); this.aguja = h('div', { class: 'aguja' }); this.hora = h('div', { class: 'hora', hidden: true });
    this.nodo = h('div', { class: 'linea', role: 'slider', tabindex: '0', 'aria-label': 'Posición en la canción', 'aria-valuemin': '0' },
      this.canvas, this.aguja, this.hora);
    const enNombres = e => e.clientX - this.nodo.getBoundingClientRect().left < MARGEN;
    this.nodo.onpointerdown = e => { if (e.button || enNombres(e)) return; this.nodo.setPointerCapture(e.pointerId); alSaltar(this.tiempo(e)); };
    this.nodo.onpointermove = e => {
      const t = this.tiempo(e), arrastra = this.nodo.hasPointerCapture(e.pointerId);
      this.hora.hidden = !arrastra && enNombres(e); this.hora.textContent = hora(t, true);
      this.hora.style.left = Math.max(MARGEN + 24, this.x(t)) + 'px';
      if (arrastra) alSaltar(t);
    };
    this.nodo.onpointerleave = () => { this.hora.hidden = true; };
    this.vigia = new ResizeObserver(() => this.dibujar());
    this.vigia.observe(this.nodo);
  }
  cerrar() { this.vigia.disconnect(); }
  poner(c) { this.c = c; this.nodo.setAttribute('aria-valuemax', c.duration); this.dibujar(); }
  get ancho() { return this.nodo.clientWidth - MARGEN; }
  x(t) { return MARGEN + t / this.c.duration * this.ancho; }
  tiempo(e) {
    const px = e.clientX - this.nodo.getBoundingClientRect().left - MARGEN;
    return Math.max(0, Math.min(1, px / this.ancho)) * this.c.duration;
  }
  mover(t) {
    if (!this.c) return;
    this.aguja.style.transform = `translateX(${this.x(t)}px)`;
    const v = Math.round(t);
    if (v !== this.dicho) { this.dicho = v; this.nodo.setAttribute('aria-valuenow', v); this.nodo.setAttribute('aria-valuetext', hora(t)); }
  }
  dibujar() {
    const { c, canvas } = this, W = canvas.clientWidth, H = canvas.clientHeight, dpr = devicePixelRatio || 1;
    if (!c || !W) return;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const g = canvas.getContext('2d');
    g.scale(dpr, dpr); g.textBaseline = 'middle';
    const letra = n => { g.font = `${n}px Bahnschrift, "Segoe UI", sans-serif`; };
    for (const s of c.sections) {
      const a = this.x(s.start), b = this.x(s.end), k = LUZ[s.type];
      g.fillStyle = `color-mix(in srgb, #ffcf8a ${k * 100}%, #34373e)`;
      g.fillRect(a, 0, Math.max(1, b - a - 1), ALTO_SEC);
      letra(15);
      const texto = NOMBRES[s.type];
      if (g.measureText(texto).width + 12 < b - a) { g.fillStyle = k > .5 ? '#231a0b' : '#eceef2'; g.fillText(texto, a + 6, ALTO_SEC / 2 + 1); }
    }
    g.fillStyle = '#5b606b';
    const base = ALTO_SEC + ALTO_ENERGIA + 4, paso = this.ancho / c.loud.length;
    c.loud.forEach((v, i) => g.fillRect(MARGEN + i * paso, base - v * ALTO_ENERGIA, paso + .5, v * ALTO_ENERGIA));
    const fila = (H - base - 8) / c.pistas.length;
    c.pistas.forEach((p, i) => {
      const y = base + 6 + i * fila;
      letra(14); g.fillStyle = '#a9aeb9';
      g.fillText(p.nombre[0] + p.nombre.slice(1).toLowerCase().replace(/ ([a-d])$/, m => m.toUpperCase()), 12, y + fila / 2);
      g.fillStyle = '#ffffff0a'; g.fillRect(MARGEN, y + 1, this.ancho, fila - 3);
      g.fillStyle = p.color;
      for (const [a, b] of p.tramos || []) g.fillRect(this.x(a), y + 4, Math.max(1.5, this.x(b) - this.x(a) - .5), fila - 9);
      for (const [t, f] of p.golpes || []) { g.globalAlpha = .45 + .55 * f; g.fillRect(this.x(t), y + 4, 2, fila - 9); }
      g.globalAlpha = 1;
    });
    letra(14); g.fillStyle = '#a9aeb9'; g.fillText('Secciones', 12, ALTO_SEC / 2 + 1); g.fillText('Energía', 12, base - ALTO_ENERGIA / 2);
  }
}
