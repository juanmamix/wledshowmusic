# Interfaz web, etapa 3: plan de implementación

**Goal:** corregir golpes sueltos, decir qué sonido es cada tramo y dibujar la figura propia de cada sonido.

**Spec:** `docs/superpowers/specs/2026-12-25-interfaz-web-design.md`, "Qué se puede editar", puntos 2 a 4. Los momentos (punto 5) ya están, como notas con dibujo.

## Global Constraints

- Las de las etapas 1 y 2. Sin correcciones, el show da exactamente los cuadros de `tests/referencia/`.
- Las correcciones se guardan por tiempo, aparte del análisis, y se aplican al final: cambiar secciones o compás no las borra.

## Modelo (se suma a `edicion`)

    "golpes": {"kicks"|"snares"|"hats"|"highs": {"agregados": [[t, fuerza]], "borrados": [t]}}
    "sonidos": [{"desde", "hasta", "parte": 3-6 | null}]      null = solo el fondo; si se pisan, vale el último
    "reparto_manual": {"etiqueta": 3-6} | null
    "partes": {"0"-"7": {..., "figura": "dibujo", "dibujo": {"efecto", "tiras"}}}

Mover un golpe es borrar uno y agregar otro. "Silencio" del diseño no se incluye: en las tiras se ve igual que el fondo.

## Tareas

- [x] **1. `score.py`.** Aplica golpes y sonidos corregidos; dibujo por parte. Cuenta las correcciones que ya no encuentran su golpe (más de 60 ms).
- [x] **2. `edicion.py`, `proyectos.py`, `server.py`.** Validar, guardar, devolver. `GET /api/songs/{id}/reparto` propone un reparto nuevo sin guardarlo.
- [x] **3. Página.** En el panel de cada sonido, "Corregir": un clic agrega o saca un golpe, arrastrar lo mueve; en los sonidos A a D, arrastrar marca o borra dónde suena.
- [x] **4. Página.** "Dibujo propio" en cada sonido, con las mismas herramientas que las notas.
- [x] **5. Cierre.** Pruebas, Chrome con tiras simuladas, documentación.

## Review Focus

1. Corregir, cambiar secciones o medio tiempo, y volver: las correcciones siguen y las que no encuentran su golpe se avisan.
2. Reanálisis con otra versión: el reparto manual, que depende de las etiquetas viejas, se descarta; lo guardado por tiempo queda.
3. Dibujo propio en un golpe con destellos apagados: respeta el tope.
4. Clic para saltar en la línea de tiempo: nunca edita si "Corregir" no está activo.
5. Modificar golpes no altera el análisis compartido en memoria.
