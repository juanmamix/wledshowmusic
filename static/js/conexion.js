// Pedidos al servidor y canal en vivo (vista previa, estado de las tiras).
export async function api(ruta, cuerpo, crudo = false) {
  let r;
  try {
    r = await fetch('/api/' + ruta, cuerpo === undefined ? {} : {
      method: 'POST', body: crudo ? cuerpo : JSON.stringify(cuerpo),
      headers: crudo ? {} : { 'Content-Type': 'application/json' },
    });
  } catch { throw Object.assign(new Error('La app no responde.'), { red: true }); }
  const datos = await r.json().catch(() => ({ error: `La app respondió ${r.status}.` }));
  if (!r.ok) throw new Error(datos.error || `La app respondió ${r.status}.`);
  return datos;
}

/** Sigue un trabajo hasta que termina. Devuelve {id} o {existe}. */
export async function seguir({ job }, alCambiar) {
  for (;;) {
    const e = await api('jobs/' + job);
    if (e.error) throw new Error(e.error);
    if (e.listo) return e;
    alCambiar(e.estado);
    await new Promise(r => setTimeout(r, 400));
  }
}

class Canal extends EventTarget {
  #ws; #cerrado = false; vivo = false;
  abrir() {
    const ws = this.#ws = new WebSocket(`ws://${location.host}/ws`);
    ws.binaryType = 'arraybuffer';
    ws.onopen = () => { this.vivo = true; this.#avisar('conectado'); };
    ws.onmessage = ({ data }) => {
      if (typeof data === 'string') { const d = JSON.parse(data); this.#avisar(d.tipo, d); }
      else this.#avisar('cuadro', new Uint8Array(data));
    };
    ws.onclose = () => {
      if (this.vivo) { this.vivo = false; this.#avisar('caido'); }
      if (!this.#cerrado) setTimeout(() => this.abrir(), 1000);
    };
  }
  cerrar() { this.#cerrado = true; this.#ws.close(); }
  mandar(d) { if (this.vivo) this.#ws.send(JSON.stringify(d)); }
  #avisar(tipo, detail) { this.dispatchEvent(new CustomEvent(tipo, { detail })); }
}
export const canal = new Canal();
