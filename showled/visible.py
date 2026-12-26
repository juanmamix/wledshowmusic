"""Qué se ve en el espectrograma con el corte puesto: eso muestran las luces, el resto es para el oído.

El corte se mide contra lo más fuerte de la canción, con los agudos realzados: es el mismo que se mueve en el visor
de tools/espectrograma.py, que usa esta cuenta.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import stft

VERSION = 1  # subir cuando cambie cómo se mide: se vuelve a medir solo
SR = 44100
CPS = 100  # columnas por segundo
F_MIN, F_MAX, FILAS = 30.0, 16000.0, 480
REALCE = 3.0  # dB por octava: la música pierde energía hacia los agudos y sin esto no se verían
# ventana larga en graves (separa notas), corta en agudos (separa golpes)
VENTANAS = (8192, 4096, 1536)
CORTES = (160, 900)  # Hz donde se pasa de una a otra, fundidas a lo largo de una octava para que no quede un escalón
CORTE = -10.0  # dB: lo eligió Juan mirando y escuchando
TECHO_MINIMO = -90.0  # dB: por debajo es silencio, no la parte fuerte de una canción
FPS = 50  # cuadros por segundo de lo que se guarda
BANDAS = {"sub": (30, 70), "bajos": (30, 160), "medios": (160, 5000), "agudos": (1000, 16001), "aire": (5000, 16001), "todo": (0, 16001)}


def frecuencias() -> np.ndarray:
    return np.geomspace(F_MIN, F_MAX, FILAS)


def _pedazo(y: np.ndarray, columnas: int) -> np.ndarray:
    f_sal = frecuencias()
    out = np.zeros((FILAS, columnas), dtype=np.float32)
    # cuánto pesa cada ventana en cada fila
    pasa = [np.clip(np.log2(f_sal / c) + 0.5, 0, 1) for c in CORTES]
    pesos = (1 - pasa[0], pasa[0] * (1 - pasa[1]), pasa[1])
    for n, peso in zip(VENTANAS, pesos):
        f, _, z = stft(y, SR, nperseg=n, noverlap=n - SR // CPS, nfft=max(n, 4096), boundary="zeros", padded=True)
        mag = np.abs(z)
        cols = np.clip(np.arange(columnas), 0, mag.shape[1] - 1)
        for i in np.flatnonzero(peso):
            # en agudos una fila abarca varias frecuencias: se queda con la más fuerte
            a, b = np.searchsorted(f, [f_sal[i] * 2 ** (-0.5 / 53), f_sal[i] * 2 ** (0.5 / 53)])
            if b - a >= 2:
                fila = mag[a:b].max(axis=0)
            else:
                k = np.clip(np.searchsorted(f, f_sal[i]), 1, len(f) - 1)
                p = (f_sal[i] - f[k - 1]) / (f[k] - f[k - 1])
                fila = mag[k - 1] * (1 - p) + mag[k] * p
            out[i] += peso[i] * fila[cols]
    return 20 * np.log10(out + 1e-9) + REALCE * np.log2(f_sal / 1000)[:, None].astype(np.float32)


def decibeles(y: np.ndarray, trozo: float = 60) -> np.ndarray:
    """[fila, columna] en dB; la fila 0 es la más grave. La columna c está centrada en c / CPS segundos.
    De a `trozo` segundos, para no llenar la memoria."""
    paso, borde, largo = SR // CPS, 10, int(trozo * CPS)  # borde: columnas de más, para que las ventanas no noten el corte
    total, partes = len(y) // paso + 1, []
    for c in range(0, total, largo):
        antes, n = min(c, borde), min(largo, total - c)
        con = y[(c - antes) * paso:(c + n + borde) * paso]
        con = np.pad(con, (0, max(0, max(VENTANAS) - len(con))))
        partes.append(_pedazo(con, antes + n)[:, antes:])
    return np.concatenate(partes, axis=1)


def techo(db: np.ndarray) -> float:
    """Lo más fuerte de la canción, sin contar algún pico suelto."""
    return max(TECHO_MINIMO, float(np.percentile(db, 99.8)))


def medir(y: np.ndarray) -> dict:
    """{"fps", una curva por banda, "cubre"}, de 0 a 100. Cada banda dice cuánto pasa el corte lo más fuerte que tiene
    (0: no se ve nada); cubre es qué parte de toda la imagen queda a la vista."""
    db = decibeles(y)
    sobra = db - techo(db) - CORTE
    f, junta = frecuencias(), CPS // FPS
    sobra = sobra[:, :sobra.shape[1] // junta * junta]
    de_a = lambda x, como: como(x.reshape(-1, junta), axis=1) if len(x) else x
    out = {"fps": FPS}
    for nombre, (a, b) in BANDAS.items():
        x = np.clip(sobra[(f >= a) & (f < b)].max(axis=0) / -CORTE, 0, 1)
        out[nombre] = np.ceil(100 * de_a(x, np.max)).astype(int).tolist()
    out["cubre"] = np.round(100 * de_a((sobra > 0).mean(axis=0), np.mean), 1).tolist()
    return out
