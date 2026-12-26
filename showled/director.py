"""El director: arma un show entero a partir de la música, un estilo y una semilla.

La base rítmica va primero: bombo, redoble y platillos llevan la luz, y las melodías acompañan (al revés donde no hay
batería). Cada sonido se lleva un efecto y un color para todo el tema. Lo que cambia con la música es la energía: cuánta luz,
cuántos golpes, en qué pantallas y qué se suma. Lo elegido a mano (editadas) manda siempre.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

from . import show
from .efectos import DE_FABRICA, TAMANOS, se_desplaza
from .musica import Musica
from .score import PARTS, VOCES

ESTILOS = {r.stem: json.loads(r.read_text(encoding="utf-8")) for r in (Path(__file__).parent / "estilos").glob("*.json")}
ESTILOS = dict(sorted(ESTILOS.items(), key=lambda x: x[1]["orden"]))
DE_ENTRADA = {"estilo": "concierto", "semilla": 1, "energia": "normal"}
ENERGIAS = {"suave": 0.7, "normal": 1.0, "fuerte": 1.2}
# a qué clase de sonido le queda bien cada efecto (rasgos de musica.Musica)
AFINIDAD = {
    "boca": {"wub": 1, "grave": 0.5}, "mordida": {"grunido": 1, "wub": 0.6}, "respiracion": {"grave": 1, "largo": 0.6},
    "sube_baja": {"wub": 0.6, "grave": 0.8}, "mitades": {"corto": 1, "wub": 0.4}, "pendulo": {"grave": 0.6, "largo": 0.6},
    "cometa": {"melodia": 1, "largo": 0.4}, "marea": {"largo": 1, "melodia": 0.4}, "escalera": {"corto": 1, "melodia": 0.6},
    "cinta": {"nota": 1, "melodia": 0.8}, "espejo": {"melodia": 0.6, "largo": 0.6}}
AZAR = 0.5         # cuánto puede torcer la elección una semilla que no es la primera
QUIETO = 0.9       # cuánto se le resta a un efecto que no se desplaza, según el tiempo que suena ese sonido
TURNO = 8          # pulsos que tiene cada pantalla cuando dialogan
ULTIMO_DROP = 1.1


def _voces(musica: Musica, estilo: dict, semilla: int) -> tuple[dict[int, str], str]:
    """El efecto de cada sonido, el que mejor le queda sin repetir, y el que queda para cuando no hay un sonido claro."""
    nombres = list(estilo["protagonistas"])
    azar = np.random.default_rng(semilla).random((len(VOCES), len(nombres))) * (AZAR if semilla > 1 else 0)
    puntos = np.zeros((len(VOCES), len(nombres)))
    for i, p in enumerate(VOCES):
        r = musica.rasgos.get(p, {})
        for j, e in enumerate(nombres):
            a = AFINIDAD[e]
            puntos[i, j] = estilo["protagonistas"][e] + sum(k * r.get(n, 0.5) for n, k in a.items()) / sum(a.values())
            if not se_desplaza(DE_FABRICA[e]["receta"]):
                puntos[i, j] -= QUIETO * r.get("tiempo", 0)
        puntos[i] *= 0.2 + r.get("tiempo", 0)  # el que más suena elige primero
    filas, columnas = linear_sum_assignment(-(puntos + azar * (0.2 + puntos.max(axis=1, keepdims=True) / 2)))
    elegidos = {VOCES[i]: nombres[j] for i, j in zip(filas, columnas)}
    libres = [e for e in nombres if e not in elegidos.values() and se_desplaza(DE_FABRICA[e]["receta"])] or nombres
    return elegidos, libres[(semilla - 1) % len(libres)]


def identidades(musica: Musica, estilo: dict, semilla: int, editadas: dict | None) -> list[dict]:
    """Efecto, lugar, color y tamaño de cada parte (en el orden de score.PARTS), con lo elegido a mano encima."""
    una = len(musica.L.counts) < 2
    voces, _ = _voces(musica, estilo, semilla)
    out = []
    for i in range(len(PARTS)):
        nombre = next((n for n, k in show.GOLPES.items() if k == i), None)
        if nombre:
            g = estilo["golpes"][nombre]
            auto = {"efecto": g["efectos"][(semilla - 1) % len(g["efectos"])], "donde": g["donde"], "papel": g["papel"],
                    "encendida": any(g["fuerza"]), "tamano": "normal"}
        else:
            auto = {"efecto": voces[i], "donde": "las dos", "papel": "protagonista", "encendida": True, "tamano": estilo["tamano"]}
        if una:
            auto["donde"] = "las dos"
        e = (editadas or {}).get(str(i), {})
        out.append({**auto, "color": e.get("color") or f"parte:{i}", "intensidad": float(e.get("intensidad", 1.0)), "fijo": bool(e.get("donde")),
                    "encendida": e.get("encendida", auto["encendida"]), "donde": e.get("donde") or auto["donde"],
                    "efecto": e["efecto"] if e.get("efecto") in musica.efectos else auto["efecto"],
                    "tamano": e["tamano"] if e.get("tamano") in TAMANOS else auto["tamano"]})
    return out


def _turnos(f: dict, musica: Musica, estilo: dict, casa: str, semilla: int) -> list[tuple[float, float, str]]:
    """(desde, hasta, dónde) de lo que se turna: una pantalla en la calma, pregunta y respuesta en la estrofa, juntas arriba."""
    if len(musica.L.counts) < 2 or f["energia"] >= 3 or f["tipo"] == "subida" or not estilo["dialogo"]:
        return [(f["desde"], f["hasta"], "las dos")]
    if f["energia"] < 2:
        return [(f["desde"], f["hasta"], casa)]
    paso, lados = TURNO * musica.periodo, ("tv", "monitor") if semilla % 2 else ("monitor", "tv")
    n = max(1, round((f["hasta"] - f["desde"]) / paso))
    cortes = np.linspace(f["desde"], f["hasta"], n + 1).tolist()
    return [(a, b, lados[k % 2]) for k, (a, b) in enumerate(zip(cortes, cortes[1:]))]


def armar(musica: Musica, estilo: str = "concierto", semilla: int = 1, energia: str = "normal", editadas: dict | None = None) -> dict:
    nombre = estilo if estilo in ESTILOS else "concierto"
    x, T, frases = ESTILOS[nombre], musica.periodo, musica.frases
    ids, (_, hueco) = identidades(musica, x, semilla, editadas), _voces(musica, x, semilla)
    ultimo = max((k for k, f in enumerate(frases) if f["tipo"] == "drop"), default=-1)
    pistas: list[dict] = []

    def pista(id: str, nombre: str, papel: str, bloques: list[dict], apagada: bool = False) -> None:
        for k, b in enumerate(bloques):
            b["id"] = f"{id}-{k}"
        pistas.append({"id": id, "nombre": nombre, "papel": papel, "apagada": apagada, "bloques": bloques})

    de_fondo = x["fondo"]["efectos"][(semilla - 1) % len(x["fondo"]["efectos"])]
    pista("fondo", "Fondo", "fondo", [
        {"desde": f["desde"], "hasta": f["hasta"], "efecto": de_fondo, "cuando": {"una": True}, "color": "segundo", "fuerza": x["fondo"]["fuerza"][f["energia"]]}
        for f in frases])
    if musica.senales.corte:  # cuánto prenden lo decide lo que se ve en el espectrograma: compositor._a_la_vista
        todo = {"desde": 0, "hasta": musica.song["duration"], "cuando": {"una": True}}
        pista("velas", "Velas de la calma", "fondo", [{**todo, "efecto": "velas", "color": "principal", "fuerza": 0.7}])
        pista("sub", "Subgrave", "base", [{**todo, "efecto": "latido", "color": "segundo", "fuerza": 0.65, "donde": "tv" if len(musica.L.counts) > 1 else "las dos"}])

    sentido = lambda k: 1 if (k + semilla) % 2 else -1  # en frases repetidas cambia la dirección, no la figura
    casa = lambda i: "tv" if musica.rasgos.get(i, {}).get("grave", 1) >= 0.5 else "monitor"  # lo grave, en la grande
    en_subida = lambda f: 0.35 if f["tipo"] == "subida" else 1.0
    # donde hay batería manda la batería: la melodía acompaña. Donde no la hay, la melodía pasa adelante
    acompana = lambda f: 1 - (1 - x["melodia"]) * f["ritmo"] if x["golpes"]["bombo"]["fuerza"][f["energia"]] else 1.0
    empuje = ENERGIAS.get(energia, 1.0)
    voz = lambda f: (0.75, 0.85, 0.9, 0.95, 1.0)[f["energia"]] * en_subida(f) * acompana(f) * empuje

    pista("hueco", "Sin un sonido claro", "protagonista", [
        {"desde": a, "hasta": b, "efecto": hueco, "cuando": {"sonido": None}, "donde": d, "color": "principal", "tamano": x["tamano"],
         "fuerza": x["hueco"][f["energia"]] * en_subida(f) * acompana(f), "sentido": sentido(k)}
        for k, f in enumerate(frases) for a, b, d in _turnos(f, musica, x, "tv", semilla)])
    for i in VOCES:
        p = ids[i]
        comun = {"efecto": p["efecto"], "cuando": {"sonido": i}, "color": p["color"], "tamano": p["tamano"]}
        pista(str(i), PARTS[i][0], p["papel"], [
            {**comun, "desde": a, "hasta": b, "donde": p["donde"] if p["fijo"] else d, "fuerza": min(1.5, voz(f) * p["intensidad"]), "sentido": sentido(k)}
            for k, f in enumerate(frases) for a, b, d in _turnos(f, musica, x, casa(i), semilla)], not p["encendida"])

    for n, i in show.GOLPES.items():
        p, g = ids[i], x["golpes"][n]
        apagado = not any(g["fuerza"])  # el estilo no lo usa: si se prende a mano, que se vea
        fuerza, separa = ([0.5, 0.6, 0.7, 0.8, 0.9], [4, 4, 2, 2, 2]) if apagado else (g["fuerza"], g["separa"])
        pista(str(i), PARTS[i][0], p["papel"], [
            {"desde": f["desde"], "hasta": f["hasta"], "efecto": p["efecto"], "cuando": {"golpe": n, "separa": separa[f["energia"]]}, "donde": p["donde"],
             "color": p["color"], "fuerza": min(1.5, fuerza[f["energia"]] * empuje * en_subida(f) * (acompana(f) ** 2 if n == "agudo" else 1) * p["intensidad"]), "tamano": p["tamano"], "sentido": sentido(k)}
            for k, f in enumerate(frases) if fuerza[f["energia"]]], not p["encendida"])

    # un remate corto cada 8 compases, salvo donde ya viene un corte de sección
    remates = [(k, f) for k, f in enumerate(frases) if x["remate"] and f["energia"] >= 3 and f["hasta"] - f["desde"] > 12 * T
               and k + 1 < len(frases) and frases[k + 1]["tipo"] != "subida"]
    pista("remate", "Remates", "transicion", [
        {"desde": f["hasta"] - 2 * T, "hasta": f["hasta"], "efecto": x["remate"][(j + semilla - 1) % len(x["remate"])], "cuando": {"una": True},
         "color": "segundo", "fuerza": 0.9, "sentido": sentido(k)} for j, (k, f) in enumerate(remates)])
    entradas, apagones = [], []
    for antes, f, sigue in zip([None, *frases], frases, [*frases[1:], None]):
        largo = f["hasta"] - f["desde"]
        if f["tipo"] == "subida" and largo > 2 * T:
            if f["n"] == 0:  # una sola carga para toda la subida, aunque tenga varias frases
                fin = next((g["hasta"] for g in reversed(frases) if g["tipo"] == "subida" and g["n"] == g["de"] - 1 and g["desde"] >= f["desde"]
                            and all(h["tipo"] == "subida" for h in frases if f["desde"] <= h["desde"] <= g["desde"])), f["hasta"])
                if not entradas or entradas[-1]["hasta"] <= f["desde"]:
                    entradas.append({"desde": f["desde"], "hasta": fin, "efecto": "carga", "cuando": {"una": True}})
            if x["apagon"] and largo > 4 * T and sigue and sigue["tipo"] in ("drop", "coro"):
                apagones.append({"desde": f["hasta"] - T / 2, "hasta": f["hasta"], "efecto": "apagon", "cuando": {"una": True}})
        if x["estallido"] and f["tipo"] == "drop" and f["n"] == 0 and largo > 4 * T and (antes is None or antes["tipo"] != "drop"):
            entradas.append({"desde": f["desde"], "hasta": f["desde"] + 4 * T, "efecto": "estallido", "cuando": {"una": True}, "tamano": x["estallido"]})
    pista("transicion", "Transiciones", "transicion", entradas)
    pista("apagon", "Apagones", "transicion", apagones)  # aparte: tapa también a la carga que está terminando

    luces = [{"desde": f["desde"], "hasta": f["hasta"], "tipo": f["tipo"], "energia": f["energia"],
              "luz": round(x["luz"][f["tipo"]] * ENERGIAS.get(energia, 1.0) * (ULTIMO_DROP if k == ultimo else 1), 4)} for k, f in enumerate(frases)]
    return show.limpiar({"estilo": nombre, "semilla": semilla, "frases": luces, "pistas": pistas}, musica.song["duration"])
