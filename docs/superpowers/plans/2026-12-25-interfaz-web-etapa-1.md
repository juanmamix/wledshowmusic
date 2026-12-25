# Interfaz web, etapa 1: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** cargar canciones como proyectos, ver y reproducir el show en la página y en las tiras, calibrar el retardo de cada tira y abrir todo desde un ícono.

**Architecture:** un hilo propio (`Motor`) dibuja y envía a 40 cuadros/s; aiohttp solo atiende rutas y WebSocket. Cada página abierta es una sesión con su propio reloj; una sola manda en las tiras. Los proyectos son carpetas en disco, sin base de datos.

**Tech Stack:** Python 3.12 de `C:\Proyectos\wled-show\.venv`, aiohttp, numpy, librosa, ffmpeg; HTML, CSS y módulos JavaScript sin compilación; `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-25-interfaz-web-design.md`. Las etapas 2 y 3 llevan su propio plan.

**Ejecución:** Juan pidió empezar enseguida; se hace en la misma sesión. No hay repositorio git, así que no hay commits: antes de empezar se copia la carpeta como respaldo.

## Global Constraints

- La app nunca cambia la configuración de WLED: solo consultas GET y envío DDP.
- No tocar `C:\Proyectos\wled-show\spike`.
- Interfaz en castellano rioplatense, oscura, desde 1280 px, sin dependencias externas ni internet.
- 40 cuadros/s, intervalo p95 de 30 ms o menos. Todo el tiempo se mide con `time.perf_counter`.
- Retardo por tira de -500 a +500 ms, pasos de 5; positivo atrasa. Brillo por tira de 0 a 1, solo baja.
- Vista previa sin brillo, gamma ni retardo.
- Con valores de fábrica, `ScoreRenderer.render` da exactamente lo de hoy.
- `tests/probar.py` sigue pasando sin cambiar sus rutas (`/api/upload`, `/api/jobs`, `/api/state`, `/api/config`, `/api/songs/{id}`, `/ws`).
- Subprocesos con `CREATE_NO_WINDOW`: la app corre con `pythonw`.
- Las pruebas usan carpetas temporales y tiras simuladas, nunca las tiras reales.

## Review Focus

1. Nombres como `AC/DC: "Live"?`, `CON`, `...` o con emojis: carpeta válida y nombre intacto en pantalla (Tarea 1).
2. Archivo roto, sin audio o de menos de 10 s: mensaje claro y ninguna carpeta a medias (Tarea 1).
3. Una tira con un nombre de red que no existe: la otra sigue a 40 cuadros/s (Tarea 2).
4. Cerrar la pestaña a mitad del tema: las tiras reciben negro y se sueltan (Tarea 2).
5. Doble clic repetido en el ícono: un solo servidor (Tarea 5).

## Archivos

| Archivo | Responsabilidad |
|---|---|
| `showled/config.py` (nuevo) | `DEFAULT_CONFIG`, `clean_config`; `server.py` los reexporta |
| `showled/sources.py` | queda con ffmpeg, formatos admitidos y descarga de YouTube; `Library` se elimina |
| `showled/audio.py` (nuevo) | copia WAV para reproducir y pista de clics |
| `showled/proyectos.py` (nuevo) | carpetas de proyectos |
| `showled/motor.py` (nuevo) | sesiones, reloj, dibujo, envío, calibración y patrón |
| `showled/server.py` | rutas y WebSocket |
| `showled/importar.py`, `showled/escritorio.py` (nuevos) | alta por consola; arranque desde el ícono |
| `static/index.html`, `static/app.css`, `static/js/*.js` (nuevos) | la página |
| `tools/instalar_icono.ps1`, `static/icono.ico` (nuevos) | acceso directo |

---

### Tarea 1: proyectos en carpetas

**Interfaces — Produces:**
- `audio.ffmpeg(args: list[str]) -> bytes`; `audio.wav(origen: Path, destino: Path) -> Path` (44100 Hz, estéreo, 16 bits); `audio.clics(destino: Path) -> Path` (120 s, un clic en cada segundo + 0,5)
- `proyectos.nombre_de_carpeta(nombre: str) -> str`
- `Proyectos(raiz: Path, cache: Path)` con `listar() -> list[dict]` (`id, title, duration, creado, editado`), `crear(archivo, nombre, *, stems=False, secciones=None, origen=None, progreso) -> id`, `buscar(huella=None, origen=None) -> dict | None`, `cargar(id) -> dict`, `guardar_secciones(id, secciones)`, `renombrar(id, nombre)`, `duplicar(id) -> id`, `borrar(id)`, `carpeta(id) -> Path`, `wav(id) -> Path`
- `cargar` devuelve el análisis más `id, title, sections, original_sections, reparto`
- `ScoreRenderer`: si `song["reparto"]` existe (`{"etiqueta": parte}`), lo usa en vez de `_assign`

- [x] Escribir `tests/test_proyectos.py` y verlo fallar. Casos:
  - crear deja `cancion.*`, `analisis.json`, `proyecto.json`, y ninguna carpeta `.tmp-*`
  - `nombre_de_carpeta`: `AC/DC: "Live"?` → `AC-DC- -Live--`; `CON` → `CON_`; `...` → `Canción`; sin punto ni espacio final; máximo 80 caracteres
  - mismo nombre dos veces → `X` y `X (2)`; `title` conserva el texto original
  - archivo roto → `ValueError` con "No pude leer el audio", y la raíz sigue vacía
  - borrar `analisis.json` y cargar → se rehace, y las secciones corregidas siguen
  - cambiar un drop a calma no cambia `ScoreRenderer(...).part_of`
  - sin `reparto`, el render es idéntico al de antes (cuadros de referencia del tema sintético guardados antes de tocar `score.py`)
  - borrar mueve a `.papelera` y sale de la lista; duplicar da otro id y la misma canción
- [x] Implementar hasta que pasen. Se arma en `.tmp-<id>/` y se renombra al final. `listar` ignora lo que empieza con punto y las carpetas ilegibles.
- [x] `python -m showled.importar tema [--nombre] [--secciones] [--stems] [--proyectos] [--datos]`; prueba: crea un proyecto con las secciones pedidas.

### Tarea 2: motor regular con retardo por tira

**Interfaces — Consumes:** `Proyectos.cargar`. **Produces:**
- `config`: cada tira suma `retardo_ms` (hereda el general anterior) y `brillo` (1.0); desaparece el `retardo_ms` general
- `Motor(proyectos, config_path, avisar)`, con `iniciar()`, `parar()`, `poner_config(raw)`, `abrir(sesion, id)`, `mensaje(sesion, dict)`, `cerrar_sesion(sesion)`, `probar_patron(segundos)`, `recargar(id)`
- `Sesion(enviar_bytes, enviar_json)`; mensaje de reloj `{"t", "playing", "rate"?, "song"?, "tiras"?, "cuadro"?, "solo"?}`; `song: "calibrar"` usa la pista de clics
- `patron_de_prueba(layout) -> ndarray`

Reglas de salida, en orden: patrón activo; sesión que manda reproduciendo (cada tira con `render(t - retardo)`); en pausa con `tiras`, negro, o el cuadro si `cuadro`; sin quien mande, un cuadro negro y silencio. Manda la última sesión que pasó a reproducir; la anterior recibe `{"tipo": "pausar"}`. Un reloj sin noticias por 3 s cuenta como pausa.

El reloj se suaviza: diferencias de más de 60 ms saltan; las menores corrigen el 10 % por mensaje.

- [x] Pasar `tools/sim_wled.py` a `perf_counter`. Escribir `tests/test_motor.py` con tiras simuladas y verlo fallar. Casos:
  - 3 s reproduciendo: 38-41 cuadros/s y p95 ≤ 30 ms en las dos tiras
  - igual, con la primera tira en `no-existe.invalid`
  - calibrar con retardos 0 y +200: los destellos llegan separados 200 ± 30 ms; con -200, 200 antes
  - pausa: llega negro durante más de 3 s; con `cuadro`, llega ese cuadro
  - cerrar la sesión: negro y después silencio
  - dos sesiones: la primera recibe `pausar`
  - vista previa igual a `render(t)` en pausa, sin retardo ni brillo
- [x] Implementar. El hilo no resuelve nombres: lo hace la consulta de estado, y `DDPSender` solo lee direcciones conocidas.

### Tarea 3: servidor

**Produces** (además de las rutas existentes): `GET /api/ping` → `{"app": "showled"}`; `POST /api/songs/{id}/renombrar|duplicar|borrar|carpeta`; `POST /api/cerrar`; `GET /media/{id}` (WAV; `calibrar` incluido). `POST /api/upload` y `/api/youtube` con canción repetida y sin `forzar` terminan el trabajo con `{"existe": {"id", "title"}}`. `GET /api/songs/{id}` suma `beats`, `downbeat`, `loud` (600 puntos) y `pistas` (8: nombre, lugar, color, `golpes` o `tramos`). Por WebSocket, `{"tipo": "estado", "tiras": [...]}` cada 10 s, con conexión, LEDs, brillo de WLED y ahorro de energía.

- [x] Escribir `tests/test_servidor.py` y verlo fallar: ping; repetida y `forzar`; renombrar; origen ajeno 403; `/media` admite rangos; id inválido 400; apagado solo con el tiempo acortado, y no mientras hay página abierta o trabajo en curso.
- [x] Implementar y correr también `tests/probar.py`.

### Tarea 4: la página

- [x] `conexion.js` (API y WebSocket con reintento), `reproductor.js` (un solo `<audio>`, reloj cada 100 ms), `lienzo.js` (LEDs), `linea.js` (secciones, energía y pistas; solo lectura en esta etapa), `tiras.js` (panel y calibración), `inicio.js`, `proyecto.js`, `main.js`.
- [x] Probar en Chrome con tiras simuladas: subir, abrir, reproducir, saltar, repetir sección, velocidad, teclado, renombrar, duplicar, borrar, calibrar, servidor caído y su vuelta. Consola sin errores.

### Tarea 5: ícono

**Produces:** `python -m showled --escritorio`. Un mutex de Windows (`Local\ShowDeLuces`) garantiza una sola copia: la segunda espera el ping en 8765-8775 y abre la página.

- [x] `escritorio.py`: registro en `datos/app.log`, puerto libre, página al responder, `MessageBoxW` si falla.
- [x] `tools/instalar_icono.ps1` usa `[Environment]::GetFolderPath('Desktop')` (en esta PC es OneDrive\Escritorio).
- [x] Probar: abrir dos veces seguidas deja un solo servidor; "Cerrar la app" lo termina.

### Tarea 6: cierre

- [x] Crear el proyecto "Pray For Riddim VIP" con `importar` y las secciones de la vista previa.
- [x] Todas las pruebas, una revisión del código y los arreglos que salgan.
- [x] Actualizar `LEEME.md`, `DISENO.md` y `TRASPASO.md`.
- [ ] Con Juan: calibrar las dos tiras y ver el tema completo desde la página.
