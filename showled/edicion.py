"""Lo que se corrige a mano en un proyecto: forma y validación.

La página manda siempre la edición completa. Lo que falta o es None queda en automático.
"""
from __future__ import annotations

import math

from . import paleta, show as documento
from .director import DE_ENTRADA, ENERGIAS
from .efectos import ID, RANGOS, TAMANOS
from .render import TYPES
from .score import DIBUJO, DONDE, FIGURAS, GOLPES, PARTS, VOCES

VACIA = {"secciones": None, "compas": 0, "medio_tiempo": None, "paleta": None, "partes": {}, "notas": [],
         "golpes": {}, "sonidos": [], "reparto_manual": None, "show": "clasico", "partes_nuevo": {}, "armado": dict(DE_ENTRADA), "bloques": [], "pistas": {}}
CAMPOS = tuple(VACIA)
SHOWS = ("clasico", "nuevo")
EFECTOS = ("fijo", "crece", "gira", "parpadea")


def _numero(v, minimo: float, maximo: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError("Número inválido")
    return max(minimo, min(maximo, v))


def _opcion(v, opciones, que: str):
    if v is not None and v not in opciones:
        raise ValueError(f"{que}: no existe «{v}»")
    return v


def armar_secciones(secciones: list[dict], duracion: float) -> list[dict]:
    """Valida, ordena y completa el final de cada una."""
    out = []
    for s in secciones:
        inicio = float(s["start"])
        if s["type"] not in TYPES or not 0 <= inicio < duracion:
            raise ValueError("Sección inválida")
        out.append({"start": inicio, "type": s["type"], "group": int(s.get("group", 0)),
                    "level": float(s.get("level", 0.5))})
    if not out:
        raise ValueError("Tiene que haber al menos una sección")
    out.sort(key=lambda s: s["start"])
    out[0]["start"] = 0.0
    for a, b in zip(out, out[1:] + [{"start": duracion}]):
        a["end"] = b["start"]
    return [s for s in out if s["end"] > s["start"]]


def _parte(e: dict) -> dict:
    out = {}
    if e.get("encendida") is False:
        out["encendida"] = False
    if e.get("color"):
        paleta.rgb(e["color"])
        out["color"] = e["color"].lower()
    if e.get("intensidad") is not None:
        out["intensidad"] = _numero(e["intensidad"], 0, 1.5)
    for clave, opciones in (("figura", {*FIGURAS, DIBUJO}), ("donde", DONDE)):
        if _opcion(e.get(clave), opciones, clave.capitalize()):
            out[clave] = e[clave]
    if dibujo := _dibujo(e.get("dibujo")):
        out["dibujo"] = dibujo
    return out


def _parte_nueva(e: dict) -> dict:
    """Lo mismo para el show nuevo: un efecto en vez de una figura."""
    out = {}
    if e.get("encendida") is not None:
        if not isinstance(e["encendida"], bool):
            raise ValueError("Encendida: tiene que ser sí o no")
        out["encendida"] = e["encendida"]
    if e.get("color"):
        paleta.rgb(e["color"])
        out["color"] = e["color"].lower()
    if e.get("intensidad") is not None:
        out["intensidad"] = _numero(e["intensidad"], 0, 1.5)
    if e.get("efecto"):
        if not isinstance(e["efecto"], str) or not ID.match(e["efecto"]):
            raise ValueError("Efecto inválido")
        out["efecto"] = e["efecto"]
    for clave, opciones, que in (("donde", DONDE, "Dónde"), ("tamano", TAMANOS, "Tamaño")):
        if _opcion(e.get(clave), opciones, que):
            out[clave] = e[clave]
    return out


def _armado(a: dict | None) -> dict:
    """Con qué estilo, versión y energía arma el show nuevo."""
    if a == []:
        raise ValueError("Armado inválido")
    a = {**DE_ENTRADA, **(a or {})}
    if not isinstance(a["estilo"], str) or not ID.match(a["estilo"]):
        raise ValueError("Estilo inválido")
    if isinstance(a["semilla"], bool) or not isinstance(a["semilla"], int) or not 1 <= a["semilla"] <= 9999:
        raise ValueError("Versión inválida")
    _opcion(a["energia"], ENERGIAS, "Energía")
    return {k: a[k] for k in DE_ENTRADA}


def _dibujo(d: dict | None) -> dict | None:
    if not d:
        return None
    tiras = []
    for tira in d["tiras"][:8]:
        for color, rangos in tira.items():
            paleta.rgb(color)
            if not RANGOS.match(rangos):
                raise ValueError("Dibujo inválido")
        tiras.append(dict(tira))
    if d["efecto"] not in EFECTOS:
        raise ValueError("Efecto desconocido")
    return {"efecto": d["efecto"], "tiras": tiras} if any(tiras) else None


def _nota(n: dict, duracion: float) -> dict:
    desde, hasta = _numero(n["desde"], 0, duracion), _numero(n["hasta"], 0, duracion)
    if hasta <= desde:
        raise ValueError("La nota termina antes de empezar")
    return {"id": str(n["id"])[:40], "desde": desde, "hasta": hasta,
            "parte": _opcion(n.get("parte"), range(len(PARTS)), "Sonido"), "texto": str(n.get("texto") or "")[:2000],
            "dibujo": _dibujo(n.get("dibujo")), "mostrar": bool(n.get("mostrar"))}


def _golpes(g: dict, duracion: float) -> dict:
    if not set(g) <= set(GOLPES.values()):
        raise ValueError("Golpe desconocido")
    out = {}
    for clase, c in g.items():
        agregados = [[_numero(t, 0, duracion), _numero(f, 0, 1)] for t, f in (c.get("agregados") or [])[:5000]]
        borrados = [_numero(t, 0, duracion) for t in (c.get("borrados") or [])[:5000]]
        if agregados or borrados:
            out[clase] = {"agregados": agregados, "borrados": borrados}
    return out


def _sonido(s: dict, duracion: float) -> dict:
    desde, hasta = _numero(s["desde"], 0, duracion), _numero(s["hasta"], 0, duracion)
    if hasta <= desde:
        raise ValueError("El tramo termina antes de empezar")
    return {"desde": desde, "hasta": hasta, "parte": _opcion(s["parte"], VOCES, "Sonido")}


def _reparto(r: dict | None) -> dict | None:
    if not r:
        return None
    if not all(k.isdigit() for k in r) or not set(r.values()) <= set(VOCES) or len(set(r.values())) < len(r):
        raise ValueError("Reparto inválido")
    return dict(r)


def _pistas(p: dict | None) -> dict:
    """Las pistas apagadas que no son de un sonido: los sonidos se apagan en partes_nuevo."""
    p = p or {}
    if not set(p) <= set(documento.PISTAS):
        raise ValueError("Pista desconocida")
    return {k: {"apagada": True} for k, x in p.items() if x.get("apagada") is True}


def limpiar(e: dict, duracion: float) -> dict:
    try:
        secciones, p, partes, nuevas = e.get("secciones"), e.get("paleta"), e.get("partes") or {}, e.get("partes_nuevo") or {}
        if secciones is not None:
            secciones = [{"start": s["start"], "type": s["type"]} for s in armar_secciones(secciones, duracion)]
        if p:
            paleta.colores(p["principal"], p["tipo"])
            p = {"principal": p["principal"].lower(), "tipo": p["tipo"]}
        compas, medio = e.get("compas") or 0, e.get("medio_tiempo")
        if compas not in (0, 1, 2, 3) or medio not in (None, True, False):
            raise ValueError("Compás inválido")
        if [] in (e.get("partes"), e.get("partes_nuevo")) or not {*partes, *nuevas} <= {str(i) for i in range(len(PARTS))}:
            raise ValueError("Sonido desconocido")
        golpes = e.get("golpes")
        limpias = {k: x for k, v in partes.items() if (x := _parte(v))}
        return {"secciones": secciones, "compas": int(compas), "medio_tiempo": medio, "paleta": p or None,
                "partes": limpias, "notas": [_nota(n, duracion) for n in (e.get("notas") or [])[:200]],
                "golpes": _golpes({} if golpes is None else golpes, duracion),
                "sonidos": [_sonido(s, duracion) for s in (e.get("sonidos") or [])[:5000]],
                "reparto_manual": _reparto(e.get("reparto_manual")), "show": _opcion(e.get("show"), SHOWS, "Show") or "clasico",
                "armado": _armado(e.get("armado")), "bloques": documento.propios((e.get("bloques") or [])[:2000], duracion), "pistas": _pistas(e.get("pistas")),
                "partes_nuevo": {k: x for k, v in nuevas.items() if (x := _parte_nueva(v))}}
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError("La edición tiene un dato que no se entiende") from error
