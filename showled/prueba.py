"""El taller: una receta suelta sobre un sonido de una canción, para verla mientras se arma."""
from __future__ import annotations

import numpy as np

from . import paleta
from .compositor import Compositor
from .efectos import TAMANOS, limpiar_receta
from .salida import pared
from .score import DONDE, PARTS, VOCES
from .show import GOLPES

CM = 7                       # distancia típica de la tira a la pared
SE_NOTA, APENAS = 0.35, 0.2  # contraste ya difuminado: desde cuánto se lee la figura
LLENO, CASI_TODA = 0.4, 0.8  # un destello grande: casi toda una pantalla que se prende a la vez
PASO = 0.025                 # un cuadro
MINIMO, LUGARES = 4.0, 6     # segundos que dura lo que se repite, y cuántos pedazos distintos se ofrecen
DE_GOLPE = {i: n for n, i in GOLPES.items()}


def pedazos(c: Compositor, parte: int | None) -> list[tuple[float, float]]:
    """Dónde conviene probar: donde más suena ese sonido, en compases enteros. Sin sonido, lo que lleva a cada drop."""
    r, dura = c.partitura, c.song["duration"]
    beats = [float(b) for b in c.song["beats"]]
    pulsos = 8
    while pulsos * c.periodo < MINIMO:
        pulsos *= 2
    if parte is None:
        out = [(max(0.0, s["start"] - pulsos * c.periodo), s["start"]) for s in c.song["sections"] if s["type"] == "drop" and s["start"] > 2]
        if out:
            return out[:LUGARES]
    todos = [(beats[i], beats[i + pulsos]) for i in range(r.downbeat % 4, len(beats) - pulsos, 4)] or [(0.0, dura)]

    def cuanto(a, b):
        if parte is None:
            return c.senales.valor("volumen", (a + b) / 2, 1, 1)
        if parte in DE_GOLPE:
            return sum(f for t, f, *_ in c.golpes[DE_GOLPE[parte]] if a <= t < b)
        return sum(max(0.0, min(b, y) - max(a, x)) for x, y, p in c.tramos if p == parte)

    out: list[tuple[float, float]] = []
    for a, b in sorted(todos, key=lambda x: -round(cuanto(*x), 1)):  # entre iguales, el primero
        if len(out) == LUGARES or (out and cuanto(a, b) <= 0):
            break
        if all(b <= x or a >= y for x, y in out):
            out.append((a, b))
    return out


class Prueba:
    def __init__(self, compositor: Compositor, pedido: dict):
        """pedido: receta, parte (el sonido, o None para una sola pasada), donde, tamano y lugar (cuál de los pedazos)."""
        c, parte = compositor, pedido.get("parte")
        if isinstance(parte, bool) or (parte is not None and parte not in range(len(PARTS))):
            raise ValueError("Ese sonido no existe")
        p = c.partes[parte] if parte is not None else {"donde": "las dos", "tamano": "normal", "nombre_color": "principal"}
        self.donde, self.tamano = pedido.get("donde") or p["donde"], pedido.get("tamano") or p["tamano"]
        if self.donde not in DONDE or self.tamano not in TAMANOS:
            raise ValueError("Ese lugar o ese tamaño no existe")
        lugar = pedido.get("lugar") or 0
        if isinstance(lugar, bool) or not isinstance(lugar, int):
            raise ValueError("Pedazo inválido")
        self.receta, self.c, self.lugares = limpiar_receta(pedido["receta"]), c, pedazos(c, parte)
        self.lugar = lugar % len(self.lugares)
        self.desde, self.hasta = self.lugares[self.lugar]
        cuando = {"una": True} if parte is None else {"golpe": DE_GOLPE[parte], "separa": 0} if parte in DE_GOLPE else {"sonido": parte}
        self.bloque = {"desde": self.desde, "hasta": self.hasta, "efecto": "prueba", "cuando": cuando, "donde": self.donde,
                       "color": p["nombre_color"], "fuerza": 1.0, "tamano": self.tamano, "sentido": 1}

    def _luz(self, t: float) -> np.ndarray:
        C = np.zeros((self.c.L.n, 3))
        if hecho := self.c.bloque(self.bloque, self.receta, t, *self.c._donde(t)[:2]):
            C = hecho[1] * hecho[0][:, None]
        return np.clip(C, 0, 1)

    def render(self, t: float) -> np.ndarray:
        t = self.desde + (t - self.desde) % (self.hasta - self.desde)  # con el retardo, la vuelta empieza antes o después
        C = self._luz(t)
        return self.c._limitar(np.zeros_like(C), np.zeros(len(C)), C)

    def medir(self) -> dict:
        """Cuánto se lee en la pared (0 a 1) y cuántos destellos grandes hay en el peor segundo."""
        L, t = self.c.L, np.arange(self.desde, min(self.hasta, self.desde + 8), PASO)
        luz = np.array([self.render(float(x)).max(axis=1) for x in t])
        lejos, contraste, peor = luz @ pared(L, CM).T, [], 0
        for d in range(len(L.counts)):
            contraste += [f.max() - f.min() for f in lejos[:, L.dev == d] if f.max() > 0.2]
            llena = (luz[:, L.dev == d] > LLENO).mean(axis=1) > CASI_TODA
            inicios = t[np.flatnonzero(llena & ~np.r_[False, llena[:-1]])]
            peor = max([peor, *(int(((inicios >= a) & (inicios < a + 1)).sum()) for a in inicios)])
        nivel = float(np.mean(contraste)) if contraste else 0.0
        return {"contraste": round(nivel, 2), "nota": "bien" if nivel >= SE_NOTA else "apenas" if nivel >= APENAS else "nada" if not contraste else "poco",
                "destellos": peor}

    def datos(self) -> dict:
        """Lo que necesita la página: qué pedazo se repite y qué sonidos hay para probar."""
        usadas = {p for _, _, p in self.c.tramos}
        return {"desde": self.desde, "hasta": self.hasta, "lugar": self.lugar, "lugares": len(self.lugares), "donde": self.donde, "tamano": self.tamano,
                "sonidos": [{"parte": i, "nombre": PARTS[i][0], "color": paleta.hexa(p["color"]), "pista": "bateria" if i < 3 else "voz" if DE_GOLPE.get(i) == "snare2" else "musica",
                             "usada": i in usadas if i in VOCES else bool(self.c.golpes[DE_GOLPE[i]])} for i, p in enumerate(self.c.partes)], **self.medir()}
