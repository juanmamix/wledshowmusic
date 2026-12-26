"""La base rítmica: tempo, fase, el 1 y cada golpe, contra un tema del que se sabe todo."""
import unittest

import numpy as np
from apoyo import analisis

import tema_de_prueba as tema
from showled import ritmo
from showled.compositor import Compositor
from showled.config import DEFAULT_CONFIG
from showled.layout import Layout
from showled.musica import Musica

CAPA = Layout(DEFAULT_CONFIG["devices"])
MEZCLA, PISTAS, _ = tema.build()
R = ritmo.analizar(MEZCLA, PISTAS["drums"])
CANCION = analisis()


def bateria(bpm, compases, patron, corrido=0.0):
    """patron: {"bombo"|"redoble"|"plato": semicorcheas de un compás}"""
    rng, s = np.random.default_rng(3), 15 / bpm
    y = np.zeros(int((compases * 16 * s + corrido + 1) * ritmo.SR))
    x = np.arange(int(0.2 * ritmo.SR)) / ritmo.SR
    ruido = rng.standard_normal(len(x))
    suena = {"bombo": np.sin(2 * np.pi * 55 * x) * np.exp(-x / 0.06), "redoble": 0.5 * ruido * np.exp(-x / 0.04), "plato": 0.3 * np.diff(ruido, prepend=0) * np.exp(-x / 0.012)}
    for c in range(compases):
        for n, donde in patron.items():
            for k in donde:
                a = int((corrido + (c * 16 + k) * s) * ritmo.SR)
                y[a:a + len(x)] += suena[n]
    return y


class Ritmo(unittest.TestCase):
    def test_tempo_fase_y_uno(self):
        self.assertEqual(R["tempo"], 140)
        beats = np.array(R["beats"])
        self.assertLess(np.abs((beats / tema.BEAT + 0.5) % 1 - 0.5).max() * tema.BEAT, 0.015)
        self.assertEqual(round(beats[R["downbeat"]] / tema.BEAT) % 4, 0)

    def test_cada_golpe_en_su_lugar(self):
        a, b = 32 * 4 * tema.BEAT, 48 * 4 * tema.BEAT  # el primer drop: bombo en el 1, redoblante en el 3, platillo en corcheas
        en = lambda k: np.array([t for t, _ in R[k] if a - 0.05 <= t < b - 0.05])
        for k, lugares in (("kicks", np.arange(a, b, 4 * tema.BEAT)), ("snares", np.arange(a + 2 * tema.BEAT, b, 4 * tema.BEAT))):
            self.assertTrue(all(np.abs(en(k) - t).min() < 0.02 for t in lugares), k)
        platos = np.arange(a, b, tema.BEAT / 2)
        self.assertGreater(np.mean([np.abs(en("hats") - t).min() < 0.02 for t in platos]), 0.9)
        self.assertLess(max(np.abs(platos - t).min() for t in en("hats")), 0.02)

    def test_no_confunde_tres_a_dos(self):
        # OVER YOU: a 150 y medio tiempo, el análisis de siempre lo lee a 100
        r = ritmo.analizar(bateria(150, 40, {"bombo": [0, 14], "redoble": [8], "plato": range(0, 16, 2)}, corrido=0.33))
        self.assertEqual((r["tempo"], r["medio_tiempo"]), (150, True))
        self.assertAlmostEqual((r["beats"][r["downbeat"]] - 0.33 + 0.8) % 1.6 - 0.8, 0, delta=0.02)

    def test_bombo_en_cada_pulso(self):
        r = ritmo.analizar(bateria(128, 40, {"bombo": [0, 4, 8, 12], "redoble": [4, 12], "plato": [2, 6, 10, 14]}, corrido=0.1))
        self.assertEqual((r["tempo"], r["medio_tiempo"]), (128, False))
        self.assertAlmostEqual((r["beats"][0] - 0.1 + 0.23) % (60 / 128) - 0.23, 0, delta=0.02)

    def test_sin_pulso_no_inventa(self):
        rng = np.random.default_rng(1)
        y = np.zeros(60 * ritmo.SR)
        for t in np.sort(rng.random(150) * 59):
            y[int(t * ritmo.SR):int(t * ritmo.SR) + 2000] += rng.standard_normal(2000) * np.exp(-np.arange(2000) / 500)
        for x in (y, np.zeros(60 * ritmo.SR), np.zeros(100), np.zeros(0)):
            self.assertIsNone(ritmo.analizar(x))


class Aplicar(unittest.TestCase):
    def test_sin_dato_queda_igual(self):
        self.assertIs(ritmo.aplicar(CANCION), CANCION)

    def test_todo_cae_en_la_grilla_y_no_toca_la_original(self):
        antes = str(CANCION)
        m = Musica({**CANCION, "ritmo": R}, CAPA)
        self.assertEqual(str(CANCION), antes)
        beats = np.array(R["beats"])
        medios = np.concatenate([beats, (beats[1:] + beats[:-1]) / 2])
        self.assertTrue(all(a < b for a, b in zip(m.partitura.slots, m.partitura.slots[1:])))
        self.assertGreater(np.mean([np.abs(medios - a).min() < 0.002 for a, _, _ in m.tramos[1:]]), 0.95)
        self.assertEqual((m.frases[0]["desde"], m.frases[-1]["hasta"]), (0, CANCION["duration"]))
        self.assertTrue(all(a["hasta"] == b["desde"] for a, b in zip(m.frases, m.frases[1:])))

    def test_lo_corregido_a_mano_manda(self):
        t = R["kicks"][20][0]
        mano = {"kicks": {"agregados": [[t + 0.04, 1]], "borrados": [R["kicks"][30][0]]}}
        m = Musica({**CANCION, "ritmo": R, "golpes": mano}, CAPA)
        k = [h[0] for h in m.partitura.hits["kicks"]]
        self.assertIn(t + 0.04, k)
        self.assertNotIn(t, k)
        self.assertNotIn(R["kicks"][30][0], k)

    def test_el_show_se_arma_entero(self):
        c = Compositor({**CANCION, "ritmo": R}, CAPA)
        self.assertGreater(max(c.render(t).max() for t in np.arange(56, 60, 0.1)), 0.5)
        self.assertEqual(c.song["beats"], R["beats"])


if __name__ == "__main__":
    unittest.main()
