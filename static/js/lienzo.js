// El escenario: cada pantalla ilumina la pared con los colores que manda el servidor.
import { ALTO_CM, nucleo, revelar } from './pared.js';

const CELDA = 7; // píxeles de cada punto de la pared calculada
export class Escenario {
  constructor(canvas) {
    this.canvas = canvas; this.x = canvas.getContext('2d');
    this.halo = document.createElement('canvas'); this.hx = this.halo.getContext('2d');
    this.colores = null; this.tiras = []; this.cm = null;
    canvas.onpointerdown = e => { if (this.pintura && !e.button) { canvas.setPointerCapture(e.pointerId); this.previo = null; this.pincel(e); } };
    canvas.onpointermove = e => { if (this.pintura && canvas.hasPointerCapture(e.pointerId)) this.pincel(e); };
    canvas.onpointerup = () => { if (this.pintura) this.alPintar?.(); };
    this.vigia = new ResizeObserver(() => this.medir());
    this.vigia.observe(canvas);
  }
  cerrar() { this.vigia.disconnect(); }
  /** Como en la pared: la luz ya mezclada, a esos centímetros. null: los LEDs de cerca. */
  pared(cm) { if (cm === this.cm) return; this.cm = cm; this.medir(); }
  poner(tiras) { this.tiras = tiras; this.colores = null; this.medir(); }
  cuadro(bytes) {
    if (bytes.length !== 3 * this.tiras.reduce((n, t) => n + t.uv.length, 0)) return;
    this.colores = bytes; if (!this.pintura) this.dibujar();
  }
  /** pintura: un color ('' = apagado) por LED de cada tira. Mientras se dibuja, reemplaza a la vista previa. */
  dibujarEn(pintura, alPintar) {
    this.pintura = pintura; this.alPintar = alPintar;
    this.canvas.classList.toggle('pintando', !!pintura);
    this.dibujar();
  }
  pincel(e) {
    const r = this.canvas.getBoundingClientRect(), p = [e.clientX - r.left, e.clientY - r.top], a = this.previo || p;
    const pasos = Math.max(1, Math.ceil(Math.hypot(p[0] - a[0], p[1] - a[1]) / 6));
    this.tiras.forEach((t, i) => {
      const b = this.cajas.get(t);
      t.uv.forEach(([u, v], j) => {
        const x = b.x + u * b.w, y = b.y + (1 - v) * b.h;
        for (let k = 0; k <= pasos; k++)
          if (Math.hypot(a[0] + (p[0] - a[0]) * k / pasos - x, a[1] + (p[1] - a[1]) * k / pasos - y) < 14) { this.pintura[i][j] = this.color || ''; break; }
      });
    });
    this.previo = p; this.dibujar();
  }
  medir() {
    const c = this.canvas, W = c.clientWidth, H = c.clientHeight, dpr = devicePixelRatio || 1;
    if (!W || !H) return;
    c.width = W * dpr; c.height = H * dpr;
    this.x.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.halo.width = Math.ceil(W / 8); this.halo.height = Math.ceil(H / 8);
    // tamaños relativos como en la pieza: el largo de la tira da el perímetro
    const orden = [...this.tiras].sort((a, b) => a.orden - b.orden);
    const caja = t => { const h = t.uv.length / (2 * (t.aspecto + 1)); return [h * t.aspecto, h]; };
    const ancho = orden.reduce((s, t) => s + caja(t)[0], 0), alto = Math.max(1, ...orden.map(t => caja(t)[1]));
    const k = Math.min((W * 0.72) / ancho, (H * 0.62) / alto);
    const hueco = (W - ancho * k) / (orden.length + 1), piso = H / 2 + alto * k / 2;
    let x = hueco;
    this.cajas = new Map();
    for (const t of orden) {
      const [w, h] = caja(t).map(v => v * k);
      this.cajas.set(t, { x, y: piso - h, w, h }); x += w + hueco;
    }
    this.nucleo = null;
    if (this.cm) {
      this.halo.width = Math.ceil(W / CELDA); this.halo.height = Math.ceil(H / CELDA);
      this.nucleo = nucleo(this.tiras.map(t => { const b = this.cajas.get(t); return { ...b, uv: t.uv, cm: ALTO_CM(t) / b.h }; }), this.halo.width, this.halo.height, CELDA, this.cm);
      this.foto = this.hx.createImageData(this.halo.width, this.halo.height);
    }
    this.dibujar();
  }
  dibujarPared() {
    const { x, hx, canvas: c } = this, W = c.clientWidth, H = c.clientHeight;
    revelar(this.nucleo, this.colores, this.foto.data);
    hx.putImageData(this.foto, 0, 0);
    x.globalCompositeOperation = 'source-over'; x.globalAlpha = 1; x.filter = 'none';
    x.clearRect(0, 0, W, H); x.imageSmoothingQuality = 'high';
    x.drawImage(this.halo, 0, 0, this.halo.width * CELDA, this.halo.height * CELDA);
    this.pantallas(0);
  }
  pantallas(margen) {
    const { x } = this;
    for (const [t, b] of this.cajas) {
      x.fillStyle = '#0b0c0e'; x.fillRect(b.x + margen, b.y + margen, b.w - 2 * margen, b.h - 2 * margen);
      x.strokeStyle = '#2c2f35'; x.lineWidth = 1; x.strokeRect(b.x + margen + 0.5, b.y + margen + 0.5, b.w - 2 * margen - 1, b.h - 2 * margen - 1);
      x.fillStyle = '#8b909b'; x.textAlign = 'center'; x.textBaseline = 'middle';
      x.font = '17px Bahnschrift, "Segoe UI", sans-serif';
      x.fillText(t.nombre, b.x + b.w / 2, b.y + b.h / 2);
    }
  }
  dibujar() {
    if (!this.cajas) return;
    if (this.nucleo && !this.pintura) return this.dibujarPared();
    const { x, hx, canvas: c } = this, W = c.clientWidth, H = c.clientHeight;
    x.clearRect(0, 0, W, H);
    hx.globalCompositeOperation = 'source-over'; hx.clearRect(0, 0, this.halo.width, this.halo.height);
    hx.globalCompositeOperation = 'lighter';
    const puntos = [];
    let i = 0;
    for (const [n, t] of this.tiras.entries()) {
      const b = this.cajas.get(t);
      for (const [j, [u, v]] of t.uv.entries()) {
        const pintado = this.pintura?.[n][j];
        const rgb = this.pintura ? (pintado ? [1, 3, 5].map(k => parseInt(pintado.slice(k, k + 2), 16)) : [0, 0, 0]) : this.colores ? [this.colores[i], this.colores[i + 1], this.colores[i + 2]] : [0, 0, 0];
        i += 3;
        const px = b.x + u * b.w, py = b.y + (1 - v) * b.h, luz = Math.max(...rgb);
        puntos.push([px, py, rgb, luz]);
        if (luz > 3) {
          hx.fillStyle = `rgb(${rgb})`;
          hx.beginPath(); hx.arc(px / 8, py / 8, Math.max(1.4, b.h / 90), 0, 7); hx.fill();
        }
      }
    }
    x.globalCompositeOperation = 'lighter';
    for (const [desenfoque, fuerza] of [[9, 1], [3, 0.9]]) {
      x.filter = `blur(${desenfoque * 4}px)`; x.globalAlpha = fuerza;
      x.drawImage(this.halo, 0, 0, W, H);
    }
    x.filter = 'none'; x.globalAlpha = 1; x.globalCompositeOperation = 'source-over';
    this.pantallas(7);
    for (const [px, py, rgb, luz] of puntos) {
      const prendido = luz > 3; // se suma a la luz de la pared: un LED tenue nunca se ve más oscuro que su propio brillo
      x.globalCompositeOperation = prendido ? 'lighter' : 'source-over';
      x.fillStyle = prendido ? `rgb(${rgb.map(v => Math.round(v * (luz / 255) ** -0.4))})` : '#23252a';
      x.beginPath(); x.arc(px, py, prendido ? 3.4 : 2.2, 0, 7); x.fill();
    }
    x.globalCompositeOperation = 'source-over';
  }
}
