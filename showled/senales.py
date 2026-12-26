"""Señales continuas de una canción (0..1), para mover los efectos con la música. Salen de lo ya analizado."""
from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import maximum_filter1d

CURVAS = {"volumen": "loud", "graves": "bass", "melodia": "melody", "wub": "wobble", "grunido": "growl", "nota": "pitch"}


class Senales:
    def __init__(self, cancion: dict):
        self.fps = cancion["fps"]
        self.curvas = {n: np.clip(np.asarray(cancion[k], dtype=float), 0, 1) for n, k in CURVAS.items()}
        # el wub se mide contra lo más fuerte de su entorno, para que use todo el recorrido
        wub = self.curvas["wub"]
        self.curvas["wub"] = np.minimum(1, wub / np.maximum(0.25, maximum_filter1d(wub, size=int(3 * self.fps) | 1)))
        self._hechas: dict[tuple, np.ndarray] = {}

    def _suavizada(self, nombre: str, sube: float, baja: float) -> np.ndarray:
        clave = (nombre, sube, baja)
        if clave not in self._hechas:
            ks, kb = (math.exp(-1 / (x * self.fps)) if x > 0 else 0.0 for x in (sube, baja))
            y, out = 0.0, []
            for x in self.curvas[nombre].tolist():
                k = ks if x > y else kb
                y = x + (y - x) * k
                out.append(y)
            self._hechas[clave] = np.array(out)
        return self._hechas[clave]

    def valor(self, nombre: str, t: float, sube: float = 0.0, baja: float = 0.0) -> float:
        """sube y baja: segundos que tarda en seguir a la música en cada sentido."""
        c = self.curvas[nombre] if not (sube or baja) else self._suavizada(nombre, sube, baja)
        return float(c[min(len(c) - 1, max(0, int(t * self.fps)))]) if len(c) else 0.0
