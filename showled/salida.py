"""De los colores a la luz real: cuánta corriente piden y cómo se ven rebotados en la pared."""
from __future__ import annotations

import numpy as np

LEDS_POR_METRO = 30  # con las tiras de Juan da 43 y 24 pulgadas
MA_POR_LED = 55      # lo que supone WLED de fábrica
MA_PLACA = 120       # lo que se lleva la placa


def alto_cm(device: dict) -> float:
    """Alto de la pantalla según el largo de su tira."""
    largo = device["leds"] / LEDS_POR_METRO * 100
    return largo if device.get("tipo") == "linea" else largo / (2 * (float(device.get("aspecto") or 16 / 9) + 1))


def pared(L, cm: float) -> np.ndarray:
    """Matriz (n, n): cuánta luz de cada LED llega a la pared detrás de cada otro. Cada tira ilumina lo suyo."""
    K = np.zeros((L.n, L.n))
    for i, d in enumerate(L.devices):
        m = np.flatnonzero(L.dev == i)
        alto = alto_cm(d)
        p = np.c_[L.u[m] * (d.get("aspecto") or 16 / 9), L.v[m]] * alto
        d2 = ((p[:, None] - p[None]) ** 2).sum(2)
        k = (cm * cm / (cm * cm + d2)) ** 2  # sale y llega de costado: cae con el coseno de cada lado
        K[np.ix_(m, m)] = k / k.sum(1).max()
    return K


def consumo(C: np.ndarray, L, *, gamma: float, brillos: list[float], ma: float = MA_POR_LED) -> list[float]:
    """Miliamperes de cada tira, con la misma cuenta que hace WLED."""
    luz = (np.clip(C, 0, 1) ** gamma).sum(axis=1)
    return [float(luz[L.dev == i].sum() * ma / 3 * b) for i, b in enumerate(brillos)]
