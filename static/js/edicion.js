// Los cambios hechos a mano: se guardan solos, de a uno por vez, y se pueden deshacer.
import { api } from './conexion.js';

export class Edicion extends EventTarget {
  #atras = []; #adelante = []; #clave = null; #cuando = 0; #reloj; #enviando = false; #pendiente = false;
  estado = 'guardado'; error = '';
  /** guardar(e) la manda al servidor; lo que devuelve va en el aviso «guardado». */
  constructor(id, inicial, guardar = e => api('songs/' + id, { edicion: e })) { super(); this.id = id; this.e = inicial; this.guardar = guardar; }

  /** fn modifica una copia. Con la misma clave, los retoques seguidos cuentan como un solo paso. */
  cambiar(fn, clave = null) {
    const nueva = structuredClone(this.e);
    fn(nueva);
    if (JSON.stringify(nueva) === JSON.stringify(this.e)) return;
    const ahora = performance.now();
    if (!clave || clave !== this.#clave || ahora - this.#cuando > 1200) this.#atras.push(this.e);
    this.#clave = clave; this.#cuando = ahora; this.#adelante = [];
    this.#poner(nueva);
  }
  /** El proyecto cambió por otro lado (otro análisis): lo que se podía deshacer ya no corresponde. */
  reiniciar(e) { this.e = e; this.#atras = []; this.#adelante = []; this.#clave = null; this.#decir('guardado'); }
  get puedeDeshacer() { return this.#atras.length > 0; }
  get puedeRehacer() { return this.#adelante.length > 0; }
  deshacer() { this.#mover(this.#atras, this.#adelante); }
  rehacer() { this.#mover(this.#adelante, this.#atras); }
  #mover(de, a) {
    if (!de.length) return;
    a.push(this.e); this.#clave = null;
    this.#poner(de.pop());
  }
  #poner(e) {
    this.e = e; this.#pendiente = true; this.#decir('guardando');
    this.dispatchEvent(new Event('cambio'));
    this.#reloj ??= setTimeout(() => this.#enviar(), 100); // sin reiniciarlo: se ve mientras se arrastra
  }
  #decir(estado, error = '') { this.estado = estado; this.error = error; this.dispatchEvent(new Event('estado')); }
  async #enviar() {
    this.#reloj = null;
    if (this.#enviando) return;
    this.#enviando = true;
    try {
      while (this.#pendiente) {
        this.#pendiente = false;
        const c = await this.guardar(this.e);
        if (!this.#pendiente) { this.#decir('guardado'); this.dispatchEvent(new CustomEvent('guardado', { detail: c })); }
      }
    } catch (err) {
      this.#decir('error', err.message);
      if (err.red) { this.#pendiente = true; this.#reloj ??= setTimeout(() => this.#enviar(), 2000); } // la app no está: insistir
    }
    this.#enviando = false;
    if (this.#pendiente && this.estado !== 'error') this.#enviar();
  }
  get sinGuardar() { return this.estado !== 'guardado'; }
}
