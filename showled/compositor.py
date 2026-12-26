"""El motor nuevo: mezcla los bloques del show por capas, con lugar para los golpes y sin pasarse de corriente.

render(t) no guarda nada entre cuadros. Los golpes y sonidos, con lo corregido a mano, los da ScoreRenderer.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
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
EDITADO = ("partes_nuevo", "bloques", "pistas")  # lo que se toca a mano
JUNTOS = 0.05  # segundos: dos que prenden más cerca que esto se ven como uno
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
        self.auto = self.show["pistas"]  # lo que armó el director, sin lo puesto a mano
        self.show = {**self.show, "pistas": documento.encimar(self.auto, cancion.get("bloques"), cancion.get("pistas"))}
        self.partes = [{**p, "zona": self.zonas[p["donde"]], "color": self.color(p["color"]), "nombre_color": p["color"]}
                       for p in director.identidades(m, director.ESTILOS[self.show["estilo"]], a["semilla"], cancion.get("partes_nuevo"))]
        self.pistas = sorted(self.show["pistas"], key=lambda p: documento.PAPELES.index(p["papel"]))
        self._desde = {p["id"]: [b["desde"] for b in p["bloques"]] for p in self.pistas}
        self._seguidos = self._muy_seguidos()
        self._abren = [p for p in self.pistas if not p["apagada"] and p["bloques"] and (p["id"] in ABREN or p["id"] in documento.MIAS)]
        self._frases = [f["desde"] for f in self.show["frases"]]
        self.maestro, self._nivelando = [1.0] * len(self._frases), False
        if not nivelar:
            return
        clave = self._clave()
        if clave not in _NIVELES:
            if any(cancion.get(k) for k in EDITADO):  # se nivela con el show sin editar: si no, desharía lo que se edita
                Compositor({**cancion, **dict.fromkeys(EDITADO)}, layout, strobes=strobes, gamma=gamma, musica=m)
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
            if (x := self.activo(p, t)) and x["efecto"] in self.musica.efectos:
                if p["id"] == "remate":
                    baja = max(baja, 0.8)
                    continue
                if "golpe" in x["cuando"]:
                    desde, _, i, _ = self.musica.golpe(x["cuando"]["golpe"], t, x["cuando"]["separa"])
                elif "cada" in x["cuando"]:
                    desde, _, i = self.cada(x["cuando"]["cada"], self._donde(t)[1])
                else:  # algo que dura: lo puesto a mano en su propia pista tiene que verse
                    baja = max(baja, 0.5 * min(1.0, x["fuerza"])) if p["id"] in documento.MIAS else baja
                    continue
                if i >= 0:
                    baja = max(baja, math.exp(-desde / VUELVE) * min(1.0, x["fuerza"]))
        return 1 - HACER_LUGAR * baja

    def _muy_seguidos(self) -> list[float]:
        """Bordes [desde, hasta, desde, hasta...] de donde lo puesto a mano, sumado a los golpes que ya había, prende más de tres
        veces por segundo: ahí no puede llenar una pantalla. Trabar un golpe automático no cuenta como algo nuevo."""
        nuevos: list[float] = []
        golpes: list[float] = []
        for p in self.pistas:
            for x in p["bloques"] if not p["apagada"] else ():
                if x["efecto"] not in self.musica.efectos or not (x["trabado"] or p["id"] in ABREN):
                    continue
                if "golpe" in x["cuando"]:
                    v = self.musica.golpes[x["cuando"]["golpe"]]
                    ralos = self.musica._ralear(v, x["cuando"]["separa"] * self.periodo * 0.9)
                    (golpes if p["id"] == str(documento.GOLPES[x["cuando"]["golpe"]]) else nuevos).extend(float(g[0]) for g in ralos if x["desde"] <= g[0] < x["hasta"])
                elif not x["trabado"]:
                    golpes.append(x["desde"])
                elif "cada" in x["cuando"]:
                    nuevos += np.arange(x["desde"], x["hasta"], x["cuando"]["cada"] * self.periodo).tolist()
                else:
                    nuevos += [x["desde"], *(a for a, _, _ in self.tramos if "sonido" in x["cuando"] and x["desde"] <= a < x["hasta"])]
        prende: list[tuple[float, bool]] = []
        for t, nuevo in sorted([(t, True) for t in nuevos] + [(t, False) for t in golpes]):
            if prende and t - prende[-1][0] < JUNTOS:  # a la vez: es un solo destello
                prende[-1] = (prende[-1][0], prende[-1][1] or nuevo)
            else:
                prende.append((t, nuevo))
        bordes: list[float] = []
        for k in range(len(prende) - 3):
            a, z = prende[k][0], prende[k + 3][0]
            if z - a < 1 and any(nuevo for _, nuevo in prende[k:k + 4]):
                if bordes and a - 0.5 <= bordes[-1]:
                    bordes[-1] = max(bordes[-1], z + 0.5)
                else:
                    bordes += [a - 0.1, z + 0.5]
        return bordes

    def cada(self, pulsos: float, pulso: float) -> tuple[float, float, int]:
        """(desde el último, hasta el próximo, número) de un golpe cada tantos pulsos, contados desde el 1."""
        n = math.floor(pulso / pulsos + 1e-6)
        desde = max(0.0, pulso - n * pulsos) * self.periodo
        return desde, pulsos * self.periodo - desde, n

    # ---------- dibujo ----------
    def _a_la_vista(self, p: dict, t: float) -> float:
        """Cuánto de la pista se muestra: solo lo que pasa el corte del espectrograma. Las raíces compensan la gamma, para
        que la luz crezca parejo con lo que se ve. Los golpes ya vienen elegidos de Musica. Trabar un bloque no cambia esto;
        lo que se agrega en «Míos» o se repite al ritmo es a propósito, y se ve siempre."""
        s = self.senales
        if not s.corte or p["id"] == "apagon" or p["id"] in PISTAS_DE_GOLPES:
            return 1.0
        if p["id"] in documento.MIAS or (x := self.activo(p, t)) and x["trabado"] and not {"cada", "golpe"}.isdisjoint(x["cuando"]):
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
        a, z = x.get("de") or (x["desde"], x["hasta"])  # un pedazo sigue por donde iba el bloque entero
        desde, falta, largo = t - a, z - t, z - a
        if "golpe" in x["cuando"]:
            desde, falta, n, golpea = self.musica.golpe(x["cuando"]["golpe"], t, x["cuando"]["separa"])
            golpe, env = True, math.exp(-desde / 0.2)
            k *= 0.55 + 0.45 * golpea if desde < falta else 1.0
        elif "cada" in x["cuando"]:
            desde, falta, n = self.cada(x["cuando"]["cada"], pulso)
            golpe, env = True, math.exp(-desde / 0.2)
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
            p = next((p for p in self.pistas if p["id"] == str(parte)), None)
            if p and (hecho := self._pista(p, t, *self._donde(t))):
                C = hecho[1] * hecho[0][:, None] * self._a_la_vista(p, t)
        return np.clip(C, 0, 1)

    def luces(self, ids: list[str], desde: float, hasta: float, n: int, respiro: float = 0.0) -> np.ndarray:
        """Cómo se ve cada pista a lo largo del tiempo: bytes (pista, tira, columna, rgb). Para dibujar los bloques con su luz.
        respiro: segundos que descansa entre columnas, para no trabar las luces que están sonando."""
        paso, cuales = (hasta - desde) / n, [next((p for p in self.pistas if p["id"] == i), None) for i in ids]
        veces = max(1, min(3, round(paso / 0.04)))  # de lejos, un golpe entra entero en una columna: se busca su mejor momento
        out, zonas = np.zeros((len(ids), len(self.L.counts), n, 3)), [self.L.dev == d for d in range(len(self.L.counts))]
        for c in range(n):
            if respiro:
                time.sleep(respiro)
            for v in range(veces):
                t = desde + (c + (v + 0.5) / veces) * paso
                if not 0 <= t < self.song["duration"]:
                    continue
                donde = self._donde(t)
                for k, p in enumerate(cuales):
                    if p and (hecho := self._pista(p, t, *donde)):
                        C = hecho[1] * hecho[0][:, None] * self._a_la_vista(p, t)
                        for d, z in enumerate(zonas):
                            x = C[z].mean(axis=0)
                            if x.sum() > out[k, d, c].sum():
                                out[k, d, c] = x
        return np.round(np.clip(1.8 * out, 0, 1) ** 0.6 * 255).astype(np.uint8)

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
        k = bisect_right(self._seguidos, t)  # adentro de un pedazo si la cuenta de bordes es impar
        return self._limitar(self._con_forma(np.clip(C, 0, 1), tapa, adelante), tapa, adelante, calmo=k % 2 == 1)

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

    def _limitar(self, atras: np.ndarray, tapa: np.ndarray, adelante: np.ndarray, calmo: bool = False) -> np.ndarray:
        """Junta todo. Si una tira se pasa de corriente, baja primero lo de atrás y recién después el conjunto. calmo: sin destellos en este momento."""
        junta = lambda k: np.clip(atras * k * (1 - tapa[:, None]) + adelante, 0, 1 if self.strobes else TOPE_SUAVE)
        C = junta(1.0)
        if calmo or not self.strobes:  # sin destellos: un cuarto de cada pantalla queda siempre por debajo de "prendido"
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
