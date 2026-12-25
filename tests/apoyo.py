"""Piezas compartidas por las pruebas: tema sintético, análisis ya hecho y tiras simuladas."""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tools")) if p not in sys.path]
REFERENCIA = ROOT / "tests" / "referencia"
FIGURAS = [
    {"para": "BOMBO", "efecto": "crece", "tiras": [{"#ff1f00": "0-15,60"}, {"#00e6ff": "3-9"}]},
    {"para": "SONIDO A", "efecto": "gira", "tiras": [{"#26ff00": "0-20"}, {}]},
    {"para": "MOMENTO", "efecto": "parpadea", "desde": 20, "hasta": 24, "tiras": [{"#ffffff": "0-90"}, {}]},
]


def analisis() -> dict:
    """Análisis del tema sintético, guardado para no repetirlo en cada prueba."""
    with gzip.open(REFERENCIA / "analisis.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def tiempos(cancion: dict) -> np.ndarray:
    return np.arange(0.05, cancion["duration"], 0.63)


def tema_corto(destino: Path, segundos: float = 24.0) -> Path:
    """Los primeros segundos del tema sintético: alcanza para analizar y es rápido."""
    import soundfile as sf
    import tema_de_prueba

    mezcla, _, _ = tema_de_prueba.build()
    sf.write(destino, mezcla[:int(segundos * tema_de_prueba.SR)], tema_de_prueba.SR)
    return destino
