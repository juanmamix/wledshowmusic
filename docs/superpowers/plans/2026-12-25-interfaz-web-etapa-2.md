# Interfaz web, etapa 2: plan de implementación

**Goal:** editar secciones, compás, colores y cada sonido desde la página, y dejar notas dibujadas o escritas.

**Spec:** `docs/superpowers/specs/2026-12-25-interfaz-web-design.md`, con su agregado. Se ejecuta en la rama `etapa-2`.

## Global Constraints

- Las de la etapa 1. Sin ediciones, el show da exactamente los cuadros de `tests/referencia/`.
- Editar secciones, compás o colores nunca cambia qué sonido es A, B, C o D.
- Todo se guarda solo y se puede deshacer. Un dato inválido se rechaza sin tocar lo guardado.

## Modelo

`proyecto.json` suma una `edicion`, que la página manda completa en cada cambio:

    {"secciones": [{"start", "type"}] | null, "compas": 0-3, "medio_tiempo": bool | null,
     "paleta": {"principal": "#rrggbb", "tipo": "acento" | "unico" | "contraste"} | null,
     "partes": {"0"-"7": {"encendida", "color", "intensidad", "figura", "donde"}},
     "notas": [{"id", "desde", "hasta", "parte", "texto", "dibujo": {"efecto", "tiras"} | null, "mostrar"}]}

Lo que falta o es `null` queda en automático.

## Tareas

- [ ] **1. `paleta.py`.** `sugerir(principal) -> list[dict]` y `colores(principal, tipo) -> {"partes": [8 colores], "fondo"}`.
      Pruebas: violeta da blanco, azul y un rojo, sin verde ni amarillo; ningún principal fuera de esa zona los trae; blanco y gris funcionan.
- [ ] **2. `score.py`.** Figuras separadas del lugar: `base, todo, puntos, barras, cierre, giro, barrido`; dónde: `tv, monitor, las dos`.
      Pruebas: cuadros de referencia idénticos; cada edición cambia solo su parte; toda figura en todo lugar da luz en ese lugar y solo ahí.
- [ ] **3. `edicion.py` y `proyectos.py`.** `limpiar(edicion, duracion)` valida; `guardar_edicion(id, edicion)`. Lee las secciones guardadas por la etapa 1.
- [ ] **4. Servidor.** `POST /api/songs/{id}` con `{"edicion"}`; `GET /api/paletas?color=`; `python -m showled.notas`.
- [ ] **5. Página.** Panel lateral según lo elegido (canción, sonido, sección o nota), línea de tiempo con acercamiento y edición, dibujo sobre los LEDs, guardado y deshacer.
- [ ] **6. Cierre.** Pruebas, Chrome con tiras simuladas, documentación.

## Review Focus

1. Guardado que falla o llega desordenado mientras se arrastra un control: gana el último cambio y se avisa el error.
2. Sección arrastrada más allá de su vecina, o de largo cero: se frena antes.
3. Dibujo hecho con otra cantidad de LEDs: se recorta, sin error.
4. Proyecto de la etapa 1, sin `edicion`: abre igual y conserva sus secciones.
5. Destellos apagados con figuras "todo" o dibujos que parpadean: se respetan.
