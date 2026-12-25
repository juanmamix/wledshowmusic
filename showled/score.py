"""La "partitura visual": cada sonido tiene siempre la misma figura, color y lugar.

1. find_voices: agrupa por timbre cada medio pulso del tema, así los sonidos que
   vuelven quedan con la misma etiqueta.
2. ScoreRenderer: le da a cada etiqueta (y a cada golpe de batería) un sitio fijo.
"""
from __future__ import annotations

from bisect import bisect_right

import numpy as np
from scipy.signal import find_peaks

from .render import WHITE, Renderer, _over, _pulse

# nombre, dónde, color
PARTS = [
    ("BOMBO", "TV abajo", (1.00, 0.12, 0.00)),
    ("REDOBLE", "monitor entero", (1.00, 1.00, 1.00)),
    ("PLATILLOS", "monitor arriba", (0.00, 0.90, 1.00)),
    ("SONIDO A", "TV costados", (0.15, 1.00, 0.00)),
    ("SONIDO B", "monitor costados", (0.70, 0.00, 1.00)),
    ("SONIDO C", "TV arriba", (1.00, 0.70, 0.00)),
    ("SONIDO D", "monitor gira", (0.05, 0.20, 1.00)),
    ("AGUDO", "barrido", (1.00, 0.20, 0.60)),
]
VOICE_COUNT = 5  # A, B, C, D y el fondo


def find_voices(harmonic: np.ndarray, high_flux: np.ndarray, sr: int, hop: int,
                beats: list[float], duration: float) -> dict:
    """harmonic: espectrograma armónico (bins x cuadros). Devuelve etiquetas por medio pulso."""
    import librosa
    from sklearn.cluster import KMeans

    mel = librosa.filters.mel(sr=sr, n_fft=2 * (harmonic.shape[0] - 1), n_mels=64, fmin=30, fmax=10000)
    M = np.log1p(100 * mel.dot(harmonic / (harmonic.max() + 1e-9) * 100))
    b = np.asarray(beats)
    slots = np.sort(np.concatenate([b, (b[:-1] + b[1:]) / 2]))
    slots = slots[slots < duration - 0.25]
    shapes, levels = [], []
    for start, end in zip(slots, np.append(slots[1:], duration)):
        i = min(int(start * sr / hop), M.shape[1] - 4)
        j = max(i + 3, int(end * sr / hop))
        parts = np.array_split(M[:, i:j], 3, axis=1)
        shapes.append(np.concatenate([p.mean(axis=1) for p in parts]))
        levels.append(float(M[:, i:j].mean()))
    X, levels = np.array(shapes), np.array(levels)
    loud = levels > 0.45 * np.percentile(levels, 95)
    labels = np.full(len(slots), -1)
    if loud.sum() >= VOICE_COUNT * 4:
        Z = X[loud] - X[loud].mean(axis=1, keepdims=True)
        Z /= np.linalg.norm(Z, axis=1, keepdims=True) + 1e-9
        labels[loud] = KMeans(VOICE_COUNT, n_init=30, random_state=0).fit_predict(Z)

    flux = high_flux / (np.percentile(high_flux, 99) + 1e-9)
    peaks, _ = find_peaks(flux, height=0.75, distance=int(1.2 * sr / hop), prominence=0.4)
    return {"slots": [round(float(s), 3) for s in slots], "labels": [int(v) for v in labels],
            "highs": [[round(float(p * hop / sr), 3), round(float(min(1, flux[p])), 3)] for p in peaks]}


def load_figures(figures: list[dict] | None, layout) -> tuple[dict, list]:
    """Dibujos hechos en static/editor.html. Cada uno: {para, efecto, tiras: [{color: "0-15,30"}]}."""
    custom, moments = {}, []
    names = [p[0] for p in PARTS]
    for f in figures or []:
        colors = np.zeros((layout.n, 3))
        start = 0
        for count, strip in zip(layout.counts, f.get("tiras", [])):
            for color, ranges in strip.items():
                rgb = [int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
                for part in str(ranges).split(","):
                    a, _, b = part.partition("-")
                    a, b = int(a), int(b or a)
                    colors[start + max(0, a):start + min(count, b + 1)] = rgb
            start += count
        effect = f.get("efecto", "fijo")
        if f.get("para") == "MOMENTO":
            moments.append((float(f["desde"]), float(f["hasta"]), colors, effect))
        elif f.get("para") in names:
            custom[names.index(f["para"])] = (colors, effect)
    return custom, moments


class ScoreRenderer(Renderer):
    """Misma estructura de secciones que Renderer, pero con lugares fijos por sonido."""

    def __init__(self, song, layout, *, strobes=True, figures=None):
        super().__init__(song, layout, strobes=strobes)
        self.custom, self.moments = load_figures(figures, layout)
        v = song["voices"]
        self.slots = v["slots"]
        rank = layout.rank[layout.dev.astype(int)]
        self.tv = rank == 0
        self.mon = rank == 1 if len(layout.counts) > 1 else rank == 0
        self.labels = self._steady(np.array(v["labels"]))
        saved = song.get("reparto")  # el proyecto lo deja fijo: editar secciones no baraja los sonidos
        self.part_of = {int(k): v for k, v in saved.items()} if saved else self._assign(self.labels)
        self.halftime = 136 <= song["tempo"] <= 156
        self.hits = self._drum_hits()
        self.hits["highs"] = v["highs"]
        self.hit_times = {k: [h[0] for h in val] for k, val in self.hits.items()}

    # ---------- preparación ----------
    def _steady(self, labels: np.ndarray) -> np.ndarray:
        """Si en una frase de 4 compases una posición casi siempre suena igual, que se vea igual."""
        out = labels.copy()
        first = bisect_right(self.slots, self.beats[self.song["downbeat"]] - 0.05)
        for block in range(first, len(out), 32):
            for pos in range(8):
                idx = np.arange(block + pos, min(block + 32, len(out)), 8)
                heard = out[idx][out[idx] >= 0]
                if len(heard) >= 3:
                    values, counts = np.unique(heard, return_counts=True)
                    if counts.max() / len(heard) >= 0.6:
                        out[idx[out[idx] >= 0]] = values[counts.argmax()]
        return out

    def _assign(self, labels: np.ndarray) -> dict[int, int]:
        """Los cuatro grupos más presentes en los drops son A, B, C y D; el resto es fondo."""
        strong = np.array([self.song["sections"][self.section_at(t)]["type"] in ("drop", "coro")
                           for t in self.slots])
        pool = labels[strong & (labels >= 0)] if (strong & (labels >= 0)).any() else labels[labels >= 0]
        order = sorted(set(labels[labels >= 0].tolist()), key=lambda c: -(pool == c).sum())
        return {c: 3 + i for i, c in enumerate(order[:4])}

    def _drum_hits(self) -> dict:
        """En dubstep (medio tiempo) el bombo va en el 1 del compás y el redoblante en el 3.

        En los drops se sigue esa grilla (donde se oye algún ataque); en el resto, lo detectado.
        """
        out = {"kicks": [], "snares": [], "hats": self.song["hats"]}
        onsets = sorted(e[0] for k in ("kicks", "snares", "hats") for e in self.song[k])

        def section(t):
            return self.song["sections"][self.section_at(t + 0.06)]["type"]

        def heard(t):
            i = bisect_right(onsets, t - 0.09)
            return i < len(onsets) and onsets[i] <= t + 0.09

        if self.halftime:
            for i, t in enumerate(self.beats):
                pos = (i - self.song["downbeat"]) % 4
                if pos in (0, 2) and t < self.song["duration"] and section(t) in ("drop", "coro") and heard(t):
                    out["kicks" if pos == 0 else "snares"].append([t, 1.0])
        for kind in ("kicks", "snares"):
            for t, strength in self.song[kind]:
                sec = section(t)
                if self.halftime and sec in ("drop", "coro"):
                    continue
                if not (self.halftime and sec in ("intro", "calma", "final")) or strength > 0.55:
                    out[kind].append([t, strength])
            out[kind].sort()
        return out

    # ---------- estado en el tiempo (lo usan el render y la leyenda) ----------
    def voice(self, t: float) -> tuple[int, float]:
        """(parte que suena o -1, intensidad)."""
        s = bisect_right(self.slots, t) - 1
        if s < 0 or self.labels[s] < 0:
            return -1, 0.0
        label = int(self.labels[s])
        i = min(len(self._wob_peak) - 1, max(0, int(t * self.fps)))
        env = min(1.0, self._curve("wobble", t) / max(0.25, float(self._wob_peak[i])))
        return self.part_of.get(label, -1), env

    def hit(self, kind: str, t: float, tau: float) -> tuple[float, float, int]:
        """(intensidad actual, segundos desde el golpe, índice)."""
        times = self.hit_times[kind]
        i = bisect_right(times, t) - 1
        if i < 0:
            return 0.0, 1e3, -1
        dt = t - times[i]
        return self.hits[kind][i][1] * _pulse(dt, tau), dt, i

    def levels(self, t: float) -> list[float]:
        part, env = self.voice(t)
        out = [self.hit("kicks", t, 0.16)[0], self.hit("snares", t, 0.16)[0], self.hit("hats", t, 0.09)[0]]
        out += [(0.35 + 0.65 * env) if part == k else 0.0 for k in (3, 4, 5, 6)]
        out.append(self.hit("highs", t, 0.3)[0])
        return out

    # ---------- dibujo ----------
    def _figure(self, C, t: float, colors: np.ndarray, effect: str, level: float, env: float):
        """Aplica un dibujo del usuario con su efecto."""
        L = self.L
        beat, ph = self._beat(t)
        mask = colors.max(axis=1) > 0
        if effect == "gira":
            out, start = colors.copy(), 0
            for count in L.counts:
                shift = int((beat + ph) / 2 * count) % count
                out[start:start + count] = np.roll(colors[start:start + count], shift, axis=0)
                start += count
            colors, mask = out, out.max(axis=1) > 0
        elif effect == "parpadea" and (ph * 2) % 1 > 0.5:
            return C
        elif effect == "crece":
            mask = mask & (L.v <= 0.15 + 0.85 * env)
        return _over(C, mask * level, colors)

    def render(self, t: float) -> np.ndarray:
        L = self.L
        C = np.zeros((L.n, 3))
        if t < 0 or t >= self.song["duration"]:
            return C
        sec = self.song["sections"][self.section_at(t)]
        kind = sec["type"]
        p = float(np.clip((t - sec["start"]) / max(0.1, sec["end"] - sec["start"]), 0, 1))
        sides = (L.u == 0) | (L.u == 1)
        top, bottom = L.v == 1, L.v == 0
        part, env = self.voice(t)
        _, ph = self._beat(t)

        # fondo: solo en las partes sin voces A-D, muy tenue, para que las figuras resalten
        if part < 0:
            breath = 0.10 + 0.22 * self._curve("loud", t)
            wave = 0.6 + 0.4 * np.sin(2 * np.pi * (L.ang - t * 0.06))
            C = np.array((0.05, 0.10, 0.55)) * (wave * breath)[:, None]

        if kind == "subida":  # la subida es una sola figura: las dos pantallas se llenan
            fill = np.clip((p - L.s) / 0.08 + 0.5, 0, 1)
            gate = float(np.exp(-((ph * (1 if p < 0.5 else 2)) % 1) * 3.0))
            C = _over(C, fill * (0.25 + 0.65 * gate), np.array((0.35, 0.35, 0.35)) + WHITE * 0.4 * p)

        color = lambda k: np.array(PARTS[k][2])
        if part in self.custom:
            C = self._figure(C, t, *self.custom[part], 0.7 + 0.3 * env, env)
        elif part == 3:  # A: dos barras que suben por los costados de la TV
            C = _over(C, self.tv * sides * (L.v <= 0.3 + 0.7 * env) * (0.7 + 0.3 * env), color(3))
        elif part == 4:  # B: lo mismo en el monitor
            C = _over(C, self.mon * sides * (L.v <= 0.3 + 0.7 * env) * (0.7 + 0.3 * env), color(4))
        elif part == 5:  # C: arriba de la TV, desde las esquinas hacia el centro
            reach = 0.2 + 0.3 * env
            C = _over(C, self.tv * top * ((L.u <= reach) | (L.u >= 1 - reach)) * (0.7 + 0.3 * env), color(5))
        elif part == 6:  # D: dos puntos que giran en el monitor
            head = (t / (self.period * 2)) % 1
            dist = np.minimum((head - L.ang) % 1, (head + 0.5 - L.ang) % 1)
            C = _over(C, self.mon * np.exp(-dist / 0.11) * (0.7 + 0.3 * env), color(6))

        kick = self.hit("kicks", t, 0.14)[0]
        if 0 in self.custom:
            C = self._figure(C, t, *self.custom[0], min(1.0, kick * 1.4), kick)
        else:
            C = _over(C, self.tv * (bottom | (sides & (L.v < 0.28))) * kick * 1.4, color(0))
        snare = self.hit("snares", t, 0.11)[0]
        if 1 in self.custom:
            C = self._figure(C, t, *self.custom[1], snare, snare)
        else:
            C = _over(C, self.mon * snare * (1.0 if self.strobes else 0.6), color(1))
        hat, _, n = self.hit("hats", t, 0.08)
        if 2 in self.custom:
            C = self._figure(C, t, *self.custom[2], min(1.0, hat * 1.3), hat)
        elif n >= 0:  # tres puntos arriba del monitor, saltando de izquierda a derecha
            spot = (0.2, 0.5, 0.8)[n % 3]
            C = _over(C, self.mon * top * (np.abs(L.u - spot) < 0.13) * hat * 1.3, color(2))

        _, since_high, m = self.hit("highs", t, 1.0)
        if m >= 0 and since_high < self.period:
            if 7 in self.custom:
                C = self._figure(C, t, *self.custom[7], 1 - since_high / self.period, since_high / self.period)
            else:  # barrido entre pantallas, alternando el sentido
                x = since_high / self.period * 1.2 - 0.1
                x = x if m % 2 == 0 else 1 - x
                C = _over(C, np.exp(-((L.x - x) / 0.09) ** 2), color(7) * 0.5 + WHITE * 0.5)

        for start, end, colors, effect in self.moments:  # un momento dibujado reemplaza todo
            if start <= t < end:
                C = self._figure(np.zeros((L.n, 3)), t, colors, effect, 1.0,
                                 0.5 - 0.5 * np.cos(np.pi * sum(self._beat(t))))

        if kind == "subida" and sec["end"] - t < self.period * 0.5:
            C = C * 0.0
        if kind == "drop" and t - sec["start"] < 0.9:
            C = _over(C, (1.0 if self.strobes else 0.55) * _pulse(t - sec["start"], 0.22), WHITE)
        if kind == "final":
            C = C * max(0.0, 1 - p) ** 0.7
        return np.clip(C, 0, 1)
