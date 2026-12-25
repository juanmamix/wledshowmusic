"""Genera un tema electrónico sintético con estructura conocida, para probar sin música real.

    python tools/tema_de_prueba.py tema.wav
"""
import sys

import numpy as np
import soundfile as sf

SR = 22050
BPM = 140
BEAT = 60 / BPM
# (nombre, compases)
STRUCTURE = [("intro", 8), ("estrofa", 16), ("subida", 8), ("drop", 16),
             ("calma", 8), ("subida", 8), ("drop", 16), ("final", 8)]
CHORDS = [(220.0, 261.6, 329.6), (174.6, 220.0, 261.6), (196.0, 246.9, 293.7), (146.8, 174.6, 220.0)]


def env(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def build():
    rng = np.random.default_rng(1)
    total = int(sum(b for _, b in STRUCTURE) * 4 * BEAT * SR) + SR
    stems = {k: np.zeros(total) for k in ("drums", "bass", "vocals", "other")}

    def add(stem, t, sig):
        a = int(t * SR)
        stems[stem][a:a + len(sig)] += sig[:max(0, total - a)]

    n = int(0.25 * SR)
    tt = np.arange(n) / SR
    kick = np.sin(2 * np.pi * (50 * tt + 40 * 0.03 * (1 - np.exp(-tt / 0.03)))) * env(n, 0.08)
    noise = lambda length: rng.standard_normal(int(length * SR))
    snare = noise(0.18) * env(int(0.18 * SR), 0.04) * 0.5
    hat = np.diff(noise(0.06), prepend=0) * env(int(0.06 * SR), 0.012) * 0.3

    bar, marks = 0, []
    for name, bars in STRUCTURE:
        marks.append((name, round(bar * 4 * BEAT, 2)))
        for b in range(bars):
            t0 = (bar + b) * 4 * BEAT
            chord = CHORDS[(bar + b) % 4]
            L = int(4 * BEAT * SR)
            x = np.arange(L) / SR
            gain = {"intro": .12, "estrofa": .10, "subida": .12, "drop": .22, "calma": .20, "final": .10}[name]
            pad = sum(np.sin(2 * np.pi * f * x) + 0.4 * np.sin(4 * np.pi * f * x) for f in chord) / 3
            add("other", t0, pad * gain * np.minimum(1, x / 0.05))
            if name in ("calma", "estrofa"):  # arpegio: una nota por pulso
                for j, f in enumerate((chord[0], chord[1], chord[2], chord[1])):
                    y = np.arange(int(BEAT * SR)) / SR
                    add("vocals", t0 + j * BEAT, np.sin(2 * np.pi * f * 2 * y) * 0.18 * env(len(y), 0.3))
            for i in range(4):
                t = t0 + i * BEAT
                if name == "drop":  # dubstep: bombo en el 1, redoblante en el 3, bajo con "wub"
                    if i == 0:
                        add("drums", t, kick * 0.9)
                    if i == 2:
                        add("drums", t, snare * 1.4)
                    for h in range(2):
                        add("drums", t + h * BEAT / 2, hat)
                    m = int(BEAT * SR)
                    y = np.arange(m) / SR
                    rate = 2 if (b % 2 == 0) else 4  # wubs por pulso
                    lfo = 0.5 - 0.5 * np.cos(2 * np.pi * rate * y / BEAT)
                    root = chord[0] / 4
                    wub = sum(np.sin(2 * np.pi * root * h * y) / h * lfo ** (1 + h / 3) for h in range(1, 14))
                    add("bass", t, wub * 0.3)
                elif name == "estrofa":
                    if i in (0, 2):
                        add("drums", t, kick * 0.55)
                    else:
                        add("drums", t, snare * 0.6)
                    add("drums", t + BEAT / 2, hat)
                elif name == "subida":
                    progress = (b * 4 + i) / (bars * 4)
                    div = 1 if progress < .4 else 2 if progress < .7 else 4
                    if not (b == bars - 1 and i == 3):
                        for h in range(div):
                            add("drums", t + h * BEAT / div, snare * (0.3 + 0.6 * progress))
                        riser = noise(BEAT) * (0.02 + 0.16 * progress ** 2)
                        add("other", t, np.diff(riser, prepend=0))
                elif name == "final" and i == 0:
                    add("drums", t, kick * 0.3)
        bar += bars
    mix = sum(stems.values())
    scale = 0.9 / np.abs(mix).max()
    return mix * scale, {k: v * scale for k, v in stems.items()}, marks


if __name__ == "__main__":
    mix, _, marks = build()
    out = sys.argv[1] if len(sys.argv) > 1 else "tema_de_prueba.wav"
    sf.write(out, mix, SR)
    print("Guardado", out)
    for name, t in marks:
        print(f"  {t:7.2f}s  {name}")
