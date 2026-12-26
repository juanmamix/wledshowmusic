# Base de sonidos: qué se ve en el espectrograma y cómo suena

La arman Juan (escucha) y Claude (mira y mide). Sirve para pasar después cada figura a código.
**Una figura vale recién cuando Juan la confirma de oído.** Hasta entonces es una hipótesis de lo que se ve.

Para verla: `python tools/espectrograma.py "proyectos/<canción>"` y abrir `espectrograma/visor.html` en esa carpeta.
En Gunslinger se agregan `165 0.144` (tempo y segundo del primer "1"). El control "Mostrar solo lo que supere" esconde lo que suena más bajo, y "Oír solo lo que se ve" también lo calla.

## Figuras

Estado: **sí** = lo dijo Juan de oído; **pendiente** = solo lo vio Claude.

| Id | Qué es | Cómo se ve | Dónde (Gunslinger) | Juan |
|---|---|---|---|---|
| F1 | Bombo | Raya vertical con cola que cae de unos 250 a 50 Hz | 0:36.51; en 0:36.87 suena junto con el "snare 2" | sí |
| F2 | Redoblante | Raya vertical ancha desde 180 Hz hasta arriba, sin cola grave | 0:35.78 | sí |
| F3 | Bajo sostenido | Banda horizontal fija en 46 Hz, con otra en 92 | 0:11.8 a 0:23.4 | pendiente |
| F4 | Subbass con ritmo | Bloques en 46 Hz, uno por corchea. Cada nota arranca con un chasquido finito de 700 Hz para arriba: es la "parte aguda" que marcó Juan | 0:35.97, 0:36.33, 0:36.64 | sí |
| F5 | Subida (buildup) | Líneas que se curvan hacia arriba juntas; la grave va de 46 a unos 130 Hz | 0:23.4 a 0:31.4 | sí |
| F6 | Golpes que se aceleran al final de la subida | Bombos que pasan de uno por pulso a dos | desde 0:30.7 | sí |
| F7 | Silencio con voz antes del drop | Líneas paralelas onduladas, con el grave vacío | 0:31.8 a 0:35.0 | sí |
| F8 | Sinte que marca el inicio de una parte | Rectángulo relleno, de bordes netos, encima del subbass | 0:35.07 a 0:35.43, 0:38.05 a 0:38.33 | sí |
| F9 | Remate A | El bajo de 46 Hz desaparece y aparece una barra en 80 Hz | 0:40.5 a 0:40.9 | sí |
| F10 | Remate B: irrumpe, corta el drop y lo retoma con una variante rítmica chica, para no perder interés | Líneas que caen en diagonal, con agudos llenos y voz | 0:46.0 a 0:46.7 | sí |
| F11 | Melodía del segundo drop | Escalones entre 700 Hz y 3 kHz | 1:57 a 2:05 | pendiente |
| F12 | Cola de platillo o impacto | Nube de agudos que baja despacio | 0:00 a 0:05 | pendiente |
| F13 | Ruido que anuncia un golpe | Nube de agudos que crece | 0:09.5 a 0:11.7 | pendiente |
| F14 | "Snare 2": golpe de otro instrumento más una voz | Raya ancha de agudos y, unos 70 ms después, rayitas horizontales entre 250 Hz y 2,6 kHz | 0:36.13 a 0:36.33 | sí |

## Qué se muestra y qué solo se oye

**Regla de Juan (26 dic):** con el control del espectrograma en **-10 dB** quedan los rasgos que las luces tienen que mostrar. Lo que está
por debajo es detalle para el oído y no se representa. En el show Nuevo desde el 26 dic.

El corte se mide contra el percentil 99,8 de la canción, con +3 dB por octava (`showled/visible.py`, que también usa el visor). Sin ese realce no es el mismo corte.

| Canción | Imagen que queda | Tiempo sin nada visible |
|---|---|---|
| Gunslinger | 9,0 % | 15 % |
| OVER YOU | 8,2 % | 17 % |
| Infected Mushroom | 11,8 % | 11 % |
| Pray For Riddim | 9,2 % | sin medir |

En Gunslinger, los drops dejan 13 a 15 % de la imagen y la calma o el final, menos de 1 %.

**En el show Nuevo** (el Clásico no lo usa; las mezclas de más de 15 minutos tampoco):

- Las melodías y el fondo siguen lo que se ve; donde no se ve nada, no prenden. Lo puesto a mano prende siempre.
- Los golpes que no pasan el corte en su zona se descartan.
- El subgrave (30-70 Hz) tiene su luz abajo en la TV. Se apaga 0,15 s antes de cada bombo: sin eso, el bombo resaltaba mucho menos.
- Donde queda a la vista menos del 2 % de la imagen (promedio de 4 s) hay velas: una cada cuatro LEDs, lentas, con el color principal,
  a unos 8 de 255. **Falta que Juan las vea en las tiras.** La fuerza está en `director.py`, pista "velas".

Correlación entre la luz real (con la gamma) y la parte de la imagen que queda a la vista:

| Canción | Antes | Ahora |
|---|---|---|
| Gunslinger | 0,25 | 0,42 |
| OVER YOU | 0,39 | 0,55 |
| Pray For Riddim | 0,12 | 0,30 |
| Infected Mushroom | 0,51 | 0,50 |

## Reglas que ya se probaron

Sobre las pistas separadas con Demucs, mirando los primeros 90 ms de cada corchea. Los umbrales salieron de los ejemplos de Juan en Gunslinger
(dB de volumen eficaz en ventanas de 8 ms); en otra canción hay que volver a calibrarlos. "Agudos" es 5-14 kHz.

| Sonido | Pista | Regla | En sus ejemplos |
|---|---|---|---|
| Bombo | batería | 50-110 Hz por encima de -14 dB | -1; los demás golpes, -29 o menos |
| Redoblante | batería | 180-400 Hz por encima de -19 y agudos por encima de -32, sin bombo | -6 y -16 |
| Golpe de voz | voz | 200-4000 Hz por encima de -24 dB | -19 a -22; sin voz, -36 o menos |
| Subbass | bajo | Una nota por corchea; el chasquido llega unos 44 ms **después** de la corchea | mediana de 32 notas |

### Las reglas en la app (`showled/ritmo.py`, show nuevo)

Los umbrales fijos de arriba solo sirven en Gunslinger. En la app cada canción pone los suyos:

- **Bombo:** los graves de los bombos forman un grupo arriba; el corte va en el hueco que queda abajo. Se compara con los 6 segundos de cada lado,
  para no perder los bombos de una parte más baja.
- **Redoblante:** además del chasquido necesita cuerpo (180-400 Hz). Sin cuerpo es un platillo. Encima de un bombo solo vale si en ese lugar del compás se repite.
- **Snare 2:** una voz que entra de golpe y vuelve en el mismo lugar del compás, en al menos la mitad de 9 compases seguidos. Se busca en la pista de voz,
  porque a veces suena sin batería debajo.

Contra la frase del drop, en 56 compases (sin el último de cada 8, que cambia):

| | Antes | Ahora |
|---|---|---|
| Redoblantes de más | 127 | 10 |
| Bombos de más | 43 | 7 |
| "Snare 2" encontrados | 0 de 104 | 92 de 104 |

Falla conocida: el último bombo del remate A (compás D, pulso 4) sale como redoblante, 8 de 8. Tiene 7 dB menos de graves que los demás y bastante cuerpo.

El "snare 2" y el redoblante se parecen en la batería (-14 contra -6 en 180-400 Hz). Lo que los separa con seguridad es la voz.

## Gunslinger (Bemah Flip)

**Pulso, medido:** 165,0 BPM fijos, primer "1" en 0,144 s. Cada compás dura 1,4545 s y los cambios grandes caen cada 8 compases (11,64 s).

| Desde | Hasta | Qué se ve | Lo que dice hoy el análisis |
|---|---|---|---|
| 0:00.1 | 0:11.8 | Impacto que se apaga y ruido que crece | intro, calma, subida |
| 0:11.8 | 0:23.4 | Bajo sostenido, sin bombo | drop |
| 0:23.4 | 0:31.4 | Subida con bombo en cada pulso | coro |
| 0:31.8 | 0:35.05 | Corte con voz | coro |
| 0:35.05 | 1:21.6 | Primer drop (32 compases) | coro |
| 1:21.6 | 1:33.2 | Descanso | calma |
| 1:33.2 | 1:44.9 | Vuelve el bajo sostenido | estrofa |
| 1:44.9 | 1:56.5 | Segunda subida y corte con voz | coro |
| 1:56.5 | 2:43.05 | Segundo drop (32 compases) | coro |
| 2:43.05 | 2:59 | Final que se apaga | final |

**La frase del drop.** Los dos drops repiten una frase de 4 compases. Contado con las reglas de arriba sobre los 64 compases:

```
pulso          1  .  2  .  3  .  4  .
compás A       B     v     S     v        B = bombo
compás B       B     Bv    S     v        S = redoblante
compás C       B     v     S     v  B     v = snare 2 (golpe con voz)
compás D       B     Bv    S  B  B        remate A
```
El subbass suena en casi todas las corcheas. En el compás C, un sinte (F8) sostiene justo después del primer bombo.

- Redoblante en el pulso 3: 62 de 64 compases. Bombo en el pulso 1: 64 de 64.
- Voz en el pulso 2: 57 de 64. En el pulso 4: 52 de 64; en la primera D de cada 8 no está porque ahí va el remate.
- Bombo en el pulso 2: siempre en B y D (32 de 32), casi nunca en A y C (1 de 32).
- Bombo en la última corchea de C: 16 de 16. Lleva hacia el remate.
- Cada 8 compases la frase D cambia: el remate A se alterna con el B, donde la voz suena casi todo el compás.

**Repetición, medida:** los compases 41 a 56 (0:58.3 a 1:21.6) son casi iguales a los 97 a 112 (2:19.8 a 2:43.05): parecido de 0,95 a 0,98
sobre 1. La primera mitad del segundo drop (1:56.5 a 2:19.8) es distinta: parecido de 0,62 a 0,75 con su equivalente del primero.

**Error encontrado en `analisis.json`:** el "1" de cada compás está mal hasta 0:05 y desde 1:25 hasta el final. En las partes tranquilas
el detector pierde un pulso (cuenta 0,395 s en vez de 0,364). Sin corregir todavía.

**Errores de batería en `analisis.json`:** en 60 de los 62 compases con redoblante en el pulso 3, la app marca también un bombo que la regla no ve.
De los 143 bombos que da la regla, la app tiene 115. El golpe con voz no lo distingue: lo mezcla con redoblantes. Sin corregir todavía.

**Notas de Juan (26 dic):** 12, en `proyectos/Liquid Stranger - Gunslinger (Bemah Flip)/marcas.json`.
