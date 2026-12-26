// Un solo elemento de audio para las canciones y para calibrar: así las dos cosas tienen la misma demora.
import { canal } from './conexion.js';

class Reproductor extends EventTarget {
  audio = new Audio();
  song = null; tiras = true; cuadro = false; solo = null;
  parte = null; pista = null; // el sonido aislado y la pista que se oye (null: la canción entera)
  dibujo = null; // qué se dibuja, si no es la canción que suena (el taller)
  callar = null; // callar(t) dice si en ese momento va en silencio
  #inicio = 0; // posición pedida antes de que el audio esté listo

  constructor() {
    super();
    const a = this.audio;
    a.preload = 'auto';
    a.addEventListener('loadedmetadata', () => { if (this.#inicio) a.currentTime = this.#inicio; this.#inicio = 0; });
    for (const e of ['play', 'pause', 'seeked', 'ratechange', 'ended', 'loadedmetadata'])
      a.addEventListener(e, () => { this.avisar(); this.dispatchEvent(new Event('cambio')); });
    a.addEventListener('error', () => { if (this.song) this.dispatchEvent(new Event('error')); });
    setInterval(() => { this.silenciar(); if (this.sonando) this.avisar(); }, 100);
    canal.addEventListener('conectado', () => this.avisar());
    canal.addEventListener('pausar', () => this.pausar());
    canal.addEventListener('caido', () => this.pausar());
  }
  get sonando() { return !this.audio.paused && !this.audio.ended; }
  get t() { return this.#inicio || this.audio.currentTime; }

  cargar(song, t = 0, repetir = false, pista = null, dibujo = null) {
    this.audio.pause();
    this.song = song; this.pista = pista; this.dibujo = dibujo; this.#inicio = t;
    this.audio.loop = repetir;
    if (song) this.audio.src = '/media/' + song + (pista ? '?pista=' + pista : ''); else this.audio.removeAttribute('src');
    this.audio.load();
    this.avisar();
  }
  /** Cambia lo que se oye sin moverse de lugar. */
  oir(pista) {
    if (pista === this.pista) return;
    const { t, sonando, song, dibujo } = this, { playbackRate, loop } = this.audio;
    this.cargar(song, t, loop, pista, dibujo);
    this.audio.playbackRate = playbackRate;
    if (sonando) this.tocar();
  }
  silenciar() {
    const m = !!this.callar?.(this.t);
    if (this.audio.muted !== m) this.audio.muted = m;
  }
  async tocar() {
    try { await this.audio.play(); } catch (e) { if (e.name !== 'AbortError') this.dispatchEvent(new Event('error')); }
  }
  pausar() { this.audio.pause(); }
  alternar() { return this.sonando ? this.pausar() : this.tocar(); }
  ir(t) {
    const fin = this.audio.duration || Infinity;
    t = Math.max(0, Math.min(t, fin - 0.05));
    if (this.audio.readyState) this.audio.currentTime = t; else this.#inicio = t;
    this.dispatchEvent(new Event('cambio'));
  }
  poner(cambios) { Object.assign(this, cambios); this.avisar(); }
  /** Le cuenta al servidor qué suena y en qué punto. */
  avisar() {
    canal.mandar({ song: this.dibujo ?? this.song, t: this.t, playing: this.sonando && !this.audio.seeking, rate: this.audio.playbackRate,
      tiras: this.tiras, cuadro: this.cuadro, solo: this.solo, parte: this.parte });
  }
}
export const reproductor = new Reproductor();
