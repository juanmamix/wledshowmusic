# Taller de efectos: plan

> **En pausa (26 dic):** Juan pidió replantear la app como software profesional. Ver `docs/superpowers/specs/2026-12-26-show-profesional-design.md`.

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Juan pidió empezar directo; se construye en esta sesión, sin agentes.

**Goal:** quince efectos nuevos y una página para crear los propios con un sonido en repetición.

**Architecture:** un efecto es una receta (dict) que `showled/efectos.py` convierte en opacidad y color por LED, sin estado. `ScoreRenderer`
la usa cuando la figura de una parte es `e:<id>`; el taller la dibuja con el mismo código sobre un sonido en repetición, como otra
"canción" del motor (igual que `calibrar`).

**Tech Stack:** Python 3.12, numpy, aiohttp, JavaScript sin compilación, unittest (`tests/correr.py`).

**Spec:** `docs/superpowers/specs/2026-12-26-taller-de-efectos-design.md`

## Global Constraints
- Sin ediciones nuevas, los cuadros son idénticos a `tests/referencia/`. No subir `analysis.VERSION` ni `MOTOR`.
- `render(t)` sin estado. Textos en castellano rioplatense. Sin dependencias nuevas ni externas en la página.
- No tocar la configuración de WLED, `spike/`, ni la carpeta de Juan hasta que lo apruebe. No publicar música, `proyectos/` ni `datos/`.

## Review Focus
1. Una canción usa un efecto borrado o desconocido: vuelve a la figura de fábrica de esa parte, nunca queda negra. (Tarea 1)
2. Archivo que no es audio, vacío o mudo: mensaje claro, y no queda guardado. (Tarea 3)
3. Sonido pegado al final de la canción: el recorte se ajusta, no falla. (Tarea 3)
4. Destellos apagados con efectos que saltan o tiemblan: lentos y hasta 60 %. (Tarea 1)
5. Una sola tira, otra cantidad de LEDs o una tira "linea": todos los efectos dibujan algo y sin error. (Tarea 1)

## Archivos
- Crear `showled/efectos.py` (piezas, los quince, validación, `pintar`), `showled/taller.py` (biblioteca en disco, sonidos, `Taller`),
  `static/js/taller.js`, `tests/test_efectos.py`, `tests/test_taller.py`.
- Modificar `score.py`, `paleta.py`, `edicion.py`, `motor.py`, `proyectos.py`, `server.py`, `static/js/{main,panel,lienzo,inicio}.js`,
  `static/index.html`, `static/app.css`, documentación.

### Tarea 1: Recetas y motor
**Produces** (`showled/efectos.py`):
- `PIEZAS: dict[str, dict[str, str]]` con las opciones y sus nombres: `eje` (vuelta, opuestos, espejo, altura, horizontal, pantallas),
  `desde` (inicio, fin, medio, puntas), `movimiento` (quieto, avanza, vaiven, crece, sonido, salta, tiembla), `borde` (neto, suave, cola),
  `color` (sonido, claro, desde_blanco, a_blanco, dos, propio).
- Receta: esas cinco claves más `ancho` 0.1-1, `pulsos` en {0.25, 0.5, 1, 2, 4, 8}, `alterna` y `apaga` (bool), `propio` (color hex).
- `DE_FABRICA: dict[id, {"nombre", "grupo", "receta"}]`, `limpiar_receta(r) -> dict` (ValueError si no se entiende).
- `pintar(receta, L, zona, *, seg, periodo, env, n, golpe, color, segundo, strobes) -> (alfa[n], rgb[n, 3])`. `seg`: segundos desde que
  empezó el golpe o la tanda; un golpe hace una sola pasada y después da 0; un sonido sostenido repite.
- `ScoreRenderer(song, layout, *, strobes, figures, efectos=None)`: `efectos` es `{id: receta}` y se suma a los de fábrica.
  `paleta.colores()` agrega `"vecino"`, el segundo color.
- `edicion`: `figura` acepta `e:<id>` (`^e:[a-z0-9_]{1,40}$`).

- [ ] Pruebas en `tests/test_efectos.py`: son quince y `limpiar_receta` no los cambia; cada uno, en bombo, sonido A y agudo, prende > 0.2 en
  su lugar y nada afuera; todos distintos entre sí; toda combinación de piezas da alfa finita en 0..1; un golpe termina en 0 tras `pulsos`;
  promedio prendido en la TV ≤ 60 %; efecto desconocido = figura de fábrica; destellos apagados ≤ 0.6 y sin saltos de menos de medio
  pulso; una tira, 10 LEDs y "linea" sin errores. `test_partes` y la referencia siguen pasando.
- [ ] Verlas fallar, implementar, verlas pasar, commit.

### Tarea 2: Biblioteca y API de efectos
**Produces** (`showled/taller.py`): `Efectos(raiz)` con `listar() -> [{id, nombre, grupo, propio, receta}]`, `recetas() -> {id: receta}`,
`guardar(nombre, receta, id=None) -> id`, `borrar(id)` (a `.papelera`). Archivo `proyectos/efectos.json`, escrito a un temporal y reemplazado.
`Proyectos.usan(figura) -> [nombre]`. `Motor(..., efectos)` y `Motor.renovar()` redibuja todo al guardar.
Rutas: `POST /api/efectos` `{id?, nombre, receta}`, `POST /api/efectos/{id}/borrar`, `GET /api/efectos/{id}/usos`.
`/api/state` suma `efectos`, `piezas`, y los nombres `e:<id>` en `figuras`.

- [ ] Pruebas en `tests/test_taller.py`: guardar, releer, cambiar y borrar; un efecto de fábrica no se pisa ni se borra; nombre vacío o repetido;
  archivo dañado no impide abrir y se conserva aparte; guardar cambia el cuadro de una canción que lo usa; `usan` da los nombres.
- [ ] Verlas fallar, implementar, verlas pasar, commit.

### Tarea 3: Sonido en repetición
**Produces**: `recorte(x, sr, periodo) -> (vuelta, largo)`: agrega silencio hasta un número entero de pulsos (al menos medio pulso) y
repite hasta unos 60 s, así el navegador casi nunca corta. `Taller(layout, strobes, ...)` con `render(t)`, usado como canción `"taller"`.
Rutas: `POST /api/taller` `{receta, donde, color?, sonido: {cancion, parte, desde, hasta} | {archivo, desde, hasta, bpm, golpe}}` -> `{audio, largo}`;
`POST /api/taller/sonido` (multipart, hasta 30 s) y `GET /api/taller/sonidos`; `/media/taller?v=<clave>`. Los sonidos van a `proyectos/.sonidos/`.

- [ ] Pruebas: largo múltiplo del pulso; `render(t) == render(t + largo)`; negro en el silencio; para un sonido A de una canción, el cuadro es
  igual a `ScoreRenderer.render_solo` en ese instante; recorte al final de la canción; archivo que no es audio, vacío o mudo da error y no queda.
- [ ] Verlas fallar, implementar, verlas pasar, commit.

### Tarea 4: Página
- [ ] `panel.js`: "Figura" en grupos (Las de siempre, Golpes, Graves y wubs, Melodía, Tensión, Mis efectos) y botón "Abrir en el taller", que lleva
  la canción, el sonido y el efecto. "Salto de pantalla" pone "Las dos" si no se había elegido dónde.
- [ ] `taller.js` en `#/taller`: lista, escenario, transporte, sonido, piezas, nombre, Guardar / Guardar como nuevo / Borrar, aviso con las canciones que lo usan.
  El borrador sin guardar se conserva al salir y volver.
- [ ] `lienzo.js`: `escenario.pared` difumina y no dibuja los LEDs. Botón "Taller de efectos" en la barra.
- [ ] Revisar en Chrome con copias de proyectos y tiras simuladas, 1280 y 1600 px, sin errores de consola.

### Tarea 5: Cierre
- [ ] `LEEME.md`, `DISENO.md`, `TRASPASO.md`. Suite completa. Revisión del diff contra este plan. Preguntarle a Juan antes de pasarlo a su carpeta y a GitHub.
