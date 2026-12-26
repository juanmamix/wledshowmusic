"""De un color principal a los colores de cada sonido.

La idea: uno manda, un vecino lo acompaña, el blanco marca los golpes y un acento aparece
poco. El verde y el amarillo ensucian casi cualquier mezcla en tiras LED, así que solo
entran si el principal ya es de esa zona.
"""
from __future__ import annotations

import colorsys
import re

import numpy as np

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
TIPOS = {"acento": "Con acento", "unico": "Un solo color", "contraste": "Más contraste"}
ZONA = (35, 170)  # del amarillo al verde
# puntos de partida para temas nuevos: violeta, azul, rojo, magenta, celeste, naranja
INICIALES = ["#8a2be2", "#1f4bff", "#ff1a2e", "#e01cc8", "#00b4ff", "#ff5a0a"]
BLANCO = (1.0, 1.0, 1.0)


def rgb(color: str) -> tuple[float, float, float]:
    if not isinstance(color, str) or not HEX.match(color):
        raise ValueError("Color inválido")
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def hexa(c) -> str:
    return "#" + "".join(f"{round(255 * float(v)):02x}" for v in c)


def _tono(grados: float, s: float = 1.0) -> tuple:
    return colorsys.hsv_to_rgb(grados % 360 / 360, s, 1.0)


def _mezcla(a, b, k: float) -> tuple:
    return tuple(x * (1 - k) + y * k for x, y in zip(a, b))


def _fuera_de_zona(grados: float) -> float:
    grados %= 360
    if not ZONA[0] < grados < ZONA[1]:
        return grados
    return 28.0 if grados < 100 else 185.0


def _base(principal: str) -> tuple:
    """(principal, vecino, medio, acento)"""
    h, s, _ = colorsys.rgb_to_hsv(*rgb(principal))
    if s < 0.15:  # blanco o gris: lo acompaña un azul frío
        return BLANCO, _tono(215, 0.55), _tono(215, 0.3), _tono(215)
    h, s = h * 360, max(s, 0.75)  # en los LEDs un color lavado se ve blanco
    en_zona = ZONA[0] <= h <= ZONA[1]
    lados = [x for x in (75, -75) if not ZONA[0] < (h + x) % 360 < ZONA[1]] or [75, -75]
    # entre los dos acentos posibles, el más cercano al rojo: es el que más resalta
    lado = min(lados, key=lambda x: min((h + x) % 360, 360 - (h + x) % 360))
    corregir = (lambda g: g % 360) if en_zona else _fuera_de_zona
    acento, vecino, medio = corregir(h + lado), corregir(h - lado * 0.53), corregir(h + lado / 2)
    if min(acento, 360 - acento) < 20:
        acento = 355
    return _tono(h, s), _tono(vecino, s), _tono(medio, s), _tono(acento)


def colores(principal: str, tipo: str = "acento") -> dict:
    """{"partes": un color por parte, en el orden de score.PARTS, "principal", "fondo"} en 0..1."""
    P, V, M, A = _base(principal)
    claro = lambda c, k: _mezcla(c, BLANCO, k)
    if tipo == "unico":
        partes = [claro(P, .45), BLANCO, claro(P, .65), P, P, claro(P, .3), tuple(.6 * v for v in P), claro(P, .8), claro(P, .15), claro(P, .5)]
    elif tipo == "contraste":
        partes = [A, BLANCO, V, P, A, V, M, BLANCO, M, claro(A, .5)]
    elif tipo == "acento":
        partes = [A, BLANCO, claro(P, .6), P, V, claro(P, .35), claro(V, .35), claro(A, .3), M, V]
    else:
        raise ValueError("Paleta desconocida")
    return {"partes": partes, "principal": P, "segundo": V, "fondo": tuple(.5 * v for v in P)}


def sugerir(principal: str) -> list[dict]:
    out = []
    for tipo, nombre in TIPOS.items():
        c = colores(principal, tipo)
        out.append({"tipo": tipo, "nombre": nombre, "partes": [hexa(x) for x in c["partes"][:8]], "fondo": hexa(c["fondo"])})
    return out


def principal_para(notas: list[int], presencia: list[float]) -> str:
    """Un color de partida según la nota que más suena. Es solo para que cada tema arranque distinto."""
    if not len(notas):
        return INICIALES[0]
    peso = np.bincount(np.asarray(notas, dtype=int) % 12, weights=np.asarray(presencia, dtype=float), minlength=12)
    return INICIALES[int(peso.argmax()) * 7 % 12 // 2]
