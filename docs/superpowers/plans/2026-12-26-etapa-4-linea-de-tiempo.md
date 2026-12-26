# Show 3, etapa 4: la línea de tiempo con bloques

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Se construye en esta sesión, sin agentes.

**Goal:** mover, estirar, copiar, repetir, borrar y trabar bloques del show nuevo, y arrastrar efectos a la línea de tiempo.

**Architecture:** el director sigue armando el show automático entero. Lo tocado a mano se guarda en la edición como `bloques` (los trabados): cada uno
ocupa un pedazo de una pista y tapa lo automático que haya ahí (`show.encimar`). Un bloque borrado es un trabado `vacio`. "Trabar" copia el automático
como propio; "soltar" lo saca de la lista. Por eso "Otra versión" no los toca y no hay dos shows que mantener iguales. La página recibe lo automático
y encima los propios con la misma cuenta (`bloques.js`), para que se vea al instante.

**Spec:** `docs/superpowers/specs/2026-12-26-show-profesional-design.md`, secciones 6 (El show), 7 (Editar) y 8 (etapa 4).

## Global Constraints
- Sin bloques propios, los mismos cuadros que hoy. El clásico no cambia. El nivelado de luz se hace con el show sin editar.
- Los bloques de una pista no se pisan: el que se pone recorta a los que estaban.
- Tiempos en segundos, pegados al pulso salvo con Alt. Todo se deshace con Ctrl+Z.

## Review Focus
1. Un bloque propio de "una vez" en la pista del bombo (que esperaba golpes).
2. Un bloque automático cortado al medio: cada pedazo sigue por donde iba, no empieza de nuevo.
3. Un efecto propio borrado que usa un bloque: no dibuja nada y no rompe.
4. Volver a analizar: los bloques hablan de letras de ese análisis.
5. Pegar cerca del final de la canción.

## Tareas
- [x] **1. Documento y compositor:** `show.encimar`, `cuando: {"cada": pulsos}`, pistas "Míos 1" y "Míos 2", pista apagada, `Compositor.luces`.
- [x] **2. Edición y API:** `bloques` y `pistas` en la edición; `abrir` manda `show`; `GET /api/songs/{id}/luces`; solo de cualquier pista.
- [x] **3. Página:** vista "Bloques" en la línea de tiempo, panel de bloque y de pista, biblioteca para arrastrar, teclas.
- [x] **4. Cierre:** suite, cuadros iguales, Chrome con copias, documentos.
