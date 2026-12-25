"""ffmpeg: copia WAV para reproducir con posición exacta y pista de clics para calibrar."""
from __future__ import annotations

import shutil
import subprocess
import uuid
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

SR = 44100
CLICS_SEGUNDOS = 120
FASE_CLIC = 0.5  # el clic suena en la mitad de cada segundo, así no se pierde el primero
# la app corre sin consola: sin esto, cada ffmpeg abriría una ventana negra
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ffmpeg_path() -> str:
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def _aparte(destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    return destino.with_name(f"{destino.stem}-{uuid.uuid4().hex[:8]}.tmp")


def wav(origen: Path, destino: Path) -> Path:
    """Decodifica igual que el análisis, para que la posición del WAV sea la del show."""
    tmp = _aparte(destino)
    cmd = [ffmpeg_path(), "-v", "error", "-y", "-i", str(origen), "-vn", "-ac", "2", "-ar", str(SR),
           "-c:a", "pcm_s16le", "-f", "wav", str(tmp)]
    p = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    if p.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise ValueError("No pude leer el audio de ese archivo.")
    tmp.replace(destino)
    return destino


def clics(destino: Path) -> Path:
    if destino.exists():
        return destino
    x = np.zeros(SR * CLICS_SEGUNDOS)
    n = np.arange(int(0.03 * SR))
    golpe = np.sin(2 * np.pi * 1800 * n / SR) * np.exp(-n / (0.005 * SR)) * 0.7
    for s in range(CLICS_SEGUNDOS):
        a = int((s + FASE_CLIC) * SR)
        x[a:a + len(golpe)] = golpe
    tmp = _aparte(destino)
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    tmp.replace(destino)
    return destino
