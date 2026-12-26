"""Efectos: recetas de una a tres capas que se dibujan sin guardar estado.

Una capa es una forma (sobre qué recorrido del marco se mide), un movimiento (qué pedazo prende en cada momento)
y un color. Todo sale del instante: saltar en la canción da siempre el mismo cuadro.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Callable

import numpy as np

PIEZAS = {
    "forma": {"vuelta": "Bloque que da la vuelta", "enfrentados": "Dos bloques enfrentados", "espejo": "Espejo por los dos costados",
              "arco": "Arco por arriba", "vertical": "De abajo a arriba", "horizontal": "De lado a lado",
              "cruza": "Cruza las dos pantallas", "pantallas": "Una pantalla y la otra", "onda": "Onda", "chispas": "Chispas", "bruma": "Bruma", "velas": "Velas"},
    "desde": {"inicio": "El principio", "fin": "El final", "medio": "El medio", "puntas": "Las puntas"},
    "lados": {"todos": "Todo el marco", "arriba_abajo": "Arriba y abajo", "costados": "Los costados", "arriba": "Arriba", "abajo": "Abajo", "dibujo": "Donde yo dibuje"},
    "mov": {"avanza": "Avanza", "vaiven": "Va y viene", "crece": "Crece", "sigue": "Sigue al sonido", "lleva": "Lo lleva la nota",
            "salta": "Salta", "tiembla": "Tiembla", "quieto": "Quieto"},
    "curva": {"pareja": "Pareja", "acelera": "Acelera", "frena": "Frena", "rebota": "Rebota"},
    "borde": {"suave": "Suave", "neto": "Neto", "cola": "Con cola"},
    "color": {"papel": "El del sonido", "blanco": "Blanco", "a_blanco": "Hacia el blanco", "desde_blanco": "Desde el blanco",
              "dos": "Dos colores", "segundo": "El segundo color", "negro": "Apaga"},
}
SENALES = {"propio": "El mismo sonido", "volumen": "Volumen", "graves": "Graves", "melodia": "Melodía", "wub": "Wub", "grunido": "Gruñido", "nota": "La nota"}
TAMANOS = {"suave": "Suave", "normal": "Normal", "fuerte": "Fuerte"}
GRUPOS = {"golpes": "Golpes", "wubs": "Graves y wubs", "melodia": "Melodía", "fondos": "Fondos", "transiciones": "Transiciones"}
# clave: (mínimo, máximo, de entrada). pulsos = 0: dura todo el bloque
NUMEROS = {"ancho": (0.05, 1, 0.35), "pulsos": (0, 32, 1), "viaje": (0.05, 1, 1), "retraso": (0, 8, 0), "fuerza": (0, 1, 1), "estela": (0, 1, 0)}
LLAVES = {"llega": "Llega con el golpe", "alterna": "Alterna el sentido", "apaga": "Se apaga", "apura": "Se apura"}
MAX_CAPAS = 3
RANGOS = re.compile(r"^\d{1,4}(-\d{1,4})?(,\d{1,4}(-\d{1,4})?)*$")  # "0-15,30": LEDs de una tira
ID = re.compile(r"^[a-z0-9_]{1,40}$")
TOPE_SUAVE = 0.6  # con los destellos apagados


@dataclass
class Momento:
    """Lo que un efecto necesita saber del instante."""
    t: float
    desde: float                    # segundos desde el golpe, o desde que empezó el bloque o el sonido
    falta: float                    # segundos hasta el próximo golpe
    periodo: float                  # cuánto dura un pulso
    pulso: float                    # posición en pulsos, para lo que se repite
    n: int = 0                      # número de golpe
    golpe: bool = True              # una pasada por golpe, o se repite mientras suena
    env: float = 1.0                # fuerza del sonido ahora
    senal: Callable[..., float] = lambda nombre, suave=0.0: 0.0  # suave: 0 sigue de cerca, 1 va lento
    sentido: int = 1
    largo: float = 1.0              # segundos que dura el bloque


# ---------- validación ----------
def limpiar_capa(c: dict) -> dict:
    if not isinstance(c, dict):
        raise ValueError("Capa inválida")
    out = {}
    for clave, opciones in PIEZAS.items():
        v = c.get(clave, next(iter(opciones)))
        if v not in opciones:
            raise ValueError(f"{clave.capitalize()}: no existe «{v}»")
        out[clave] = v
    for clave, (minimo, maximo, defecto) in NUMEROS.items():
        v = c.get(clave, defecto)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"Número inválido en {clave}")
        out[clave] = max(minimo, min(maximo, v))
    out.update({k: bool(c.get(k, False)) for k in LLAVES})
    mueve = c.get("mueve") or {}
    if not isinstance(mueve, dict) or not set(mueve) <= {"ancho", "fuerza"}:
        raise ValueError("Eso no se puede mover con el sonido")
    out["mueve"] = {}
    for clave, m in mueve.items():
        if not isinstance(m, dict) or m.get("con") not in SENALES or not isinstance(m.get("cuanto"), (int, float)) or not math.isfinite(m["cuanto"]):
            raise ValueError("Señal inválida")
        suave = m.get("suave", 0)
        if isinstance(suave, bool) or not isinstance(suave, (int, float)) or not math.isfinite(suave):
            raise ValueError("Señal inválida")
        out["mueve"][clave] = {"con": m["con"], "cuanto": max(-1, min(1, m["cuanto"])), "suave": round(4 * max(0, min(1, suave))) / 4}
    if dibujo := c.get("dibujo"):  # qué LEDs de cada tira, para lados = "dibujo"
        if not isinstance(dibujo, list) or not all(isinstance(x, str) and (not x or RANGOS.match(x)) for x in dibujo):
            raise ValueError("Dibujo inválido")
        out["dibujo"] = dibujo[:8]
    return out


def limpiar_receta(r: dict) -> dict:
    capas = r.get("capas") if isinstance(r, dict) else None
    if not isinstance(capas, list) or not 1 <= len(capas) <= MAX_CAPAS:
        raise ValueError(f"Un efecto lleva de 1 a {MAX_CAPAS} capas")
    return {"capas": [limpiar_capa(c) for c in capas]}


# ---------- dibujo ----------
def _suave(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _curva(nombre: str, q: float) -> float:
    if nombre == "acelera":
        return q ** 2.2
    if nombre == "frena":
        return 1 - (1 - q) ** 2.2
    if nombre == "rebota":  # llega, rebota dos veces y se queda
        for ancho, base, piso in ((1 / 2.75, 0, 0), (2 / 2.75, 1.5 / 2.75, .75), (2.5 / 2.75, 2.25 / 2.75, .9375), (1.01, 2.625 / 2.75, .984375)):
            if q < ancho:
                return min(1.0, 7.5625 * (q - base) ** 2 + piso)
    return q


def _bloque(d, w: float, borde: str):
    """Prende a menos de w/2 de d = 0."""
    b = 0.03 if borde == "neto" else max(0.04, 0.35 * w)
    return _suave((w / 2 - np.abs(d)) / b + 0.5)


def _hasta(c, largo: float, borde: str):
    """Prende desde 0 hasta `largo`."""
    if largo <= 0.005:
        return np.zeros(len(c))
    if largo >= 0.999:
        return np.ones(len(c)) if borde != "cola" else np.clip(c, 0, 1) ** 1.2
    if borde == "cola":  # el frente es lo más fuerte
        return np.where(c <= largo, np.clip(c / largo, 0, 1) ** 1.2, np.clip(1 - (c - largo) / 0.04, 0, 1))
    b = 0.03 if borde == "neto" else 0.14
    return np.clip((largo * (1 + b / 2) - c) / b + 0.5, 0, 1) * min(1.0, largo / b)  # con 1 prende todo


def _pasa(atras, w: float, borde: str):
    """Un frente que avanza: `atras` es cuánto quedó cada LED detrás del frente."""
    if borde == "cola":
        return np.where(atras >= 0, np.clip(1 - atras / w, 0, 1) ** 1.4, np.clip(1 + atras / 0.03, 0, 1))
    return _bloque(atras - w / 2, w, borde)


def _ruido(paso: int) -> float:
    x = math.sin(paso * 127.1 + 11.7) * 43758.5453
    return x - math.floor(x)


def _dibujados(L, dibujo: tuple) -> np.ndarray:
    m = np.zeros(L.n, bool)
    for d, rangos in enumerate(dibujo[:len(L.counts)]):
        suyos = np.flatnonzero(L.dev == d)
        for r in filter(None, rangos.split(",")):
            a, _, b = r.partition("-")
            m[suyos[int(a):int(b or a) + 1]] = True
    return m


def _mascara(L, capa: dict) -> np.ndarray:
    """Los LEDs de esos lados. Una tira que no los tiene (una línea) entra entera; de un dibujo, solo lo dibujado."""
    lados, guardadas = capa["lados"], L.__dict__.setdefault("_mascaras", {})
    if lados == "dibujo":
        clave = tuple(capa.get("dibujo") or ())
        if clave not in guardadas:
            if len(guardadas) > 200:  # cada trazo del taller deja uno
                guardadas.clear()
            guardadas[clave] = _dibujados(L, clave)
        return guardadas[clave]
    if lados not in guardadas:
        arriba, abajo, costados = L.v == 1, L.v == 0, (L.u == 0) | (L.u == 1)
        m = {"todos": np.ones(L.n, bool), "arriba_abajo": arriba | abajo, "costados": costados, "arriba": arriba, "abajo": abajo}[lados].copy()
        for d in range(len(L.counts)):
            if not m[L.dev == d].any():
                m |= L.dev == d
        guardadas[lados] = m
    return guardadas[lados]


def _a_lo_ancho(L) -> np.ndarray:
    """La posición horizontal. Una columna de LEDs no tiene ancho: se recorre a lo largo."""
    if "_ancho" not in L.__dict__:
        u = L.u.copy()
        for d in range(len(L.counts)):
            z = L.dev == d
            if np.ptp(u[z]) == 0:
                u[z] = L.v[z]
        L.__dict__["_ancho"] = u
    return L.__dict__["_ancho"]


def _recorrido(capa: dict, L, zona, invertir: bool):
    """(posición 0..1 de cada LED en el recorrido, si da la vuelta, qué LEDs entran)"""
    forma, circular, entra = capa["forma"], False, zona & _mascara(L, capa)
    if forma in ("vuelta", "onda"):
        c, circular = L.ang, True
    elif forma == "enfrentados":
        c, circular = (2 * L.ang) % 1, True
    elif forma == "espejo":
        c = L.s
    elif forma == "arco":
        c = (L.ang - 0.19) / 0.62
        entra = entra & (c >= 0) & (c <= 1)
        c = np.clip(c, 0, 1)
    elif forma == "vertical":
        c = L.v
    else:
        cuales = np.unique(L.dev[zona]).astype(int)
        if forma == "horizontal" or len(cuales) < 2:
            c = np.where(L.u >= 0.5, 0.75, 0.25) if forma == "pantallas" else _a_lo_ancho(L)
        elif forma == "cruza":
            a, b = L.x[zona].min(), L.x[zona].max()
            c = np.clip((L.x - a) / max(1e-6, b - a), 0, 1)
        else:
            lugar = np.argsort(np.argsort(L.rank[cuales]))
            tabla = np.zeros(len(L.counts))
            tabla[cuales] = (lugar + 0.5) / len(cuales)
            c = tabla[L.dev.astype(int)]
    if invertir:
        c = 1 - c
    if capa["desde"] == "fin":
        c = 1 - c
    elif capa["desde"] in ("medio", "puntas"):
        c, circular = np.abs(2 * c - 1), False
        if capa["desde"] == "puntas":
            c = 1 - c
    return c, circular, entra


def _velas(L, x: float) -> np.ndarray:
    """Una vela cada cuatro LEDs, cada una con su vaivén y fundida con las de al lado. x: vueltas dadas."""
    if "_velas" not in L.__dict__:
        azar, mechas = np.random.default_rng(11), []
        for n in L.counts:
            cuantas = max(1, round(n / 4))
            lugar = np.arange(n) / n * cuantas
            una = lugar.astype(int)
            mechas.append((azar.random((4, cuantas)), una, (una + 1) % cuantas, _suave(lugar - una)))
        L.__dict__["_velas"] = mechas
    out = []
    for (f1, d1, f2, d2), una, otra, pasa in L.__dict__["_velas"]:
        v = 0.8 + 0.14 * np.sin(2 * np.pi * (x * (0.7 + 0.6 * f1) + d1)) + 0.06 * np.sin(2 * np.pi * (x * (1.6 + 0.8 * f2) + d2))
        out.append(v[una] * (1 - pasa) + v[otra] * pasa)
    return np.concatenate(out)


def _movimiento(capa: dict, c, circular: bool, q: float, vez: int, w: float, m: Momento, estrobos: bool):
    mov, borde = capa["mov"], capa["borde"]
    dif = (lambda x: (c - x + 0.5) % 1 - 0.5) if circular else (lambda x: c - x)
    if mov == "avanza":
        return _pasa((q - c) % 1 if circular else q * (1 + w) - c, w, borde)
    if mov == "crece":
        return _hasta(c, q * w, borde)
    if mov == "sigue":
        return _hasta(c, w * (0.1 + 0.9 * m.env), borde)
    if mov == "vaiven":
        return _bloque(dif(0.5 + (0.5 - w / 2) * math.sin(2 * math.pi * q)), w, borde)
    if mov == "lleva":
        return _bloque(dif(w / 2 + (1 - w) * m.senal("nota")), w, borde)
    if mov == "salta":
        lugares = len(np.unique(c)) if capa["forma"] == "pantallas" else max(2, round(1 / w))
        lugares = max(2, lugares)
        if m.golpe or capa["forma"] == "pantallas":
            return _bloque(dif((vez % lugares + 0.5) / lugares), 1 / lugares, "neto")
        paso = vez + float(_suave(q / 0.35)) - 1  # se desliza rápido y espera
        x = paso + 0.5 if circular else abs((paso % (2 * lugares - 2)) - (lugares - 1)) + 0.5
        return _bloque(dif((x / lugares) % 1 if circular else x / lugares), w, borde)
    if mov == "tiembla":
        x = _ruido(int(m.pulso * 8)) * 2 - 1 if estrobos else math.sin(m.pulso * math.pi / 2)
        return _bloque(dif(0.5 + 0.28 * x), w, borde)
    return _bloque(dif(0.0), w, borde) if circular else _hasta(c, w, borde)


def _tiempo(capa: dict, m: Momento, estrobos: bool) -> tuple[float, int] | None:
    """(avance 0..1, número de pasada), o nada si la capa no está sonando."""
    pulsos = capa["pulsos"]
    if not estrobos and capa["mov"] == "salta":
        pulsos = max(1, pulsos)
    if not pulsos:
        p = (m.desde - capa["retraso"] * m.periodo) / max(0.05, m.largo)
        return (min(p, 0.9999), 0) if 0 <= p < 1.0001 else None
    if m.golpe:
        if capa["llega"]:
            dura = min(pulsos * m.periodo, m.desde + m.falta)
            p = 1 - m.falta / max(1e-6, dura)
            n = m.n + 1
        else:
            p, n = (m.desde - capa["retraso"] * m.periodo) / (pulsos * m.periodo), m.n
        return (p, n) if 0 <= p < 1 else None
    veces = (m.pulso - capa["retraso"]) / pulsos
    if capa["apura"] and m.desde > m.largo / 2:
        veces *= 2 if m.desde < 0.8 * m.largo else 4
    return veces % 1, math.floor(veces)


def _capa(capa: dict, L, zona, m: Momento, tamano: str, estrobos: bool):
    """(alfa por LED, cuánto del otro color, avance) o nada."""
    tiempo = _tiempo(capa, m, estrobos)
    if tiempo is None:
        return None
    p, vez = tiempo
    w, fuerza = capa["ancho"], capa["fuerza"]
    for clave, x in capa["mueve"].items():
        v = x["cuanto"] * (m.senal(x["con"], x["suave"]) if x["suave"] else m.env if x["con"] == "propio" else m.senal(x["con"]))
        w, fuerza = (w + v, fuerza) if clave == "ancho" else (w, fuerza + v)
    k = {"suave": (0.65, 0.6), "normal": (1, 0.85), "fuerte": (1.35, 1)}[tamano] if capa["color"] != "negro" else (1, 1)
    w, fuerza = min(1.0, max(0.05, w * k[0])), min(1.0, max(0.0, fuerza * k[1]))
    if capa["forma"] == "bruma":
        x = m.t / m.periodo / max(1, capa["pulsos"])
        a = (0.5 + 0.5 * np.sin(2 * np.pi * (L.x * 0.9 + L.v * 0.35 - x)) * np.sin(2 * np.pi * (L.ang * 2 + x * 0.74))) * zona
    elif capa["forma"] == "velas":
        a = _velas(L, m.t / m.periodo / max(1, capa["pulsos"])) * zona
    elif capa["forma"] == "chispas":  # brasas de tres LEDs, cada una a su ritmo
        grupo = np.arange(L.n) // 3
        azar = np.random.default_rng(7).random((grupo[-1] + 1, 2))
        x = m.pulso / max(0.25, capa["pulsos"])
        a = np.clip((np.sin(2 * np.pi * (x * (0.6 + 0.8 * azar[:, 0]) + azar[:, 1])) - 1 + 2 * w) / 0.6, 0, 1)[grupo] * zona * _mascara(L, capa)
    else:
        c, circular, entra = _recorrido(capa, L, zona, (m.sentido < 0) != (capa["alterna"] and vez % 2 == 1))
        if capa["forma"] == "onda":
            crestas = max(1, round(0.5 / w))
            a = (0.5 + 0.5 * np.cos(2 * np.pi * (crestas * c - (vez + p)))) ** 2
        else:
            def ver(x):
                return _movimiento(capa, c, circular, _curva(capa["curva"], min(1.0, x / capa["viaje"])), vez, w, m, estrobos)
            a = ver(p)
            if capa["estela"] and capa["mov"] in ("avanza", "vaiven", "crece"):
                for i in range(1, 5):
                    antes = p - i * 0.06
                    if antes >= 0 or not m.golpe:
                        a = np.maximum(a, ver(antes % 1) * capa["estela"] ** i)
        a = a * entra
    if capa["apaga"]:
        inicio = 0.6 * capa["viaje"]
        fuerza *= (1 - max(0.0, (p - inicio) / (1 - inicio))) ** 1.6
    elif m.golpe and not capa["llega"] and capa["pulsos"]:
        fuerza *= min(1.0, (1 - p) / 0.15)  # sin corte brusco al terminar
    color = capa["color"]
    otro = {"a_blanco": min(1.0, m.desde / max(0.05, m.largo)) if not m.golpe else p, "desde_blanco": math.exp(-5 * p), "blanco": 1.0, "dos": float(vez % 2)}.get(color, 0.0)
    return np.clip(a * fuerza, 0, 1), otro


def pintar(receta: dict, L, zona, m: Momento, papel, segundo, *, tamano: str = "normal", estrobos: bool = True):
    """(opacidad por LED, color por LED) de un efecto en ese momento."""
    papel, segundo = np.asarray(papel, float), np.asarray(segundo, float)
    alfa, rgb = np.zeros(L.n), np.zeros((L.n, 3))
    for capa in receta["capas"]:
        hecho = _capa(capa, L, zona, m, tamano, estrobos)
        if hecho is None:
            continue
        a, otro = hecho
        color = {"negro": np.zeros(3), "segundo": segundo, "dos": papel * (1 - otro) + segundo * otro}.get(capa["color"])
        if color is None:
            color = papel * (1 - otro) + otro
        rgb = rgb * (1 - a[:, None]) + color * a[:, None]
        alfa = alfa + a - alfa * a
    rgb = rgb / np.maximum(alfa, 1e-9)[:, None]
    if not estrobos and not any(c["color"] == "negro" for c in receta["capas"]):
        alfa = alfa * TOPE_SUAVE
    return alfa, rgb


def se_desplaza(receta: dict) -> bool:
    """Si la figura principal viaja por el marco, en vez de prender y apagar en su lugar."""
    return any(c["mov"] in ("avanza", "vaiven", "lleva", "salta") or c["forma"] == "onda" for c in receta["capas"])


# ---------- los de fábrica ----------
def _efecto(nombre: str, grupo: str, *capas: dict) -> dict:
    return {"nombre": nombre, "grupo": grupo, "receta": limpiar_receta({"capas": list(capas)})}


def _c(forma: str, mov: str, **k) -> dict:
    return {"forma": forma, "mov": mov, **k}


DE_FABRICA = {
    # golpes: una pasada por golpe
    "explosion": _efecto("Explosión", "golpes",
                         _c("horizontal", "crece", desde="medio", lados="arriba_abajo", ancho=0.9, viaje=0.35, curva="frena", apaga=True, color="desde_blanco"),
                         _c("vertical", "avanza", desde="puntas", lados="costados", ancho=0.5, viaje=0.6, retraso=0.2, curva="frena", apaga=True, fuerza=0.5)),
    "martillazo": _efecto("Martillazo", "golpes",
                          _c("vertical", "avanza", desde="fin", lados="costados", ancho=0.38, pulsos=0.6, curva="acelera", llega=True, fuerza=0.8),
                          _c("espejo", "crece", ancho=0.45, viaje=0.4, curva="frena", apaga=True)),
    "portazo": _efecto("Portazo", "golpes",
                       _c("horizontal", "avanza", desde="puntas", lados="arriba_abajo", ancho=0.4, pulsos=0.6, curva="acelera", llega=True, fuerza=0.8),
                       _c("horizontal", "quieto", desde="medio", lados="arriba_abajo", ancho=0.45, pulsos=1, viaje=0.1, apaga=True, color="desde_blanco")),
    "latigazo": _efecto("Latigazo", "golpes",
                        _c("arco", "avanza", borde="cola", ancho=0.9, viaje=0.45, pulsos=1.5, alterna=True, apaga=True, color="desde_blanco")),
    "salto": _efecto("Salto de pantalla", "golpes", _c("pantallas", "salta", ancho=1, viaje=0.3, lados="arriba_abajo", apaga=True)),
    "chasquido": _efecto("Chasquido", "golpes",  # se abre de golpe arriba y abajo; los costados quedan libres para que no sea un destello
                         _c("horizontal", "crece", desde="medio", lados="arriba_abajo", ancho=0.75, viaje=0.25, curva="frena", apaga=True, color="desde_blanco")),
    "pasos": _efecto("Pasos", "golpes", _c("vuelta", "salta", ancho=0.2, pulsos=1, viaje=0.6, apaga=True)),  # un lugar por golpe: para patrones seguidos
    "eco": _efecto("Eco", "golpes",
                   _c("espejo", "avanza", ancho=0.3, pulsos=1.5, curva="frena", apaga=True),
                   _c("espejo", "avanza", ancho=0.3, pulsos=1.5, retraso=0.5, curva="frena", apaga=True, fuerza=0.55, color="segundo")),
    # graves y wubs: siguen al sonido
    "respiracion": _efecto("Respiración", "wubs", _c("espejo", "sigue", ancho=0.72)),
    "boca": _efecto("Boca", "wubs",
                    _c("horizontal", "sigue", desde="medio", lados="arriba_abajo", ancho=0.8),
                    _c("vertical", "sigue", desde="medio", lados="costados", ancho=0.05, mueve={"ancho": {"con": "propio", "cuanto": 0.45}}, fuerza=0.8)),
    "sube_baja": _efecto("Sube y baja", "wubs", _c("vertical", "vaiven", ancho=0.4, pulsos=4, mueve={"ancho": {"con": "propio", "cuanto": 0.2}})),
    "pendulo": _efecto("Péndulo", "wubs", _c("cruza", "vaiven", ancho=0.36, pulsos=4, estela=0.5, mueve={"ancho": {"con": "propio", "cuanto": 0.15}})),
    "mitades": _efecto("Mitades", "wubs", _c("horizontal", "salta", ancho=0.5, pulsos=1, color="dos", mueve={"fuerza": {"con": "propio", "cuanto": 0.3}}, fuerza=0.7)),
    "latido": _efecto("Latido", "wubs", _c("horizontal", "sigue", desde="medio", lados="abajo", ancho=1)),
    "mordida": _efecto("Mordida", "wubs", _c("horizontal", "sigue", desde="puntas", lados="arriba_abajo", ancho=0.95, borde="neto")),
    # melodía: se desplazan
    "cometa": _efecto("Cometa", "melodia", _c("enfrentados", "avanza", borde="cola", ancho=0.75, pulsos=4, mueve={"ancho": {"con": "propio", "cuanto": 0.15}})),
    "marea": _efecto("Marea", "melodia", _c("onda", "avanza", ancho=0.5, pulsos=8), _c("onda", "avanza", ancho=0.25, pulsos=8, desde="fin", fuerza=0.45, color="segundo")),
    "escalera": _efecto("Escalera", "melodia", _c("vuelta", "salta", ancho=0.25, pulsos=1, mueve={"ancho": {"con": "propio", "cuanto": 0.12}})),
    "cinta": _efecto("Cinta", "melodia", _c("horizontal", "lleva", ancho=0.36, estela=0.5)),
    "espejo": _efecto("Espejo", "melodia", _c("espejo", "avanza", borde="cola", ancho=0.6, pulsos=4, alterna=True)),
    # fondos
    "brasas": _efecto("Brasas", "fondos", _c("chispas", "quieto", ancho=0.35, pulsos=8, fuerza=0.7)),
    "aurora": _efecto("Aurora", "fondos", _c("bruma", "quieto", pulsos=32, fuerza=0.7)),
    "horizonte": _efecto("Horizonte", "fondos", _c("espejo", "sigue", ancho=0.3, fuerza=0.6, mueve={"ancho": {"con": "volumen", "cuanto": 0.15}})),
    "velas": _efecto("Velas", "fondos", _c("velas", "quieto", pulsos=16, fuerza=0.4)),
    # transiciones
    "carga": _efecto("Carga", "transiciones",
                     _c("espejo", "crece", ancho=1, pulsos=0, fuerza=0.45, color="a_blanco"),
                     _c("espejo", "avanza", ancho=0.42, pulsos=1, borde="cola", apura=True, color="a_blanco")),
    "temblor": _efecto("Temblor", "transiciones", _c("vertical", "tiembla", ancho=0.4, color="a_blanco")),
    "apagon": _efecto("Apagón", "transiciones", _c("espejo", "quieto", ancho=1, pulsos=0, borde="neto", color="negro")),
    "estallido": _efecto("Estallido", "transiciones",
                         _c("espejo", "crece", ancho=1, pulsos=0, viaje=0.15, curva="frena", apaga=True, color="desde_blanco")),
}
