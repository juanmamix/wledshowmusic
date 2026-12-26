"""El motor que busca sonidos, el solo, las pistas y volver a analizar."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from apoyo import analisis

from showled import analysis, stems
from showled.config import DEFAULT_CONFIG
from showled.layout import Layout
from showled.motor import Sesion
from showled.proyectos import Proyectos
from showled.score import ScoreRenderer
from showled.server import pistas
from showled.sonidos import _entre_parecidos, _tramos, detectar

CAPA = Layout(DEFAULT_CONFIG["devices"])
SR, HOP, N = analysis.SR, analysis.HOP, analysis.N_FFT // 2 + 1
BEATS = [round(0.5 * i, 3) for i in range(160)]  # 120 bpm; un medio pulso son 0,25 s
DUR = 80.0


def capa(patron, tonos, ruido=0.05):
    """Magnitud con un timbre por sonido, siguiendo el patrón de medios pulsos (-1: silencio)."""
    r = np.random.default_rng(1)
    cuadros = int(DUR * SR / HOP)
    timbres = [np.exp(-((np.arange(N) - c) / 12.0) ** 2) for c in tonos]
    slot = np.minimum((np.arange(cuadros) * HOP / SR / 0.25).astype(int), len(patron) - 1)
    S = np.stack([timbres[patron[s]] if patron[s] >= 0 else np.zeros(N) for s in slot], axis=1)
    return S * (1 + ruido * r.standard_normal(S.shape)).clip(0) + 1e-4


def patron(frase, largo=320):
    return (frase * (largo // len(frase) + 1))[:largo]


class Detectar(unittest.TestCase):
    # cinco sonidos, silencios, y uno que dura solo dos pulsos
    FRASE = [0] * 8 + [1] * 8 + [0] * 8 + [2] * 4 + [-1] * 4 + [3] * 8 + [1] * 8 + [4] * 12 + [-1] * 4
    TONOS = (20, 60, 120, 200, 320)

    def buscar(self, frase):
        S = capa(frase, self.TONOS)
        return np.array(detectar(S, S, BEATS, DUR, SR, HOP)[1])

    def test_encuentra_los_sonidos(self):
        frase = patron(self.FRASE)
        labels = self.buscar(frase)
        pares = {}
        for a, b in zip(frase, labels):
            pares.setdefault(a, []).append(int(b))
        mayoria = {a: max(set(b), key=b.count) for a, b in pares.items()}
        self.assertEqual(len(set(mayoria.values())), len(mayoria), "dos sonidos distintos quedaron con la misma etiqueta")
        self.assertLess(np.mean([mayoria[a] != b for a, b in zip(frase, labels)]), 0.03)

    def test_no_hay_va_y_vuelve(self):
        frase = patron(self.FRASE)
        for i in range(3, 316, 16):  # un medio pulso suelto de otro sonido, a propósito
            if frase[i - 1] == frase[i] == frase[i + 1] >= 0:
                frase[i] = (frase[i] + 1) % 5
        labels = self.buscar(frase)
        cortos = [a for a, b in _tramos(labels) if b - a == 1 and labels[a] >= 0 and 0 < a and b < len(labels)
                  and max(labels[a - 1], labels[b]) >= 0]
        self.assertEqual(cortos, [])

    def test_compases_parecidos_reciben_lo_mismo(self):
        # un compás dudoso (mitad de camino entre dos sonidos) decide como los que suenan igual
        Z = np.eye(3)[[0] * 8 + [1] * 8 + [0] * 8 + [2] * 8]
        costo = np.tile([0.0, 1.0], (32, 1))
        costo[16:24] = [0.6, 0.5]
        junto = _entre_parecidos(costo, Z, np.ones(32, dtype=bool))
        self.assertTrue((junto[16:24].argmin(axis=1) == 0).all())
        np.testing.assert_array_equal(junto[24:], costo[24:])  # el que no se parece a nadie decide solo

    def test_silencio_y_tema_corto(self):
        bateria = capa([0] * 320, (400,))  # suena solo la batería: no hay sonidos que buscar
        self.assertEqual(set(detectar(np.full_like(bateria, 1e-4), bateria, BEATS, DUR, SR, HOP)[1]), {-1})
        S = capa([0] * 320, (20,))[:, :430]
        slots, labels = detectar(S, S, BEATS[:20], 10.0, SR, HOP)
        self.assertEqual(len(slots), len(labels))


class Pulso(unittest.TestCase):
    def test_medio_tiempo_no_se_lee_en_tres_contra_cuatro(self):
        """Bombo y redoble a 150 en medio tiempo: el seguidor lee 100 y va a los saltos; hay que darse cuenta."""
        def seguir(oenv, bpm=None):
            r = np.random.default_rng(0)
            return (100.0, np.arange(200) * 0.6 + r.normal(0, 0.05, 200)) if bpm is None else \
                (bpm, np.arange(int(120 * bpm / 60)) * 60 / bpm + (0 if abs(bpm - 75) < 1 else r.normal(0, 0.04, int(120 * bpm / 60))))
        with mock.patch.object(analysis, "_seguir", side_effect=seguir):
            tempo, beats = analysis._beat_grid(np.zeros(10), 120.0)
        self.assertAlmostEqual(tempo, 150.0, places=1)
        self.assertLess(analysis._desparejo(beats), 0.001)

    def test_un_pulso_parejo_no_se_toca(self):
        with mock.patch.object(analysis, "_seguir", return_value=(128.0, np.arange(200) * 60 / 128)) as s:
            tempo, _ = analysis._beat_grid(np.zeros(10), 93.0)
        self.assertEqual((round(tempo), s.call_count), (128, 1))


def nuevo():
    """El análisis de referencia, como si lo hubiera hecho el motor 2."""
    a = {**analisis(), "motor": 2, "stems": True}
    a["voices"] = {**a["voices"], "labels": [(i // 8) % 6 - 1 for i in range(len(a["voices"]["slots"]))]}
    return a


class Dibujar(unittest.TestCase):
    def test_cinco_sonidos(self):
        r = ScoreRenderer(nuevo(), CAPA)
        self.assertEqual(set(r.part_of.values()), {3, 4, 5, 6, 8})
        p = pistas(r)
        self.assertEqual([x["usada"] for x in p], [True] * 9 + [False])  # el "snare 2" es del show nuevo
        self.assertEqual([p[i]["pista"] for i in (0, 3, 8)], ["bateria", "musica", "musica"])
        self.assertTrue(p[8]["tramos"])
        viejo = pistas(ScoreRenderer(analisis(), CAPA))
        self.assertEqual([i for i, x in enumerate(viejo) if x["usada"]], list(range(8)))

    def test_solo(self):
        r = ScoreRenderer({**analisis(), "partes": {"0": {"encendida": False}}}, CAPA)
        t = r.hits["kicks"][20][0] + 0.01
        self.assertGreater(r.render_solo(t, 0).max(), 0.3, "aislar un sonido apagado lo muestra igual")
        self.assertEqual(r.render_solo(t + 100000, 0).max(), 0)
        x = ScoreRenderer(nuevo(), CAPA)
        for i in range(60, 120, 7):
            t = x.slots[i] + 0.05
            suena = x.voice(t)[0]
            for parte in (3, 4, 5, 6, 8):
                self.assertEqual(x.render_solo(t, parte).max() > 0.1, parte == suena, (i, parte))
        s = Sesion(None, None)
        np.testing.assert_array_equal(s.pintar(r, 30.0), r.render(30.0))
        s.parte = 0
        np.testing.assert_array_equal(s.pintar(r, 30.0), r.render_solo(30.0, 0))


class VolverAAnalizar(unittest.TestCase):
    ID = "d" * 16

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = self.tmp / "p" / "Tema"
        self.d.mkdir(parents=True)
        self.a = {**analisis(), "version": analysis.VERSION}
        (self.d / "analisis.json").write_text(json.dumps(self.a), encoding="utf-8")
        datos = {"version": 1, "id": self.ID, "nombre": "Tema", "cancion": "c.wav", "huella": "h1", "origen": None, "stems": False,
                 "creado": 1, "editado": None, "duracion": self.a["duration"], "reparto_de": [self.a["version"], self.a["stems"]],
                 "reparto": {str(k): v for k, v in ScoreRenderer(self.a, CAPA).part_of.items()}}
        (self.d / "proyecto.json").write_text(json.dumps(datos), encoding="utf-8")
        self.p = Proyectos(self.tmp / "p", self.tmp / "cache")

    def rehacer(self, nuevo_):
        with mock.patch.object(Proyectos, "_analizar", return_value={**nuevo_, "version": analysis.VERSION}), \
             mock.patch.object(stems, "available", return_value=True):
            self.p.reanalizar(self.ID)

    def test_ida_y_vuelta(self):
        self.p.guardar_edicion(self.ID, {"golpes": {"kicks": {"agregados": [[1.0, 1.0]], "borrados": []}},
                                         "paleta": {"principal": "#8a2be2", "tipo": "acento"}})
        antes = self.p.cargar(self.ID)
        self.assertFalse(antes["otro"])
        self.rehacer(nuevo())
        c = self.p.cargar(self.ID)
        self.assertEqual((c["motor"], c["otro"], set(c["reparto"].values())), (2, True, {3, 4, 5, 6, 8}))
        self.assertEqual((c["golpes"], c["paleta"]), (antes["golpes"], antes["paleta"]))
        self.p.alternar(self.ID)
        self.assertEqual({**self.p.cargar(self.ID), "otro": False}, antes)
        self.p.alternar(self.ID)
        self.assertEqual(self.p.cargar(self.ID), c)

    def test_ida_y_vuelta_sin_ediciones(self):
        antes = self.p.cargar(self.ID)
        self.rehacer(nuevo())
        self.assertEqual(self.p.cargar(self.ID)["edicion"], {**antes["edicion"], "reparto_manual": None})
        self.p.alternar(self.ID)
        self.assertEqual({**self.p.cargar(self.ID), "otro": False}, antes)

    def test_las_letras_editadas_siguen_a_su_sonido(self):
        viejo = ScoreRenderer(self.p.cargar(self.ID), CAPA)
        self.p.guardar_edicion(self.ID, {"partes": {"4": {"color": "#ff00ff"}}})
        # el análisis nuevo encuentra los mismos cuatro sonidos, con otros números
        n = nuevo()
        otra = {3: 3, 4: 0, 5: 2, 6: 1, -1: -1}
        n["voices"]["labels"] = [otra[p] for p in viejo.suena]
        self.rehacer(n)
        self.assertEqual(self.p.cargar(self.ID)["reparto"], {"3": 3, "0": 4, "2": 5, "1": 6})

    def test_el_uno_corregido_se_conserva(self):
        self.p.guardar_edicion(self.ID, {"compas": 1})
        uno = (self.a["downbeat"] + 1) % 4
        n = {**nuevo(), "beats": self.a["beats"][1:], "downbeat": 0}  # el análisis nuevo arranca un pulso después
        self.rehacer(n)
        c = self.p.cargar(self.ID)
        self.assertEqual(c["beats"][(c["downbeat"] + c["compas"]) % 4::4][0], [b for b in self.a["beats"][uno::4] if b >= c["beats"][0]][0])

    def test_pistas_para_escuchar(self):
        self.assertEqual(self.p.pistas(self.ID), [])
        with self.assertRaises(ValueError):
            self.p.ruta_pista(self.ID, "bajo")
        x = np.random.default_rng(0).standard_normal((2, 44100)).astype("float32") * 2  # se pasa de 1: tiene que recortar
        stems._guardar({k: x for k in ("bateria", "bajo", "voz", "resto")}, 44100, self.tmp / "cache" / "h1")
        self.assertEqual(self.p.pistas(self.ID), list(stems.PISTAS))
        self.assertEqual(self.p.ruta_pista(self.ID, "musica").name, "h1-musica.flac")
        for malo in ("../x", "nada"):
            with self.assertRaises(ValueError):
                self.p.ruta_pista(self.ID, malo)
        self.p.separar(self.ID)  # ya están: no hace nada
        self.p.borrar(self.ID)
        self.assertEqual(list((self.tmp / "cache").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
