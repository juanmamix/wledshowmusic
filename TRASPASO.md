# Traspaso (26 dic 2026)

Leer primero este archivo, después `docs/superpowers/specs/2026-12-26-show-profesional-design.md`: es el rumbo aprobado.

## Estado
- **Etapa 1 de la interfaz: hecha.** Proyectos, reproducción, vista previa, retardo por tira, calibración e ícono.
  Pruebas: `python tests/correr.py`.
- **Probado en las tiras reales:** el patrón y el tema completo, con `tools/patron.py` y `tools/tocar.py`. Juan: "se vio bien".
- **Etapas 2 y 3: hechas.** Color principal con paleta sugerida; edición de sonidos, secciones y compás; golpes y sonidos
  corregidos a mano; dibujo propio por sonido; notas con texto o dibujo; guardado automático y deshacer.
  Probadas en Chrome con tiras simuladas, **no en las tiras reales**.
- **Falta probar con Juan:** la edición en las tiras y la calibración del retardo.
- **YouTube:** el 25 de diciembre pidió iniciar sesión para comprobar que no es un robot. No esquivar ese control;
  la app lo explica y ofrece cargar el archivo.
- **Aislar y motor nuevo: hechos** (plan `docs/superpowers/plans/2026-12-25-aislar-y-motor-nuevo.md`). Probados en Chrome con
  tiras simuladas y cinco canciones de Juan, **no en las tiras reales**. Los proyectos viejos no cambian hasta que toque "Volver a analizar".
- **Demucs:** anda (placa RTX 3070 Ti, 10 a 15 s por canción). Sirve para el pulso, los golpes y escuchar pistas. No sirve para
  encontrar los sonidos: se midió y repetía peor que la mezcla.

- **Show 3, etapa 1: hecha** (plan `docs/superpowers/plans/2026-12-26-etapa-1-motor-y-efectos.md`). Motor por capas y 24 efectos, vista de la
  pared y tope de corriente leído del WLED. Los proyectos siguen en clásico hasta que Juan elija "Nuevo". Medido en seis canciones: el drop es
  lo más luminoso y hay hasta 3 destellos grandes por segundo. Probado en Chrome con tiras simuladas, **no en las tiras reales**.

- **Show 3, etapa 2: hecha** (plan `docs/superpowers/plans/2026-12-26-etapa-2-director.md`). Cuatro estilos, energía y "Otra versión"; ritmo exacto
  (OVER YOU va a 150, no a 100) y la batería primero. Probado en Chrome con tiras simuladas, **no en las tiras reales**.
- **Show 3, etapa 3: hecha** (plan `docs/superpowers/plans/2026-12-26-etapa-3-taller.md`). Página "Efectos": copiar, crear, dibujar dónde prende,
  "Que lo mueva" y usar en cualquier canción. Falta que Juan la pruebe con las tiras.
- **Show 3, etapa 4: hecha** (plan `docs/superpowers/plans/2026-12-26-etapa-4-linea-de-tiempo.md`). "Editar": pistas de bloques con su luz, biblioteca para
  arrastrar, trabar y comparar A/B. Probada en Chrome con tiras simuladas, **no en las tiras reales**.

## Próximo paso
Show 3, **etapa 5 (análisis)** o **6 (tocar y grabar con teclas)**. Antes, que Juan vea las etapas 1 a 4 en las tiras: si los golpes caen a tiempo, si la
vista de la pared coincide y qué efectos se notan. El análisis de canciones quedó para el 27 de diciembre o después.

1. **Recordarle a Juan** que señale en qué parte de Gunslinger pasa esto, y no corregirlo antes de hablarlo:
   - se superponen efectos y, con el rebote en la pared, casi no se notan;
   - un efecto cambia de golpe a otro que dura menos de un segundo y vuelve el anterior.
2. Leer sus notas con `python -m showled.notas` y usarlas para mejorar figuras y análisis. Lo que corrigió a mano
   (`golpes` y `sonidos` en cada `proyecto.json`) también muestra dónde se equivoca el análisis.

## Devolución de Juan
- Cada sonido que se repite tiene siempre la misma figura, en el mismo lugar.
- La v2 le encantó en varios efectos; cambiaría otros, todavía sin definir.
- Quiere poder dibujar o editar figuras de forma simple.
- Los colores le resultaban demasiado variados. Ejemplo: violeta va con blanco, azul y algún rojo; no con verde ni amarillo.
- **No tocar la configuración de WLED**, en especial el ahorro de energía de la TV: es una limitación de su fuente.

## No tocar
`C:\Proyectos\wled-show\spike`.
