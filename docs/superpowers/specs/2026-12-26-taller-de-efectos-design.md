# Taller de efectos: diseño

> **En pausa (26 dic):** Juan pidió replantear la app como software profesional. Ver `docs/superpowers/specs/2026-12-26-show-profesional-design.md`.

Aprobado por Juan el 26 de diciembre de 2026 ("apruebo el diseño, armá el plan y empezá"). Leer antes `DISENO.md`.

## Para qué
Más y mejores efectos, que se noten en la pared, y poder inventar los propios mirando las luces mientras suena un sonido en
repetición. Los efectos de hoy son siete y la luz rebotada los difumina.

**Sería un fracaso si:** cambian los shows que ya existen; un efecto se ve bien en la página y no en la pared; o para crear
uno hace falta programar.

**No entra ahora** (Juan lo dejó para el 27): nada de análisis de canciones, ni el espectro con parecidos.

## Enfoques
- **A. Receta de piezas** (forma, movimiento, color, duración) que dibuja el motor del servidor. **Aprobado.** Sigue al sonido
  y los quince de fábrica se arman igual que los propios.
- **B. Dibujar cuadro por cuadro.** Más libre, pero lento y no sigue al sonido.
- **C. Que Claude programe cada uno.** Juan no podría crearlos.

## Qué incluye
1. **Quince efectos nuevos** en la lista "Figura" de cada sonido. Golpes: Explosión, Martillazo, Portazo, Latigazo, Salto de
   pantalla. Graves y wubs: Respiración, Boca, Sube y baja, Péndulo, Mitades. Melodía: Cometa, Marea, Escalera. Tensión: Carga, Temblor.
2. **Página "Taller"**: lista de efectos, vista previa con el sonido en repetición y los controles de las piezas.
   - Los de fábrica no se pisan: se duplican. Los propios se pueden cambiar, renombrar y borrar.
   - El sonido sale de una canción ya analizada (un sonido A-E o un golpe) o de un archivo cargado.
   - "Ver como en la pared" difumina la vista previa. También se puede mandar a las tiras.
3. **Color:** por defecto el del sonido, así respeta la paleta de la canción.
4. **Los propios sirven en todas las canciones.** Cambiar uno lo cambia donde se use; se avisa antes, con los nombres.

## Límites a respetar
- Los shows actuales dan los mismos cuadros hasta que Juan elija un efecto nuevo (`tests/referencia/`).
- La TV tiene un tope de 800 mA por su fuente y no se toca: prender bloques grandes, pero no toda la tira todo el tiempo.
- Con "Destellos fuertes" apagado, ningún efecto salta ni tiembla rápido, ni pasa del 60 %.
- Los efectos y sonidos propios se guardan junto a los proyectos (no se publican), no en `datos/`, que se puede rehacer.

## A criterio nuestro
Nombres y rangos de los controles, formato en disco, rutas de la API y aspecto, siguiendo la página que ya existe.
