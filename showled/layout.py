"""Geometría de las tiras: cada tira es el perímetro de una pantalla.

Orden canónico de una tira: arranca en la esquina inferior izquierda y va en
sentido horario (mirando la pantalla de frente): sube por la izquierda, cruza
arriba hacia la derecha, baja por la derecha y vuelve por abajo.
"""
from __future__ import annotations

import numpy as np


def default_sides(leds: int, aspect: float = 16 / 9) -> list[int]:
    """Reparte los LEDs en [izquierda, arriba, derecha, abajo] según la proporción."""
    horiz = int(round(leds * aspect / (2 * (aspect + 1))))
    rest = leds - 2 * horiz
    left = rest // 2
    return [rest - left, horiz, left, horiz]


def canonical_positions(sides: list[int], aspect: float) -> np.ndarray:
    """(u, v) de cada posición canónica. u: izquierda->derecha, v: abajo->arriba, en 0..1."""
    left, top, right, bottom = sides
    pts = []
    pts += [(0.0, (i + 0.5) / left) for i in range(left)]
    pts += [((i + 0.5) / top, 1.0) for i in range(top)]
    pts += [(1.0, 1 - (i + 0.5) / right) for i in range(right)]
    pts += [(1 - (i + 0.5) / bottom, 0.0) for i in range(bottom)]
    return np.array(pts, dtype=float).reshape(-1, 2)


class Layout:
    """Coordenadas de todos los LEDs, concatenadas en el orden de los dispositivos.

    s     : 0 en el centro de abajo, 1 en el centro de arriba (simétrico)
    ang   : 0..1 dando la vuelta a la pantalla en sentido horario desde abajo al centro
    u, v  : posición dentro de la pantalla
    x     : posición horizontal en la pieza (0..1) para barridos entre pantallas
    dev   : índice de la tira
    """

    def __init__(self, devices: list[dict]):
        self.devices = devices
        self.counts = [int(d["leds"]) for d in devices]
        order = sorted(range(len(devices)), key=lambda i: devices[i].get("orden", i))
        widths = [np.sqrt(c) for c in self.counts]
        gap = 0.06 * sum(widths)
        total = sum(widths) + gap * (len(devices) - 1)
        x0, acc = [0.0] * len(devices), 0.0
        for i in order:
            x0[i] = acc / total
            acc += widths[i] + gap
        cols = {k: [] for k in ("s", "ang", "u", "v", "x", "dev")}
        for i, d in enumerate(devices):
            n = self.counts[i]
            if d.get("tipo") == "linea":  # LEDs de la PC (RAM, coolers): una columna de abajo a arriba
                v = (np.arange(n) + 0.5) / n
                u = np.where(np.arange(n) % 2 == 0, 0.0, 1.0) if n < 4 else np.full(n, 0.0)
                cols["u"].append(u)
                cols["v"].append(v)
                cols["ang"].append(v / 2)
                cols["s"].append(v)
                cols["x"].append(np.full(n, x0[i] + widths[i] / total / 2))
                cols["dev"].append(np.full(n, i))
                continue
            aspect = float(d.get("aspecto") or 16 / 9)
            sides = d.get("lados")
            if not sides or sum(sides) != n:
                sides = default_sides(n, aspect)
            canon = canonical_positions(sides, aspect)
            step = -1 if d.get("antihorario") else 1
            phys = (int(d.get("inicio", 0)) + step * np.arange(n)) % n  # LED i -> canónica
            uv = canon[phys]
            u, v = uv[:, 0], uv[:, 1]
            # distancia recorrida por el perímetro desde el centro de abajo, horario
            w, h = aspect, 1.0
            per = 2 * (w + h)
            d_along = np.where(
                v == 0.0, np.where(u <= 0.5, (0.5 - u) * w, per - (u - 0.5) * w),
                np.where(u == 0.0, w / 2 + v * h,
                         np.where(v == 1.0, w / 2 + h + u * w, w / 2 + h + w + (1 - v) * h)))
            ang = (d_along / per) % 1.0
            cols["u"].append(u)
            cols["v"].append(v)
            cols["ang"].append(ang)
            cols["s"].append(1 - np.abs(2 * ang - 1))
            cols["x"].append(x0[i] + u * widths[i] / total)
            cols["dev"].append(np.full(n, i))
        for k, val in cols.items():
            setattr(self, k, np.concatenate(val) if val else np.zeros(0))
        self.n = sum(self.counts)
        self.rank = np.zeros(len(devices), dtype=int)
        for r, i in enumerate(order):
            self.rank[i] = r

    def split(self, frame: np.ndarray) -> list[np.ndarray]:
        out, a = [], 0
        for c in self.counts:
            out.append(frame[a:a + c])
            a += c
        return out
