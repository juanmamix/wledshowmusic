# Show 3, etapa 1: motor y efectos

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Se construye en esta sesión, sin agentes.

**Goal:** un motor por capas con 24 efectos, que se elige por proyecto y convive con el show clásico.

**Architecture:** `efectos.py` dibuja recetas; `show.py` arma pistas y bloques; `compositor.py` los mezcla con `render(t)` sin estado, apoyado
en `ScoreRenderer` solo como fuente de golpes y sonidos. El proyecto guarda `show` ("clasico" o "nuevo") y lo editado de cada una aparte.

**Spec:** `docs/superpowers/specs/2026-12-26-show-profesional-design.md`

## Global Constraints
- `score.py` no cambia: el clásico da los cuadros de `tests/referencia/`. No subir `analysis.VERSION` ni `MOTOR`.
- Menos de 5 ms por cuadro. Sin dependencias nuevas. Textos en castellano rioplatense.
- WLED solo lectura. La carpeta de Juan y GitHub, solo cuando lo apruebe. No publicar canciones, `proyectos/` ni `datos/`.

## Review Focus
1. Proyecto sin tocar: abre en clásico y nada cambia. (3)
2. Una sola tira, tira "linea" o pocos LEDs: los 24 efectos dibujan y no fallan. (1)
3. Canción sin sonidos, sin golpes o con una sección de un segundo. (2)
4. Destellos apagados: tope del 60 % y nada que salte o tiemble rápido. (1, 2)
5. WLED que no responde o no informa su tope: no se limita, no falla. (3)

## Tareas
- [x] **1. `efectos.py` y `salida.py`.** `PIEZAS`, `limpiar_capa(c)`, `DE_FABRICA {id: {nombre, grupo, receta}}` (24), `Momento(t, desde, falta, periodo, pulso,
  n, golpe, env, senal, sentido, largo)`, `pintar(receta, L, zona, momento, papel, segundo, tamano, estrobos) -> (alfa, rgb)`.
  `salida.pared(L, cm) -> matriz`, `salida.consumo(C, L, ...)`. Pruebas: son 24 y válidos; prenden en su lugar y nada afuera; distintos entre sí; "llega"
  termina en el golpe y "sale" empieza en él; un golpe termina en 0; contraste en la pared ≥ 0,35 salvo fondos y destellos; toda combinación de piezas da
  alfa finita en 0..1; una tira, "linea" y 10 LEDs.
- [x] **2. `senales.py`, `show.py`, `compositor.py`.** `Senales(cancion).valor(nombre, t, sube, baja)`. `show.basico(cancion, partitura) -> show`: un bloque por sonido y
  golpe, bruma, Carga en las subidas, medio pulso oscuro y Estallido al entrar al drop. `show.limpiar(show)`. `Compositor(cancion, layout, strobes, limites)` con
  `render(t)`, `render_solo(t, parte)`, `levels`, `partes`, `partitura`. Pruebas: sin estado (cualquier orden da lo mismo); el acento baja lo de abajo;
  el drop es la sección más luminosa; hasta 3 destellos grandes por segundo; el tope de corriente se cumple y baja primero el fondo; < 5 ms; canciones raras.
- [x] **3. Proyecto, servidor y motor.** `edicion`: `show` (la clave `version` ya era del archivo) y `partes_nuevo` (`efecto, donde, color, intensidad, tamano, encendida`). `Motor._armar` elige. `wled.ajustes` lee `tope_ma`.
  `config`: `pared_cm` (3 a 20, 7). `/api/state`: `efectos`. Pruebas de ida y vuelta, y de que el clásico queda igual.
- [x] **4. Página.** Elegir versión en el panel de la canción; efectos agrupados, tamaño y "Dónde" en el panel del sonido; "Como en la pared" en el transporte y su distancia en
  "Tiras y retardo". Revisar en Chrome con copias y tiras simuladas.
- [x] **5. Cierre.** Medir con las cinco canciones, documentación, revisión del diff, preguntarle a Juan antes de instalar.

El director de la etapa 2 va a reemplazar a `show.basico`; por eso los proyectos siguen en clásico hasta que Juan elija el nuevo.
