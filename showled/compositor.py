"""El motor nuevo: mezcla los bloques del show por capas, con lugar para los golpes y sin pasarse de corriente.

render(t) no guarda nada entre cuadros. Los golpes y sonidos, con lo corregido a mano, los da ScoreRenderer.
"""
from __future__ import annotations

import hashlib
import json
import math
from bisect import bisect_right

import numpy as np

from . import director, paleta, show as documento
from .efectos import TOPE_SUAVE, Momento, pintar
from .render import WHITE
from .salida import consumo
from .musica import Musica
from .score import PARTS, VOCES

HACER_LUGAR, VUELVE = 0.8, 0.28  # cuánto baja lo de atrás en un golpe, y en cuántos segundos vuelve
FRENTE = ("acento", "transicion")
ABREN = ("0", "1", "9", "remate")  # las pistas que piden lugar: bombo, redoble, snare 2 y remates
CORRE = 0.15  # segundos antes de un bombo en que el subgrave empieza a apagarse
PISTAS_DE_GOLPES = {str(i) for i in documento.GOLPES.values()}
MUESTRAS = 14  # cuadros por frase para nivelar, como mucho
SUBE = (1.0, 1.0, 1.0, 0.9, 1.4)  # cuánto puede reforzar a la melodía el nivelado, por energía: más, y taparía a los golpes
LLENO, COBERTURA = 0.4, 0.65  # desde cuánta luz cuenta como prendido, y cuánta pantalla puede estarlo

_NIVELES: dict[str, list[float]] = {}  # se arma de nuevo en cada retoque: nivelar es lo que más tarda


class Compositor:
    def __init__(self, cancion: dict, layout, *, strobes: bool = True, limites: list[dict | None] | None = None, gamma: float = 2.0,
                 musica: Musica | None = None, nivelar: bool = True):
        """limites: por tira, {"ma": corriente que queda para los LEDs, "factor": brillo total aplicado} o None.
        nivelar: ajustar la luz de cada frase; para probar un efecto suelto no hace falta, y es lo que más tarda."""
        self.song, self.L, self.strobes, self.limites, self.gamma = cancion, layout, strobes, limites, gamma
        self.musica = m = musica or Musica(cancion, layout, strobes)
        self.song = m.song  # con la base rítmica ya puesta
        self.partitura, self.periodo, self.zonas, self.senales = m.partitura, m.periodo, m.partitura.zonas, m.senales
        self.golpes, self.tramos, self.suena_en = m.golpes, m.tramos, m.suena_en
        self._colores()
        a = {**director.DE_ENTRADA, **(cancion.get("armado") or {})}
        self.show = director.armar(m, a["estilo"], a["semilla"], a["energia"], cancion.get("partes_nuevo"))
        self.partes = [{**p, "zona": self.zonas[p["donde"]], "color": self.color(p["color"]), "nombre_color": p["color"]}
                       for p in director.identidades(m, director.ESTILOS[self.show["estilo"]], a["semilla"], cancion.get("partes_nuevo"))]
        self.pistas = sorted(self.show["pistas"], key=lambda p: documento.PAPELES.index(p["papel"]))
        self._desde = {p["id"]: [b["desde"] for b in p["bloques"]] for p in self.pistas}
        self._abren = [p for p in self.pistas if not p["apagada"] and p["bloques"] and p["id"] in ABREN]
        self._frases = [f["desde"] for f in self.show["frases"]]
        self.maestro, self._nivelando = [1.0] * len(self._frases), False
        if not nivelar:
            return
        clave = self._clave()
        if clave not in _NIVELES:
            if cancion.get("partes_nuevo"):  # se nivela con el show sin editar: si no, desharía lo que se edita
                Compositor({**cancion, "partes_nuevo": {}}, layout, strobes=strobes, gamma=gamma, musica=m)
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
                 r.downbeat, r.period, s.get("figuras"), {**director.DE_ENTRADA, **(s.get("armado") or {})}, self.L.devices, self.strobes, self.gamma, float(np.sum(s["loud"])), float(np.sum(s["wobble"])),
                 [float(c.sum()) for n, c in self.senales.curvas.items() if n.startswith("ve_")]]
        return hashlib.sha1(json.dumps(cosas, default=float).encode()).hexdigest()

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
        """Ajusta cada frase para que dé la luz que le pidió el director."""
        limites, self.limites, self._nivelando = self.limites, None, True  # el tope de una tira no tiene que cambiar a las otras
        frases = self.show["frases"]
        n = max(6, min(MUESTRAS, 1200 // max(1, len(frases))))
        for _ in range(3):
            for i, f in enumerate(frases):
                if f["hasta"] - f["desde"] < 4 * self.periodo:
                    continue
                t = np.linspace(f["desde"], f["hasta"], n + 2)[1:-1] + np.linspace(0, self.periodo, n)
                luz = np.mean([self.render(float(x)).max(axis=1).mean() for x in t])
                self.maestro[i] = float(np.clip(self.maestro[i] * f["luz"] / max(0.01, luz), 0.25, SUBE[f["energia"]]))
        self.limites, self._nivelando = limites, False

    # ---------- estado en el tiempo ----------
    def activo(self, p: dict, t: float) -> dict | None:
        """El bloque de esa pista que está sonando."""
        i = bisect_right(self._desde[p["id"]], t) - 1
        return p["bloques"][i] if i >= 0 and t < p["bloques"][i]["hasta"] else None

    def lugar(self, t: float) -> float:
        """Cuánto queda de lo de atrás: un golpe lo baja un instante para que se lea, y un remate lo baja mientras dura."""
        baja = 0.0
        for p in self._abren:
            if x := self.activo(p, t):
                if p["id"] == "remate":
                    baja = max(baja, 0.8)
                    continue
                desde, _, i, _ = self.musica.golpe(x["cuando"]["golpe"], t, x["cuando"]["separa"])
                if i >= 0:
                    baja = max(baja, math.exp(-desde / VUELVE) * min(1.0, x["fuerza"]))
        return 1 - HACER_LUGAR * baja

    # ---------- dibujo ----------
    def _a_la_vista(self, p: dict, t: float) -> float:
        """Cuánto de la pista se muestra: solo lo que pasa el corte del espectrograma. Las raíces compensan la gamma, para
        que la luz crezca parejo con lo que se ve. Los golpes ya vienen elegidos de Musica."""
        s = self.senales
        if not s.corte or p["id"] == "apagon" or p["id"] in PISTAS_DE_GOLPES:
            return 1.0
        if self._nivelando:  # como si se viera todo: lo que apaga el corte no se compensa con más luz
            return 0.0 if p["id"] in ("velas", "sub") else 1.0
        if p["id"] == "velas":
            return s.valor("calma", t)
        if p["id"] == "sub":  # se corre un instante antes de cada bombo, para que el golpe se lea
            return s.valor("ve_sub", t, 0.02, 0.08) ** 0.5 * min(1.0, self.musica.golpe("bombo", t)[1] / CORRE) * self.lugar(t)
        if p["papel"] == "protagonista":
            if any(c["parte"] in VOCES and c["desde"] <= t < c["hasta"] for c in self.song.get("sonidos") or []):
                return 1.0  # lo puesto a mano se ve siempre
            return s.valor("ve_medios", t, 0.02, 0.08) ** 0.5
        if p["papel"] == "fondo":
            return s.valor("ve_todo", t, 0.05, 0.3) * (1 - s.valor("calma", t))
        return s.valor("ve_todo", t, 0.05, 0.2) ** 0.5

    def _pista(self, p: dict, t: float, b: int, pulso: float, frase: int):
        """(opacidad, color) de la pista en t, o nada. Sin contar todavía cuánto queda a la vista."""
        x = self.activo(p, t)
        efecto = x and self.musica.efectos.get(x["efecto"])
        if not efecto or not x["fuerza"]:
            return None
        hecho = self.bloque(x, efecto["receta"], t, b, pulso, "ve_sub" if p["id"] == "sub" else "wub")
        if not hecho:
            return None
        maestro = self.maestro[frase] if p["id"] != "velas" else 1.0
        k = {"protagonista": maestro, "fondo": min(1.0, maestro), "base": min(1.0, maestro ** 0.5)}.get(p["papel"], maestro if x["efecto"] == "carga" else 1.0)
        if x["efecto"] == "estallido" and not self.strobes:
            k *= 0.6  # la entrada al drop se nota, pero no es un destello
        return (np.clip(hecho[0] * k, 0, 1) if x["efecto"] != "apagon" else hecho[2]), hecho[1]

    def bloque(self, x: dict, receta: dict, t: float, b: int, pulso: float, con: str = "wub"):
        """(opacidad con su fuerza, color, opacidad de la receta) de un bloque que está sonando, o nada."""
        k, golpe, n, sube, baja = x["fuerza"], False, 0, 0.02, 0.12
        env = self.senales.valor(con, t, sube, baja)
        desde, falta, largo = t - x["desde"], x["hasta"] - t, x["hasta"] - x["desde"]
        if "golpe" in x["cuando"]:
            desde, falta, n, golpea = self.musica.golpe(x["cuando"]["golpe"], t, x["cuando"]["separa"])
            golpe, env = True, math.exp(-desde / 0.2)
            k *= 0.55 + 0.45 * golpea if desde < falta else 1.0
        elif "sonido" in x["cuando"]:
            parte, desde, n = self.suena_en(t)
            if parte != (-1 if x["cuando"]["sonido"] is None else x["cuando"]["sonido"]):
                return None
            con, sube, baja = "wub" if parte >= 0 else "volumen", 0.04, 0.2
            env = self.senales.valor(con, t, sube, baja)
            k *= 0.7 + 0.3 * env
            largo = self.tramos[n][1] - self.tramos[n][0]

        def senal(nombre: str, suave: float = 0.0) -> float:
            if nombre != "propio":
                return self.senales.valor(nombre, t, 0.03 + 0.3 * suave, 0.15 + 0.9 * suave)
            return math.exp(-desde / (0.2 + 0.6 * suave)) if golpe else self.senales.valor(con, t, sube + 0.3 * suave, baja + 0.9 * suave)

        m = Momento(t=t, desde=desde, falta=falta, periodo=self.periodo, pulso=pulso, n=max(0, n), golpe=golpe, env=env,
                    senal=senal, sentido=x["sentido"], largo=largo)
        a, rgb = pintar(receta, self.L, self.zonas[x["donde"]], m, self.color(x["color"]), self._tonos["segundo"], tamano=x["tamano"], estrobos=self.strobes)
        return a * k, rgb, a

    def _donde(self, t: float) -> tuple[int, float, int]:
        b, ph = self.partitura._beat(t)
        return b, b - self.partitura.downbeat + ph, max(0, bisect_right(self._frases, t) - 1)

    def render_solo(self, t: float, parte: int) -> np.ndarray:
        """Una sola parte sobre negro, aunque esté apagada."""
        C = np.zeros((self.L.n, 3))
        if 0 <= t < self.song["duration"]:
            p = next(p for p in self.pistas if p["id"] == str(parte))
            if hecho := self._pista(p, t, *self._donde(t)):
                C = hecho[1] * hecho[0][:, None] * self._a_la_vista(p, t)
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
            ve = 0.0 if p["apagada"] else self._a_la_vista(p, t)
            hecho = self._pista(p, t, *donde) if ve > 0.002 else None
            if not hecho:
                continue
            a, rgb = hecho[0] * ve, hecho[1]
            if p["papel"] in FRENTE:
                adelante = adelante * (1 - a[:, None]) + rgb * a[:, None]
                tapa = 1 - (1 - tapa) * (1 - a)
            else:
                a = a * lugar if p["papel"] != "base" and p["id"] != "velas" else a  # las velas no saltan con nada
                C = C * (1 - a[:, None]) + rgb * a[:, None]
        s = self.song["sections"][self.partitura.section_at(t)]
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
