// Inicio: cargar canciones y elegir proyectos.
import { api, seguir } from './conexion.js';
import { avisar, fecha, h, hora } from './util.js';

const FORMATOS = '.mp3,.m4a,.wav,.flac,.ogg,.opus,.aac,.mp4,.webm,.mkv';

export async function inicio(estado) {
  let vivo = true;
  const lista = h('ul', { class: 'proyectos' }), trabajos = h('div', { class: 'cargar' });
  const separar = h('input', { type: 'checkbox', checked: estado.demucs });
  const link = h('input', { type: 'url', class: 'crece', placeholder: 'Link de YouTube', 'aria-label': 'Link de YouTube' });
  const archivo = h('input', { type: 'file', accept: FORMATOS, multiple: true,
    onchange: () => { subir([...archivo.files]); archivo.value = ''; } });

  /** Muestra un trabajo y su resultado. pedir(forzar) arranca el alta. */
  async function alta(nombre, pedir, abrir) {
    const texto = h('span', { class: 'suave' }, 'Enviando'), caja = h('div', { class: 'trabajo' }, h('span', { class: 'girando' }), h('b', {}, nombre), texto);
    trabajos.append(caja);
    const cerrar = h('button', { class: 'plano', onclick: () => caja.remove() }, 'Descartar');
    try {
      const e = await seguir(await pedir(false), s => { texto.textContent = s; });
      if (e.existe) {
        caja.replaceChildren(h('b', {}, nombre), h('span', { class: 'suave' }, `Esa canción ya está en «${e.existe.title}».`),
          h('button', { onclick: () => { location.hash = '#/p/' + e.existe.id; } }, 'Abrir ese proyecto'),
          h('button', { onclick: () => { caja.remove(); alta(nombre, () => pedir(true), abrir); } }, 'Crear otro'), cerrar);
        return;
      }
      caja.remove();
      if (abrir && vivo) location.hash = '#/p/' + e.id; else { avisar(`«${nombre}» está listo.`); refrescar(); }
    } catch (err) {
      caja.replaceChildren(h('b', {}, nombre), h('span', { class: 'mal' }, err.message), cerrar);
    }
  }
  function subir(archivos) {
    for (const f of archivos) alta(f.name.replace(/\.[^.]+$/, ''), forzar => {
      const d = new FormData();
      d.append('stems', separar.checked ? '1' : '0'); d.append('forzar', forzar ? '1' : '0');
      d.append('nombre', f.name.replace(/\.[^.]+$/, '')); d.append('file', f);
      return api('upload', d, true);
    }, archivos.length === 1);
  }
  function youtube(e) {
    e.preventDefault();
    const url = link.value.trim();
    if (!url) return link.focus();
    link.value = '';
    alta(url, forzar => api('youtube', { url, forzar, stems: separar.checked }), true);
  }

  async function hacer(p, accion, cuerpo = {}) {
    try { await api(`songs/${p.id}/${accion}`, cuerpo); if (accion !== 'carpeta') await refrescar(); }
    catch (err) { avisar(err.message); }
  }
  function fila(p) {
    const li = h('li');
    const normal = () => li.replaceChildren(
      h('button', { class: 'nombre', onclick: () => { location.hash = '#/p/' + p.id; } }, p.title),
      h('span', { class: 'suave' }, hora(p.duration)),
      h('span', { class: 'suave' }, p.editado ? 'Editado ' + fecha(p.editado) : 'Creado ' + fecha(p.creado)),
      h('div', { class: 'acciones' },
        h('button', { class: 'plano', onclick: renombrar }, 'Renombrar'),
        h('button', { class: 'plano', onclick: () => hacer(p, 'duplicar') }, 'Duplicar'),
        h('button', { class: 'plano', onclick: () => hacer(p, 'carpeta') }, 'Abrir carpeta'),
        h('button', { class: 'plano', onclick: borrar }, 'Borrar')));
    function renombrar() {
      const campo = h('input', { type: 'text', class: 'crece', value: p.title, 'aria-label': 'Nombre nuevo', maxlength: '200',
        onkeydown: e => { if (e.key === 'Escape') normal(); } });
      li.replaceChildren(h('form', { class: 'fila ancha', onsubmit: e => { e.preventDefault(); hacer(p, 'renombrar', { nombre: campo.value }); } },
        campo, h('button', { class: 'principal' }, 'Renombrar'), h('button', { type: 'button', class: 'plano', onclick: normal }, 'Cancelar')));
      campo.select();
    }
    function borrar() {
      const si = h('button', { class: 'principal', onclick: () => hacer(p, 'borrar') }, 'Borrar');
      li.replaceChildren(h('div', { class: 'fila ancha' }, h('span', { class: 'crece' }, `¿Borrar «${p.title}»? Queda en la carpeta .papelera, por si te arrepentís.`),
        si, h('button', { class: 'plano', onclick: normal }, 'Cancelar')));
      si.focus();
    }
    normal();
    return li;
  }
  async function refrescar() {
    const { songs } = await api('state');
    lista.replaceChildren(...songs.map(fila));
    if (!songs.length) lista.append(h('p', { class: 'suave' }, 'Todavía no hay ninguno. Cargá una canción y el show se arma solo.'));
  }
  // al volver a la pestaña puede haber proyectos nuevos; no pisar un cambio de nombre o un borrado a medias
  const alVolver = () => { if (!lista.querySelector('.ancha')) refrescar().catch(() => {}); };

  const nodo = h('div', { class: 'inicio' },
    h('section', { class: 'cargar' },
      h('label', { class: 'soltar' }, h('span', {}, 'Arrastrá una canción o elegila de tu PC', h('small', {}, 'MP3, WAV, FLAC, M4A, OGG o un video')), archivo),
      h('form', { class: 'fila', onsubmit: youtube }, link, h('button', {}, 'Bajar y armar el show')),
      estado.demucs && h('label', { class: 'fila suave' }, separar, 'Separar los instrumentos: encuentra mejor los golpes y te deja oír cada pista. Suma alrededor de medio minuto.'),
      trabajos),
    h('section', {}, h('h2', { style: 'font-size:24px' }, 'Proyectos'), lista),
    h('div', {}, h('button', { class: 'plano', onclick: async () => { await api('cerrar', {}).catch(() => {}); estado.apagar(); } }, 'Cerrar la app')));

  const encima = e => { e.preventDefault(); nodo.classList.toggle('arrastrando', e.type === 'dragover'); };
  const soltado = e => { encima(e); subir([...e.dataTransfer.files]); };
  addEventListener('dragover', encima); addEventListener('dragleave', encima); addEventListener('drop', soltado); addEventListener('focus', alVolver);
  await refrescar();
  return {
    titulo: null, nodo,
    cerrar() {
      vivo = false;
      removeEventListener('dragover', encima); removeEventListener('dragleave', encima); removeEventListener('drop', soltado); removeEventListener('focus', alVolver);
    },
  };
}
