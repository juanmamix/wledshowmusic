"""Guarda cuadros del motor para detectar cambios de aspecto sin querer.

Correr solo cuando el cambio de aspecto es a propósito:  python tests/hacer_referencia.py
"""
import gzip
import json
import tempfile
from pathlib import Path

import numpy as np
from apoyo import FIGURAS, REFERENCIA, analisis, tiempos

import soundfile as sf
import tema_de_prueba
from showled import analysis
from showled.layout import Layout
from showled.score import ScoreRenderer
from showled.server import DEFAULT_CONFIG
from showled.sources import ffmpeg_path

if not (REFERENCIA / "analisis.json.gz").exists():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "t.wav"
        mezcla, _, _ = tema_de_prueba.build()
        sf.write(ruta, mezcla, tema_de_prueba.SR)
        datos = analysis.analyze(analysis.decode(str(ruta), ffmpeg_path()))
    with gzip.open(REFERENCIA / "analisis.json.gz", "wt", encoding="utf-8") as f:
        json.dump(datos, f)
cancion, capa = analisis(), Layout(DEFAULT_CONFIG["devices"])
cuadros = {}
for nombre, opciones in {"normal": {}, "suave": {"strobes": False}, "figuras": {"figures": FIGURAS}}.items():
    r = ScoreRenderer(cancion, capa, **opciones)
    cuadros[nombre] = np.array([r.render(float(t)) for t in tiempos(cancion)])
np.savez_compressed(REFERENCIA / "cuadros.npz", **cuadros)
print({k: v.shape for k, v in cuadros.items()})
