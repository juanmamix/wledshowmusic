"""Compara el análisis de ahora con el otro guardado (o consigo mismo) en cada proyecto que tenga los dos.

    python tools/comparar_motor.py [carpeta de proyectos]

"Iguales": de los compases que suenan casi igual (medido con MFCC y notas, que el motor no usa),
qué parte de los medios pulsos recibió el mismo sonido. "Instantes": tramos de un solo medio pulso.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from showled import analysis, audio  # noqa: E402
from showled.sonidos import _tramos  # noqa: E402


def compases_iguales(cancion: Path, slots: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    import librosa

    y = analysis.decode(str(cancion), audio.ffmpeg_path())
    S = librosa.decompose.hpss(np.abs(librosa.stft(y, n_fft=analysis.N_FFT, hop_length=analysis.HOP)))[0]
    mel = librosa.power_to_db(librosa.feature.melspectrogram(S=S ** 2, sr=analysis.SR))
    m = np.vstack([librosa.feature.mfcc(S=mel, n_mfcc=20)[1:], librosa.feature.chroma_stft(S=S ** 2, sr=analysis.SR)])
    m = (m - m.mean(axis=1, keepdims=True)) / (m.std(axis=1, keepdims=True) + 1e-9)
    X = np.array([m[:, i:i + 5].mean(axis=1) for i in (slots * analysis.FPS).astype(int)])
    n = len(X) // 8
    X = X[:n * 8].reshape(n, -1)
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-9
    P = X @ X.T
    P[np.abs(np.subtract.outer(np.arange(n), np.arange(n))) < 2] = -1  # el vecino siempre se parece: no dice nada
    par, valor = P.argmax(axis=1), P.max(axis=1)
    i = np.flatnonzero(valor >= np.median(valor))
    return (i[:, None] * 8 + np.arange(8)).ravel(), (par[i][:, None] * 8 + np.arange(8)).ravel()


def comparar(d: Path) -> str:
    out = [d.name]
    pares = {}  # si los dos comparten el pulso, los compases iguales son los mismos
    for archivo in ("analisis-otro.json", "analisis.json"):
        a = json.loads((d / archivo).read_text(encoding="utf-8"))
        labels, slots = np.array(a["voices"]["labels"]), a["voices"]["slots"]
        if tuple(slots) not in pares:
            pares[tuple(slots)] = compases_iguales(next(d.glob("cancion.*")), np.array(slots))
        x, y = (labels[v] for v in pares[tuple(slots)])
        largos = np.array([q - p for p, q in _tramos(labels) if labels[p] >= 0])
        out.append(f"  motor {a.get('motor', 1)}: iguales {100 * (x == y)[(x >= 0) | (y >= 0)].mean():.0f}% | instantes "
                   f"{100 * (largos == 1).mean():.0f}% | cambios por minuto {60 * len(largos) / a['duration']:.0f} | tempo {a['tempo']}")
    return "\n".join(out)


def main(raiz: Path) -> None:
    carpetas = [d for d in sorted(raiz.iterdir()) if (d / "analisis-otro.json").exists()]
    with ProcessPoolExecutor(4) as pool:
        for texto in pool.map(comparar, carpetas):
            print(texto)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "proyectos")
