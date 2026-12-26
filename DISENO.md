# Show de luces para WLED: diseño y estado

## Lo que pidió Juan
- Reproducir un MP3 o un video de YouTube y manejar las tiras con un show armado para ese tema.
  Los presets "music reactive" y las apps tipo OpenRGB le parecen mediocres.
- Gusto: electrónica, sobre todo dubstep. Como un show de concierto: partes que marquen la
  "batería", otras que se muevan con la melodía, cambios de color, muy dinámico.
- 2 tiras, cada una con su ESP: 91 y 47 LEDs. Una detrás de la TV y otra del monitor, en perímetro.
  Qué largo va en cada pantalla no está dicho (se asume 91 = TV, debe ser configurable).
- Idea extra: correrlo en la PC y manejar también las luces del gabinete y la RAM.

## Lo que ya existe
| Proyecto | Qué es | Qué se toma |
|---|---|---|
| [LedFx](https://github.com/LedFx/LedFx) | Efectos en vivo según el audio, a WLED | No conoce el tema de antemano |
| [xLights](https://www.xlights.org/) | Secuenciador manual de shows navideños | La idea de línea de tiempo editable; armar un tema a mano lleva horas |
| [DropLight](https://github.com/Guciolek/DropLight) | Según su descripción: analiza el tema entero y marca subidas y drops en WLED | **Probarlo antes de seguir.** No se pudo leer la página, solo el resumen del buscador |
| [Dropsight](https://github.com/anaelchevillard/Dropsight) | Otra app de fiesta para WLED | No revisado |

Vale la pena lo propio si DropLight no logra: dubstep a medio tiempo, batería y melodía separadas,
geometría de perímetro en dos pantallas, edición de secciones y luces de la PC.

## Arquitectura (Python, app local con interfaz en el navegador)
1. **Entrada:** archivo o YouTube (yt-dlp + deno). Se baja el video y se reproduce ese archivo,
   así no hay publicidades que desincronicen.
2. **Análisis, una vez por tema** (`analysis.py`): pulso y compás, bombo / redoblante / platillos,
   secciones (intro, estrofa, subida, drop, calma, final), nota de la melodía, envolvente del "wub"
   y apertura del filtro. Demucs opcional (RTX 3070 Ti) para separar instrumentos de verdad.
3. **Show:** `render(t)` sin estado, así pausar y saltar funciona siempre. Hay dos, y cada proyecto elige (`show` en `proyecto.json`):
   - **Clásico** (`score.py`, `render.py`): una figura por sonido.
   - **Nuevo:** `ritmo.py` mide la grilla exacta y los golpes (una vez, a la caché), `musica.py` junta lo que se sabe del tema, `director.py`
     arma el show según un estilo (`showled/estilos/*.json`) y una semilla, `show.py` valida pistas y bloques, `efectos.py` dibuja cada receta, `compositor.py` las mezcla por capas,
     `senales.py` da las curvas que las mueven y `salida.py` calcula corriente y luz en la pared. Usa `ScoreRenderer` solo para saber qué suena.
   - **Efectos propios:** `propios.py` los guarda de a uno en `proyectos/.efectos/`; `Musica.efectos` es el catálogo (fábrica + propios). Si falta uno, vuelve
     el automático. `prueba.py` dibuja una receta suelta sobre un sonido para el taller (`static/js/taller.js`); en el motor es el dibujo `taller:<clave>`.
   - Lo puesto a mano va en la edición como `bloques` (los trabados) y `pistas` (las apagadas). El director arma siempre el show entero y `show.encimar`
     pone los propios encima, recortando lo automático; un lugar borrado es un bloque `vacio`. `static/js/bloques.js` hace la misma cuenta en la página:
     si cambia una, cambia la otra. La luz se nivela con el show sin editar. Donde lo propio prende más de tres veces por segundo, el
     compositor no deja que llene una pantalla (`_muy_seguidos`). `Compositor.luces` dibuja cada pista en el tiempo (`GET /api/songs/{id}/luces`).
4. **Salida** (`motor.py`, `wled.py`): un hilo propio manda DDP por UDP 4048 a 40 cuadros/s, con un retardo por tira.
5. **Sincronía** (`server.py`, `static/js/`): el navegador manda la posición por WebSocket.
6. **Sonidos** (`sonidos.py`): agrupa por timbre cada medio pulso de la mezcla; cambiar cuesta y los compases parecidos deciden juntos.
7. **Edición** (`edicion.py`, `paleta.py`, `notas.py`): lo corregido a mano se guarda aparte del análisis, en `proyecto.json`.
8. **Proyectos** (`proyectos.py`): una carpeta por canción. Diseño completo en `docs/superpowers/specs/`.

## Puntos de diseño a respetar
- **Primero la base rítmica**, en todas las canciones: la luz tiene que subir en cada golpe y las melodías acompañan.
- Cada tira es un rectángulo, no una línea: efectos desde abajo al centro, costados, vueltas.
  Configurable por tira: LED inicial, sentido y LEDs por lado. Patrón de prueba con un color por lado.
- Capas separadas: batería (onda del bombo, redoblante a los costados, chispas) y melodía
  (color según la nota, "cae" desde arriba). Las pantallas se turnan los roles.
- Drop de dubstep: el ancho de la luz sigue el wub, el color sigue el filtro, haces tipo láser con
  el redoblante, destello al entrar y apagón medio pulso antes.
- Las secciones se tienen que poder corregir a mano en una línea de tiempo: el análisis va a fallar
  en algunos temas.
- Interruptor para apagar estrobos (fotosensibilidad) y brillo máximo. Con muchos LEDs en blanco
  conviene tener activado el limitador de corriente de WLED.
- No cambiar la configuración de WLED de la TV, ni el ahorro de energía: es una limitación de su fuente.
- **Colores:** pocos y con uno que mande. El verde y el amarillo solo entran si el color principal es de esa zona.
- La luz rebota en la pared y se difumina: en las tiras se ve mucho menos detalle que en la vista previa.
- Luces de la PC: usar el servidor SDK de OpenRGB solo como "driver" (paquete `openrgb-python`,
  `set_custom_mode()` y `set_colors(..., fast=True)` en un hilo aparte, ~30 cuadros/s). Cada
  dispositivo entra al `Layout` con `"tipo": "linea"`. Puede requerir cerrar el software del
  fabricante (iCUE, Armoury Crate).

## Estado del código (25 dic)
**Hecho y probado con un tema sintético:** análisis, render, video de vista previa
(`python -m showled.preview`), servidor y envío DDP a dos tiras simuladas (`python tests/probar.py`).

**Sin probar:** descarga de YouTube (la nube no llega a youtube.com), Demucs, mDNS, consulta a WLED,
tiras reales, música real y Windows.

**Falta:** mejorar figuras y análisis con las notas de Juan, y las luces de la PC.

**De la sesión de la PC** (copiado en `spike-recuperado/`): otra prueba con su propia página, que corre
con audio sintético. Sus IPs y lados por tira ya son los valores por defecto de `showled`.

## Secciones de "Pray For Riddim VIP" según la sesión de la PC (con Demucs, sin confirmar por Juan)
`0:intro 0:26:calma 0:32:estrofa 0:57:subida 1:10:drop 1:46:calma 1:49:drop 2:42:calma 2:49:final`

Sirve para comparar con el análisis de la nube, o para forzarlo con `--secciones`.

**25 dic, con el MP3 (sin Demucs):** tempo 149,8. Secciones usadas en la vista previa:
`0:intro 0:26:calma 0:32.4:estrofa 0:54.9:subida 1:10.5:drop 1:47.2:calma 1:48.8:drop 2:17.6:drop 2:43.2:coro 2:46:calma 2:49.6:subida 2:56:drop 3:02.3:final`
