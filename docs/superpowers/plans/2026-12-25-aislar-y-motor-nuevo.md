# Aislar sonidos y motor nuevo: diseño y plan

Aprobado por Juan el 25 de diciembre ("me cierra, arrancá con aislar sonidos y el motor nuevo"). Después vienen el taller
de efectos y el espectro con parecidos.

## Por qué

- Los sonidos A a D salían de la mezcla completa aunque se separaran los instrumentos.
- Se elegía un solo sonido por medio pulso, entre cinco grupos fijos. En Gunslinger, el 39 % de los tramos duraba un medio
  pulso (0,2 s) y el 26 % era un "va y vuelve", que es justo lo que Juan notó.

## Motor nuevo (`showled/sonidos.py`)

- Busca sonidos por capa: **bajo** y **melodía** (voz + resto). Sin Demucs hay una sola capa, **mezcla**.
- La cantidad de sonidos (2 a 4 por capa) es la que mejor se repite a los 2 y a los 4 compases. Los de menos del 4 % se reparten.
- Cambiar de sonido tiene un costo (Viterbi). Un sonido de un solo medio pulso pegado a otro se absorbe; suelto entre silencios, queda.
- Hasta dos sonidos a la vez, uno por capa. De fábrica el bajo va en la TV y la melodía en el monitor, para que no se tapen.
- Hay hasta ocho sonidos: A a H (partes 3 a 6 y 8 a 11).

**Medido** en cuatro canciones de Juan: "va y vuelve" de 26, 18, 19 y 3 % a 0 %. Qué tan igual suena cada sonido a los 8 compases
(distancia que el motor no usa para elegir): bajo 0,22 / 0,25 / 0,94 / 0,11 contra 0,12 / 0,10 / 0,28 / 0,14 de antes.
En OVER YOU no mejora el bajo, sí la melodía.

## Proyectos que ya existen

- No cambian hasta tocar "Volver a analizar". El análisis anterior queda guardado y un botón alterna entre los dos.
- Si había sonidos corregidos o con otro color o figura, cada letra pasa al sonido nuevo que más coincide en el tiempo.
- El "1" corregido se conserva aunque el análisis nuevo lo cuente distinto.

## Aislar

- "Solo" en cada sonido: se ven únicamente sus luces y se oye su pista. Los sonidos A a H se oyen solo cuando suenan.
- Pistas en `datos/cache/<huella>-<pista>.flac`: batería, bajo, voz, resto y melodía. Se rehacen solas si faltan.
- En canciones de más de 15 minutos no se guardan pistas, por el espacio: el solo muestra las luces con la canción entera.

## Tareas

- [ ] 1. `sonidos.py` con pruebas sobre patrones armados. `analysis.py` lo usa.
- [ ] 2. `score.py`: capas, hasta ocho sonidos, `render_solo`. Los análisis viejos dan los cuadros de `tests/referencia/`.
- [ ] 3. `stems.py` y `proyectos.py`: guardar pistas, volver a analizar, alternar análisis.
- [ ] 4. Servidor y página: Solo, escuchar pistas, volver a analizar.
- [ ] 5. Pruebas, Chrome, tus canciones reales, documentación.
