"""El motor nuevo: mezcla los bloques del show por capas, con lugar para los golpes y sin pasarse de corriente.

render(t) no guarda nada entre cuadros. Los golpes y sonidos, con lo corregido a mano, los da ScoreRenderer.
"""
from __future__ import annotations

import hashlib
import json
import math
from bisect import bisect_right

import numpy as np

from . import paleta, show as documento
from .efectos import DE_FABRICA, TOPE_SUAVE, Momento, pintar
from .render import WHITE
from .salida import consumo
from .score import PARTS, ScoreRenderer
from .senales import Senales

HACER_LUGAR, VUELVE = 0.65, 0.15  # cuánto baja lo de atrás en un golpe, y en cuántos segundos vuelve
FRENTE = ("acento", "transicion")
# luz media de cada tipo de sección: el drop siempre es lo más alto
META = {"calma": 0.08, "intro": 0.09, "final": 0.06, "estrofa": 0.15, "coro": 0.22, "subida": 0.2, "drop": 0.34}
CLASES = {"bombo": "kicks", "redoble": "snares", "platillos": "hats", "agudo": "highs"}
MUESTRAS = 14  # cuadros por sección para nivelar
LLENO, COBERTURA = 0.4, 0.65  # desde cuánta luz cuenta como prendido, y cuánta pantalla puede estarlo
CORTO = 3      # medios pulsos: menos que esto es un cambio que no se llega a ver

_NIVELES: dict[str, list[float]] = {}  # se arma de nuevo en cada retoque: nivelar es lo que más tarda


class Compositor:
    def __init__(self, cancion: dict, layout, *, strobes: bool = True, limites: list[dict | None] | None = None, gamma: float = 2.0):
        """limites: por tira, {"ma": corriente que queda para los LEDs, "factor": brillo total aplicado} o None."""
        self.song, self.L, self.strobes, self.limites, self.gamma = cancion, layout, strobes, limites, gamma
        self.partitura = r = ScoreRenderer({**cancion, "partes": {}}, layout, strobes=strobes)
        self.periodo, self.zonas, self.senales = r.period, r.zonas, Senales(cancion)
        self.golpes = {n: self._ralear(r.hits[k]) for n, k in CLASES.items()}
        self._cuando = {n: [h[0] for h in v] for n, v in self.golpes.items()}
        self.tramos = self._estables()
        self._inicios = [a for a, _, _ in self.tramos]
        self._colores()
        self.partes = [{**p, "zona": self.zonas[p["donde"]], "color": self.color(p["color"])} for p in documento.partes(cancion.get("partes_nuevo"))]
        self.show = documento.basico(cancion, self.periodo)
        self.pistas = sorted(self.show["pistas"], key=lambda p: documento.PAPELES.index(p["papel"]))
        self._desde = {p["id"]: [b["desde"] for b in p["bloques"]] for p in self.pistas}
        self.maestro = [1.0] * len(cancion["sections"])
        clave = self._clave()
        if clave not in _NIVELES:
            if cancion.get("partes_nuevo"):  # se nivela con el show sin editar: si no, desharía lo que se edita
                Compositor({**cancion, "partes_nuevo": {}}, layout, strobes=strobes, gamma=gamma)
            else:
                self._nivelar()
                while len(_NIVELES) >= 16:
                    _NIVELES.pop(next(iter(_NIVELES)), None)
                _NIVELES[clave] = self.maestro
        self.maestro = _NIVELES[clave]

    # ---------- preparación ----------
    def _clave(self) -> str:
        """Todo lo que cambia el nivelado: con los mismos golpes, sonidos, secciones, colores y tiras, da lo mismo."""
        s, r = self.song, self.partitura
        cosas = [s["duration"], [[x["start"], x["end"], x["type"]] for x in s["sections"]], s.get("paleta"), self.golpes, self.tramos,
                 r.downbeat, r.period, s.get("figuras"), self.L.devices, self.strobes, self.gamma, float(np.sum(s["loud"])), float(np.sum(s["wobble"]))]
        return hashlib.sha1(json.dumps(cosas, default=float).encode()).hexdigest()

    @staticmethod
    def _ralear(golpes: list) -> list:
        """Dos golpes de la misma clase a menos de 0,16 s se verían como un parpadeo."""
        out = []
        for g in golpes:
            if not out or g[0] - out[-1][0] >= 0.16:
                out.append(g)
        return out

    def _estables(self) -> list[tuple[float, float, int]]:
        """(desde, hasta, parte) de lo que suena, sin cambios de un instante. Lo puesto a mano queda como está.

        Un hueco corto se tapa con el sonido anterior. Donde los sonidos cambian muy seguido, manda el que más suena
        cada dos pulsos.
        """
        r = self.partitura
        partes = list(r.suena)
        mano = [any(c["desde"] - 0.02 <= t < c["hasta"] - 0.02 for c in self.song.get("sonidos") or []) for t in r.slots]

        def tandas():
            """(i, j) de cada seguidilla del mismo sonido, sin mezclar lo puesto a mano."""
            i, clave = 0, lambda k: (partes[k], mano[k])
            while i < len(partes):
                j = i
                while j < len(partes) and clave(j) == clave(i):
                    j += 1
                yield i, j
                i = j

        def vecino(i, j):
            """El sonido de al lado: el de antes y, si no hay, el de después."""
            return next((partes[k] for k in (i - 1, j) if 0 <= k < len(partes) and partes[k] >= 0), None)

        for i, j in list(tandas()):
            if partes[i] < 0 and j - i <= CORTO and not mano[i] and (v := vecino(i, j)) is not None:
                partes[i:j] = [v] * (j - i)
        inestable = [False] * len(partes)
        for i, j in tandas():
            if partes[i] >= 0 and j - i <= CORTO and not mano[i]:
                inestable[i:j] = [True] * (j - i)
        votos: dict[int, dict[int, int]] = {}
        medio_compas = [math.floor((sum(r._beat(t + 0.01)) - r.downbeat) / 2) for t in r.slots]
        for k, m in enumerate(medio_compas):
            if inestable[k]:
                cuenta = votos.setdefault(m, {})
                cuenta[partes[k]] = cuenta.get(partes[k], 0) + 1
        partes = [max(votos[m], key=votos[m].get) if x else p for p, x, m in zip(partes, inestable, medio_compas)]
        for i, j in list(tandas()):  # puntas que quedaron sueltas
            if partes[i] >= 0 and j - i < CORTO and not mano[i] and (v := vecino(i, j)) is not None:
                partes[i:j] = [v] * (j - i)
        for i, j in list(tandas()):  # uno solo entre dos silencios: que se llegue a ver
            for k in range(j, min(i + CORTO, len(partes))):
                if partes[i] < 0 or mano[i] or mano[k] or partes[k] >= 0:
                    break
                partes[k] = partes[i]
        fines = [*r.slots[1:], self.song["duration"]]
        out: list[tuple[float, float, int]] = []
        for a, b, p in zip(r.slots, fines, partes):
            if out and out[-1][2] == p:
                out[-1] = (out[-1][0], float(b), p)
            else:
                out.append((float(a), float(b), p))
        return out

    def _colores(self) -> None:
        p = self.song.get("paleta")
        tonos = paleta.colores(p["principal"], p["tipo"]) if p else None
        partes = tonos["partes"] if tonos else [c for _, _, c in PARTS]
        self._tonos = {f"parte:{i}": np.array(c, float) for i, c in enumerate(partes)}
        self._tonos.update(principal=np.array(tonos["principal"] if tonos else (0.35, 0.2, 1.0), float),
                           segundo=np.array(tonos["segundo"] if tonos else (0.05, 0.2, 1.0), float), blanco=WHITE)

    def color(self, nombre: str) -> np.ndarray:
        return self._tonos[nombre] if nombre in self._tonos else np.array(paleta.rgb(nombre))

    def _nivelar(self) -> None:
        """Ajusta el protagonista de cada sección para que la luz siga a la energía del tema."""
        limites, self.limites = self.limites, None  # el tope de una tira no tiene que cambiar a las otras
        for _ in range(3):
            for i, s in enumerate(self.song["sections"]):
                if s["end"] - s["start"] < 4 * self.periodo:
                    continue
                t = np.linspace(s["start"], s["end"], MUESTRAS + 2)[1:-1] + np.linspace(0, self.periodo, MUESTRAS)
                luz = np.mean([self.render(float(x)).max(axis=1).mean() for x in t])
                self.maestro[i] = float(np.clip(self.maestro[i] * META[s["type"]] / max(0.01, luz), 0.25, 1.7))
        self.limites = limites

    # ---------- estado en el tiempo ----------
    def suena_en(self, t: float) -> tuple[int, float, int]:
        """(parte o -1, segundos desde que empezó, número de tramo)"""
        i = bisect_right(self._inicios, t) - 1
        if i < 0 or t >= self.tramos[i][1]:
            return -1, 0.0, -1
        return self.tramos[i][2], t - self.tramos[i][0], i

    def _golpe(self, nombre: str, t: float) -> tuple[float, float, int, float]:
        """(desde el último, hasta el próximo, número, fuerza)"""
        v = self._cuando[nombre]
        i = bisect_right(v, t) - 1
        return (t - v[i] if i >= 0 else 1e3), (v[i + 1] - t if i + 1 < len(v) else 1e3), i, (self.golpes[nombre][i][1] if i >= 0 else 0.0)

    def lugar(self, t: float) -> float:
        """Cuánto queda de lo de atrás: un golpe lo baja un instante para que se lea."""
        baja = 0.0
        for nombre in ("bombo", "redoble"):
            p = self.partes[documento.GOLPES[nombre]]
            if p["encendida"]:
                desde, _, i, _ = self._golpe(nombre, t)
                if i >= 0:
                    baja = max(baja, math.exp(-desde / VUELVE) * min(1.0, p["intensidad"]))
        return 1 - HACER_LUGAR * baja

    # ---------- dibujo ----------
    def _pista(self, p: dict, t: float, b: int, pulso: float, seccion: int):
        """(opacidad, color) de la pista en t, o nada."""
        i = bisect_right(self._desde[p["id"]], t) - 1
        if i < 0 or t >= p["bloques"][i]["hasta"]:
            return None
        x = p["bloques"][i]
        efecto = DE_FABRICA.get(x["efecto"])
        if not efecto or not x["fuerza"]:
            return None
        env = self.senales.valor("wub", t, 0.02, 0.12)
        k, golpe, n = x["fuerza"], False, 0
        desde, falta, largo = t - x["desde"], x["hasta"] - t, x["hasta"] - x["desde"]
        if "golpe" in x["cuando"]:
            desde, falta, n, golpea = self._golpe(x["cuando"]["golpe"], t)
            golpe, env = True, math.exp(-desde / 0.2)
            k *= 0.55 + 0.45 * golpea if desde < falta else 1.0
        elif "sonido" in x["cuando"]:
            parte, desde, n = self.suena_en(t)
            if parte != (-1 if x["cuando"]["sonido"] is None else x["cuando"]["sonido"]):
                return None
            env = self.senales.valor("wub" if parte >= 0 else "volumen", t, 0.04, 0.2)
            k *= 0.7 + 0.3 * env
            largo = self.tramos[n][1] - self.tramos[n][0]
        maestro = self.maestro[seccion]
        k *= {"protagonista": maestro, "fondo": min(1.0, maestro), "base": min(1.0, maestro ** 0.5)}.get(p["papel"], maestro if x["efecto"] == "carga" else 1.0)
        m = Momento(t=t, desde=desde, falta=falta, periodo=self.periodo, pulso=pulso, n=max(0, n), golpe=golpe, env=env,
                    senal=lambda nombre: self.senales.valor(nombre, t, 0.03, 0.15), sentido=x["sentido"], largo=largo)
        a, rgb = pintar(efecto["receta"], self.L, self.zonas[x["donde"]], m, self.color(x["color"]), self._tonos["segundo"], tamano=x["tamano"], estrobos=self.strobes)
        if x["efecto"] == "estallido" and not self.strobes:
            k *= 0.6  # la entrada al drop se nota, pero no es un destello
        return np.clip(a * k, 0, 1) if x["efecto"] != "apagon" else a, rgb

    def _donde(self, t: float) -> tuple[int, float, int]:
        b, ph = self.partitura._beat(t)
        return b, b - self.partitura.downbeat + ph, self.partitura.section_at(t)

    def render_solo(self, t: float, parte: int) -> np.ndarray:
        """Una sola parte sobre negro, aunque esté apagada."""
        C = np.zeros((self.L.n, 3))
        if 0 <= t < self.song["duration"]:
            p = next(p for p in self.pistas if p["id"] == str(parte))
            if hecho := self._pista(p, t, *self._donde(t)):
                C = hecho[1] * hecho[0][:, None]
        return np.clip(C, 0, 1)

    def render(self, t: float) -> np.ndarray:
        L, C = self.L, np.zeros((self.L.n, 3))
        if t < 0 or t >= self.song["duration"]:
            return C
        for desde, hasta, colores, efecto in self.partitura.moments:  # un momento dibujado reemplaza todo
            if desde <= t < hasta:
                onda = 0.5 - 0.5 * math.cos(math.pi * sum(self.partitura._beat(t)))
                return self._limitar(np.clip(self.partitura._figure(C, t, colores, efecto, 1.0, onda), 0, 1), np.zeros(L.n), C)
        donde, lugar = self._donde(t), self.lugar(t)
        adelante, tapa = np.zeros((L.n, 3)), np.zeros(L.n)  # lo de adelante ya multiplicado, y cuánto tapa
        for p in self.pistas:
            hecho = None if p["apagada"] else self._pista(p, t, *donde)
            if not hecho:
                continue
            a, rgb = hecho
            if p["papel"] in FRENTE:
                adelante = adelante * (1 - a[:, None]) + rgb * a[:, None]
                tapa = 1 - (1 - tapa) * (1 - a)
            else:
                a = a * lugar if p["papel"] != "base" else a
                C = C * (1 - a[:, None]) + rgb * a[:, None]
        s = self.song["sections"][donde[2]]
        if s["type"] == "final":
            resto = max(0.0, (s["end"] - t) / (s["end"] - s["start"])) ** 0.7
            C, adelante = C * resto, adelante * resto
        return self._limitar(self._con_forma(np.clip(C, 0, 1), tapa, adelante), tapa, adelante)

    def _con_forma(self, atras: np.ndarray, tapa: np.ndarray, adelante: np.ndarray) -> np.ndarray:
        """Si entre todos llenan una pantalla, baja lo más débil de atrás: sin partes oscuras no hay figura, hay un destello."""
        luz = (atras * (1 - tapa[:, None]) + adelante).max(axis=1)
        out = atras
        for d in range(len(self.L.counts)):
            z = self.L.dev == d
            llena = float(np.clip(luz[z] / LLENO, 0, 1).mean())
            if llena <= COBERTURA:
                continue
            k = min(1.0, (llena - COBERTURA) / (0.95 - COBERTURA))
            mia = atras[z].max(axis=1)
            debil = 1 - np.clip(mia / max(1e-6, luz[z].max()), 0, 1)
            if out is atras:
                out = atras.copy()
            out[z] = atras[z] * (np.clip(1 - k * 3 * debil, 0.1, 1) * (1 - 0.35 * k * float(tapa[z].max())))[:, None]
        return out

    def _limitar(self, atras: np.ndarray, tapa: np.ndarray, adelante: np.ndarray) -> np.ndarray:
        """Junta todo. Si una tira se pasa de corriente, baja primero lo de atrás y recién después el conjunto."""
        junta = lambda k: np.clip(atras * k * (1 - tapa[:, None]) + adelante, 0, 1 if self.strobes else TOPE_SUAVE)
        C = junta(1.0)
        if not self.strobes:  # sin destellos: un cuarto de cada pantalla queda siempre por debajo de "prendido"
            for d in range(len(self.L.counts)):
                z = self.L.dev == d
                if (piso := float(np.quantile(C[z].max(axis=1), 0.25))) > 0.95 * LLENO:
                    C[z] *= 0.95 * LLENO / piso
            atras, adelante, tapa = C, np.zeros_like(C), np.zeros(self.L.n)
        if not self.limites:
            return C
        gasto = lambda x: consumo(x, self.L, gamma=self.gamma, brillos=[l["factor"] if l else 0.0 for l in self.limites])
        for i, limite in enumerate(self.limites):
            if not limite or gasto(C)[i] <= limite["ma"]:
                continue
            z, bajo, alto = self.L.dev == i, 0.35, 1.0
            for _ in range(5):
                k = (bajo + alto) / 2
                bajo, alto = (k, alto) if gasto(junta(k))[i] <= limite["ma"] else (bajo, k)
            C[z] = junta(bajo)[z]
            if (mA := gasto(C)[i]) > limite["ma"]:
                C[z] *= (limite["ma"] / mA) ** (1 / self.gamma)
        return C
