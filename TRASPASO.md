# Traspaso (25 dic 2026)

Leer primero este archivo, después `docs/superpowers/specs/2026-12-25-interfaz-web-design.md`.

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

## Próximo paso
Aprobado por Juan, en este orden: **taller de efectos** (unas 15 figuras nuevas, grandes y claras, y una sección para crear
propias con un sonido en repetición) y **espectro con parecidos** (marcar un sonido, buscar parecidos y sugerir efectos).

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
