"""Señales continuas de una canción (0..1), para mover los efectos con la música. Salen de lo ya analizado."""
from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import maximum_filter1d, uniform_filter1d

from . import visible

CURVAS = {"volumen": "loud", "graves": "bass", "melodia": "melody", "wub": "wobble", "grunido": "growl", "nota": "pitch"}
CALMA = (2.0, 3.5)  # qué parte de la imagen (en %) queda a la vista en una zona calma, y desde cuánta ya no lo es
MIRA, CAMBIA = 4.0, 3.0  # segundos que se promedian para decidirlo, y los que tarda en entrar o salir


class Senales:
    def __init__(self, cancion: dict):
        self.fps = cancion["fps"]
        self.curvas = {n: np.clip(np.asarray(cancion[k], dtype=float), 0, 1) for n, k in CURVAS.items()}
        # el wub se mide contra lo más fuerte de su entorno, para que use todo el recorrido
        wub = self.curvas["wub"]
        self.curvas["wub"] = np.minimum(1, wub / np.maximum(0.25, maximum_filter1d(wub, size=int(3 * self.fps) | 1)))
        self._hechas: dict[tuple, np.ndarray] = {}
        self.corte = bool(cancion.get("visible"))  # si se midió qué pasa el corte del espectrograma
        if self.corte:
            self._lo_visible(cancion["visible"])

    def _lo_visible(self, v: dict) -> None:
        """Suma a las curvas cuánto se ve de cada banda (ve_sub, ve_medios...) y calma: 1 donde casi no se ve nada."""
        cuadro = (np.arange(len(self.curvas["volumen"])) / self.fps * v["fps"]).astype(int)

        def curva(nombre: str) -> np.ndarray:
            x = np.append(np.asarray(v[nombre], dtype=float), 0.0)  # después del final no se ve nada
            return x[np.minimum(cuadro, len(x) - 1)]

        self.curvas.update({f"ve_{b}": curva(b) / 100 for b in visible.BANDAS})
        cubre = uniform_filter1d(curva("cubre"), int(MIRA * self.fps) | 1)
        self.curvas["calma"] = uniform_filter1d(np.clip((CALMA[1] - cubre) / (CALMA[1] - CALMA[0]), 0, 1), int(CAMBIA * self.fps) | 1)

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
