# Show 3, etapa 2: el director

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Se construye en esta sesión, sin agentes.

**Goal:** que el show nuevo se arme solo como un show: frases con energía, un efecto por sonido elegido según cómo suena, diálogo entre pantallas,
remates y cuatro estilos, con "Otra versión".

**Architecture:** `musica.py` junta lo que se sabe del tema (golpes, sonidos estables, frases, rasgos de cada sonido). `director.py` lo convierte en
un show de pistas y bloques según un estilo (`showled/estilos/*.json`) y una semilla. `compositor.py` solo dibuja y nivela por frase. Reemplaza a `show.basico`.

**Spec:** `docs/superpowers/specs/2026-12-26-show-profesional-design.md`, sección 6, "Director".

## Global Constraints
- El clásico no cambia. No subir `analysis.VERSION` ni `MOTOR`. Sin dependencias nuevas. Menos de 5 ms por cuadro.
- Mismo sonido, misma identidad (efecto y color) en todo el tema. La misma semilla da el mismo show.
- La carpeta de Juan y GitHub, solo cuando lo apruebe.

## Review Focus
1. Canción sin sonidos, sin golpes, sin pulso claro o con secciones de un segundo.
2. Lo elegido a mano sobrevive a "Otra versión" y a cambiar de estilo.
3. Mezcla de 42 minutos: armar no puede tardar mucho más que hoy.
4. Una sola tira: el diálogo entre pantallas no puede dejar tramos a oscuras.
5. Estilo desconocido (archivo borrado): se usa Concierto.

## Tareas
- [x] **1. `musica.py`.** `Musica(cancion, layout, strobes)`: `partitura, periodo, golpes, tramos, senales, frases, rasgos`; `golpe(nombre, t, separa)`, `suena_en(t)`.
  Frase: `{desde, hasta, tipo, energia 0-4, n, de}`; 8 compases pegados al pulso; el resto de menos de 4 compases se une a la anterior.
- [x] **2. `director.py` y estilos.** `identidades(musica, estilo, semilla, editadas)`, `armar(musica, estilo, semilla, energia, editadas) -> show`.
- [x] **3. Compositor.** Nivela por frase con la luz que pide el show; el remate también hace lugar.
- [x] **4. Proyecto y página.** `armado: {estilo, semilla, energia}` en la edición. En el panel: estilos, energía y "Otra versión".
- [x] **5. Cierre.** Medir: drop más luminoso, hasta 3 destellos grandes por segundo, más del 50 % de la luz en figuras que se desplazan. Chrome, documentos, revisión.

## Agregado en el camino: primero la base rítmica
Nota de Juan en OVER YOU: "los platillos de esta zona no están a ritmo [...] enfocarnos principalmente en la base rítmica por sobre el resto de
melodías como objetivo principal de todas las canciones".
- [x] **6. `ritmo.py`.** El tema va a 150 y el análisis lo leía a 99,9 (3 a 2), con los pulsos de todas las canciones unos 35 ms tarde. Busca una sola
  grilla para todo el tema, el 1 del compás y cada golpe en su semicorchea, con la batería separada si se puede. Va a `datos/cache/<huella>-ritmo.json`
  y lo usa solo el show nuevo (`ritmo.aplicar`): ni el análisis ni el clásico cambian.
- [x] **7. La batería manda.** Las melodías bajan según cuánta batería hay en cada frase, y se abren en cada golpe. Platillos por pasos. Sin capa de apoyo.
- Medido en OVER YOU, estilo Concierto: la luz sube en el 79 % de los bombos y el 99 % de los redobles (antes 42 % y 37 %, con la misma medición).

**Queda afuera:** en una mezcla de más de 15 minutos no hay una sola grilla: sigue con el pulso del análisis. Los golpes corregidos a mano se
comparten entre el clásico y el nuevo; uno borrado en el nuevo puede no encontrar a su par en el clásico.
