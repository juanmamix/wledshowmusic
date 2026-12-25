"""Analiza los stems de Demucs y genera analysis.json para el preview."""
import json, sys
import numpy as np, librosa
from scipy.signal import butter, sosfilt

STEMS = sys.argv[1] if len(sys.argv) > 1 else "separated/htdemucs/song"
SR, HOP = 22050, 256
FPS = SR / HOP  # ~86 frames/s


def load(name):
    y, _ = librosa.load(f"{STEMS}/{name}.wav", sr=SR, mono=True)
    return y


def band(y, lo, hi):
    if lo is None:
        sos = butter(4, hi, "lowpass", fs=SR, output="sos")
    elif hi is None:
        sos = butter(4, lo, "highpass", fs=SR, output="sos")
    else:
        sos = butter(4, [lo, hi], "bandpass", fs=SR, output="sos")
    return sosfilt(sos, y)


def env(y):
    e = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]
    return e / (np.percentile(e, 99.5) + 1e-9)


def hits(y, delta, wait_s=0.09):
    oenv = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    oenv = oenv / (oenv.max() + 1e-9)
    on = librosa.onset.onset_detect(onset_envelope=oenv, sr=SR, hop_length=HOP,
                                    delta=delta, wait=int(wait_s * FPS), units="frames")
    e = env(y)
    return [[round(float(f / FPS), 3), round(float(min(1, e[min(f + 2, len(e) - 1)])), 2)] for f in on
            if e[min(f + 2, len(e) - 1)] > 0.12]


drums, bass, other, vocals = (load(n) for n in ("drums", "bass", "other", "vocals"))

kick = hits(band(drums, None, 120), 0.12)
snare = hits(band(drums, 180, 2500), 0.15)
hat = hits(band(drums, 6000, None), 0.10, 0.05)
# el filtro de redoble también "oye" el ataque del bombo: descartar redobles pegados a un bombo
kt = np.array([k[0] for k in kick])
snare = [s for s in snare if kt.size == 0 or np.abs(kt - s[0]).min() > 0.035 or s[1] > 0.8]

r = lambda a: [round(float(v), 3) for v in np.clip(a, 0, 1)]
bass_env = env(bass)
sub_env = env(band(bass, None, 80))
bass_hi = env(band(bass, 300, None))  # "growl"/texture of riddim bass
other_env = env(other)
vocal_env = env(vocals)

# pitch class of melodic content -> hue (smoothed)
chroma = librosa.feature.chroma_cqt(y=other, sr=SR, hop_length=HOP)
pc = chroma.argmax(0)
conf = chroma.max(0) / (chroma.sum(0) + 1e-9)
# spectral centroid of 'other' -> brightness / position
cent = librosa.feature.spectral_centroid(y=other, sr=SR, hop_length=HOP)[0]
cent = (np.log(cent + 1) - np.log(300)) / (np.log(6000) - np.log(300))

n = min(len(bass_env), len(other_env), len(pc))
y_mix, _ = librosa.load("song.wav", sr=SR, mono=True)
mix_env = env(y_mix)[:n]

# sections: smooth loudness, find large changes
sm = np.convolve(mix_env, np.ones(int(FPS)) / FPS, mode="same")
mix_analysis = json.load(open("mix_analysis.json"))

out = {
    "fps": FPS, "frames": int(n), "duration": n / FPS,
    "tempo": mix_analysis["tempo"],
    "segments": mix_analysis["segments"],
    "kick": kick, "snare": snare, "hat": hat,
    "bass": r(bass_env[:n]), "sub": r(sub_env[:n]), "growl": r(bass_hi[:n]),
    "melody": r(other_env[:n]), "vocal": r(vocal_env[:n]),
    "pitch": [int(x) for x in pc[:n]], "pitchConf": r(conf[:n] * 3),
    "bright": r(cent[:n]), "energy": r(sm[:n]),
}
json.dump(out, open("analysis.json", "w"), separators=(",", ":"))
print(f"kicks {len(kick)} snares {len(snare)} hats {len(hat)} frames {n}")
for name, ev in (("kick", kick), ("snare", snare)):
    print(name, "primeros:", [e[0] for e in ev[:10]])
