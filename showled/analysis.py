"""Análisis offline de la canción: pulso, compases, golpes, curvas de energía y secciones.

Se hace una sola vez por tema, antes de reproducirlo, así el show puede
"ver venir" las subidas y los drops.
"""
from __future__ import annotations

import subprocess

import librosa
import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import find_peaks

from .audio import SIN_VENTANA
from .sonidos import detectar

SR = 22050
HOP = 512
N_FFT = 2048
FPS = SR / HOP  # ~43 cuadros de análisis por segundo

MOTOR = 2  # cómo se buscan los sonidos; los análisis sin este dato son del motor 1
VERSION = 6  # subir cuando cambie el análisis para invalidar la caché


def _melody(source: np.ndarray, freqs: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Nota dominante cuadro a cuadro: altura (0..1), nota (0..11) y presencia (0..1)."""
    band = (freqs >= 180) & (freqs < 2000)
    M = median_filter(source[band], size=(1, 5))
    f = freqs[band]
    top = np.argmax(M, axis=0)
    amp = M[top, np.arange(M.shape[1])]
    # interpolar entre bins para no saltar de a escalones
    i = np.clip(top, 1, len(f) - 2)
    cols = np.arange(M.shape[1])
    a, b, c = np.log(M[i - 1, cols] + 1e-9), np.log(M[i, cols] + 1e-9), np.log(M[i + 1, cols] + 1e-9)
    shift = np.clip(0.5 * (a - c) / (a - 2 * b + c - 1e-9), -0.5, 0.5)
    hz = f[i] + shift * (f[1] - f[0])
    midi = 69 + 12 * np.log2(hz / 440.0)
    presence = _norm(amp, 95)
    voiced = midi[presence > 0.2]
    lo, hi = (np.percentile(voiced, 4), np.percentile(voiced, 96)) if voiced.size > 20 else (55, 90)
    height = np.clip((midi - lo) / max(7.0, hi - lo), 0, 1)
    return height, np.round(midi).astype(int) % 12, presence


def _wobble(S: np.ndarray, freqs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """El "wub": envolvente rápida de graves-medios y cuán abierto está el filtro."""
    band = (freqs >= 45) & (freqs < 2500)
    B = S[band]
    energy = np.sqrt((B ** 2).mean(axis=0))
    env = _norm(energy, 96)
    cent = (freqs[band][:, None] * B).sum(axis=0) / (B.sum(axis=0) + 1e-9)
    cent = np.log(cent + 1.0)
    loud = cent[env > 0.3] if (env > 0.3).sum() > 20 else cent
    lo, hi = np.percentile(loud, 5), np.percentile(loud, 95)
    return env, np.clip((cent - lo) / (hi - lo + 1e-9), 0, 1)


def decode(path: str, ffmpeg: str, sr: int = SR) -> np.ndarray:
    """Decodifica cualquier formato a mono float32 usando ffmpeg."""
    cmd = [ffmpeg, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr),
           "-f", "f32le", "-"]
    p = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("No pude leer el audio: " + p.stderr.decode(errors="replace")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def _norm(x: np.ndarray, pct: float = 98.0) -> np.ndarray:
    top = np.percentile(x, pct) if x.size else 0.0
    if top <= 1e-9:
        return np.zeros_like(x)
    return np.clip(x / top, 0.0, 1.0)


def _band_flux(S: np.ndarray, freqs: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Cuánto sube de golpe la energía en una banda (detector de ataques)."""
    band = S[(freqs >= lo) & (freqs < hi)]
    logb = np.log1p(30.0 * band)
    flux = np.maximum(0.0, np.diff(logb, axis=1, prepend=logb[:, :1])).mean(axis=0)
    flux = np.maximum(0.0, flux - median_filter(flux, size=int(FPS * 0.5) | 1))
    return flux


def _events(env: np.ndarray, min_gap: float, floor: float) -> list[list[float]]:
    env = _norm(env, 99.0)
    peaks, props = find_peaks(env, height=floor, distance=max(1, int(min_gap * FPS)),
                              prominence=floor * 0.6)
    return [[round(float(i) / FPS, 3), round(float(h), 3)]
            for i, h in zip(peaks, props["peak_heights"])]


def _frame_of(t: np.ndarray | float, n: int) -> np.ndarray:
    return np.clip(np.round(np.asarray(t) * FPS).astype(int), 0, n - 1)


def _seguir(oenv: np.ndarray, bpm: float | None = None) -> tuple[float, np.ndarray]:
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=SR, hop_length=HOP, bpm=bpm,
                                           trim=False, units="time")
    return float(np.atleast_1d(tempo)[0]), np.asarray(beats, dtype=float)


def _desparejo(beats: np.ndarray) -> float:
    """Cuántos segundos se apartan los pulsos de una marcha pareja, de a 32 (lo típico en el tema)."""
    x = np.arange(32)
    w = [np.std(b - np.polyval(np.polyfit(x, b, 1), x))
         for i in range(0, len(beats) - 31, 16) for b in [beats[i:i + 32]]]
    return float(np.median(w)) if w else 0.0


def _beat_grid(oenv: np.ndarray, duration: float) -> tuple[float, np.ndarray]:
    tempo, beats = _seguir(oenv)
    if tempo > 0 and _desparejo(beats) > 0.02:
        # un tema a 150 a medio tiempo puede leerse como 100: los pulsos quedan a los saltos entre golpe y golpe
        otros = [_seguir(oenv, tempo * r) for r in (3 / 4, 4 / 3, 2 / 3, 3 / 2)]
        mejor = min(otros, key=lambda o: _desparejo(o[1]))
        if _desparejo(mejor[1]) < 0.5 * _desparejo(beats):
            tempo, beats = mejor
    if tempo <= 0 or beats.size < 8:  # tema sin pulso claro: grilla fija a 100 BPM
        tempo = 100.0
        beats = np.arange(0.0, duration, 0.6)
    # evitar pulsos a doble/mitad de velocidad
    while tempo > 176 and beats.size > 16:
        beats, tempo = beats[::2], tempo / 2
    while tempo < 95:  # dubstep a 140 con golpe a medio tiempo suele leerse como 70
        mids = (beats[:-1] + beats[1:]) / 2
        beats, tempo = np.sort(np.concatenate([beats, mids])), tempo * 2
    # extender la grilla hasta el principio y el final, promediando de a 16 pulsos
    # (un solo intervalo está redondeado al cuadro de análisis y acumula deriva)
    k = min(16, beats.size - 1)
    period = float(np.median((beats[k:] - beats[:-k]) / k))
    head = np.arange(beats[0] - period, -period * 0.25, -period)[::-1]
    tail = np.arange(beats[-1] + period, duration, period)
    beats = np.concatenate([np.maximum(head, 0.0), beats, tail])
    return 60.0 / period, beats


def _downbeat_phase(beats: np.ndarray, chroma: np.ndarray, low_env: np.ndarray,
                    rms_db: np.ndarray) -> int:
    """Elige cuál de cada 4 pulsos es el '1' del compás.

    El '1' suele coincidir con cambios de acorde y de energía.
    """
    n = chroma.shape[1]
    frames = _frame_of(beats, n)
    if frames.size < 12:
        return 0
    bounds = np.append(frames, n - 1)
    seg = lambda x, a, b: x[..., a:max(a + 1, b)].mean(axis=-1)
    ch = np.array([seg(chroma, a, b) for a, b in zip(bounds[:-1], bounds[1:])])
    ch /= np.linalg.norm(ch, axis=1, keepdims=True) + 1e-9
    en = np.array([seg(rms_db, a, b) for a, b in zip(bounds[:-1], bounds[1:])])
    chord = np.r_[0.0, 1.0 - np.sum(ch[1:] * ch[:-1], axis=1)]
    jump = np.r_[0.0, np.abs(np.diff(en))]
    low = np.array([low_env[max(0, f - 2):f + 3].max() for f in frames])
    z = lambda x: (x - x.mean()) / (x.std() + 1e-9)
    # cambios grandes de energía pesan más: son los límites de sección
    score = 1.0 * z(chord) + 1.0 * z(jump ** 2) + 1.0 * z(low)
    return int(np.argmax([score[p::4].mean() for p in range(4)]))


def _bar_features(bar_times: np.ndarray, feats: list[np.ndarray], n: int) -> np.ndarray:
    frames = _frame_of(bar_times, n)
    out = []
    for i, a in enumerate(frames):
        b = frames[i + 1] if i + 1 < len(frames) else n
        out.append(np.concatenate([np.atleast_2d(f)[:, a:max(a + 1, b)].mean(axis=1) for f in feats]))
    return np.array(out)


def _boundaries(F: np.ndarray, energy: np.ndarray, low: np.ndarray) -> list[int]:
    """Compases donde arranca una sección nueva (novedad + saltos de energía)."""
    n = len(F)
    if n < 8:
        return [0]
    Fz = (F - F.mean(axis=0)) / (F.std(axis=0) + 1e-9)
    Fz /= np.linalg.norm(Fz, axis=1, keepdims=True) + 1e-9
    ssm = Fz @ Fz.T
    nov = np.zeros(n)
    jump = np.zeros(n)
    for i in range(1, n):
        k = min(4, i, n - i)
        if k >= 2:
            a, b = slice(i - k, i), slice(i, i + k)
            nov[i] = (ssm[a, a].mean() + ssm[b, b].mean()) / 2 - ssm[a, b].mean()
        w = min(2, i, n - i)
        jump[i] = (abs(energy[i:i + w].mean() - energy[i - w:i].mean())
                   + abs(low[i:i + w].mean() - low[i - w:i].mean())) / 2
    score = _norm(np.maximum(nov, 0), 100) + 1.3 * _norm(jump, 100)
    order = np.argsort(score)[::-1]
    threshold = max(0.45, float(score.mean() + 0.35 * score.std()))
    anchor = int(order[0])
    # las frases musicales suelen ir de a 4 compases desde el corte más fuerte
    boosted = score * np.where((np.arange(n) - anchor) % 4 == 0, 1.2, 1.0)
    chosen: list[int] = []
    for i in np.argsort(boosted)[::-1]:
        i = int(i)
        if boosted[i] < threshold:
            break
        if i >= 2 and i <= n - 2 and all(abs(i - c) >= 4 for c in chosen):
            chosen.append(i)
    return [0] + sorted(chosen)


def _group(F: np.ndarray, bounds: list[int]) -> list[int]:
    """Agrupa secciones que se repiten (todos los estribillos comparten grupo)."""
    Fz = (F - F.mean(axis=0)) / (F.std(axis=0) + 1e-9)
    edges = bounds + [len(F)]
    means = [Fz[a:b].mean(axis=0) for a, b in zip(edges[:-1], edges[1:])]
    groups: list[int] = []
    reps: list[np.ndarray] = []
    for m in means:
        sims = [float(m @ r / (np.linalg.norm(m) * np.linalg.norm(r) + 1e-9)) for r in reps]
        if sims and max(sims) > 0.72:
            groups.append(int(np.argmax(sims)))
        else:
            reps.append(m)
            groups.append(len(reps) - 1)
    return groups


def _label(bounds: list[int], groups: list[int], energy: np.ndarray, low: np.ndarray,
           rise: np.ndarray) -> list[dict]:
    n = len(energy)
    mix = 0.6 * energy + 0.4 * low
    lo, hi = np.percentile(mix, 8), np.percentile(mix, 92)
    level = np.clip((mix - lo) / (hi - lo + 1e-9), 0, 1)
    edges = bounds + [n]
    secs = [{"a": a, "b": b, "group": g, "level": float(np.median(level[a:b]))}
            for a, b, g in zip(edges[:-1], edges[1:], groups)]
    for i, s in enumerate(secs):
        prev = secs[i - 1] if i else None
        if s["level"] >= 0.68:
            jumped = prev is not None and s["level"] - prev["level"] >= 0.22
            after_build = prev is not None and prev.get("type") == "subida"
            s["type"] = "drop" if (jumped or after_build) else "coro"
        elif s["level"] <= 0.36:
            s["type"] = "calma"
        else:
            s["type"] = "estrofa"
        if i == 0 and s["level"] < 0.68:
            s["type"] = "intro"
        if i == len(secs) - 1 and i and s["level"] < 0.6:
            s["type"] = "final"
    # todo lo tranquilo después del último momento fuerte es un solo final
    strong = [i for i, s in enumerate(secs) if s["type"] in ("coro", "drop")]
    if strong and strong[-1] < len(secs) - 1:
        tail = secs[strong[-1] + 1:]
        if tail[-1]["b"] - tail[0]["a"] <= 20:
            secs = secs[:strong[-1] + 1] + [{**tail[0], "b": tail[-1]["b"], "type": "final"}]
    # subidas: los compases antes de un drop donde la tensión va creciendo
    out: list[dict] = []
    for i, s in enumerate(secs):
        nxt = secs[i + 1] if i + 1 < len(secs) else None
        if nxt and nxt["type"] == "drop":
            length = s["b"] - s["a"]
            best = 0
            for k in (8, 4, 2):
                if k > length:
                    continue
                seg = rise[s["b"] - k:s["b"]]
                slope = np.polyfit(np.arange(len(seg)), seg, 1)[0] * len(seg) if len(seg) > 1 else 0
                if slope > 0.18:
                    best = k
                    break
            if not best and length <= 8 and i > 0:
                best = length  # sección corta antes del drop: toda es subida
            best = best or min(4, length)
            if length - best >= 2:
                out.append({**s, "b": s["b"] - best})
                out.append({**s, "a": s["b"] - best, "type": "subida"})
            else:
                out.append({**s, "type": "subida"})
        else:
            out.append(s)
    # una subida partida en dos (la tensión venía creciendo desde antes) es una sola
    j = 1
    while j < len(out):
        prev, cur = out[j - 1], out[j]
        if (cur["type"] == "subida" and prev["type"] in ("calma", "estrofa") and prev["b"] - prev["a"] <= 4
                and rise[prev["a"]:prev["b"]].mean() <= rise[cur["a"]:cur["b"]].mean() and j > 1):
            out[j - 1:j + 1] = [{**cur, "a": prev["a"]}]
        else:
            j += 1
    return out


def analyze(y: np.ndarray, stems: dict[str, np.ndarray] | None = None, progress=lambda m: None) -> dict:
    """Devuelve un diccionario serializable con todo lo que necesita el render.

    `stems` (opcional) viene de Demucs: drums, bass, vocals, other en mono a SR.
    """
    duration = len(y) / SR
    if duration < 10:
        raise ValueError("El audio dura menos de 10 segundos.")
    tope = np.abs(y).max() + 1e-9
    y = y / tope
    progress("Separando percusión y armonía")
    S = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP))
    H, P = librosa.decompose.hpss(S, margin=1.0)
    freqs = librosa.fft_frequencies(sr=SR, n_fft=N_FFT)
    n = S.shape[1]

    def spec(x):
        m = np.abs(librosa.stft(x / (np.abs(x).max() + 1e-9), n_fft=N_FFT, hop_length=HOP))
        return m[:, :n] if m.shape[1] >= n else np.pad(m, ((0, 0), (0, n - m.shape[1])))

    drums = spec(stems["drums"]) if stems else P
    progress("Buscando el pulso y los golpes")
    low_env = _band_flux(drums, freqs, 25, 140)
    mid_env = _band_flux(drums, freqs, 1500, 4500)  # redoblante / clap, lejos del bombo
    hat_env = _band_flux(drums, freqs, 7000, 11000)
    mel = librosa.feature.melspectrogram(S=drums ** 2, sr=SR, n_mels=96)
    oenv = librosa.onset.onset_strength(S=librosa.power_to_db(mel, ref=np.max), sr=SR)
    tempo, beats = _beat_grid(oenv, duration)

    rms = librosa.feature.rms(S=S, frame_length=N_FFT)[0]
    rms_db = 20 * np.log10(rms + 1e-5)
    chroma = librosa.feature.chroma_stft(S=H ** 2, sr=SR)
    mfcc = librosa.feature.mfcc(S=librosa.power_to_db(
        librosa.feature.melspectrogram(S=S ** 2, sr=SR)), n_mfcc=13)

    phase = _downbeat_phase(beats, chroma, low_env, rms_db)
    bar_times = beats[phase::4]
    if bar_times[0] > 0.3:
        bar_times = np.r_[0.0, bar_times]

    progress("Separando las secciones del tema")
    low_energy = S[(freqs >= 25) & (freqs < 140)].mean(axis=0)
    loud_n = np.clip((rms_db - (np.percentile(rms_db, 98) - 36)) / 36, 0, 1)
    low_n = _norm(low_energy)
    bar_energy = _bar_features(bar_times, [loud_n], n)[:, 0]
    bar_low = _bar_features(bar_times, [low_n], n)[:, 0]
    F = _bar_features(bar_times, [mfcc[1:], chroma * 8, loud_n * 10, low_n * 10], n)
    bounds = _boundaries(F, bar_energy, bar_low)
    groups = _group(F, bounds)

    # "tensión": brillo + densidad de ataques, que es lo que sube antes de un drop
    cent = librosa.feature.spectral_centroid(S=S, sr=SR)[0]
    bright = np.clip(uniform_filter1d(cent, int(FPS)) / (np.percentile(cent, 98) + 1e-9), 0, 1)
    dens = _norm(uniform_filter1d(oenv[:n] if len(oenv) >= n else np.pad(oenv, (0, n - len(oenv))), int(FPS)))
    rise = _bar_features(bar_times, [(bright + dens) / 2], n)[:, 0]

    secs = _label(bounds, groups, bar_energy, bar_low, rise)
    sections = []
    for s in secs:
        start = float(bar_times[s["a"]]) if s["a"] else 0.0
        end = float(bar_times[s["b"]]) if s["b"] < len(bar_times) else duration
        sections.append({"start": round(start, 3), "end": round(end, 3),
                         "type": s["type"], "group": int(s["group"]),
                         "level": round(s["level"], 3)})

    if stems:
        voice = librosa.feature.rms(S=spec(stems["vocals"]), frame_length=N_FFT)[0]
        bass_curve = librosa.feature.rms(S=spec(stems["bass"]), frame_length=N_FFT)[0]
        melody = _norm(voice)
        bass = _norm(bass_curve)
        lead = spec(stems["vocals"] + stems["other"])
        wob, growl = _wobble(spec(stems["bass"] + stems["other"]), freqs)
    else:
        melody = _norm(H[(freqs >= 250) & (freqs < 3500)].mean(axis=0))
        bass = low_n
        lead = H
        wob, growl = _wobble(H, freqs)
    pitch, note, presence = _melody(lead, freqs)

    progress("Buscando los sonidos que se repiten")
    high = (freqs >= 3000) & (freqs < 9000)
    logh = np.log1p(30.0 * H[high])
    high_flux = np.maximum(0.0, np.diff(logh, axis=1, prepend=logh[:, :1])).mean(axis=0)
    flux = high_flux / (np.percentile(high_flux, 99) + 1e-9)
    peaks, _ = find_peaks(flux, height=0.75, distance=int(1.2 * SR / HOP), prominence=0.4)
    slots, labels = detectar(H, S, beats, duration, SR, HOP)
    voices = {"slots": slots, "labels": labels,
              "highs": [[round(float(p * HOP / SR), 3), round(float(min(1, flux[p])), 3)] for p in peaks]}

    smooth = lambda c: [round(float(v), 3) for v in uniform_filter1d(c, 3)]
    return {
        "version": VERSION,
        "motor": MOTOR,
        "duration": round(duration, 3),
        "tempo": round(float(tempo), 1),
        "stems": bool(stems),
        "beats": [round(float(b), 3) for b in beats],
        "downbeat": int(phase),
        "sections": sections,
        "kicks": _events(low_env, 0.14, 0.30),
        "snares": _events(mid_env, 0.18, 0.32),
        "hats": _events(hat_env, 0.09, 0.30),
        "fps": FPS,
        "loud": smooth(loud_n),
        "bass": smooth(bass),
        "melody": smooth(melody),
        "pitch": [round(float(v), 3) for v in pitch],
        "note": [int(v) for v in note],
        "presence": smooth(presence),
        "wobble": [round(float(v), 3) for v in wob],
        "growl": smooth(growl),
        "voices": voices,
    }
