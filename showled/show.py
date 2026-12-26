"""El show como documento: frases con la luz que piden, y pistas con bloques. Lo arma director.py."""
from __future__ import annotations

import math

from . import paleta
from .efectos import ID, TAMANOS
from .render import TYPES
from .score import DONDE, PARTS, VOCES

PAPELES = ("fondo", "base", "protagonista", "acento", "transicion")  # de atrás hacia adelante
GOLPES = {"bombo": 0, "redoble": 1, "platillos": 2, "agudo": 7, "snare2": 9}
COLORES = ("principal", "segundo", "blanco", *(f"parte:{i}" for i in range(len(PARTS))))


def _numero(v, minimo: float, maximo: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError("Número inválido en el show")
    return max(minimo, min(maximo, v))


def _de(v, opciones, que: str):
    if v not in opciones:
        raise ValueError(f"{que}: no existe «{v}»")
    return v


def _bloque(b: dict, duracion: float) -> dict:
    desde, hasta = _numero(b["desde"], 0, duracion), _numero(b["hasta"], 0, duracion)
    if hasta <= desde:
        raise ValueError("Un bloque termina antes de empezar")
    cuando = b.get("cuando") or {}
    if "golpe" in cuando and set(cuando) <= {"golpe", "separa"}:
        cuando = {"golpe": _de(cuando["golpe"], GOLPES, "Golpe"), "separa": _numero(cuando.get("separa", 0), 0, 64)}
    elif set(cuando) == {"sonido"}:
        _de(cuando["sonido"], (*VOCES, None), "Sonido")  # None: cuando no suena ninguno
    elif cuando != {"una": True}:
        raise ValueError("Falta decir cuándo suena un bloque")
    if not isinstance(b["efecto"], str) or not ID.match(b["efecto"]):
        raise ValueError("Efecto inválido")
    color = b.get("color", "principal")
    if color not in COLORES:
        paleta.rgb(color)
    return {"id": str(b["id"])[:40], "desde": desde, "hasta": hasta, "efecto": b["efecto"], "cuando": dict(cuando),
            "donde": _de(b.get("donde", "las dos"), DONDE, "Dónde"), "color": color, "fuerza": _numero(b.get("fuerza", 1.0), 0, 1.5),
            "tamano": _de(b.get("tamano", "normal"), TAMANOS, "Tamaño"), "sentido": -1 if b.get("sentido") == -1 else 1,
            "trabado": bool(b.get("trabado"))}


def limpiar(show: dict, duracion: float) -> dict:
    try:
        pistas = []
        for p in show["pistas"][:64]:
            bloques = sorted((_bloque(b, duracion) for b in p["bloques"][:2000]), key=lambda b: b["desde"])
            pistas.append({"id": str(p["id"])[:40], "nombre": str(p["nombre"])[:60], "papel": _de(p["papel"], PAPELES, "Papel"),
                           "apagada": bool(p.get("apagada")), "bloques": bloques})
        frases = [{"desde": _numero(f["desde"], 0, duracion), "hasta": _numero(f["hasta"], 0, duracion), "tipo": _de(f["tipo"], TYPES, "Sección"),
                   "energia": int(_numero(f["energia"], 0, 4)), "luz": _numero(f["luz"], 0, 1)} for f in (show.get("frases") or [])[:2000]]
        return {"version": 3, "estilo": str(show.get("estilo") or "")[:40], "semilla": int(show.get("semilla") or 1), "frases": frases, "pistas": pistas}
    except (AttributeError, KeyError, TypeError) as e:
        raise ValueError("El show tiene un dato que no se entiende") from e
