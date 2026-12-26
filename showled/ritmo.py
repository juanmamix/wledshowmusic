"""La base rítmica: tempo y fase exactos, el 1 del compás y cada golpe sobre su lugar.

La música hecha en computadora va a un tempo parejo. En vez de seguir el pulso de a poco, se busca la grilla que
mejor explica todos los ataques del tema y después se mira qué suena en cada semicorchea.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import find_peaks, stft

VERSION = 1  # subir cuando cambie cómo se mide: se vuelve a medir solo
SR = 22050
PASO = 110               # 5 ms por cuadro
FPS = SR / PASO
VENTANA = 512
BANDAS = {"kicks": (30, 120), "snares": (1500, 5000), "hats": (7000, 11000)}
TEMPOS = (95.0, 176.0)
CONFIANZA = 0.45         # menos que esto: no hay un pulso claro
TROZO = 20.0             # segundos que se miran a la vez para ver si la grilla sigue en su lugar
LARGA = 900.0            # más que esto es una mezcla: cada tema trae su tempo y no hay una sola grilla
CICLO = 32               # semicorcheas de dos compases: lo que suele repetirse una batería
SALTO = 0.35             # cuánto tiene que cambiar el volumen para ser un corte de sección
CERCA = 0.03             # segundos que un ataque se puede apartar de su semicorchea


def _bandas(y: np.ndarray) -> dict[str, np.ndarray]:
    """Cuánto ataca cada banda, cada 5 ms. De a un minuto, para no llenar la memoria."""
    largo, partes = int(60 * FPS) * PASO, {n: [] for n in BANDAS}
    for a in range(0, len(y), largo):
        con = y[max(0, a - VENTANA * 2 // PASO * PASO):a + largo + VENTANA * 2]
        antes = (a - max(0, a - VENTANA * 2 // PASO * PASO)) // PASO
        if len(con) < VENTANA:
            con = np.pad(con, (0, VENTANA - len(con)))
        f, _, Z = stft(con, SR, nperseg=VENTANA, noverlap=VENTANA - PASO)
        M = np.log1p(100 * np.abs(Z))
        n = int(np.ceil(len(y[a:a + largo]) / PASO))
        for nombre, (lo, hi) in BANDAS.items():
            m = M[(f >= lo) & (f < hi)]
            e = np.zeros(m.shape[1])
            e[1:-1] = np.maximum(0, m[:, 2:] - m[:, :-2]).mean(axis=0)
            partes[nombre].append(np.pad(e[antes:antes + n], (0, max(0, n - len(e[antes:antes + n])))))
    out = {}
    for nombre, v in partes.items():
        e = np.concatenate(v)
        tope = float(np.percentile(e, 99.7)) if len(e) else 0.0
        out[nombre] = np.clip(e / tope, 0, 1.2) if tope > 1e-4 else np.zeros(len(e))
    return out


def _ataques(e: np.ndarray, minimo: float = 0.25) -> tuple[np.ndarray, np.ndarray]:
    p, x = find_peaks(e, height=minimo, distance=int(0.07 * FPS), prominence=minimo * 0.6)
    return p / FPS, x["peak_heights"]


def _onda(t: np.ndarray, w: np.ndarray, hz) -> np.ndarray:
    """Cuánto coinciden los ataques con una marcha de esa frecuencia (módulo) y en qué fase cae."""
    hz = np.atleast_1d(hz)
    return np.concatenate([(w * np.exp(-2j * np.pi * np.outer(h, t))).sum(axis=1) for h in np.array_split(hz, max(1, len(hz) // 500))]) / max(1e-9, w.sum())


def _puntaje(t, w, bpm):
    return np.abs(_onda(t, w, bpm / 60)) + np.abs(_onda(t, w, bpm / 30)) + 0.5 * np.abs(_onda(t, w, bpm / 15))


def _afinar(t, w, bpm: float, margen: float) -> float:
    for paso in (margen / 25, margen / 400):
        cerca = np.arange(bpm - paso * 25, bpm + paso * 25, paso)
        bpm = float(cerca[_puntaje(t, w, cerca).argmax()])
    dura = float(t.max() - t.min())
    redondo = round(bpm)
    # los programas de música trabajan con tempos enteros: si a lo largo del tema da lo mismo, es ese
    return float(redondo) if abs(bpm - redondo) * dura / 60 < 0.35 else bpm


def _fase(t, w, bpm: float) -> float:
    """Segundos de la primera semicorchea."""
    hz = bpm / 15
    return float((-np.angle(_onda(t, w, hz)[0]) / (2 * np.pi) % 1) / hz)


def _ventanas(t: np.ndarray, w: np.ndarray, duracion: float, bpm: float) -> list[tuple[float, float, float]]:
    """(desde, fase de 0 a 1 de la semicorchea, qué tan clara es) cada TROZO segundos."""
    out = []
    for a in np.arange(0, duracion, TROZO):
        z = (t >= a) & (t < a + TROZO)
        if z.sum() >= 12:
            onda = _onda(t[z], w[z], bpm / 15)[0]
            out.append((float(a), float(-np.angle(onda) / (2 * np.pi) % 1), float(abs(onda))))
    return out


def _grilla(t: np.ndarray, w: np.ndarray, duracion: float) -> tuple[float, float] | None:
    """(tempo, segundos de la primera semicorchea) si una sola marcha pareja explica todo el tema."""
    todos, suma = np.arange(*TEMPOS, 0.05), np.zeros(0)
    for a in np.arange(0, duracion, 6 * TROZO):  # de a pedazos primero: un silencio en el medio no confunde
        z = (t >= a) & (t < a + 6 * TROZO)
        if z.sum() >= 24:
            suma = _puntaje(t[z], w[z], todos) * z.sum() + (suma if len(suma) else 0)
    if not len(suma):
        return None
    bpm = _afinar(t, w, float(todos[suma.argmax()]), 0.1)
    fase = _fase(t, w, bpm)
    firmes = [abs((f - fase * bpm / 15 + 0.5) % 1 - 0.5) < 0.2 for _, f, clara in _ventanas(t, w, duracion, bpm) if clara > 0.35]
    if _puntaje(t, w, np.array([bpm]))[0] < CONFIANZA or not firmes or np.mean(firmes) < 0.8:
        return None
    return bpm, fase


def _en_grilla(E: dict, g: np.ndarray) -> dict[str, np.ndarray]:
    """Lo más fuerte de cada banda alrededor de cada semicorchea."""
    r = int(CERCA * FPS)
    i = np.round(g * FPS).astype(int)
    return {n: np.max([e[np.clip(i + k, 0, len(e) - 1)] for k in range(-r, r + 1)], axis=0) for n, e in E.items()}


def _uno(V: dict, salto: np.ndarray) -> tuple[int, bool]:
    """(en qué semicorchea de 16 cae el 1, si va a medio tiempo)."""
    dobla = lambda x: np.array([x[p::16].mean() if len(x[p::16]) else 0.0 for p in range(16)])

    def destaca(x):
        """Lo que sobresale de lo que suena parejo: los platillos también se cuelan en la banda del redoblante."""
        x = np.maximum(0, x - np.quantile(x, 0.7))
        return x / (x.max() or 1)

    pla = dobla(V["hats"])
    bom, red, sal = (destaca(dobla(x)) for x in (V["kicks"], V["snares"], salto))
    puntos = {}
    for o in range(16):
        en = lambda x, k: x[(o + k) % 16]
        pares = np.mean([en(pla, k) for k in range(0, 16, 2)]) - np.mean([en(pla, k) for k in range(1, 16, 2)])
        comun = bom[o] + 0.5 * pares + 0.6 * sal[o]
        puntos[o, True] = comun + en(red, 8) - 0.5 * (en(red, 4) + en(red, 12)) - 0.5 * en(red, 0)
        puntos[o, False] = comun + 0.5 * (en(red, 4) + en(red, 12)) - 0.5 * en(red, 8) - 0.5 * en(red, 0) + 0.3 * (en(bom, 8) - 0.5 * en(bom, 4) - 0.5 * en(bom, 12))
    return max(puntos, key=puntos.get)


def _golpes(v: np.ndarray, e: np.ndarray, g: np.ndarray, minimo_fuera: float = 0.7) -> list[list[float]]:
    """Los golpes de una banda. Uno flojo vale si en esa posición se repite; uno suelto tiene que ser fuerte."""
    n = len(v) // CICLO * CICLO
    repite = np.zeros(len(v))
    if n:
        hay = (v[:n].reshape(-1, CICLO) > 0.3).astype(float)
        for c in range(len(hay)):
            repite[c * CICLO:(c + 1) * CICLO] = hay[max(0, c - 3):c + 4].mean(axis=0)
        repite[n:] = repite[n - CICLO:n][:len(v) - n]
    si = (v >= 0.6) | ((v >= 0.28) & (repite >= 0.55))
    si &= ~((v < 0.8) & (repite < 0.2))
    out = [[float(t), float(min(1, f))] for t, f in zip(g[si], v[si])]
    tomados = g[si]
    for t, f in zip(*_ataques(e, minimo_fuera)):  # lo que de verdad cae entre semicorcheas, como un tresillo
        if np.abs(g - t).min(initial=9) > CERCA and np.abs(tomados - t).min(initial=9) > 0.07:
            out.append([float(t), float(min(1, f))])
    return [[round(t, 3), round(f, 3)] for t, f in sorted(out)]


def analizar(y: np.ndarray, bateria: np.ndarray | None = None) -> dict | None:
    """{"tempo", "beats", "downbeat", "medio_tiempo", "bateria", "kicks", "snares", "hats"}, o nada si no hay un pulso parejo.

    bateria: la pista separada, si está. Sin ella, los graves de la melodía ensucian el bombo.
    """
    y = np.asarray(y, dtype=float)
    duracion = len(y) / SR
    if not 8 <= duracion <= LARGA:
        return None
    E = _bandas(y if bateria is None else np.asarray(bateria, dtype=float))
    juntos = [_ataques(e) for e in E.values()]
    marcha = _grilla(*(np.concatenate([x[k] for x in juntos]) for k in (0, 1)), duracion)
    if not marcha:
        return None
    bpm, fase = marcha
    g = np.arange(fase, duracion, 15 / bpm)
    V = _en_grilla(E, g)
    # cuánto cambia el volumen de los dos pulsos de antes a los dos de después: los cortes de sección caen en un 1
    n = len(y) // PASO
    suma = np.r_[0, np.cumsum(np.log1p(20 * np.sqrt((y[:n * PASO].reshape(-1, PASO) ** 2).mean(axis=1))))]
    en, dos = np.round(g * FPS).astype(int), int(120 / bpm * FPS)
    entre = lambda a, b: (suma[np.clip(b, 0, n)] - suma[np.clip(a, 0, n)]) / np.maximum(1, np.clip(b, 0, n) - np.clip(a, 0, n))
    salto = np.abs(entre(en, en + dos) - entre(en - dos, en))
    uno, medio = _uno(V, np.where(salto > SALTO, salto, 0) ** 2)
    return {"tempo": round(bpm, 2), "beats": [round(float(x), 3) for x in g[uno % 4::4]], "downbeat": uno // 4, "medio_tiempo": bool(medio),
            "bateria": bateria is not None, **{k: _golpes(V[k], E[k], g) for k in BANDAS}}


def aplicar(cancion: dict) -> dict:
    """La canción con esta base rítmica en lugar de la del análisis. Lo corregido a mano sigue mandando."""
    r = cancion.get("ritmo")
    if not r:
        return cancion
    beats = np.array(r["beats"])
    fino = np.sort(np.concatenate([beats, (beats[:-1] + beats[1:]) / 2]))
    unos = beats[r["downbeat"]::4]
    cerca = lambda g, t: float(g[np.abs(g - t).argmin()])

    def corte(t: float) -> float:
        """Un cambio de sección, al 1 que tiene al lado. Si no hay ninguno cerca, queda donde estaba."""
        x = cerca(unos, t)
        return x if 0 < t < cancion["duration"] and abs(x - t) < 1.1 * (beats[1] - beats[0]) else t

    slots, antes = [], -1.0
    for t in cancion["voices"]["slots"]:  # cada sonido empieza en un medio pulso, sin cambiar el orden
        x = cerca(fino, t)
        antes = x if x > antes else max(t, antes + 0.02)
        slots.append(round(antes, 3))
    a_mano = cancion.get("golpes") or {}
    golpes = {}
    for k in BANDAS:
        puestos = np.array([x[0] for x in (a_mano.get(k) or {}).get("agregados", [])])
        golpes[k] = [h for h in r[k] if np.abs(puestos - h[0]).min(initial=9) > 0.07]
    medio = cancion.get("medio_tiempo")
    sonidos = [{**c, "desde": cerca(np.array(slots), c["desde"]), "hasta": cerca(np.array([*slots, cancion["duration"]]), c["hasta"])}
               for c in cancion.get("sonidos") or []]
    return {**cancion, "ritmo": None, "tempo": round(r["tempo"], 1), "beats": r["beats"], "downbeat": r["downbeat"], **golpes, "sonidos": sonidos,
            "voices": {**cancion["voices"], "slots": slots},
            "sections": [{**s, "start": corte(s["start"]), "end": corte(s["end"])} for s in cancion["sections"]],
            # con la batería separada se siguen los golpes de verdad; sin ella, conviene el patrón de medio tiempo
            "medio_tiempo": medio if medio is not None else r["medio_tiempo"] and not r["bateria"]}
