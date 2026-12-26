# Aislar sonidos y motor nuevo: diseño y resultado

Aprobado por Juan el 25 de diciembre ("me cierra, arrancá con aislar sonidos y el motor nuevo"). Después vienen el taller
de efectos y el espectro con parecidos.

## Qué se pensaba y qué dio la medición

La idea era buscar los sonidos por separado en el bajo y en la melodía, con hasta dos a la vez. **No funcionó:** a compases
iguales les daba sonidos distintos más seguido que el motor viejo. Se descartó y quedó un sonido a la vez, buscado en la mezcla.

Lo que sí sirvió (`showled/sonidos.py`):

- Cambiar de sonido tiene un costo (Viterbi). Un medio pulso suelto pegado a otro sonido se absorbe.
- Los compases que suenan casi igual deciden juntos.
- El quinto sonido, que antes quedaba de fondo, ahora es el **sonido E**.
- **Pulso:** si sale muy desparejo se prueban otras velocidades. OVER YOU se leía a 100 y va a 150.

## Medido en cinco canciones de Juan, con el mismo pulso

"Repite" es cuánto coinciden los sonidos en compases iguales, descontado el azar (1 es siempre), contando y sin contar la batería.
"Instantes" son los sonidos que duran un solo medio pulso.

| Canción | Repite, antes | Repite, ahora | Instantes | Cambios por minuto |
|---|---|---|---|---|
| Infected Mushroom | 0,90 / 0,85 | 0,96 / 0,90 | 51 % → 0 % | 40 → 7 |
| Gunslinger | 0,81 / 0,91 | 0,86 / 0,86 | 36 % → 0 % | 56 → 17 |
| OVER YOU | 0,72 / 0,69 | 0,79 / 0,77 | 10 % → 0 % | 15 → 12 |
| Pray For Riddim | 0,76 / 0,66 | 0,73 / 0,62 | 38 % → 0 % | 50 → 18 |
| Red Lips | 0,95 / 0,86 | 1,00 / 0,85 | 38 % → 0 % | 39 → 12 |

La mejora grande es que ya no hay cambios de un instante. Que los sonidos queden mejor reconocidos es una mejora chica, y en
Pray For Riddim repite apenas peor. OVER YOU está medido antes de corregirle el pulso. Que los compases parecidos decidan juntos ayuda
por construcción a esta medida, aunque los parecidos se buscan con otros rasgos.

## Proyectos que ya existen

- No cambian hasta tocar "Volver a analizar". El análisis anterior queda guardado (`analisis-otro.json`) y un botón alterna.
- Si había sonidos corregidos o con otro color o figura, cada letra pasa al sonido nuevo que más coincide en el tiempo.
- El "1" corregido se conserva, salvo que cambie el tempo.

## Aislar

- "Solo" en cada sonido, o la tecla S. Los sonidos A a E se callan fuera de sus tramos, menos mientras se corrige dónde suenan.
- Lo que se oye de un sonido es la música sin la batería **en los momentos en que suena**: no es un instrumento aislado. Los golpes
  se oyen con la batería completa.
- Pistas en `datos/cache/<huella>-<pista>.flac`: música, batería, bajo, voz y resto. Coinciden muestra por muestra con el original y
  saltar en Chrome es igual de exacto que en WAV. En canciones de más de 15 minutos no se guardan, por el espacio.

## Tareas

- [x] 1. `sonidos.py` con pruebas sobre patrones armados. `analysis.py` lo usa.
- [x] 2. `score.py`: sonido E y `render_solo`. Los análisis viejos dan los cuadros de `tests/referencia/`.
- [x] 3. `stems.py` y `proyectos.py`: guardar pistas, volver a analizar, alternar análisis.
- [x] 4. Servidor y página: Solo, escuchar pistas, volver a analizar.
- [x] 5. Pruebas, Chrome, canciones reales, documentación.
