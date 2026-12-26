"""Lo que se sabe de un tema, listo para componer: golpes, qué suena, frases y cómo es cada sonido."""
from __future__ import annotations

import math
from bisect import bisect_right

import numpy as np

from . import ritmo
from .efectos import DE_FABRICA
from .score import VOCES, ScoreRenderer
from .senales import Senales

CLASES = {"bombo": "kicks", "redoble": "snares", "platillos": "hats", "agudo": "highs", "snare2": "snares2"}
SE_VE_EN = {"bombo": "bajos", "redoble": "medios", "platillos": "aire", "agudo": "agudos", "snare2": "medios"}  # visible.BANDAS
ATAQUE = (0.03, 0.09)  # segundos antes y después de un golpe donde se mira si pasa el corte
CORTO = 3   # medios pulsos: menos que esto es un cambio que no se llega a ver
FRASE = 32  # pulsos: 8 compases
ENERGIA = {"calma": 0, "intro": 1, "final": 0, "estrofa": 2, "subida": 2, "coro": 3, "drop": 4}


class Musica:
    def __init__(self, cancion: dict, layout, strobes: bool = True):
        cancion = ritmo.aplicar(cancion)
        self.song, self.L = cancion, layout
        self.efectos = {**DE_FABRICA, **(cancion.get("efectos_propios") or {})}
        self.partitura = ScoreRenderer({**cancion, "partes": {}}, layout, strobes=strobes)  # golpes y sonidos, ya corregidos
        self.periodo, self.senales = self.partitura.period, Senales(cancion)
        self.golpes = {n: self._ralear(self._a_la_vista(n, self.partitura.hits[k]), 0.16) for n, k in CLASES.items()}
        self._ralos: dict[tuple, tuple] = {}
        self.tramos = self._estables()
        self._inicios = [a for a, _, _ in self.tramos]
        self.frases = self._frases()
        self.rasgos = self._rasgos()

    # ---------- golpes ----------
    def _a_la_vista(self, nombre: str, golpes: list) -> list:
        """Los que pasan el corte del espectrograma. Los puestos a mano quedan siempre."""
        if not self.senales.corte:
            return golpes
        mano = [g[0] for g in ((self.song.get("golpes") or {}).get(CLASES[nombre]) or {}).get("agregados", [])]
        ve, fps = self.senales.curvas[f"ve_{SE_VE_EN[nombre]}"], self.senales.fps
        pasa = lambda t: ve[max(0, int((t - ATAQUE[0]) * fps)):int((t + ATAQUE[1]) * fps) + 1].any()
        return [g for g in golpes if pasa(g[0]) or any(abs(g[0] - m) < 0.01 for m in mano)]

    @staticmethod
    def _ralear(golpes: list, minimo: float) -> list:
        """Deja al menos `minimo` segundos entre uno y otro: más seguidos se verían como un parpadeo."""
        out = []
        for g in golpes:
            if not out or g[0] - out[-1][0] >= minimo:
                out.append(g)
        return out

    def golpe(self, nombre: str, t: float, separa: float = 0) -> tuple[float, float, int, float]:
        """(desde el último, hasta el próximo, número, fuerza). separa: pulsos que tiene que haber entre golpes."""
        clave = (nombre, separa)
        if clave not in self._ralos:
            v = self._ralear(self.golpes[nombre], separa * self.periodo * 0.9)
            self._ralos[clave] = ([float(g[0]) for g in v], v)
        cuando, v = self._ralos[clave]
        i = bisect_right(cuando, t) - 1
        return (t - cuando[i] if i >= 0 else 1e3), (cuando[i + 1] - t if i + 1 < len(v) else 1e3), i, (v[i][1] if i >= 0 else 0.0)

    # ---------- sonidos ----------
    def suena_en(self, t: float) -> tuple[int, float, int]:
        """(parte o -1, segundos desde que empezó, número de tramo)"""
        i = bisect_right(self._inicios, t) - 1
        if i < 0 or t >= self.tramos[i][1]:
            return -1, 0.0, -1
        return self.tramos[i][2], t - self.tramos[i][0], i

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

    def _rasgos(self) -> dict[int, dict[str, float]]:
        """Cómo es cada sonido, de 0 a 1 comparado con los otros del mismo tema, y qué parte del tiempo suena."""
        fps, curvas = self.senales.fps, self.senales.curvas
        crudo = {}
        for p in VOCES:
            suyos = [(a, b) for a, b, q in self.tramos if q == p]
            if not suyos:
                continue
            junta = lambda n: np.concatenate([curvas[n][int(a * fps):max(int(a * fps) + 1, int(b * fps))] for a, b in suyos])
            medio = lambda n: float(np.nan_to_num(junta(n).mean())) if len(junta(n)) else 0.0
            crudo[p] = {"wub": medio("wub"), "grave": medio("graves"), "grunido": medio("grunido"), "melodia": medio("melodia"),
                        "nota": float(np.std(junta("nota"))) if len(junta("nota")) else 0.0,
                        "largo": float(np.median([b - a for a, b in suyos])), "tiempo": sum(b - a for a, b in suyos)}
        total = sum(x["tiempo"] for x in crudo.values()) or 1.0
        out = {p: {"tiempo": x["tiempo"] / total} for p, x in crudo.items()}
        for n in ("wub", "grave", "grunido", "melodia", "nota", "largo"):
            v = [x[n] for x in crudo.values()]
            rango = max(v, default=0) - min(v, default=0)
            for p in crudo:
                out[p][n] = (crudo[p][n] - min(v)) / rango if rango > 1e-6 else 0.5
        for x in out.values():
            x["corto"] = 1 - x["largo"]
        return out

    # ---------- frases ----------
    def _frases(self) -> list[dict]:
        """Las secciones partidas cada 8 compases, sobre el pulso, con su energía de 0 a 4."""
        beats, out = np.asarray(self.partitura.beats, dtype=float), []
        for s in self.song["sections"]:
            if s["end"] <= s["start"]:
                continue
            cortes = [float(s["start"])]
            if len(beats):
                i = int(np.abs(beats - s["start"]).argmin()) + FRASE
                while i < len(beats) and beats[i] < s["end"] - FRASE / 2 * self.periodo:
                    if beats[i] > cortes[-1]:
                        cortes.append(float(beats[i]))
                    i += FRASE
            for n, (a, b) in enumerate(zip(cortes, [*cortes[1:], float(s["end"])])):
                out.append({"desde": a, "hasta": b, "tipo": s["type"], "energia": ENERGIA[s["type"]], "n": n, "de": len(cortes)})
        for f in out:
            f["ritmo"] = self._bateria(f)
        fuerza = [self._empuje(f) for f in out]
        # comparada con las demás del mismo tipo: un coro flojo baja, una estrofa fuerte sube. El drop y la calma no se discuten
        for f, x in zip(out, fuerza):
            if f["tipo"] in ("estrofa", "coro", "intro"):
                medio = float(np.median(fuerza))
                f["energia"] += int(x > medio + 0.2 and f["tipo"] == "estrofa") - int(x < medio - 0.2)
        return out

    def _bateria(self, f: dict) -> float:
        """De 0 (no hay batería) a 1 (hay una base): con un bombo y un redoble por compás ya la hay."""
        n = sum(f["desde"] - 0.05 <= g[0] < f["hasta"] - 0.05 and g[1] > 0.4 for c in ("bombo", "redoble") for g in self.golpes[c])
        return min(1.0, n * self.periodo / max(0.1, f["hasta"] - f["desde"]) / 0.4)

    def _empuje(self, f: dict) -> float:
        fps = self.senales.fps
        a, b = int(f["desde"] * fps), max(int(f["desde"] * fps) + 1, int(f["hasta"] * fps))
        medio = lambda n: float(self.senales.curvas[n][a:b].mean()) if a < len(self.senales.curvas[n]) else 0.0
        golpes = sum(f["desde"] <= g[0] < f["hasta"] for n in ("bombo", "redoble") for g in self.golpes[n])
        return 0.5 * medio("volumen") + 0.3 * medio("graves") + 0.2 * min(1.0, golpes * self.periodo / (f["hasta"] - f["desde"]))
