"""El show como documento: frases con la luz que piden, y pistas con bloques. Lo arma director.py."""
from __future__ import annotations

import math

from . import paleta
from .efectos import ID, TAMANOS
from .render import TYPES
from .score import DONDE, PARTS, VOCES

PAPELES = ("fondo", "base", "protagonista", "acento", "transicion")  # de atrás hacia adelante
GOLPES = {"bombo": 0, "redoble": 1, "platillos": 2, "agudo": 7, "snare2": 9}
CADA = (0.25, 0.5, 1, 2, 4, 8, 16)  # pulsos
MIAS = {"mios_a": "Míos 1", "mios_b": "Míos 2"}  # las pistas que el director deja vacías, para lo que se agrega a mano
PISTAS = ("fondo", "velas", "sub", "hueco", "remate", "transicion", "apagon", *(str(i) for i in range(len(PARTS))), *MIAS)
MINIMO = 0.05  # segundos: un pedazo más corto no se llega a ver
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
    elif set(cuando) == {"cada"}:
        _de(cuando["cada"], CADA, "Cada cuánto")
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


def recortar(bloques: list[dict], desde: float, hasta: float, marcar: bool = False) -> list[dict]:
    """Los mismos bloques, sin lo que cae entre desde y hasta. marcar: que cada pedazo recuerde el bloque entero, para seguir por donde iba."""
    out = []
    for b in bloques:
        if b["hasta"] <= desde or b["desde"] >= hasta:
            out.append(b)
            continue
        entero = {"de": b.get("de") or [b["desde"], b["hasta"]]} if marcar else {}
        if desde - b["desde"] >= MINIMO:
            out.append({**b, "hasta": desde, **entero})
        if b["hasta"] - hasta >= MINIMO:
            out.append({**b, "desde": hasta, "id": f'{b["id"].split("@")[0][:28]}@{hasta:g}', **entero})
    return out


def propios(bloques: list[dict], duracion: float) -> list[dict]:
    """Los bloques puestos a mano: {"pista", ...} o, para un lugar que queda sin nada, {"pista", "desde", "hasta", "vacio"}."""
    out: list[dict] = []
    for b in bloques:
        _de(b["pista"], PISTAS, "Pista")
        if b.get("vacio"):
            uno = {"id": str(b["id"])[:40], "desde": _numero(b["desde"], 0, duracion), "hasta": _numero(b["hasta"], 0, duracion), "vacio": True}
            if uno["hasta"] <= uno["desde"]:
                raise ValueError("Un bloque termina antes de empezar")
        else:
            uno = _bloque(b, duracion)
            uno.pop("trabado")
        suyos = recortar([x for x in out if x["pista"] == b["pista"]], uno["desde"], uno["hasta"])
        out = [x for x in out if x["pista"] != b["pista"]] + suyos + [{**uno, "pista": b["pista"]}]
    if len({b["id"] for b in out}) < len(out):
        raise ValueError("Hay dos bloques con el mismo nombre")
    return sorted(out, key=lambda b: (PISTAS.index(b["pista"]), b["desde"]))


def encimar(pistas: list[dict], bloques: list[dict] | None, ajustes: dict | None = None) -> list[dict]:
    """Las pistas del director con lo puesto a mano encima, más las propias. ajustes: {pista: {"apagada"}}."""
    out = []
    for p in [*pistas, *({"id": k, "nombre": n, "papel": "acento", "apagada": False, "bloques": []} for k, n in MIAS.items())]:
        suyos, quedan = [b for b in bloques or [] if b["pista"] == p["id"]], p["bloques"]
        for b in suyos:
            quedan = recortar(quedan, b["desde"], b["hasta"], marcar=True)
        quedan = sorted([*quedan, *({**b, "trabado": True} for b in suyos if not b.get("vacio"))], key=lambda b: b["desde"])
        out.append({**p, "bloques": quedan, "apagada": p["apagada"] or bool((ajustes or {}).get(p["id"], {}).get("apagada"))})
    return out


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
