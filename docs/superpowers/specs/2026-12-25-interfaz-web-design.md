# Interfaz web del show de luces: diseño

Estado: aprobado por Juan el 25 de diciembre de 2026. Etapas 1 a 3 construidas. Leer antes `DISENO.md` y `TRASPASO.md`.

## Para qué

Juan quiere usar el show v2 en sus tiras sin comandos: cargar una canción, recibir un show ya armado,
verlo, corregirlo hasta que quede fino y guardarlo para volver a ponerlo.

**Lo que pidió (sus decisiones):**
1. Cargar una canción subiéndola a la app o mandándosela a Claude.
2. Ver el show generado solo, previsualizarlo y editarlo hasta "dejar cada cosa fina".
3. Afinar los retardos de la conexión con las tiras.
4. Elegir temas ya hechos y editados. Cada proyecto se guarda con su canción en una carpeta.
5. Un ícono que ponga en marcha la app y abra la página web.
6. Una página web servida por el servidor v2 existente (enfoque A).
7. No tocar el ahorro de energía de la TV: es una limitación de su fuente.

La estética y el contenido los delegó. Lo marcado **[propuesta]** es decisión nuestra y se puede cambiar.

**No entra:** luces de la PC, uso desde el celular, varios usuarios, edición simultánea, cuentas, y
armar el show en vivo con lo que suene en la PC.

**Sería un fracaso si:** la vista previa no coincide con las tiras; se pierde una edición; reanalizar pisa
lo corregido a mano; o hay que abrir una consola para usarla.

## Enfoques considerados

- **A. Página HTML y JavaScript sin compilación, servida por `showled/server.py`. Elegido por Juan.**
  Agrega poco y reusa los cuadros que el servidor ya manda por WebSocket.
- **B. React o similar.** Ordena mejor una interfaz grande, pero suma Node y un paso de compilación.
- **C. App de escritorio (Electron, pywebview).** Más pesada, y Juan pidió una página web.

## Cómo es hoy

- El servidor ya sube temas, los analiza en segundo plano, guarda secciones, prueba tiras y envía DDP.
  Falta `static/index.html`.
- Con análisis v2 usa `ScoreRenderer` (`showled/score.py`): 8 partes con figura, lugar y color fijos en `PARTS`.
- `ScoreRenderer` **ignora la paleta** (`theme`): un selector de paleta no tendría efecto.
- Las secciones influyen en qué sonidos son A-D, en la batería, en la subida, en el destello del drop y en el final.
- `render(t)` no guarda estado: se puede dibujar cualquier instante, también futuro.
- En pausa no se dibuja nada. Hay un solo `retardo_ms` para todas las tiras.
- `figuras.json` es uno solo para todos los temas.
- Las canciones van a `datos/canciones/<código>/`, carpetas que una persona no reconoce.

**Medido el 25 dic en la PC de Juan:**
- `tests/probar.py` pasa en Windows. Promedio de 44 cuadros/s, pero con intervalo p95 de 47 ms (debería rondar 22).
- `ScoreRenderer._assign` reparte los sonidos A-D según los tipos de sección. Cambiar un solo tipo en el tema de Juan
  los baraja en 15 de 78 casos.
- Las dos tiras (WLED 0.15.4) vuelven a su efecto a los 2,5 s sin señal y tienen un tope de 42 cuadros/s.
- WLED aplica su propio brillo al show: 120 en la TV y 255 en el monitor. La TV tiene activado el ahorro de energía
  del Wi-Fi y un límite de 800 mA; el monitor, el ahorro desactivado y 1500 mA.

## Pantallas

Una sola página, oscura, en castellano rioplatense, pensada para la PC desde 1280 px de ancho.

### Inicio: proyectos

```
 Show de luces                          TV ●  Monitor ●   [Tiras y retardo]
 ┌ Arrastrá una canción o elegí un archivo ┐   [ link de YouTube ] [Bajar]
 └ [ ] Separar instrumentos (más lento)    ┘
 Pray For Riddim VIP      3:10   editado hoy      [Abrir] [⋯]
 Otro tema                4:02   sin editar       [Abrir] [⋯]
```

- El menú ⋯ tiene Renombrar, Duplicar, Abrir carpeta y Borrar. Borrar pide confirmación dentro de la página
  y manda la carpeta a `proyectos/.papelera/`; no la elimina. **[propuesta]**
- Durante el análisis se ve el estado que informa el trabajo. Al terminar abre el proyecto.
- "Separar instrumentos" aparece solo si Demucs está disponible.

### Proyecto: ver y editar

```
 ‹ Proyectos   Pray For Riddim VIP      Guardado ✓  [Deshacer] [Rehacer]
 ┌──────────── TV ────────────┐  ┌─ Monitor ─┐ │ SONIDO A
 │  LEDs en su lugar real      │  │           │ │ [x] Encendido   Color ■
 │                             │  │           │ │ Figura [Barras ▾]
 └─────────────────────────────┘  └───────────┘ │ Dónde  [TV ▾]
 ▶ 1:10.5 / 3:10  [Repetir sección] [Vel. 1×]   │ Intensidad ───●──
                   [Enviar a las tiras: SÍ]     │ [Dibujar a mano]
 Secciones  |intro    |calma|estrofa |subida|drop        |
 Bombo      | ▪ ▪ ▪ ▪                                    |
 Redoble    |   ▪   ▪                                    |
 Sonido A   | ███   ██                                   |
 ... una fila por parte, más "Momentos"
```

**Vista previa.** Siempre la dibuja el motor del servidor; no se copia el motor a JavaScript. Va sin brillo ni gamma y
sin ningún retardo, para que coincida con lo que se oye. En pausa, al mover el cursor o al editar, el servidor manda el
cuadro de ese instante (hoy no lo hace; hay que agregarlo).

**Audio.** La posición tiene que ser exacta también después de saltar. El navegador reproduce una copia WAV que el servidor
genera en `datos/cache/`, no el MP3. Eso evita además que Windows bloquee la carpeta del proyecto al renombrarla.

**Enviar a las tiras.** Interruptor visible: con NO se edita sin encender nada. Arranca en SÍ. En pausa las tiras
quedan apagadas, salvo que se active "Ver el cuadro en las tiras". **[propuesta]** Para que queden apagadas, el servidor
sigue mandando negro mientras haya un proyecto abierto con el envío activo. Con NO, o en el inicio, las suelta y WLED
vuelve a su efecto.

**Teclado.** Espacio reproduce o pausa; flechas mueven un pulso; Ctrl+Z y Ctrl+Y deshacen y rehacen.

## Qué se puede editar

1. **Secciones:** mover un borde (se pega al pulso; con Alt, libre), partir, unir y cambiar el tipo.
   "Volver a las automáticas" restaura las originales.
2. **Cada parte** (bombo, redoble, platillos, sonidos A-D, agudo): encendida o no, color, intensidad (0-150 %),
   figura y dónde (TV, monitor o las dos). Figuras: las ocho actuales, cada una utilizable en cualquier parte,
   más "Dibujo a mano". Hoy cada figura está atada a su lugar en `ScoreRenderer.render`, así que hay que separarlas.
   **Condición:** con los valores de fábrica, cada cuadro sale idéntico al de hoy, y una prueba lo compara contra el
   motor actual. En un lugar nuevo, la figura se adapta a ese perímetro.
3. **Golpes** (bombo, redoble, platillos, agudo): clic en un lugar vacío agrega; seleccionar y Supr borra;
   arrastrar mueve. Se edita la lista final que usa el render, después de aplicar la grilla de medio tiempo.
4. **Sonidos A-D:** cada medio pulso se puede reasignar a A, B, C, D, fondo o silencio, de a uno o por rango.
5. **Momentos:** dibujo a mano que reemplaza todo entre dos tiempos, como ya admite `load_figures`.
   El dibujo usa la lógica de `static/editor.html`, con la cantidad de LEDs y los lados de la configuración real.

6. **Compás:** mover el "1" un pulso y activar o no el medio tiempo (hoy se decide solo, entre 136 y 156 BPM). Si el análisis
   erra el "1", el bombo y el redoble de los drops salen corridos, y es lo primero a corregir en un tema nuevo.
   Corregir el tempo queda afuera. **[propuesta]**

**Los sonidos A-D no se barajan.** El reparto se decide al crear el proyecto y queda guardado; editar secciones no lo cambia.
Es lo que pidió Juan: cada sonido, siempre la misma figura. "Repartir de nuevo" lo recalcula solo si él lo pide.

Cambiar una sección no borra golpes ni reasignaciones hechas a mano: esas correcciones se guardan aparte y se
aplican sobre el resultado automático.

Todo cambio se ve enseguida y se guarda solo, medio segundo después del último cambio. El indicador dice
"Guardando", "Guardado" o el error. Deshacer vale para la sesión abierta.

## Tiras y retardo

Panel global, igual para todos los proyectos:

- Por tira: nombre, IP, LEDs, lados, LED inicial, sentido, "Probar conexión" y **retardo propio**.
- Buscar tiras en la red, patrón de prueba, brillo máximo y estrobos.
- **La app nunca cambia la configuración de WLED** (ahorro de energía, límite de corriente ni brillo). La TV está limitada
  por su fuente; lo dijo Juan el 25 de diciembre. El brillo de WLED solo se muestra.
- Brillo por tira dentro de la app, de 0 a 100 %, que solo puede bajar. Sirve para emparejar el monitor con la TV.
- El ahorro de energía de la TV puede dejar un retardo algo irregular, que el control de retardo no corrige del todo.

**Regularidad.** Los cuadros salen a 40 por segundo, por debajo del tope de WLED, con intervalo p95 de 30 ms o menos en Windows,
medido con `tools/sim_wled.py`. Sin esto, afinar el retardo no sirve.

**Retardo.** Control de -500 a +500 ms por tira, con pasos de 5. Positivo atrasa las luces y negativo las adelanta,
igual que en `tools/tocar.py`. Como las tiras suelen llegar tarde, lo habitual va a ser un valor negativo; el control
lo dice con palabras: "Adelantar 40 ms". El `retardo_ms` anterior pasa como valor inicial de cada tira.

**Calibrar.** El navegador reproduce un clic por segundo y las tiras destellan con cada uno. Se puede probar una tira
o las dos. Juan mueve el control hasta que coincidan. El clic sale por el mismo elemento de audio que las canciones,
para que tenga la misma demora. Con estrobos apagados el destello es suave.

## Proyectos en disco

```
proyectos/
  Pray For Riddim VIP/
    cancion.mp3
    analisis.json      lo automático; no se edita a mano
    proyecto.json      nombre, secciones, partes, golpes, reasignaciones, momentos
  .papelera/
```

- La carpeta `proyectos/` está dentro de la app; se puede cambiar con `--proyectos`. **[propuesta]**
- El nombre de la carpeta es el del proyecto sin los caracteres que Windows no admite; si ya existe, agrega " (2)".
- Cada proyecto tiene un id propio, que no depende del audio, y su copia de la canción. Dos proyectos pueden usar la misma.
  La huella del archivo solo sirve para detectar repetidas. Esto reemplaza a `datos/canciones/`, que todavía no existe
  en esta PC: no hay nada que migrar.
- `proyecto.json` lleva un número de versión. Se escribe a un archivo temporal y después se reemplaza.
- Si `analisis.json` falta o es de otra versión, se rehace sin tocar `proyecto.json`. Una corrección que ya no
  encuentre su golpe (a menos de 60 ms) se ignora y se avisa cuántas fueron.
- Subir una canción que ya existe ofrece abrir ese proyecto o crear otro.
- **Mandársela a Claude:** `python -m showled.importar "tema.mp3" [--nombre N] [--secciones "..."]` crea el mismo tipo
  de proyecto, y aparece en la lista al volver al inicio.
- **Primer proyecto:** se crea con `tema.mp3` y las secciones "usadas en la vista previa" de `DISENO.md`. Son las del
  video v2 y las del show que Juan vio en las tiras el 25 de diciembre ("se vio bien"). No las revisó una por una.

## Ícono

- Acceso directo "Show de luces" en el escritorio, con ícono propio, creado por `tools/instalar_icono.ps1`.
- Arranca el servidor con el Python de `C:\Proyectos\wled-show\.venv`, sin consola, y abre la página cuando responde.
- Si la app ya estaba abierta, solo abre la página. Si otro programa usa el puerto 8765, prueba los siguientes.
- Si no arranca, muestra un cuadro de Windows con el motivo y la ruta del registro, `datos/app.log`.
- Se cierra con "Cerrar la app", o sola tras 10 minutos sin ninguna página abierta y sin trabajos en curso. **[propuesta]**
- Al cerrar o perder la página, las tiras se apagan y a los 2,5 s WLED vuelve a su efecto.

## Errores

- **Tira que no responde:** punto rojo y su nombre; el show sigue en la otra. Se consulta cada 10 s por HTTP, sin frenar el envío.
- **Servidor caído:** aviso fijo, el audio se pausa y la página reintenta. No se descartan los cambios sin guardar.
- **Archivo que no se puede leer o YouTube que falla:** mensaje claro y ninguna carpeta a medias.
- **Dos pestañas:** manda la última en la que se apretó reproducir; las otras se pausan.

## Cómo se comprueba

- Pruebas automáticas con tiras simuladas (`tools/sim_wled.py`): sin ediciones, el render da lo mismo que hoy;
  cambiar secciones no baraja los sonidos; los cuadros salen parejos; cada tipo de edición cambia lo esperado; el retardo de cada tira se cumple; guardar y reabrir da el mismo show;
  reanalizar conserva las correcciones; `tests/probar.py` sigue pasando.
- En el navegador: cargar `tema.mp3`, editar, recargar y ver que quedó.
- Con Juan: calibrar las dos tiras, ver el tema completo y usar el ícono.

## Orden de construcción

1. Proyectos en carpetas, inicio, reproducción, vista previa, retardo por tira con calibración, e ícono. **Ya se puede usar.**
2. Edición de secciones, compás y partes, guardado automático y deshacer.
3. Edición de golpes, sonidos y momentos, y dibujo a mano.

Cada etapa se prueba en las tiras antes de seguir.

## Queda a criterio de quien lo construya

Colores, tipografía y espaciado; división en archivos de JavaScript y CSS; forma de las rutas de la API; formato interno
de las correcciones; y cómo se dibuja la línea de tiempo. Sin dependencias externas en la página: funciona sin internet.
No tocar `C:\Proyectos\wled-show\spike`.

## Agregado del 25 de diciembre: paleta y notas

Después de probar la etapa 1, Juan pidió dos cosas más.

**Paleta.** Los colores eran demasiado variados y dispersos. Quiere elegir un color principal y que la app sugiera la
paleta. Su ejemplo: con violeta van blanco, azul y algún rojo; no van verde ni amarillo.
- Del color principal salen tres sugerencias: "Con acento" (la recomendada), "Un solo color" y "Más contraste".
- El verde y el amarillo solo aparecen si el principal ya está en esa zona o al lado.
- La paleta también tiñe el fondo y las subidas. Se puede cambiar el color de un sonido suelto.
- Los proyectos que ya existen conservan sus colores hasta que él elija. Los nuevos arrancan con una paleta sugerida. **[propuesta]**

**Notas.** Quiere marcar partes con sonidos específicos y dibujar o describir cómo las animaría, para mejorar la app y su
análisis automático.
- Se marcan arrastrando en la fila "Notas". Cada una tiene texto, a qué sonido se refiere y un dibujo opcional sobre los LEDs.
- El dibujo se puede mostrar en el show (es el "momento" de la etapa 3, que se adelanta).
- `python -m showled.notas` las lista junto con lo que detectó el análisis en ese tramo, para que Claude las lea.

## Ajustes al construir la etapa 3

- Golpes y sonidos se editan solo con "Corregir" activo en el panel de ese sonido: así, un clic para saltar nunca cambia nada.
- Un clic sobre un golpe lo saca; no hace falta seleccionarlo y apretar Supr.
- No hay "silencio" aparte del fondo: en las tiras se ven igual.
