# Show 3, etapa 3: el taller de efectos

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Se construye en esta sesión, sin agentes.

**Goal:** que Juan cree efectos propios mirando las luces mientras un sonido de su canción suena en repetición, y los use en cualquier canción.

**Architecture:** un efecto propio es una receta igual a las de fábrica, guardada en `proyectos/.efectos/<id>.json` (`propios.py`). `Proyectos.cargar`
se los pasa a la canción (`efectos_propios`) y `Musica.efectos` es el catálogo completo que usan el director y el compositor. `prueba.py` dibuja una receta
suelta sobre un sonido de una canción; el motor la trata como un dibujo más (`TALLER`), así se ve en la página y en las tiras.

**Spec:** `docs/superpowers/specs/2026-12-26-show-profesional-design.md`, secciones 6 (Efectos), 7 y 8 (etapa 3).

## Global Constraints
- Los shows que ya existen dan los mismos cuadros hasta que Juan elija un efecto propio.
- Los de fábrica no se pisan: se duplican. Lo propio no se publica (`proyectos/` está en `.gitignore`) ni va a `datos/`.
- Menos de 5 ms por cuadro. Sin dependencias nuevas. La carpeta de Juan y GitHub, solo cuando lo apruebe.

## Review Focus
1. Archivo de efecto roto o de una versión futura: se ignora ese solo, el resto sigue.
2. Efecto borrado que una canción usa: vuelve al automático, sin error; si se recupera de la papelera, vuelve solo.
3. Un efecto que prende todo: se avisa que puede encandilar.
4. Cambiar la configuración de las tiras, o reiniciar la app, con el taller abierto.
5. Cambiar un efecto usado en una canción abierta en otra pestaña.

## Tareas
- [x] **1. `propios.py` y catálogo.** `Propios(carpeta)`: `todos()`, `guardar(id|None, nombre, grupo, receta) -> id`, `borrar(id)`. `Proyectos.usos()`.
- [x] **2. `prueba.py` y motor.** `Prueba(compositor, receta, ...)`: `render(t)`, `medir() -> {contraste, destellos}`; `Motor.probar(...)`.
- [x] **3. API.** `GET/POST /api/efectos`, `POST /api/efectos/{id}`, `.../borrar`, `POST /api/prueba`.
- [x] **4. Página "Efectos".** Lista, vista previa con el sonido en repetición, capas, "Que lo mueva", deshacer, "Usarlo en".
- [x] **5. Cierre.** Suite, Chrome con copias, documentos.

## Decisiones
- Lo que se cambia se guarda solo, como en las canciones, con Deshacer. El aviso de qué canciones lo usan está siempre a la vista.
- "Donde yo dibuje" entró en esta etapa: es la forma simple de armar figuras que pidió Juan.
- El sonido sale de canciones ya cargadas; no hay carga de archivos sueltos.
- "Usar en" copia también el lugar y el tamaño con que se probó. No cambia el show Clásico a Nuevo: avisa.
