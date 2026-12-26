"""Espectrograma de un proyecto, para mirarlo y escucharlo a la vez.

    python tools/espectrograma.py "proyectos/Mi tema"
    python tools/espectrograma.py "proyectos/Mi tema" 165 0.144    dibuja un pulso fijo: tempo y segundo del primer "1"

Deja en proyectos/Mi tema/espectrograma/:
    visor.html       la página: suena, se acerca y se marcan recuadros. Es un solo archivo, sin servidor
    general.png      la canción entera
    tramo-*.png      de a 12 segundos, con más detalle
"""
from __future__ import annotations

import base64
import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from showled.visible import CPS, F_MAX, F_MIN, FILAS, SR, decibeles, frecuencias, techo

RANGO_DB = 60
MARCAS_HZ = (30, 60, 120, 250, 500, 1000, 2000, 4000, 8000, 16000)
# paleta "magma": la luminosidad siempre sube, así que más claro es siempre más fuerte
MAGMA = ((0, 0, 4), (20, 14, 54), (59, 15, 112), (100, 26, 128), (140, 41, 129), (183, 55, 121),
         (222, 73, 104), (247, 112, 92), (254, 159, 109), (254, 207, 146), (252, 253, 191))


def leer(archivo: Path) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(archivo), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, dtype=np.float32)


def a_grises(db: np.ndarray) -> np.ndarray:
    return (np.clip((db - techo(db)) / RANGO_DB + 1, 0, 1) * 255).astype(np.uint8)


def colores() -> np.ndarray:
    x = np.linspace(0, 1, len(MAGMA))
    return np.stack([np.interp(np.linspace(0, 1, 256), x, c) for c in zip(*MAGMA)], axis=1).astype(np.uint8)


def reloj(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}"


def lamina(gris: np.ndarray, desde: float, hasta: float, ancho: int, alto: int, analisis: dict, paso: float) -> Image.Image:
    izq, arr, aba = 70, 46, 30
    img = Image.new("RGB", (izq + ancho + 12, arr + alto + aba), (18, 18, 20))
    d = ImageDraw.Draw(img)
    letra = ImageFont.load_default(15)
    trozo = gris[::-1, int(desde * CPS):int(hasta * CPS)]
    img.paste(Image.fromarray(colores()[trozo]).resize((ancho, alto), Image.Resampling.BILINEAR), (izq, arr))
    x = lambda s: izq + (s - desde) / (hasta - desde) * ancho
    y = lambda f: arr + alto * (1 - np.log(f / F_MIN) / np.log(F_MAX / F_MIN))
    for f in MARCAS_HZ:
        d.line([(izq - 5, y(f)), (izq, y(f))], fill=(190, 190, 190))
        d.text((izq - 9, y(f)), f"{f // 1000}k" if f >= 1000 else str(f), fill=(210, 210, 210), font=letra, anchor="rm")
    for s in np.arange(np.ceil(desde / paso) * paso, hasta, paso):
        d.line([(x(s), arr + alto), (x(s), arr + alto + 5)], fill=(190, 190, 190))
        d.text((x(s), arr + alto + 8), reloj(s), fill=(210, 210, 210), font=letra, anchor="ma")
    if hasta - desde < 30:  # pulsos: raya larga en el primero de cada compás
        for i, t in enumerate(analisis["beats"]):
            if desde <= t < hasta:
                uno = i % 4 == analisis["downbeat"]
                d.line([(x(t), arr - (14 if uno else 6)), (x(t), arr - 1)], fill=(255, 255, 255) if uno else (130, 130, 130))
    for s in analisis["sections"]:
        if s["end"] > desde and s["start"] < hasta:
            a = x(max(s["start"], desde))
            d.line([(a, 6), (a, arr - 1)], fill=(110, 200, 230))
            d.text((a + 5, 6), s["type"], fill=(210, 210, 210), font=letra)
    return img


def en_texto(datos: bytes, tipo: str) -> str:
    return f"data:{tipo};base64,{base64.b64encode(datos).decode()}"


def visor(gris: np.ndarray, cancion: Path, nombre: str, analisis: dict, marcas: list[dict]) -> str:
    tejas = []
    for a in range(0, gris.shape[1], 2000):
        b = io.BytesIO()
        Image.fromarray(gris[::-1, a:a + 2000]).save(b, "WEBP", quality=88)
        tejas.append(en_texto(b.getvalue(), "image/webp"))
    # opus declara su propio relleno inicial: al decodificarlo, el segundo 0 queda en su lugar
    cmd = ["ffmpeg", "-v", "error", "-i", str(cancion), "-vn", "-c:a", "libopus", "-b:a", "160k", "-f", "ogg", "-"]
    audio = subprocess.run(cmd, capture_output=True, check=True).stdout
    datos = {"nombre": nombre, "cps": CPS, "fmin": F_MIN, "fmax": F_MAX, "filas": FILAS, "duracion": gris.shape[1] / CPS,
             "marcas": MARCAS_HZ, "rango": RANGO_DB, "marcas_guardadas": marcas, "colores": colores().tolist(), "tejas": tejas, "audio": en_texto(audio, "audio/ogg"),
             "beats": analisis["beats"], "downbeat": analisis["downbeat"], "secciones": analisis["sections"]}
    plantilla = Path(__file__).with_name("espectrograma.html").read_text(encoding="utf-8")
    return plantilla.replace("/*DATOS*/null", json.dumps(datos, ensure_ascii=False).replace("</", "<\\/"))


def main(carpeta: Path, tempo: float = 0, primero: float = 0) -> None:
    proyecto = json.loads((carpeta / "proyecto.json").read_text(encoding="utf-8"))
    analisis = json.loads((carpeta / "analisis.json").read_text(encoding="utf-8"))
    cancion = carpeta / proyecto["cancion"]
    y = leer(cancion)
    if tempo:  # solo para dibujar: no cambia el análisis guardado
        analisis["beats"], analisis["downbeat"] = np.arange(primero, len(y) / SR, 60 / tempo).round(3).tolist(), 0
    gris, dur = a_grises(decibeles(y)), len(y) / SR
    guardadas = carpeta / "marcas.json"
    marcas = json.loads(guardadas.read_text(encoding="utf-8")) if guardadas.exists() else []
    salida = carpeta / "espectrograma"
    salida.mkdir(exist_ok=True)
    lamina(gris, 0, dur, 2400, 620, analisis, 10).save(salida / "general.png")
    for a in range(0, int(dur), 12):
        lamina(gris, a, min(a + 12, dur), int(1700 * (min(a + 12, dur) - a) / 12), 800, analisis, 1).save(salida / f"tramo-{a:03d}s.png")
    (salida / "visor.html").write_text(visor(gris, cancion, proyecto["nombre"], analisis, marcas), encoding="utf-8")
    print(salida / "visor.html")


if __name__ == "__main__":
    main(Path(sys.argv[1]), *map(float, sys.argv[2:4]))
