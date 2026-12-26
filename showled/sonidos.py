"""Qué sonidos se repiten en la canción y en qué medios pulsos suena cada uno.

Se busca en lo armónico de la mezcla. Buscar en las pistas separadas (sin batería, o bajo y
melodía aparte) se probó en cinco canciones y repitió peor: a compases iguales les daba sonidos
distintos más seguido. Lo que ayuda es que cambiar de sonido cueste y que los compases
parecidos decidan juntos. Ver tools/comparar_motor.py.
"""
from __future__ import annotations

import librosa
import numpy as np

SONIDOS = 5
CAMBIAR = 1.5  # costo de cambiar de sonido, en distancias típicas entre dos sonidos
PARECIDOS = 3  # cuántos compases parecidos opinan sobre cada uno
CASI_NADA = 0.04  # un sonido que ocupa menos que esto se reparte entre los otros


def medios_pulsos(beats: list[float], duration: float) -> np.ndarray:
    b = np.asarray(beats, dtype=float)
    slots = np.sort(np.concatenate([b, (b[:-1] + b[1:]) / 2]))
    return slots[slots < duration - 0.25]


def _retratos(armonico: np.ndarray, slots: np.ndarray, duration: float, sr: int, hop: int) -> tuple[np.ndarray, np.ndarray]:
    """El timbre de cada medio pulso (cómo empieza, sigue y termina) y su nivel."""
    mel = librosa.filters.mel(sr=sr, n_fft=2 * (armonico.shape[0] - 1), n_mels=64, fmin=30, fmax=10000)
    M = np.log1p(100 * mel.dot(armonico / (armonico.max() + 1e-9) * 100))
    energia = (armonico ** 2).mean(axis=0)
    timbre, nivel = [], []
    for a, b in zip(slots, np.append(slots[1:], duration)):
        i = min(int(a * sr / hop), M.shape[1] - 4)
        j = max(i + 3, int(b * sr / hop))
        timbre.append(np.concatenate([q.mean(axis=1) for q in np.array_split(M[:, i:j], 3, axis=1)]))
        # los dos primeros cuadros todavía oyen el medio pulso anterior: alargarían cada sonido al cortarse
        nivel.append(float(np.sqrt(energia[min(i + 2, j - 1):j].mean())))
    X = np.array(timbre)
    X = X - X.mean(axis=1, keepdims=True)
    return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9), np.array(nivel)


def _tramos(labels: np.ndarray) -> list[tuple[int, int]]:
    cortes = np.flatnonzero(np.r_[True, labels[1:] != labels[:-1], True])
    return list(zip(cortes[:-1], cortes[1:]))


def _presente(nivel: np.ndarray, pico: float) -> np.ndarray:
    """Dónde hay música. Entra fuerte y sale suave, para no titilar alrededor de un solo umbral."""
    tope = np.percentile(nivel, 95)
    alto, bajo = nivel > max(0.35 * tope, 0.08 * pico), nivel > max(0.18 * tope, 0.05 * pico)
    out = np.zeros(len(nivel), dtype=bool)
    for a, b in _tramos(bajo.astype(int)):
        if bajo[a] and alto[a:b].any() and (b - a > 1 or nivel[a] > 0.6 * tope):  # uno suelto, solo si es un golpe claro
            out[a:b] = True
    return out


def _entre_parecidos(costo: np.ndarray, Z: np.ndarray, suena: np.ndarray) -> np.ndarray:
    """Promedia el costo de cada compás con el de los que suenan casi igual, para que reciban lo mismo.
    No importa si el compás está bien contado: alcanza con comparar de a ocho medios pulsos."""
    n = len(Z) // 8
    X = (Z[:n * 8] * suena[:n * 8, None]).reshape(n, -1)
    X = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    parecido = X @ X.T
    np.fill_diagonal(parecido, -1)
    minimo = min(0.9, float(np.median(parecido.max(axis=1))))
    antes = costo[:n * 8].reshape(n, 8, -1)
    out = antes.copy()
    for i in range(n):
        amigos = [j for j in np.argsort(-parecido[i])[:PARECIDOS] if parecido[i, j] >= minimo]
        out[i] = (antes[i] + antes[amigos].sum(axis=0)) / (1 + len(amigos))
    return np.concatenate([out.reshape(n * 8, -1), costo[n * 8:]])


def _camino(costo: np.ndarray, cambiar: float) -> np.ndarray:
    """Viterbi: el recorrido más barato si cada cambio de sonido se paga."""
    n, k = costo.shape
    total, desde = costo[0].copy(), np.zeros((n, k), dtype=int)
    for t in range(1, n):
        mejor = total.argmin()
        quedarse = total <= total[mejor] + cambiar
        desde[t] = np.where(quedarse, np.arange(k), mejor)
        total = np.where(quedarse, total, total[mejor] + cambiar) + costo[t]
    out = [int(total.argmin())]
    for t in range(n - 1, 0, -1):
        out.append(int(desde[t][out[-1]]))
    return np.array(out[::-1])


def _sin_saltos(labels: np.ndarray, costo: np.ndarray) -> np.ndarray:
    """Un sonido de un solo medio pulso pegado a otro pasa a ser ese otro; un hueco de uno solo se rellena."""
    out = labels.copy()
    for _ in range(3):
        for a, b in _tramos(out):
            if b - a > 1 or a == 0 or b == len(out):
                continue
            antes, despues = out[a - 1], out[b]
            if out[a] < 0:
                if antes == despues:
                    out[a] = antes
            elif vecinos := [v for v in (antes, despues) if v >= 0]:
                out[a] = min(vecinos, key=lambda v: costo[a, v])
    return out


def detectar(armonico: np.ndarray, mezcla: np.ndarray, beats: list[float], duration: float,
             sr: int, hop: int) -> tuple[list[float], list[int]]:
    """armonico: magnitud de lo armónico de `mezcla`. Devuelve los medios pulsos y
    la etiqueta de cada uno: 0 es el sonido más presente, -1 es silencio."""
    from sklearn.cluster import KMeans

    slots = medios_pulsos(beats, duration)
    horas = [round(float(s), 3) for s in slots]
    Z, nivel = _retratos(armonico, slots, duration, sr, hop)
    pico = float(np.percentile(np.sqrt((mezcla ** 2).mean(axis=0)), 95))
    suena = _presente(nivel, pico)
    if suena.sum() < SONIDOS * 4:
        return horas, [-1] * len(slots)
    km = KMeans(SONIDOS, n_init=30, random_state=0).fit(Z[suena])
    costo = km.transform(Z) ** 2
    cerca = np.sort(costo[suena], axis=1)
    paga = CAMBIAR * float(np.median(cerca[:, 1] - cerca[:, 0]))
    costo = _entre_parecidos(costo, Z, suena)

    def recorrer():  # en silencio no cuesta nada seguir en cualquiera
        return np.where(suena, _camino(np.where(suena[:, None], costo, 0), paga), -1)

    labels = recorrer()
    parte = np.bincount(labels[labels >= 0], minlength=SONIDOS) / suena.sum()
    if (parte < CASI_NADA).any():
        costo = np.where(parte < CASI_NADA, 1e6, costo)
        labels = recorrer()
    labels = _sin_saltos(labels, costo)
    presentes = sorted(set(labels[labels >= 0].tolist()), key=lambda c: -(labels == c).sum())
    orden = {c: i for i, c in enumerate(presentes)}
    return horas, [orden.get(int(c), -1) for c in labels]
