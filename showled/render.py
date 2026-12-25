"""El "iluminador": convierte análisis + plan en colores para un instante t.

render(t) no guarda estado entre cuadros, así que pausar, saltar o rebobinar
funciona siempre igual.
"""
from __future__ import annotations

from bisect import bisect_right

import numpy as np
from scipy.ndimage import maximum_filter1d

from .layout import Layout

# Cada tema: (tres colores tranquilos, tres colores de momentos fuertes)
THEMES = {
    "dubstep": ([(0.20, 0.00, 0.55), (0.00, 0.30, 0.20), (0.00, 0.05, 0.60)],
                [(0.20, 1.00, 0.00), (0.65, 0.00, 1.00), (0.00, 0.75, 1.00)]),
    "laser": ([(0.00, 0.00, 0.45), (0.35, 0.00, 0.30), (0.00, 0.20, 0.35)],
              [(1.00, 0.00, 0.00), (0.00, 1.00, 0.10), (0.05, 0.10, 1.00)]),
    "neon": ([(0.10, 0.00, 0.60), (0.00, 0.35, 0.80), (0.45, 0.00, 0.70)],
             [(1.00, 0.00, 0.45), (0.00, 0.80, 1.00), (0.60, 0.00, 1.00)]),
    "fuego": ([(0.55, 0.03, 0.00), (0.80, 0.22, 0.00), (0.35, 0.00, 0.10)],
              [(1.00, 0.08, 0.00), (1.00, 0.55, 0.00), (1.00, 0.00, 0.35)]),
    "oceano": ([(0.00, 0.08, 0.50), (0.00, 0.35, 0.45), (0.05, 0.00, 0.40)],
               [(0.00, 0.30, 1.00), (0.00, 1.00, 0.65), (0.35, 0.00, 1.00)]),
    "atardecer": ([(0.40, 0.00, 0.35), (0.80, 0.15, 0.10), (0.15, 0.00, 0.45)],
                  [(1.00, 0.25, 0.00), (1.00, 0.00, 0.55), (0.35, 0.00, 1.00)]),
    "toxico": ([(0.00, 0.30, 0.05), (0.00, 0.25, 0.35), (0.20, 0.00, 0.40)],
               [(0.25, 1.00, 0.00), (0.80, 0.00, 1.00), (0.00, 1.00, 0.80)]),
}
TYPES = ["intro", "estrofa", "coro", "subida", "drop", "calma", "final"]
WHITE = np.ones(3)


def _pulse(dt: float, tau: float) -> float:
    return float(np.exp(-dt / tau)) if dt >= 0 else 0.0


def _over(base: np.ndarray, alpha, color) -> np.ndarray:
    """Pinta `color` encima de `base` con opacidad `alpha` (escalar o por LED)."""
    a = np.clip(np.asarray(alpha, dtype=float), 0, 1)
    a = a[..., None] if a.ndim else a
    return base * (1 - a) + np.asarray(color) * a


class Renderer:
    def __init__(self, song: dict, layout: Layout, *, strobes: bool = True):
        self.song = song
        self.L = layout
        self.strobes = strobes
        self.beats = song["beats"]
        self.period = 60.0 / song["tempo"]
        self.fps = song["fps"]
        self.events = {k: ([e[0] for e in song[k]], [e[1] for e in song[k]])
                       for k in ("kicks", "snares", "hats")}
        self.starts = [s["start"] for s in song["sections"]]
        self._arrays = {k: np.asarray(song[k]) for k in ("presence", "pitch", "note")}
        # el wub se mide contra lo más fuerte de su entorno, para que use todo el recorrido
        self._wob_peak = maximum_filter1d(np.asarray(song["wobble"]), size=int(3 * self.fps) | 1)

    # ---------- utilidades de tiempo ----------
    def _beat(self, t: float) -> tuple[int, float]:
        b = self.beats
        i = max(0, bisect_right(b, t) - 1)
        length = (b[i + 1] - b[i]) if i + 1 < len(b) else self.period
        return i, float(np.clip((t - b[i]) / (length or self.period), 0, 0.999))

    def _last(self, kind: str, t: float) -> tuple[float, float, int]:
        times, strength = self.events[kind]
        i = bisect_right(times, t) - 1
        if i < 0:
            return 1e3, 0.0, -1
        return t - times[i], strength[i], i

    def _curve(self, name: str, t: float) -> float:
        c = self.song[name]
        return c[min(len(c) - 1, max(0, int(t * self.fps)))]

    def _palette(self, sec: dict) -> tuple[list, list]:
        calm, peak = THEMES.get(self.song.get("theme", "neon"), THEMES["neon"])
        r = sec.get("group", 0) % 3  # las secciones repetidas rotan igual los colores
        rot = lambda c: [np.array(c[(i + r) % 3]) for i in range(3)]
        return rot(calm), rot(peak)

    def _sparkle(self, C, t, density: float, color, tau=0.09):
        dt, st, i = self._last("hats", t)
        if i < 0 or dt > 4 * tau:
            return C
        rng = np.random.default_rng(9173 + i)
        pick = rng.choice(self.L.n, size=max(1, int(self.L.n * density)), replace=False)
        a = np.zeros(self.L.n)
        a[pick] = st * _pulse(dt, tau)
        return _over(C, a, color)

    def _ripple(self, C, t, color, speed_beats=0.7, width=0.13, kind="kicks"):
        """Onda que sale de abajo al centro y sube por los dos costados."""
        dt, st, i = self._last(kind, t)
        if i < 0:
            return C
        front = dt / (self.period * speed_beats)
        a = np.exp(-((self.L.s - front) / width) ** 2) * st * _pulse(dt, 0.30)
        a = np.maximum(a, (self.L.s < 0.12) * st * _pulse(dt, 0.12))
        return _over(C, a * 1.4, color)

    # ---------- escenas ----------
    def _intro(self, t, sec, p):
        L, (c, _) = self.L, self._palette(sec)
        mix = 0.5 + 0.5 * np.sin(2 * np.pi * (L.ang - t * 0.05))
        base = c[0] * mix[:, None] + c[1] * (1 - mix[:, None])
        level = 0.22 + 0.55 * self._curve("melody", t) + 0.2 * self._curve("loud", t)
        C = base * min(1.0, level)
        # si la intro ya trae un bajo fuerte (riddim), que la luz lo siga
        heavy = float(np.clip((self._curve("loud", t) - 0.55) / 0.3, 0, 1))
        if heavy > 0:
            wub = self._wobble_layer(t, [c[1], self._palette(sec)[1][0], c[2]])
            C = C * (1 - 0.65 * heavy) + wub * heavy
        if sec["start"] < 1.0:  # el tema "enciende" las pantallas de abajo hacia arriba
            C = C * np.clip((p * 1.8 - L.s) / 0.25 + 0.15, 0, 1)[:, None]
        C = self._ripple(C, t, c[2], speed_beats=1.2, width=0.2)
        return self._sparkle(C, t, 0.03, WHITE * 0.7)

    # ---------- capas: batería y melodía ----------
    def _series(self, name: str, times: np.ndarray) -> np.ndarray:
        c = self._arrays[name]
        idx = np.clip((times * self.fps).astype(int), 0, len(c) - 1)
        return c[idx]

    def _note_colors(self, notes: np.ndarray, k: list) -> np.ndarray:
        """Cada nota tiene su color, mezclando los tres de la paleta en rueda."""
        pos = (notes.astype(float) * 7 % 12) / 4.0  # notas vecinas -> colores distintos
        i = pos.astype(int) % 3
        f = (pos - np.floor(pos))[:, None]
        cols = np.array(k)
        return cols[i] * (1 - f) + cols[(i + 1) % 3] * f

    def _melody_layer(self, t: float, k: list, travel_beats: float = 2.0) -> np.ndarray:
        """La melodía "cae" desde arriba: arriba suena ahora, abajo sonó hace un par de pulsos.

        El color es la nota; el brillo, su presencia; los tonos agudos encienden
        además una zona más ancha.
        """
        L = self.L
        delay = (1 - L.s) * self.period * travel_beats
        times = np.maximum(t - delay, 0)
        pres = self._series("presence", times)
        pitch = self._series("pitch", times)
        col = self._note_colors(self._series("note", times), k)
        level = np.clip((pres - 0.12) / 0.6, 0, 1) ** 1.3
        # contraste entre notas: agudas a pleno, graves algo más tenues
        level *= 0.55 + 0.45 * pitch
        return col * level[:, None]

    def _drum_layer(self, t: float, C: np.ndarray, k: list, bar: int) -> np.ndarray:
        """Bombo: onda desde abajo. Redoblante: costados. Platillos: chispas."""
        L = self.L
        C = self._ripple(C, t, k[bar % 3], speed_beats=0.6, width=0.14)
        dt, st, n = self._last("snares", t)
        if n >= 0:
            sides = (L.u == 0) | (L.u == 1)
            C = _over(C, sides * st * _pulse(dt, 0.12), WHITE * 0.85 + k[(bar + 1) % 3] * 0.15)
        return self._sparkle(C, t, 0.06, WHITE * 0.8)

    def _wobble_layer(self, t: float, k: list) -> np.ndarray:
        """El wub del bajo: la luz crece desde los costados con el volumen y cambia
        de color cuando se abre el filtro."""
        L = self.L
        i = min(len(self._wob_peak) - 1, max(0, int(t * self.fps)))
        env = min(1.0, self._curve("wobble", t) / max(0.25, float(self._wob_peak[i])))
        growl = self._curve("growl", t)
        length = 0.12 + 0.88 * env ** 1.3
        side = 1 - np.abs(2 * L.s - 1)  # 0 arriba y abajo, 1 en la mitad de los costados
        reach = np.clip((length - (1 - side)) / 0.12 + 0.3, 0, 1)
        col = k[0] * (1 - growl) + k[1] * growl
        core = np.clip((length * 0.45 - (1 - side)) / 0.1, 0, 1) * growl * env
        C = col * (0.10 + reach * (0.15 + 0.75 * env))[:, None]
        return _over(C, core * 0.7, WHITE)

    def _lasers(self, t: float, C: np.ndarray, color, kind="snares") -> np.ndarray:
        """Haces finos que salen disparados dando la vuelta, como un láser."""
        L = self.L
        times, strength = self.events[kind]
        i = bisect_right(times, t) - 1
        rank = L.rank[L.dev.astype(int)]
        for j in range(max(0, i - 1), i + 1):
            dt = t - times[j]
            if dt > self.period * 1.5:
                continue
            direction = np.where((rank + j) % 2 == 0, 1.0, -1.0)
            head = dt / (self.period * 0.75)
            tail = (head - (direction * L.ang)) % 1
            beam = np.exp(-tail / 0.045) * strength[j] * _pulse(dt, 0.45)
            twin = np.exp(-((tail - 0.5) % 1) / 0.045) * strength[j] * _pulse(dt, 0.45)
            C = _over(C, np.maximum(beam, twin) * 1.3, color)
            C = _over(C, (tail < 0.02) * _pulse(dt, 0.3), WHITE)
        return C

    def _split_roles(self, bar: int, every: int = 4) -> np.ndarray:
        """True en los LEDs que ahora marcan batería; se turnan las pantallas."""
        rank = self.L.rank[self.L.dev.astype(int)]
        if len(self.L.counts) == 1:
            return self.L.v < 0.34  # una sola tira: abajo batería, el resto melodía
        return (rank + bar // every) % 2 == 1

    # ---------- escenas principales ----------
    def _estrofa(self, t, sec, p):
        L, (c, k) = self.L, self._palette(sec)
        i, ph = self._beat(t)
        bar = (i - self.song["downbeat"]) // 4
        base = c[0] * (1 - L.v[:, None]) + c[1] * L.v[:, None]
        melody = base * 0.12 + self._melody_layer(t, k)
        drums = self._drum_layer(t, base * (0.10 + 0.20 * self._curve("loud", t)), k, bar)
        role = self._split_roles(bar, every=4 if sec.get("group", 0) % 2 == 0 else 8)
        C = np.where(role[:, None], drums, melody)
        return C

    def _coro(self, t, sec, p):
        L, (c, k) = self.L, self._palette(sec)
        i, ph = self._beat(t)
        bar = (i - self.song["downbeat"]) // 4
        kdt, kst, _ = self._last("kicks", t)
        boost = max(kst * _pulse(kdt, 0.15), 0.6 * _pulse(ph * self.period, 0.15))
        if (bar // 4 + sec.get("group", 0)) % 2 == 0:  # bandas que giran al tempo + batería
            phase = L.ang * 3 - (i + ph) / 2
            band = np.clip(1.6 * np.cos(np.pi * ((phase % 1) - 0.5)) ** 2 - 0.3, 0, 1)
            col = np.where((np.floor(phase) % 2 == 0)[:, None], k[0], k[1])
            spin = col * (band * (0.45 + 0.55 * boost))[:, None]
        else:  # "vúmetro" de graves de abajo hacia arriba
            fill = np.clip((0.12 + 0.95 * self._curve("bass", t) - L.v) / 0.12 + 0.5, 0, 1)
            col = k[0] * (1 - L.v[:, None]) + k[1] * L.v[:, None]
            spin = col * (fill * (0.5 + 0.5 * boost))[:, None]
        drums = self._drum_layer(t, spin.copy(), k, bar)
        melody = spin * 0.03 + self._melody_layer(t, k, travel_beats=1.0)
        C = np.where(self._split_roles(bar)[:, None], drums, np.maximum(melody, spin * 0.35))
        return self._fill(C, t, sec, k[2])

    def _drop(self, t, sec, p):
        L, (_, k) = self.L, self._palette(sec)
        i, ph = self._beat(t)
        bar = (i - self.song["downbeat"]) // 4
        since = t - sec["start"]
        phrase = int(max(0.0, since + 0.1) / (self.period * 16))  # cada 4 compases
        k = [k[(j + phrase // 2) % 3] for j in range(3)]
        kdt, kst, _ = self._last("kicks", t)
        sdt, sst, _ = self._last("snares", t)
        wub = self._wobble_layer(t, k)
        if phrase % 2 == 0:  # una pantalla hace el wub, la otra la batería
            drums = k[2] * np.full((L.n, 1), 0.14 + 0.55 * kst * _pulse(kdt, 0.12))
            drums = self._drum_layer(t, drums, [k[2], k[1], k[0]], bar)
            drums = _over(drums, sst * 0.8 * _pulse(sdt, 0.09), k[2])
            C = np.where(self._split_roles(bar)[:, None], drums, wub)
        else:  # las dos: wub de fondo, láseres con el redoblante, estallido con el bombo
            C = wub * 0.6
            C = self._ripple(C, t, k[2], speed_beats=0.45, width=0.12)
            C = self._lasers(t, C, k[2])
        C = self._sparkle(C, t, 0.07 if self.strobes else 0.04, WHITE, tau=0.06)
        C = self._fill(C, t, sec, WHITE)
        if since < 1.2:  # impacto en el primer golpe
            top = 1.0 if self.strobes else 0.55
            C = _over(C, top * _pulse(since, 0.25), WHITE)
        return C

    def _fill(self, C, t, sec, color):
        """En el último pulso de cada 8 compases, un barrido cruza la pieza."""
        i, ph = self._beat(t)
        if (i - self.song["downbeat"]) % 32 == 31:
            x = ph if ((i // 32) % 2 == 0) else 1 - ph
            C = _over(C, np.exp(-((self.L.x - x) / 0.07) ** 2), color)
        return C

    def _subida(self, t, sec, p):
        L, (c, k) = self.L, self._palette(sec)
        i, ph = self._beat(t)
        div = 1 if p < 0.4 else 2 if p < 0.7 else 4
        if not self.strobes:
            div = min(div, 2)
        gate = float(np.exp(-((ph * div) % 1) * 3.5))
        tint = k[0] + (WHITE - k[0]) * p ** 2.5
        fill = np.clip((p * 1.05 - L.s) / 0.08 + 0.5, 0, 1)
        C = c[0] * (0.25 * (1 - p)) * np.ones((L.n, 1))
        C = _over(C, fill, tint * (0.25 + 0.75 * gate))
        C = self._sparkle(C, t, 0.02 + 0.08 * p, WHITE)
        if sec["end"] - t < self.period * 0.5:  # silencio de luz justo antes del drop
            C = C * 0.0
        return C

    def _calma(self, t, sec, p):
        L, (c, _) = self.L, self._palette(sec)
        i, ph = self._beat(t)
        breath = 0.5 - 0.5 * np.cos(2 * np.pi * ((i - self.song["downbeat"] + ph) / 8))
        k = self._palette(sec)[1]
        mix = 0.5 + 0.5 * np.sin(2 * np.pi * (L.v * 0.5 + t * 0.03))
        C = (c[0] * mix[:, None] + c[2] * (1 - mix[:, None])) * (0.20 + 0.30 * breath)
        mel = self._melody_layer(t, k, travel_beats=4.0)
        C = _over(C, mel.max(axis=1) * 0.9, mel / (mel.max(axis=1, keepdims=True) + 1e-9) * 0.9)
        return self._sparkle(C, t, 0.015, WHITE * 0.5, tau=0.25)

    def _final(self, t, sec, p):
        return self._intro(t, {**sec, "start": 99.0}, p) * max(0.0, 1 - p) ** 1.2

    # ---------- entrada principal ----------
    def _scene(self, idx: int, t: float) -> np.ndarray:
        sec = self.song["sections"][idx]
        p = float(np.clip((t - sec["start"]) / max(0.1, sec["end"] - sec["start"]), 0, 1))
        fn = getattr(self, "_" + (sec["type"] if sec["type"] in TYPES else "estrofa"))
        return fn(t, sec, p)

    def section_at(self, t: float) -> int:
        return max(0, bisect_right(self.starts, t) - 1)

    def render(self, t: float) -> np.ndarray:
        """Matriz (n_leds, 3) en 0..1, sin corrección gamma."""
        if t < 0 or t >= self.song["duration"]:
            return np.zeros((self.L.n, 3))
        idx = self.section_at(t)
        C = self._scene(idx, t)
        sec = self.song["sections"][idx]
        fade = self.period * 0.8
        since = t - sec["start"]
        if idx and since < fade and sec["type"] != "drop":
            a = since / fade
            C = self._scene(idx - 1, t) * (1 - a) + C * a
        return np.clip(C, 0, 1)


def to_bytes(frame: np.ndarray, brightness: float = 1.0, gamma: float = 2.0) -> np.ndarray:
    """Convierte a bytes para los LEDs (brillo máximo + gamma)."""
    return np.round(np.clip(frame, 0, 1) ** gamma * 255 * float(np.clip(brightness, 0, 1))).astype(np.uint8)
