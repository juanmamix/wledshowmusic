"""Opcional: separa batería, bajo, voz y resto con Demucs (usa la placa de video si hay)."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import numpy as np

from .analysis import SR
from .audio import SIN_VENTANA

PISTAS = ("musica", "bateria", "bajo", "voz", "resto")  # musica: todo menos la batería
NOMBRES = {"drums": "bateria", "bass": "bajo", "vocals": "voz", "other": "resto"}
LARGA = 15 * 60  # más larga que esto, las pistas no se guardan: ocuparían más de 1 GB


def available() -> bool:
    return all(importlib.util.find_spec(m) for m in ("torch", "demucs"))


def rutas(base: Path) -> dict[str, Path]:
    """base: carpeta/huella. Dónde va cada pista para escuchar."""
    return {p: base.with_name(f"{base.name}-{p}.flac") for p in PISTAS}


def _estereo(path: str, ffmpeg: str, sr: int) -> np.ndarray:
    cmd = [ffmpeg, "-v", "error", "-i", path, "-vn", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"]
    p = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("No pude leer el audio: " + p.stderr.decode(errors="replace")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).T.copy()


def separate(path: str, ffmpeg: str, progress=lambda m: None, guardar: Path | None = None) -> dict[str, np.ndarray]:
    """Devuelve cada pista en mono a SR, para analizar. guardar: base de `rutas` donde dejarlas para escuchar."""
    import librosa
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    device = "cuda" if torch.cuda.is_available() else "cpu"
    progress(f"Separando instrumentos ({'unos segundos' if device == 'cuda' else 'sin placa de video tarda varios minutos'})")
    model = get_model("htdemucs")
    model.eval()
    sr = model.samplerate
    wav = torch.from_numpy(_estereo(path, ffmpeg, sr))
    ref_mean, ref_std = wav.mean(), wav.std() + 1e-8
    with torch.no_grad():
        out = apply_model(model, ((wav - ref_mean) / ref_std)[None], device=device, progress=False)[0]
    out = (out * ref_std + ref_mean).cpu().numpy()
    if device == "cuda":
        torch.cuda.empty_cache()
    if guardar and out.shape[-1] / sr <= LARGA:
        progress("Guardando las pistas")
        _guardar({NOMBRES[n]: out[i] for i, n in enumerate(model.sources)}, sr, guardar)
    return {name: librosa.resample(out[i].mean(axis=0), orig_sr=sr, target_sr=SR)
            for i, name in enumerate(model.sources)}


def _guardar(pistas: dict[str, np.ndarray], sr: int, base: Path) -> None:
    import soundfile as sf

    pistas["musica"] = pistas["bajo"] + pistas["voz"] + pistas["resto"]
    base.parent.mkdir(parents=True, exist_ok=True)
    for nombre, ruta in rutas(base).items():
        tmp = ruta.with_suffix(".tmp")
        sf.write(tmp, np.clip(pistas[nombre], -1, 1).T, sr, format="FLAC", subtype="PCM_16")
        tmp.replace(ruta)
