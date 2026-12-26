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
from showled.score import ScoreRenderer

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


class Separados(unittest.TestCase):
    """Con la batería y la voz aparte: el patrón de Gunslinger, K . v . S . v ., con bombo extra cada dos compases."""
    @classmethod
    def setUpClass(cls):
        cls.s, cls.n = 15 / 165, 48
        bat = 0.5 * bateria(165, cls.n, {"bombo": [0], "redoble": [8], "plato": [2, 6, 10, 14]}, corrido=0.2)
        extra = 0.5 * bateria(165, cls.n, {"bombo": [4]}, corrido=0.2)
        for c in range(0, cls.n, 2):
            a = int((0.2 + c * 16 * cls.s) * ritmo.SR)
            extra[a:a + int(16 * cls.s * ritmo.SR)] = 0
        # el chasquido de todo bombo: es lo que antes se tomaba por un redoblante
        clic = 0.12 * bateria(165, cls.n, {"redoble": [0]}, corrido=0.2)
        cls.bat, cls.voz = bat + extra + clic, np.zeros(len(bat))
        x = np.arange(int(0.12 * ritmo.SR)) / ritmo.SR
        for c in range(cls.n):
            for k in (4, 12):
                a = int((0.2 + (c * 16 + k) * cls.s) * ritmo.SR)
                cls.voz[a:a + len(x)] += np.sin(2 * np.pi * 600 * x) * np.exp(-x / 0.05)
                cls.bat[a:a + 1500] += 0.12 * np.random.default_rng(k).standard_normal(1500) * np.exp(-np.arange(1500) / 300)
        cls.r = ritmo.analizar(cls.bat + cls.voz, cls.bat, cls.voz)

    def lugares(self, k, r=None):
        """{semicorchea de dos compases: en qué parte de las vueltas está}"""
        d = [round((t - 0.2) / self.s) % 32 for t, _ in (r or self.r)[k]]
        return {p: d.count(p) / (self.n / 2) for p in set(d)}

    def test_cada_golpe_es_lo_que_es(self):
        self.assertEqual(self.r["tempo"], 165)
        for k, van in (("kicks", {0, 16, 20}), ("snares", {8, 24}), ("snares2", {4, 12, 20, 28})):
            hay = self.lugares(k)
            self.assertEqual({p for p, x in hay.items() if x > 0.1}, van, (k, hay))
            self.assertGreater(min(hay[p] for p in van), 0.9, (k, hay))

    def test_sin_la_voz_no_hay_snare_2(self):
        r = ritmo.analizar(self.bat, self.bat)
        self.assertEqual(r["snares2"], [])

    def test_una_voz_que_no_sigue_el_ritmo_no_es_un_golpe(self):
        rng, voz = np.random.default_rng(5), np.zeros(len(self.bat))
        x = np.arange(int(0.12 * ritmo.SR)) / ritmo.SR
        for t in np.sort(rng.random(40)) * (len(voz) / ritmo.SR - 1):
            a = int(t * ritmo.SR)
            voz[a:a + len(x)] += np.sin(2 * np.pi * 600 * x) * np.exp(-x / 0.05)
        self.assertLess(len(ritmo.analizar(self.bat + voz, self.bat, voz)["snares2"]), 5)

    def test_un_tema_con_una_parte_mas_baja_no_pierde_el_bombo(self):
        medio = len(self.bat) // 2
        baja = np.r_[self.bat[:medio], self.bat[medio:] * 0.3]
        k = np.array([t for t, _ in ritmo.analizar(baja, baja)["kicks"]])
        self.assertGreater((k > medio / ritmo.SR + 7).sum(), 0.9 * sum(t > medio / ritmo.SR + 7 for t, _ in self.r["kicks"]))


class Snare2(unittest.TestCase):
    CON = {**CANCION, "ritmo": {**R, "snares2": [[t + 0.4, 1.0] for t, _ in R["snares"]]}}

    def test_tiene_su_luz_en_el_show_nuevo(self):
        for estilo in ("concierto", "fluido", "minimo", "fiesta"):
            armado = {"armado": {"estilo": estilo, "semilla": 1, "energia": "normal"}}
            c = Compositor({**self.CON, **armado}, CAPA)
            solo = Compositor({**self.CON, **armado, "partes_nuevo": {"9": {"encendida": False}}}, CAPA)
            t = next(t for t, _ in c.golpes["snare2"] if 60 < t < 75)
            self.assertGreater(max(np.abs(c.render(x) - solo.render(x)).max() for x in np.arange(t, t + 0.2, 0.02)), 0.2, estilo)

    def test_se_corrige_a_mano(self):
        t = self.CON["ritmo"]["snares2"][5][0]
        m = Musica({**self.CON, "golpes": {"snares2": {"agregados": [[50.0, 1]], "borrados": [t]}}}, CAPA)
        k = [h[0] for h in m.partitura.hits["snares2"]]
        self.assertIn(50.0, k)
        self.assertNotIn(t, k)

    def test_el_clasico_no_cambia(self):
        mano = {"golpes": {"snares2": {"agregados": [[60.1, 1]], "borrados": [3.0]}}}
        a, b = ScoreRenderer(CANCION, CAPA), ScoreRenderer({**self.CON, **mano}, CAPA)
        self.assertEqual((b.hits["snares2"], b.perdidas), ([], {}))
        for t in np.arange(55, 65, 0.1):
            np.testing.assert_array_equal(a.render(t), b.render(t))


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
