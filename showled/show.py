"""El show como documento: pistas con bloques. `basico` arma uno a partir de lo analizado."""
from __future__ import annotations

import math

from . import paleta
from .efectos import DE_FABRICA, ID, TAMANOS
from .score import DONDE, PARTS, VOCES

PAPELES = ("fondo", "base", "protagonista", "acento", "transicion")  # de atrás hacia adelante
GOLPES = {"bombo": 0, "redoble": 1, "platillos": 2, "agudo": 7}
COLORES = ("principal", "segundo", "blanco", *(f"parte:{i}" for i in range(len(PARTS))))
# (efecto, dónde, papel, encendida) de cada parte si no se edita, en el orden de score.PARTS
PARTES = [("martillazo", "tv", "base", True), ("latigazo", "monitor", "acento", True), ("portazo", "monitor", "acento", False),
          ("cometa", "las dos", "protagonista", True), ("boca", "las dos", "protagonista", True), ("pendulo", "las dos", "protagonista", True),
          ("escalera", "las dos", "protagonista", True), ("eco", "las dos", "acento", True), ("marea", "las dos", "protagonista", True)]
# cuánto pesa cada parte y cuánto fondo hay según la sección: lo más fuerte se guarda para el drop
PESO = {"intro": 0.7, "calma": 0.6, "final": 0.6, "estrofa": 0.8, "coro": 0.9, "subida": 0.3, "drop": 1.0}
FONDO = {"intro": 0.55, "calma": 0.7, "final": 0.5, "estrofa": 0.35, "coro": 0.2, "subida": 0.2, "drop": 0.12}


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
    if set(cuando) == {"golpe"}:
        _de(cuando["golpe"], GOLPES, "Golpe")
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
        return {"version": 3, "pistas": pistas}
    except (AttributeError, KeyError, TypeError) as e:
        raise ValueError("El show tiene un dato que no se entiende") from e


def partes(editadas: dict | None) -> list[dict]:
    """Cómo queda cada parte: lo de fábrica con lo editado encima."""
    out = []
    for i, (efecto, donde, papel, encendida) in enumerate(PARTES):
        e = (editadas or {}).get(str(i), {})
        elegido = e.get("efecto")
        out.append({"encendida": e.get("encendida", encendida), "efecto": elegido if elegido in DE_FABRICA else efecto, "donde": e.get("donde") or donde,
                    "papel": papel, "color": e.get("color") or f"parte:{i}", "intensidad": float(e.get("intensidad", 1.0)),
                    "tamano": e.get("tamano") or "normal"})
    return out


def basico(cancion: dict, periodo: float) -> dict:
    """Un show entero: cada sonido y cada golpe con su efecto, fondo, subidas y entradas de los drops.

    Las partes apagadas quedan igual, en una pista apagada, para poder verlas solas.
    """
    secciones = [s for s in cancion["sections"] if s["end"] > s["start"]]

    def pista(id: str, nombre: str, papel: str, bloques: list[dict], apagada: bool = False) -> dict:
        for k, b in enumerate(bloques):
            b["id"] = f"{id}-{k}"
        return {"id": id, "nombre": nombre, "papel": papel, "apagada": apagada, "bloques": bloques}

    pistas = [pista("fondo", "Fondo", "fondo", [
        {"desde": s["start"], "hasta": s["end"], "efecto": "aurora", "cuando": {"una": True}, "color": "segundo", "fuerza": FONDO[s["type"]]} for s in secciones])]
    pistas.append(pista("hueco", "Sin un sonido claro", "protagonista", [
        {"desde": s["start"], "hasta": s["end"], "efecto": "respiracion", "cuando": {"sonido": None}, "fuerza": PESO[s["type"]]}
        for s in secciones if s["type"] in ("drop", "coro")]))
    golpe = {i: n for n, i in GOLPES.items()}
    for i, p in enumerate(partes(cancion.get("partes_nuevo"))):
        pistas.append(pista(str(i), PARTS[i][0], p["papel"], [
            {"desde": s["start"], "hasta": s["end"], "efecto": p["efecto"], "cuando": {"golpe": golpe[i]} if i in golpe else {"sonido": i},
             "donde": p["donde"], "color": p["color"], "fuerza": min(1.5, PESO[s["type"]] * p["intensidad"]), "tamano": p["tamano"],
             "sentido": 1 if k % 2 == 0 else -1} for k, s in enumerate(secciones)], not p["encendida"]))
    entradas = []
    for antes, s, sigue in zip([None, *secciones], secciones, [*secciones[1:], None]):
        largo = s["end"] - s["start"]
        if s["type"] == "subida" and largo > 2 * periodo:
            entradas.append({"desde": s["start"], "hasta": s["end"], "efecto": "carga", "cuando": {"una": True}})
        if s["type"] == "drop" and largo > 4 * periodo and (antes is None or antes["type"] != "drop"):
            entradas.append({"desde": s["start"], "hasta": s["start"] + 4 * periodo, "efecto": "estallido", "cuando": {"una": True}, "tamano": "fuerte"})
        if s["type"] == "subida" and largo > 4 * periodo and sigue and sigue["type"] in ("drop", "coro"):
            entradas.append({"desde": s["end"] - periodo / 2, "hasta": s["end"], "efecto": "apagon", "cuando": {"una": True}})
    # el apagón va aparte: tapa también a la carga que está terminando
    pistas.append(pista("transicion", "Transiciones", "transicion", [b for b in entradas if b["efecto"] != "apagon"]))
    pistas.append(pista("apagon", "Apagones", "transicion", [b for b in entradas if b["efecto"] == "apagon"]))
    return limpiar({"pistas": pistas}, cancion["duration"])
