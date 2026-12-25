"""Opcional: separa batería, bajo, voz y resto con Demucs (usa la placa de video si hay)."""
from __future__ import annotations

import importlib.util

import numpy as np

from .analysis import SR, decode


def available() -> bool:
    return all(importlib.util.find_spec(m) for m in ("torch", "demucs"))


def separate(path: str, ffmpeg: str, progress=lambda m: None) -> dict[str, np.ndarray]:
    import librosa
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    device = "cuda" if torch.cuda.is_available() else "cpu"
    progress(f"Separando instrumentos con Demucs ({'placa de video' if device == 'cuda' else 'CPU, tarda'})")
    model = get_model("htdemucs")
    model.eval()
    sr = model.samplerate
    mono = decode(path, ffmpeg, sr)
    wav = torch.from_numpy(np.stack([mono, mono]))
    ref_mean, ref_std = wav.mean(), wav.std() + 1e-8
    with torch.no_grad():
        out = apply_model(model, ((wav - ref_mean) / ref_std)[None], device=device, progress=False)[0]
    out = (out * ref_std + ref_mean).cpu().numpy()
    return {name: librosa.resample(out[i].mean(axis=0), orig_sr=sr, target_sr=SR)
            for i, name in enumerate(model.sources)}
