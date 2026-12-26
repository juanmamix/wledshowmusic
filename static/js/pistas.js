// Las pistas de bloques dentro de la línea de tiempo: dibujarlas con su luz, elegir, mover y estirar.
import { MARGEN } from './linea.js';

const COLUMNAS = 480, BORDE = 6;

export class Pistas {
  #luz = new Map(); #reloj; #pidiendo = false;
  /** a: {song, tiras(), filas(), elegidos() -> ids, elegir(ids), elegirPista(id), marcada() -> id, nombre(efecto), saltar(t), mover(ids, dt, pista), estirar(id, desde, hasta), solo() -> id} */
  constructor(linea, a) { this.l = linea; this.a = a; this.suelta = null; }
  cerrar() { clearTimeout(this.#reloj); this.cerrada = true; }

  // ---------- la luz de cada pista ----------
  #firma(f) { return JSON.stringify([f.color, f.bloques]); }
  pedir() { clearTimeout(this.#reloj); this.#reloj = setTimeout(() => this.#traer(), 160); }
  async #traer() {
    if (this.#pidiendo || this.cerrada || this.l.modo !== this) return;
    const { desde, visible } = this.l, hasta = desde + visible, tiras = this.a.tiras();
    const faltan = this.a.filas().map(f => [f.id, this.#firma(f)]).filter(([id, firma]) => { const x = this.#luz.get(id); return !x || x.firma !== firma || x.desde !== desde || x.hasta !== hasta; });
    if (!faltan.length) return;
    this.#pidiendo = true;
    try {
      const r = await fetch(`/api/songs/${this.a.song}/luces?pistas=${faltan.map(x => x[0])}&desde=${desde}&hasta=${hasta}&n=${COLUMNAS}`);
      if (r.ok) {
        const b = new Uint8Array(await r.arrayBuffer()), largo = COLUMNAS * tiras * 3;
        faltan.forEach(([id, firma], k) => {
          const img = new OffscreenCanvas(COLUMNAS, tiras), g = img.getContext('2d'), d = g.createImageData(COLUMNAS, tiras);
          for (let i = 0; i < COLUMNAS * tiras; i++) { for (let j = 0; j < 3; j++) d.data[i * 4 + j] = b[k * largo + i * 3 + j]; d.data[i * 4 + 3] = 255; }
          g.putImageData(d, 0, 0); this.#luz.set(id, { firma, desde, hasta, img });
        });
      }
    } catch { /* la app no responde: ya lo dice el cartel */ }
    this.#pidiendo = false;
    if (this.l.modo === this && !this.cerrada) { this.l.dibujar(); }
  }

  // ---------- gestos ----------
  bloque(id) { for (const f of this.filas || []) { const b = f.bloques.find(x => x.id === id); if (b) return b; } return null; }
  fila(py) { return this.filas[Math.floor((py - this.l.arriba) / this.l.fila)]; }
  debajo(px, py, t) {
    const f = this.fila(py), l = this.l;
    if (!f) return { que: 'nada' };
    const cerca = f.bloques.filter(b => !b.vacio && l.x(b.hasta) - l.x(b.desde) > 3 * BORDE).flatMap(b => [[b, false, b.desde], [b, true, b.hasta]]).filter(([, , v]) => Math.abs(l.x(v) - px) <= BORDE);
    const punta = cerca.find(([b]) => b.desde <= t && t <= b.hasta) || cerca[0];
    if (punta) return { que: 'bloques', hace: 'estirar', b: punta[0], fin: punta[1], cursor: 'ew-resize' };
    const b = f.bloques.find(x => x.desde <= t && t < x.hasta);
    return b ? { que: 'bloques', hace: 'mover', b, cursor: b.vacio ? 'pointer' : 'grab' } : { que: 'bloques', hace: 'marco', cursor: 'default' };
  }
  apretar(e, d, t) {
    const [px, py] = this.l.punto(e), g = { ...d, bloques: true, x0: px, y0: py, t0: t, sumar: e.shiftKey || e.ctrlKey };
    if (d.hace === 'marco') return g;
    const ids = this.a.elegidos();
    if (g.sumar) { this.a.elegir(ids.includes(d.b.id) ? ids.filter(x => x !== d.b.id) : [...ids, d.b.id]); return { ...g, hace: 'nada' }; }
    if (!ids.includes(d.b.id)) this.a.elegir([d.b.id]);
    return g;
  }
  arrastrar(g, e, t) {
    const [px, py] = this.l.punto(e);
    if (!g.movido && Math.hypot(px - g.x0, py - g.y0) < 4) return;
    g.movido = true; g.x1 = px; g.y1 = py;
    if (g.hace === 'estirar') {
      const v = this.l.pegar(t, e), min = 0.1;
      g.rango = g.fin ? [g.b.desde, Math.max(g.b.desde + min, v)] : [Math.min(g.b.hasta - min, v), g.b.hasta];
    } else if (g.hace === 'mover' && !g.b.vacio) {
      const van = this.a.elegidos().map(id => this.bloque(id)).filter(b => b && !b.vacio);
      const dt = this.l.pegar(Math.max(0, g.b.desde + t - g.t0), e) - g.b.desde;
      g.van = van; g.dt = Math.max(-Math.min(...van.map(b => b.desde)), Math.min(this.l.c.duration - Math.max(...van.map(b => b.hasta)), dt));
      const una = van.every(b => b.pista === g.b.pista), f = this.fila(Math.max(this.l.arriba, Math.min(this.l.arriba + this.filas.length * this.l.fila - 1, py)));
      g.pista = una && f ? f.id : null;
    }
    this.l.dibujar();
  }
  soltar(g) {
    if (g.hace === 'marco' && g.movido) {
      const [a, b] = [g.x0, g.x1].sort((x, y) => x - y), [c, d] = [g.y0, g.y1].sort((x, y) => x - y), { arriba, fila } = this.l;
      const ids = this.filas.flatMap((f, k) => arriba + (k + 1) * fila < c || arriba + k * fila > d ? [] : f.bloques.filter(x => !x.vacio && this.l.x(x.hasta) > a && this.l.x(x.desde) < b).map(x => x.id));
      this.a.elegir(g.sumar ? [...new Set([...this.a.elegidos(), ...ids])] : ids);
    } else if (g.hace === 'estirar' && g.rango && (g.rango[0] !== g.b.desde || g.rango[1] !== g.b.hasta)) this.a.estirar(g.b.id, ...g.rango);
    else if (g.hace === 'mover' && g.movido && g.van?.length) { if (g.dt || g.pista && g.pista !== g.b.pista) this.a.mover(g.van.map(b => b.id), g.dt, g.pista); }
    else if (!g.movido && g.hace !== 'nada') {
      if (g.hace === 'marco' && !g.sumar) this.a.elegir([]);
      else if (g.hace === 'mover' && !g.sumar) this.a.elegir([g.b.id]);
      this.a.saltar(g.t0);
    }
    this.l.dibujar();
  }
  /** Dónde caería un efecto arrastrado desde la biblioteca: un bloque para cambiarle el efecto, o un hueco. */
  caer(e) {
    const l = this.l, r = l.nodo.getBoundingClientRect(), [px, py] = l.punto(e);
    const f = e.clientX >= r.left + MARGEN && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom ? this.fila(py) : null;
    let donde = null;
    if (f) {
      const t = l.tiempo(e), b = f.bloques.find(x => !x.vacio && x.desde <= t && t < x.hasta);
      if (b) donde = { pista: f.id, id: b.id, desde: b.desde, hasta: b.hasta };
      else {
        const libres = f.bloques.filter(x => !x.vacio), antes = Math.max(0, ...libres.filter(x => x.hasta <= t).map(x => x.hasta)), sigue = Math.min(l.c.duration, ...libres.filter(x => x.desde > t).map(x => x.desde));
        const desde = Math.max(antes, Math.min(l.pegar(t, e, 1), sigue - 0.1));
        donde = { pista: f.id, id: null, desde, hasta: Math.min(sigue, l.sumar(desde, 8)) };
      }
    }
    this.suelta = donde; l.dibujar();
    return donde;
  }

  /** Qué hay bajo el mouse, para el cartelito de la hora. */
  dice(e) {
    const [px, py] = this.l.punto(e), t = this.l.tiempo(e), b = px >= MARGEN && this.fila(py)?.bloques.find(x => x.desde <= t && t < x.hasta);
    return !b ? '' : b.vacio ? 'Sin luz' : this.a.nombre(b.efecto);
  }

  // ---------- dibujo ----------
  nombres(g, letra) {
    const solo = this.a.solo(), marcada = this.a.marcada();
    letra(14);
    this.filas.forEach((f, k) => {
      const y = this.l.arriba + (k + .5) * this.l.fila;
      g.fillStyle = f.encendida ? f.color : '#4a4e57'; g.fillRect(12, y - 5, 10, 10);
      g.fillStyle = marcada === f.id ? '#ffcf8a' : f.encendida ? '#eceef2' : '#7d828d'; g.fillText(f.nombre, 29, y + 1, MARGEN - 33);
      if (solo === f.id) { g.fillStyle = '#ffcf8a'; g.fillRect(0, y - this.l.fila / 2 + 2, 4, this.l.fila - 4); }
    });
  }
  dibujar(g, W, letra) {
    const l = this.l, ids = new Set(this.a.elegidos()), ge = l.gesto?.bloques ? l.gesto : null, solo = this.a.solo(), alto = l.fila - 3;
    const uno = (f, b, y, { desde = b.desde, hasta = b.hasta, corre = 0, alfa = 1, sel = false } = {}) => {
      const x = l.x(desde), w = Math.max(2, l.x(hasta) - x - 1);
      if (x + w < MARGEN || x > W) return;
      g.globalAlpha = alfa;
      if (b.vacio) {
        g.save(); g.setLineDash([4, 4]); g.strokeStyle = sel ? '#fff' : '#6a6f7b'; g.lineWidth = sel ? 2 : 1; g.strokeRect(x + 1, y + 1, w - 2, alto - 2); g.restore();
        if (w > 74) { letra(13); g.fillStyle = '#a9aeb9'; g.fillText('Sin luz', Math.max(x, MARGEN) + 7, y + alto / 2 + 1); }
      } else {
        g.fillStyle = '#0b0c0e'; g.fillRect(x, y, w, alto);
        const luz = this.#luz.get(b.pista), por = luz && COLUMNAS / (luz.hasta - luz.desde);
        if (luz) { // de lo que está a la vista, la parte que la imagen tiene
          const a = Math.max(desde, luz.desde + corre, l.desde), z = Math.min(hasta, luz.hasta + corre, l.desde + l.visible);
          if (z > a) { g.imageSmoothingEnabled = false; g.drawImage(luz.img, (a - corre - luz.desde) * por, 0, Math.max(.01, (z - a) * por), luz.img.height, l.x(a), y + 1, Math.min(l.x(z) - l.x(a), x + w - l.x(a)), alto - 2); }
        }
        g.strokeStyle = sel ? '#fff' : b.mio ? '#ffcf8a' : '#565b67'; g.lineWidth = sel ? 2 : 1;
        g.strokeRect(x + g.lineWidth / 2, y + g.lineWidth / 2, Math.max(1, w - g.lineWidth), alto - g.lineWidth);
        if (b.mio) { g.fillStyle = '#ffcf8a'; g.fillRect(x, y, Math.min(4, w), alto); }
        const izq = Math.max(x, MARGEN) + 7, texto = this.a.nombre(b.efecto);
        letra(13);
        const largo = g.measureText(texto).width;
        if (largo * 2 + 14 < x + w - izq || sel && largo + 14 < x + w - izq) { g.fillStyle = '#000000b8'; g.fillRect(izq - 3, y + 2, largo + 6, alto - 4); g.fillStyle = '#fff'; g.fillText(texto, izq, y + alto / 2 + 1); }
      }
      g.globalAlpha = 1;
    };
    const van = ge?.movido && ge.hace === 'mover' && ge.van ? new Set(ge.van.map(b => b.id)) : null;
    this.filas.forEach((f, k) => {
      const y = l.arriba + k * l.fila, brillo = (solo === null ? f.encendida : solo === f.id) ? 1 : .3;
      g.fillStyle = '#ffffff0a'; g.fillRect(MARGEN, y, l.ancho, alto);
      for (const b of f.bloques) {
        if (ge?.rango && ge.b.id === b.id) continue;
        uno(f, b, y, { alfa: van?.has(b.id) ? .25 : brillo, sel: ids.has(b.id) });
      }
      if (ge?.rango && f.id === ge.b.pista) uno(f, ge.b, y, { desde: ge.rango[0], hasta: ge.rango[1], sel: true });
      if (van) for (const b of ge.van) if ((ge.pista || b.pista) === f.id) uno(f, b, y, { desde: b.desde + ge.dt, hasta: b.hasta + ge.dt, corre: ge.dt, alfa: .9, sel: true });
      if (this.suelta?.pista === f.id) { const x = l.x(this.suelta.desde); g.fillStyle = '#ffcf8a55'; g.strokeStyle = '#ffcf8a'; g.lineWidth = 2; g.fillRect(x, y, l.x(this.suelta.hasta) - x, alto); g.strokeRect(x + 1, y + 1, l.x(this.suelta.hasta) - x - 2, alto - 2); }
    });
    if (ge?.hace === 'marco' && ge.movido) { g.strokeStyle = '#fff'; g.fillStyle = '#ffffff18'; g.lineWidth = 1; const r = [ge.x0, ge.y0, ge.x1 - ge.x0, ge.y1 - ge.y0]; g.fillRect(...r); g.strokeRect(...r); }
    this.pedir();
  }
}
