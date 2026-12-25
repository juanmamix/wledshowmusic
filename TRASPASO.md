# Traspaso (25 dic 2026)

Leer primero este archivo, después `docs/superpowers/specs/2026-12-25-interfaz-web-design.md`.

## Estado
- **Etapa 1 de la interfaz: hecha.** Proyectos, reproducción, vista previa, retardo por tira, calibración e ícono.
  Pruebas: `python tests/correr.py`.
- **Probado en las tiras reales:** el patrón y el tema completo, con `tools/patron.py` y `tools/tocar.py`. Juan: "se vio bien".
- **Falta probar con Juan:** la página nueva en las tiras y la calibración.
- **YouTube:** el 25 de diciembre pidió iniciar sesión para comprobar que no es un robot. No esquivar ese control;
  la app lo explica y ofrece cargar el archivo.
- **Demucs:** la opción está en la página, sin probar.

## Próximo paso
Etapa 2: editar secciones, compás y cada sonido (color, figura, lugar, intensidad), con guardado automático y deshacer.
Hay que escribir su plan. `tests/referencia/` asegura que, sin ediciones, el show no cambie.

## Devolución de Juan
- Cada sonido que se repite tiene siempre la misma figura, en el mismo lugar.
- La v2 le encantó en varios efectos; cambiaría otros, todavía sin definir.
- Quiere poder dibujar o editar figuras de forma simple.
- **No tocar la configuración de WLED**, en especial el ahorro de energía de la TV: es una limitación de su fuente.

## No tocar
`C:\Proyectos\wled-show\spike`.
