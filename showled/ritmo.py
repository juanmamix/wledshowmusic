"""La base rítmica: tempo y fase exactos, el 1 del compás y cada golpe sobre su lugar.

La música hecha en computadora va a un tempo parejo. En vez de seguir el pulso de a poco, se busca la grilla que
mejor explica todos los ataques del tema y después se mira qué suena en cada semicorchea.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, find_peaks, sosfiltfilt, stft

VERSION = 2  # subir cuando cambie cómo se mide: se vuelve a medir solo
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
NIVELES = {"grave": (45, 110), "cuerpo": (180, 400), "chasquido": (1500, 5000)}  # Hz: bombo, caja del redoblante y su ruido
HUECO = (-15.0, -3.0)    # dB bajo lo más fuerte: ahí se busca la separación entre los bombos y lo demás
SUBE = 6.0               # dB que tiene que crecer una banda para que sea un golpe y no la cola del anterior
ZONA, BAJA = 6.0, 14.0   # segundos a cada lado con los que se compara un golpe, y cuántos dB puede bajar una parte entera
VOZ = (200, 4000)
CORTE_VOZ = 12.0         # dB que sube la voz en un golpe de voz: antes había casi silencio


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


def _nivel(y: np.ndarray, banda: tuple[float, float]) -> np.ndarray:
    """Volumen de una banda en dB, cada 5 ms."""
    x = sosfiltfilt(butter(4, banda, "band", fs=SR, output="sos"), y)
    suma = np.r_[0, np.cumsum(x ** 2)]
    centro = np.arange(0, len(y), PASO)
    medio = SR // 90 if banda[0] < 100 else SR // 250  # en los graves, una vuelta entera de la onda: si no, el volumen tiembla
    a, b = np.clip(centro - medio, 0, len(y)), np.clip(centro + medio, 0, len(y))
    return 10 * np.log10((suma[b] - suma[a]) / np.maximum(1, b - a) + 1e-12)


def _alrededor(e: np.ndarray, i: np.ndarray, a: int, b: int, junta=np.max) -> np.ndarray:
    return junta([e[np.clip(i + k, 0, len(e) - 1)] for k in range(a, b)], axis=0)


def _separa(x: np.ndarray) -> float:
    """El volumen que divide a los golpes propios de una banda de lo que solo se cuela en ella.

    Los bombos de un tema suenan casi todos igual: forman un grupo arriba, con un hueco abajo.
    """
    tope = np.percentile(x, 95)
    borde = np.arange(HUECO[0], HUECO[1] - 2, 0.5)
    cuantos = np.array([((x >= tope + b) & (x < tope + b + 3)).sum() for b in borde])
    vacios = borde[cuantos == cuantos.min()]
    return float(tope + vacios[len(vacios) // 2] + 1.5)


def _en_su_zona(x: np.ndarray, cuando: np.ndarray) -> np.ndarray:
    """Los volúmenes como si cada parte del tema sonara tan fuerte como la que más: hay bombos más bajos en una estrofa.

    Con un tope: donde no hay ningún bombo, lo más fuerte es lo que se cuela de otro golpe.
    """
    tope = np.percentile(x, 95)
    cerca = [x[np.abs(cuando - t) < ZONA] for t in cuando]
    aca = np.array([np.percentile(v, 95) if len(v) >= 12 else tope for v in cerca])
    return x + np.where(aca >= tope - BAJA, tope - aca, 0)


def _repite(cuales: np.ndarray, donde: np.ndarray, de: np.ndarray) -> np.ndarray:
    """De los golpes `de` que caen en ese lugar del compás en las frases cercanas, qué parte está en `cuales`."""
    n = max(donde.max(initial=0), de.max(initial=0)) // 16 + 1
    si, todos = np.zeros((n, 16)), np.zeros((n, 16))
    np.add.at(si, (cuales // 16, cuales % 16), 1)
    np.add.at(todos, (de // 16, de % 16), 1)
    junta = lambda x: np.array([x[max(0, k - 8):k + 9].sum(axis=0) for k in range(n)])
    si, todos = junta(si), junta(todos)
    return np.where(todos >= 4, si / np.maximum(1, todos), 0)[donde // 16, donde % 16]


def _separados(E: dict, bateria: np.ndarray, g: np.ndarray) -> dict[str, list]:
    """Bombo y redoblante de cada ataque, mirando cuánto suena cada banda y no solo cuánto sube.

    Un bombo también hace ruido arriba y un redoblante también tiene graves: por eso no alcanza con que la banda ataque.
    """
    cuando, _ = _ataques(np.max([E["kicks"], E["snares"]], axis=0), 0.2)
    if len(cuando) < 12:
        return {"kicks": [], "snares": []}
    i = np.round(cuando * FPS).astype(int)
    cual = np.abs(g[:, None] - cuando).argmin(axis=0)  # en qué semicorchea cae cada ataque
    fuerte, crece = {}, {}
    for n, banda in NIVELES.items():
        e = _nivel(bateria, banda)
        fuerte[n] = _alrededor(e, i, 1, 15)
        crece[n] = fuerte[n] - _alrededor(e, i, -8, 4, np.min)
    bombo = (_en_su_zona(fuerte["grave"], cuando) >= _separa(fuerte["grave"])) & (crece["grave"] >= SUBE)
    ruido = fuerte["chasquido"] - np.percentile(fuerte["chasquido"], 95)
    caja = fuerte["cuerpo"] >= max(_separa(fuerte["cuerpo"]), np.percentile(fuerte["cuerpo"], 95) - 7)
    lugar = g[cual]
    # el chasquido de un bombo se parece a un redoblante: juntos solo valen si en ese lugar del compás se repite
    encima = bombo & (ruido >= -6)
    redoble = (crece["chasquido"] >= SUBE) & np.where(bombo, encima & (_repite(cual[encima], cual, cual[bombo]) >= 0.7), (ruido >= -8) & caja)  # sin cuerpo es un platillo
    t = np.where(np.abs(lugar - cuando) <= CERCA, lugar, cuando)  # lo que cae entre semicorcheas queda donde suena
    fuerza = lambda x: np.clip(1 + (x - np.percentile(x, 95)) / 20, 0.3, 1)
    junta = lambda si, f: [[round(float(a), 3), round(float(b), 3)] for a, b in zip(t[si], f[si])]
    return {"kicks": junta(bombo, fuerza(fuerte["grave"])), "snares": junta(redoble, fuerza(fuerte["chasquido"]))}


def _golpes_de_voz(voz: np.ndarray, g: np.ndarray) -> list[list[float]]:
    """El "snare 2": una voz cortada que entra de golpe, fuerte, y vuelve en el mismo lugar del compás.

    Se busca en la pista de voz y no en los ataques de la batería: muchas veces suena sola.
    """
    e = np.maximum(_nivel(voz, VOZ), -70)
    tope = np.percentile(e, 95)
    if tope < -45:  # no hay voz: lo que queda es resto de la separación
        return []
    i = find_peaks(e[8:] - e[:-8], height=CORTE_VOZ, distance=int(0.07 * FPS))[0] + 4
    nivel, antes = _alrededor(e, i, 0, 24), _alrededor(e, i, -14, -4, np.mean)
    i = i[(nivel >= tope - 9) & (nivel - antes >= CORTE_VOZ)]
    lejos = np.abs(g[:, None] - i / FPS)
    cual = lejos.argmin(axis=0)[lejos.min(axis=0, initial=9) <= 2 * CERCA]  # una voz entra más de a poco que un golpe
    hay = np.zeros((len(g) // 16 + 1, 16))
    hay[cual // 16, cual % 16] = 1
    vuelve = np.zeros_like(hay)
    for k in range(len(hay)):  # alcanza con que se repita hacia un lado: así no se pierden ni la primera vez ni la última
        vuelve[k] = np.maximum(*(x.mean(axis=0) if len(x) >= 8 else np.zeros(16) for x in (hay[max(0, k - 8):k + 1], hay[k:k + 9])))
    return [[round(float(g[c]), 3), 1.0] for c in np.unique(cual) if vuelve[c // 16, c % 16] >= 0.5]


def analizar(y: np.ndarray, bateria: np.ndarray | None = None, voz: np.ndarray | None = None) -> dict | None:
    """{"tempo", "beats", "downbeat", "medio_tiempo", "bateria", "kicks", "snares", "hats", "snares2"}, o nada si no hay un pulso parejo.

    bateria: la pista separada, si está. Sin ella, los graves de la melodía ensucian el bombo.
    voz: también separada. Con ella aparece el "snare 2": un golpe de voz que forma parte del ritmo.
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
    golpes = {k: _golpes(V[k], E[k], g) for k in BANDAS}
    if bateria is not None:
        golpes.update(_separados(E, np.asarray(bateria, dtype=float), g))
    return {"tempo": round(bpm, 2), "beats": [round(float(x), 3) for x in g[uno % 4::4]], "downbeat": uno // 4, "medio_tiempo": bool(medio),
            "bateria": bateria is not None, **golpes,
            "snares2": [] if voz is None else _golpes_de_voz(np.asarray(voz, dtype=float), g)}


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
    for k in (*BANDAS, "snares2"):
        puestos = np.array([x[0] for x in (a_mano.get(k) or {}).get("agregados", [])])
        golpes[k] = [h for h in r.get(k, []) if np.abs(puestos - h[0]).min(initial=9) > 0.07]
    medio = cancion.get("medio_tiempo")
    sonidos = [{**c, "desde": cerca(np.array(slots), c["desde"]), "hasta": cerca(np.array([*slots, cancion["duration"]]), c["hasta"])}
               for c in cancion.get("sonidos") or []]
    return {**cancion, "ritmo": None, "tempo": round(r["tempo"], 1), "beats": r["beats"], "downbeat": r["downbeat"], **golpes, "sonidos": sonidos,
            "voices": {**cancion["voices"], "slots": slots},
            "sections": [{**s, "start": corte(s["start"]), "end": corte(s["end"])} for s in cancion["sections"]],
            # con la batería separada se siguen los golpes de verdad; sin ella, conviene el patrón de medio tiempo
            "medio_tiempo": medio if medio is not None else r["medio_tiempo"] and not r["bateria"]}
