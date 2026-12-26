# Show de luces WLED

## Usar la app
Doble clic en **Show de luces**, en el escritorio. Tarda unos segundos y abre la página.

- **Cargar:** arrastrá una canción a la página, o pegá un link de YouTube. El show se arma solo.
- **Retardo:** en "Tiras y retardo", tocá Empezar y mové cada control hasta que el destello y el clic coincidan.
- **Colores:** elegí un color principal y una de las tres paletas que sugiere. Las canciones nuevas ya vienen con una.
- **Cada sonido:** tocá su nombre (Bombo, Sonido A) para cambiarle color, figura, lugar e intensidad, o apagarlo.
- **Show clásico o nuevo:** arriba de todo en el panel de la canción. El nuevo trae 26 efectos por capas: en el panel de cada
  sonido se elige Efecto, Tamaño y Dónde. Cada show guarda lo suyo, así que podés ir y volver.
- **Estilo (show nuevo):** Concierto, Fluido, Mínimo o Fiesta, con energía suave, normal o fuerte. "Otra versión" reparte otros efectos;
  Ctrl+Z vuelve a la de antes, y lo que elegiste a mano se queda. Manda la batería: las melodías acompañan.
  La primera vez que abrís una canción con el show nuevo, mide el ritmo: separa la batería y tarda unos 10 segundos.
- **Efectos (el taller):** botón "Efectos" arriba a la derecha, o "Taller" al lado del efecto de un sonido. Elegís una canción y un sonido, y se
  repite ese pedazo mientras cambiás el efecto. Los que trae la app se copian; los tuyos se guardan solos y sirven en todas las canciones.
  Podés dibujar dónde prende y, con el botón ≈, hacer que la música mueva el ancho o la fuerza. "Usar en…" se lo pone a ese sonido.
- **Editar bloque por bloque (show nuevo):** "Editar", al lado del título. Cada fila es una pista y cada bloque muestra la luz que hace. Arrastrá
  un bloque para moverlo o de una punta para estirarlo; arrastrá un efecto de la lista a una pista para agregarlo, o sobre un bloque para
  cambiárselo. Lo que tocás queda trabado (borde amarillo) y "Otra versión" no lo cambia. "Míos 1" y "Míos 2" son para agregar cosas encima.
  Con Mayús elegís varios. Ctrl+C copia, Ctrl+V pega en la aguja, Ctrl+D repite, Supr borra, Alt suelta el pulso.
- **Comparar dos versiones:** en el panel de la canción, abajo de "Otra versión". Va y vuelve entre la A y la B en el mismo punto.
- **Como en la pared:** debajo de las pantallas. Muestra la luz ya mezclada en vez de cada LED. La distancia de las tiras a la
  pared se ajusta en "Tiras y retardo".
- **Solo:** en el panel de un sonido, "Solo" muestra únicamente sus luces y te deja oír solo ese sonido. En "Se oye" podés
  elegir la canción entera, la batería, el bajo, la voz o el resto. La primera vez separa las pistas: tarda unos segundos.
- **Volver a analizar:** en los proyectos de antes, al final del panel de la canción. Conserva lo que corregiste, y el mismo
  lugar te deja ir y volver entre el análisis nuevo y el anterior.
- **Secciones:** arrastrá sus bordes, o tocá una para cambiarle el tipo, partirla o unirla.
- **Corregir golpes:** en el panel de Bombo, Redoble, Platillos o Agudo, tocá "Corregir golpes". En su fila, un clic
  agrega o saca un golpe, y arrastrarlo lo mueve.
- **Corregir sonidos:** en Sonido A a E, "Corregir dónde suena". Arrastrá en un hueco para marcarlo, o sobre un tramo para borrarlo.
- **Dibujo propio:** en Figura, elegí "Dibujo propio" y pintá los LEDs. Sale cada vez que suena ese sonido.
- **Notas:** arrastrá en la última fila para marcar un pedazo. Escribí o dibujá cómo lo animarías.
- **Acercar:** rueda del mouse sobre la línea de tiempo; con Shift se corre hacia los costados.
- **Teclas:** espacio reproduce o pausa; las flechas saltan un pulso; S aísla el sonido elegido; Ctrl+Z deshace y Ctrl+Y rehace.
- **Guardado:** se guarda solo, en cada cambio.
- **Cerrar:** "Cerrar la app", al pie del inicio. También se cierra sola tras 10 minutos sin ninguna página abierta.
- **Dónde queda todo:** `proyectos/`, una carpeta por canción. Lo borrado va a `proyectos/.papelera/`. Las pistas separadas
  ocupan unos 100 MB por canción en `datos/cache/`; se pueden borrar, se rehacen solas.

Si no abre, el motivo queda en `datos/app.log`. Si movés la carpeta de lugar, rehacé el ícono:

```
powershell -ExecutionPolicy Bypass -File tools\instalar_icono.ps1
```

Por consola, con el Python de `C:\Proyectos\wled-show\.venv`:

```
python -m showled                                   la app, con los mensajes a la vista
python -m showled.importar "tema.mp3" --nombre "X"  agrega un proyecto
python -m showled.notas                             las notas, con lo que detectó el análisis en cada una
python tests/correr.py                              todas las pruebas, con tiras simuladas
```

## Video de vista previa (no necesita las tiras)
En la carpeta `show-wled`, con Python instalado:

```
pip install -r requirements.txt
python -m showled.preview "tema.mp3" --salida vista.mp4
```

- Si en vez del MP3 le pasás un video, aparece dentro de la TV.
- `--desde 60 --hasta 90` hace solo ese tramo.
- `--secciones "0:intro 0:32:subida 1:10:drop"` corrige las secciones a mano.
- `--foto pieza.jpg --pantalla x,y,ancho,alto` (una por tira, en fracciones de 0 a 1) usa tu pieza de fondo.
- `--demucs` separa los instrumentos (necesita `torch` y `demucs` instalados).

## Dibujar tus figuras
Abrí `static/editor.html` en el navegador (o la página que te pasé), pintá, tocá "Copiar para mandar" y
pegá el texto en `figuras.json`. Después:

```
python -m showled.preview "tema.mp3" --figuras figuras.json
```
