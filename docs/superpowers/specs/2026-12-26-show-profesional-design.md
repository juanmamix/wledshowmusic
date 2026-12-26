# Show de luces 3: de reaccionar a componer

Estado: **aprobado por Juan el 26 de diciembre de 2026.** Vio el video de la etapa 0 y pidió seguir con la 1. Juan pidió pensarlo como un software profesional de animaciones
audiorítmicas, "incluso si tenés que cambiar gran parte de todo". Reemplaza a `2026-12-26-taller-de-efectos-design.md`;
los quince efectos y el taller quedan adentro.

## 1. La idea
Hoy cada sonido prende siempre la misma figura: la app **reacciona**. Un programa profesional **compone**: como conoce el tema
entero, decide qué se ve en cada frase, prepara el drop, deja momentos oscuros y guarda lo más fuerte para cuando importa.

Quien lo usa es una sola persona, sin experiencia en luces, con dos tiras. Sería un fracaso si: el show automático no mejora a
simple vista; se vuelve un programa difícil; se ve bien en la página y no en la pared; o se pierde algo de lo que ya corrigió.

## 2. Qué limita a los shows de hoy
Medido el 26 de diciembre sobre copias de cinco canciones de Juan, sin la mezcla larga (análisis actual, motor 1).

| Problema | Medición |
|---|---|
| Casi nada se mueve | Del 9 al 17 % de la luz viene de figuras que se desplazan. El resto prende, crece o se apaga en su lugar |
| El drop no es el punto más alto | En 3 de 5 es más oscuro que otra parte (Infected: drop 0,17, estrofa 0,30). En Gunslinger, drop, estrofa y coro dan casi lo mismo |
| El redoble tapa todo | El monitor entero destella de 23 a 131 veces por minuto, y hasta 6 en un segundo. En Gunslinger es donde más pasa |
| Se pierde en la pared | "Dos puntos que giran" baja de 0,57 a 0,20 de contraste al difuminar mucho; "Desde abajo", de 0,98 a 0,71 |
| Los destellos blancos no rinden | La TV entera en blanco pide unos 1.850 mA y el tope es 800: WLED la baja a menos de la mitad |
| Sobra margen | La mitad del tiempo la TV usa menos de 110 mA. El motor tarda 0,1 ms por cuadro y tiene 25; veinte capas con estela tardan 0,7 |

El consumo y la pared son estimaciones: el primero usa los 55 mA por LED configurados en WLED; la distancia real a la pared no está medida.

Además, por diseño: suena un solo sonido A-E a la vez, cada parte tiene una figura para todo el tema, y no se puede decir "acá, esto".

## 3. Qué hacen los profesionales y qué tomamos

| Programa | Lo que lo hace profesional | Lo que tomamos |
|---|---|---|
| xLights (secuenciador) | Efectos como bloques en una línea de tiempo, marcas de tiempo, capas que se mezclan, curvas que mueven un parámetro | Bloques, capas y curvas |
| SoundSwitch, rekordbox | Arman el show según las frases del tema, con estilos por sección, y después se corrige | El director automático con estilos |
| Resolume (visuales) | Cualquier parámetro puede seguir al audio o al pulso | "Que lo mueva el sonido", en cualquier control |
| grandMA3 (consolas) | Se guardan referencias a presets, no valores; recetas; velocidades comunes | Efectos y paletas por referencia: cambiás uno y cambia donde se usa |
| Animación gráfica | Aceleración, anticipación, un protagonista por vez | Curvas de movimiento y efectos que **llegan** al golpe |

**La ventaja que tenemos:** al conocer el tema de antemano, un efecto puede empezar antes del sonido y caer justo en el golpe. Uno que
escucha en vivo siempre llega después.

## 4. Principios
1. **Mismo sonido, misma identidad.** Es lo que pidió Juan: figura, lugar y color fijos. Lo que cambia con la música es la energía:
   tamaño, velocidad, brillo y cuánto acompaña.
2. **Un protagonista por vez**, más un acento y un fondo. Cuando entra un acento, lo demás baja.
3. **La oscuridad es parte del show.** Lo más fuerte se guarda para el drop.
4. **Lo automático y lo manual son lo mismo:** bloques. Todo lo que arma el director se puede tocar, y lo tocado queda trabado.
5. **Manda la pared,** no la pantalla.
6. **Simple primero.** Se puede usar sin abrir nunca la línea de tiempo.

## 5. Caminos posibles
- **A. Núcleo nuevo dentro de esta app. Recomendado.** Se conserva lo que anda (análisis, envío a las tiras, retardo, proyectos,
  paletas, servidor) y se reemplaza el corazón: motor, armado automático, línea de tiempo y panel.
- **B. Sumar efectos al motor actual** (el plan anterior). Es rápido, pero no arregla el drop flojo, el redoble que tapa ni la falta de composición.
- **C. Pasarse a xLights** y mandarle nuestro análisis. Ya tiene muchos efectos y línea de tiempo, pero está pensado para casas con muchos
  modelos, está en inglés, y se pierde el armado automático y la vista de la pared. Queda como exportación posible, no ahora.
- **D. Rehacer todo como programa de escritorio.** Meses rehaciendo lo que ya funciona, sin que las luces se vean mejor.

## 6. Cómo queda por dentro

```
canción ─ análisis ─┬ señales   curvas: graves, melodía, wub, volumen
                    ├ golpes    bombo, redoble, platillos, agudos
                    └ forma     pulso, frases, secciones, energía
                              │
   estilo + paleta ──── DIRECTOR ───► show (pistas y bloques) ◄── edición, grabar tocando
                                            │
   efectos (recetas) ─────────────── COMPOSITOR ──► salida ──► tiras y vista previa
```

| Módulo | Hace | Estado |
|---|---|---|
| `analysis.py`, `sonidos.py`, `stems.py` | Análisis | Se conservan |
| `motor.py`, `wled.py`, `layout.py`, `config.py`, `proyectos.py`, `server.py`, `paleta.py` | Reloj, envío, tiras, disco, rutas, colores | Se conservan y amplían |
| `senales.py` | Señales con subida y caída suaves, y golpes, de lo ya analizado | Nuevo |
| `efectos.py` | Piezas, recetas de fábrica y su dibujo | Nuevo |
| `show.py` | Formato, validación y edición de pistas y bloques | Nuevo |
| `compositor.py` | `Compositor(cancion, layout, show, efectos).render(t)`, sin estado | Nuevo |
| `director.py` | `armar(cancion, estilo, semilla, trabados) -> show` | Nuevo |
| `salida.py` | Consumo estimado, reparto de la luz y vista de la pared | Nuevo |
| `score.py` | Show clásico | Queda sin cambios hasta que Juan diga que ya no lo usa |

**Shows actuales.** Cada proyecto tiene dos versiones, "clásico" y "nuevo", y se alterna con un botón, como ya pasa con el análisis. El
clásico da los mismos cuadros de hoy (`tests/referencia/`). Las correcciones de golpes, sonidos, secciones y compás valen para los dos.

### El show
```json
{"version": 3, "estilo": "concierto", "semilla": 7,
 "pistas": [{"id": "p1", "nombre": "Bombo", "papel": "base", "apagada": false, "bloques": [
   {"id": "b12", "desde": 70.5, "hasta": 96.1, "efecto": "martillazo", "cuando": {"golpe": "bombo", "llega": true},
    "donde": "tv", "color": "acento", "fuerza": 0.9, "ajustes": {"ancho": 0.4},
    "mueve": {"ancho": {"con": "wub", "cuanto": 0.6, "sube": 0.02, "baja": 0.15}},
    "trabado": false}]}]}
```
- Los tiempos van en segundos, porque el audio no cambia aunque se corrija el pulso. Al editar se pegan al pulso.
- `cuando`: en cada golpe de una clase, cada N pulsos, mientras suena un sonido A-E, o una vez al empezar el bloque.
- `color` es un papel de la paleta (principal, vecino, acento, blanco) o uno fijo. Cambiar la paleta tiñe todo.
- `papel`: fondo, base, protagonista, acento, transición. Define el orden de las capas y quién baja cuando entra otro.

### Efectos
Una receta tiene de una a tres capas. Cada capa combina:

| Pieza | Opciones |
|---|---|
| Forma | bloque, dos enfrentados, espejo, franja vertical, franja horizontal, de pantalla a pantalla, onda, chispas, bruma, dibujo propio |
| Sale desde | principio, final, medio, puntas |
| Movimiento | quieto, avanza, va y viene, crece, salta, tiembla, sigue al sonido |
| Curva | pareja, acelera, frena, rebota |
| Llegada | sale con el golpe, o llega con el golpe |
| Borde y estela | neto, suave, con cola; estela de 0 a 1 |
| Duración | 1/4 a 8 pulsos |
| Color | del papel, hacia el blanco, desde el blanco, dos colores |

Cualquier número puede ser fijo, seguir una señal o seguir una curva dibujada a lo largo del bloque. La estela se calcula mirando instantes
anteriores, así `render(t)` sigue sin estado y saltar en la canción es exacto.

**De fábrica, 24**, cada uno en suave, normal y fuerte:
- Golpes: Explosión, Martillazo, Portazo, Latigazo, Salto de pantalla, Eco.
- Graves y wubs: Respiración, Boca, Sube y baja, Péndulo, Mitades, Mordida.
- Melodía: Cometa, Marea, Escalera, Cinta (sigue la nota), Espejo.
- Fondos: Brasas, Aurora, Horizonte.
- Transiciones: Carga, Temblor, Apagón, Estallido.

Un efecto entra a la lista solo si su contraste, ya difuminado, es de 0,35 o más. Quedan afuera de esa regla los fondos y destellos.

### Compositor y salida
- Orden: fondo, base, protagonista, acento, transición, maestro. Mezclas: encima, sumar, recortar.
- **Hacer lugar:** un acento baja lo que tiene debajo al 35 % y lo devuelve en 150 ms. Así se lee cada golpe en vez de encimarse.
- **Luz disponible:** se estima el consumo de cada tira con lo que informa WLED, solo lectura. Si un cuadro se pasa, se baja primero
  el fondo y último el acento. La vista previa muestra ese mismo resultado.
- **Destellos:** nunca más de tres de pantalla casi entera por segundo. Con "Destellos fuertes" apagado, ninguno, y tope del 60 %.
- **Vista de la pared:** difumina según la distancia, que Juan elige una vez comparando con lo que ve. También vale para medir los efectos.

### Director
1. **Frases y energía.** Parte las secciones en frases de 8 compases y les pone energía de 0 a 4 según volumen, graves y golpes.
2. **Reparto de identidades.** A cada sonido y golpe le asigna efecto, lugar y papel de color para todo el tema: lo percusivo, efectos cortos;
   lo sostenido, los que siguen la señal; lo grave, abajo y en la TV; lo agudo, arriba y en el monitor.
3. **Quién manda en cada frase.** El sonido más presente es protagonista. Los demás acompañan a menos del 40 % o callan.
4. **Cuánta luz.** Calma 0,05-0,10; estrofa 0,12-0,18; subida de 0,10 a 0,30; drop 0,30-0,40; último drop, un poco más. El drop siempre es lo
   más luminoso, y el movimiento crece con la energía.
5. **Batería con criterio.** El redoble deja de prender el monitor entero en cada golpe: es un acento de media pantalla. El destello
   completo se reserva para entradas de drop y, como mucho, una vez cada 8 compases.
6. **Transiciones.** La subida acelera (1, 1/2, 1/4 de pulso), hay medio pulso a oscuras y el drop estalla. Cada 8 compases, un remate corto.
7. **Diálogo entre pantallas.** Drop: juntas. Estrofa: pregunta y respuesta. Calma: una sola.
8. **Variación.** En frases repetidas cambia la dirección o se suma un detalle, sin cambiar la identidad. El segundo drop agrega una capa.
9. **Repetible.** La misma semilla da el mismo show. "Otra versión" la cambia y respeta lo trabado.

Estilos al empezar: **Concierto** (el de dubstep), **Fluido** (todo se desliza, sin destellos), **Mínimo** (pocas figuras, mucha oscuridad) y **Fiesta**.
Cada uno es un archivo con estos números, para poder afinarlos con lo que Juan vea en la pared.

## 7. Cómo se usa
```
 ‹ Proyectos   Gunslinger        [Armar] [Editar] [Efectos] [Tocar]          TV ●  Monitor ●
 ┌ Biblioteca ┐ ┌──────────────── pared ────────────────┐ ┌ Bloque ───────────┐
 │ Golpes     │ │        [ TV ]         [ Monitor ]      │ │ Martillazo        │
 │  Martillazo│ │                                       │ │ Dónde  [TV ▾]     │
 │  Portazo   │ │                                       │ │ Tamaño ──●── [≈]  │
 │ Wubs …     │ └───────────────────────────────────────┘ │  lo mueve: Wub    │
 │ Míos …     │  ▶ 1:10.5   [Como en la pared] [A/B]      │ Llega al golpe [x]│
 └────────────┘ intro  │ calma │ subida ◢│ DROP          └───────────────────┘
  Bombo         ▂▂▂▂▂▂▂▂        ▂ ▂▂▂▂▂▂ ▐████████████▌🔒
  Protagonista          ~~~~~~          ▐▞▞▞▞▞▐▚▚▚▚▚▚▌   cada bloque muestra
  Acentos                  ·   ·    ·   ▐ ▌ ▐ ▌ ▐ ▌ ▐    su luz en el tiempo
  Transición                      ◢◢◢◢▌█
```
- **Armar.** Estilo, paleta, energía y "Otra versión". Alcanza para tener un buen show sin editar.
- **Editar.** Arrastrar un efecto a la línea de tiempo; mover, estirar, copiar y repetir bloques; trabar; pista sola o apagada; varios a la vez.
  Cada bloque se dibuja con la luz real que produce: el show se *ve* sin reproducirlo.
- **Efectos.** El taller aprobado: crear y duplicar efectos con un sonido en repetición.
- **Tocar.** Suena el tema, apretás teclas y cada una dispara un efecto. Queda grabado como bloques pegados al pulso.
- El botón **[≈]** al lado de un control abre "Que lo mueva": señal, cuánto y qué tan suave.
- **A/B** compara dos versiones en el mismo punto. Deshacer vale para todo.

## 8. Etapas
Cada una se instala por separado, sirve sola y se prueba en las tiras antes de seguir. Cada una tendrá su plan.

| Etapa | Qué recibe Juan | Cómo se sabe que está bien |
|---|---|---|
| **0. Prueba** | Un video con sonido de un minuto de "Pray For Riddim VIP": show de hoy y show nuevo, en vista de pared. Código descartable | Juan lo ve y dice si va por ahí. **Si no convence, no se cambia la app** |
| **1. Motor y efectos** | Los 24 efectos, movimiento con curvas, "llega al golpe", hacer lugar, luz disponible y vista de la pared. Se eligen desde el panel actual | El clásico da cuadros idénticos; cada efecto pasa la medida de pared; menos de 5 ms por cuadro |
| **2. Director** | "Armar" con cuatro estilos y "Otra versión" | En las cinco canciones el drop es lo más luminoso, hay 3 destellos grandes por segundo como máximo y más del 50 % de la luz se mueve |
| **3. Taller** | Página "Efectos" con sonido en repetición y "Que lo mueva" | Juan crea uno y lo usa en dos canciones |
| **4. Línea de tiempo** | "Editar" con bloques | Mover, copiar y trabar; "Otra versión" no toca lo trabado; guardar y reabrir da el mismo show |
| **5. Análisis** | Señales por instrumento, remates y energía por frase; espectro con parecidos | Medido contra lo de hoy en las mismas cinco canciones |
| **6. Tocar** | Grabar con teclas y curvas dibujadas | Lo grabado cae en el pulso, descontando el retardo |

La etapa 5 es el análisis que Juan dejó para el 27: se puede adelantar, porque las demás usan señales que ya existen. Las pistas separadas
servirían para **mover** efectos, no para reconocer sonidos: eso ya se midió y repetía peor.

## 9. Riesgos
- **Que el director no guste.** Por eso existen la etapa 0, los estilos en archivos y el botón para volver al clásico.
- **Que se vuelva complicado.** "Armar" tiene que alcanzar solo; lo demás está en otra solapa.
- **Que el análisis se equivoque de sección.** El director hereda ese error. Corregir la sección rearma solo esa parte.
- **Que la vista de la pared no coincida.** Se ajusta con Juan mirando las tiras, en la etapa 1.
- **Dos motores a la vez.** Se acepta por un tiempo; el clásico se quita cuando Juan lo diga.

## 10. Límites que siguen
No cambiar la configuración de WLED ni el ahorro de energía de la TV. No publicar canciones, `proyectos/` ni `datos/`. No tocar `spike/`. La carpeta
de Juan y GitHub se actualizan solo cuando lo aprueba. Sin dependencias externas en la página.

**Afuera:** luces de la PC, celular, varios usuarios, armar en vivo con lo que suene en la PC, y otros equipos DMX.
