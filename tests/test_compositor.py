"""El motor nuevo: capas, lugar para los acentos, drop, destellos y corriente."""
import copy
import time
import unittest

import numpy as np
from apoyo import analisis

from showled import efectos, show
from showled.compositor import Compositor
from showled.config import DEFAULT_CONFIG
from showled.layout import Layout
from showled.score import PARTS
from showled.senales import Senales

CAPA = Layout(DEFAULT_CONFIG["devices"])
CANCION = {**analisis(), "paleta": {"principal": "#8a2be2", "tipo": "acento"}}


def cuadros(c, t):
    return np.array([c.render(float(x)) for x in t])


def solo(i, **mas):
    return {str(k): ({**mas} if k == i else {"encendida": False}) for k in range(len(PARTS))}


class Senal(unittest.TestCase):
    def test_rango_y_suavidad(self):
        s = Senales(CANCION)
        for n in efectos.SENALES:
            if n != "propio":
                v = [s.valor(n, t) for t in np.arange(-1, CANCION["duration"] + 1, 0.37)]
                self.assertTrue(0 <= min(v) and max(v) <= 1, n)
        t = np.arange(50, 70, 0.02)
        salto = lambda **k: max(abs(np.diff([s.valor("wub", x, **k) for x in t])))
        self.assertLess(salto(sube=0.05, baja=0.4), salto())


class Motor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = Compositor(CANCION, CAPA)
        cls.t = np.arange(0.01, CANCION["duration"], 0.05)
        cls.f = cuadros(cls.c, cls.t)

    def test_sin_estado(self):
        t = np.random.default_rng(1).permutation(len(self.t))[:200]
        np.testing.assert_array_equal(cuadros(self.c, self.t[t]), self.f[t])
        self.assertEqual(self.c.render(-1).max(), 0)
        self.assertEqual(self.c.render(CANCION["duration"] + 1).max(), 0)
        self.assertTrue(np.isfinite(self.f).all() and self.f.min() >= 0 and self.f.max() <= 1)

    def test_el_drop_es_lo_mas_luminoso(self):
        luz = {}
        for s in CANCION["sections"]:
            if s["end"] - s["start"] > 4:
                luz.setdefault(s["type"], []).append(self.f[(self.t >= s["start"]) & (self.t < s["end"])].max(2).mean())
        luz = {k: np.mean(v) for k, v in luz.items()}
        self.assertEqual(max(luz, key=luz.get), "drop", luz)

    def test_hasta_tres_destellos_grandes_por_segundo(self):
        t = np.arange(0.01, CANCION["duration"], 0.02)
        f = cuadros(self.c, t).max(2)
        for d in (0, 1):
            m = (f[:, CAPA.dev == d] > 0.4).mean(1) > 0.8
            ini = t[np.flatnonzero(m & ~np.r_[False, m[:-1]])]
            self.assertLessEqual(max([sum((ini >= a) & (ini < a + 1)) for a in ini] or [0]), 3)

    def test_oscuro_y_estallido_al_entrar_al_drop(self):
        s = self.c.partitura.song["sections"]
        drop = next(b["start"] for a, b in zip(s, s[1:]) if b["type"] == "drop" and a["type"] == "subida")
        self.assertEqual(self.c.render(drop - 0.05).max(), 0)
        self.assertGreater(self.c.render(drop + 0.35).max(1).mean(), 0.6)

    def test_rapido(self):
        t = time.perf_counter()
        cuadros(self.c, self.t[:400])
        self.assertLess((time.perf_counter() - t) / 400, 0.005)


class Capas(unittest.TestCase):
    def test_el_acento_hace_lugar(self):
        """Justo en el redoble, el protagonista baja; un rato después vuelve."""
        c = Compositor({**CANCION, "partes_nuevo": {"1": {"donde": "monitor"}}}, CAPA)
        g = next(h[0] for h in c.golpes["redoble"] if 58 < h[0] < 75 and not any(abs(k[0] - h[0]) < 0.35 for k in c.golpes["bombo"]))
        self.assertLess(c.lugar(g + 0.01), 0.5)
        self.assertGreater(c.lugar(g + 0.6) if not any(0 < h[0] - g < 0.7 for v in c.golpes.values() for h in v) else 1, 0.8)

    def test_lo_que_se_edita_se_ve(self):
        t = np.arange(55, 75, 0.09)
        sin = Compositor(CANCION, CAPA)
        base = cuadros(sin, t)
        for i in (0, 1, 3, 4):
            if i >= 3 and i not in {sin.suena_en(x)[0] for x in t}:
                continue
            for cambio in ({"encendida": False}, {"color": "#00ff00"}, {"efecto": "eco"}, {"intensidad": 0.2}, {"tamano": "suave"}):
                f = cuadros(Compositor({**CANCION, "partes_nuevo": {str(i): cambio}}, CAPA), t)
                self.assertGreater(np.abs(f - base).max(), 0.05, (i, cambio))

    def test_solo(self):
        c = Compositor(CANCION, CAPA)
        t = np.arange(55, 75, 0.09)
        f = np.array([c.render_solo(float(x), 0) for x in t])
        self.assertGreater(f.max(), 0.3)
        apagado = Compositor({**CANCION, "partes_nuevo": {"0": {"encendida": False}}}, CAPA)
        np.testing.assert_allclose(np.array([apagado.render_solo(float(x), 0) for x in t]), f)

    def test_sonidos_de_un_instante_no_cortan(self):
        """Un sonido de medio pulso en el medio de otro no se ve; si lo puso Juan a mano, sí."""
        c = Compositor(CANCION, CAPA)
        largos = [b - a for a, b, parte in c.tramos if parte >= 0]
        self.assertGreaterEqual(min(largos), 0.9 * c.periodo)
        s = c.partitura.slots
        i = next(i for i in range(200, len(s)) if s[i] > 55)
        mano = {"desde": s[i], "hasta": s[i + 1], "parte": 8}
        c = Compositor({**CANCION, "sonidos": [mano]}, CAPA)
        self.assertEqual(c.suena_en((s[i] + s[i + 1]) / 2)[0], 8)

    def test_corriente(self):
        limites = [{"ma": 300, "factor": 0.8}, None]
        c = Compositor(CANCION, CAPA, limites=limites, gamma=2.0)
        t = np.arange(50, 90, 0.05)
        from showled.salida import consumo
        f = cuadros(c, t)
        self.assertLessEqual(max(consumo(x, CAPA, gamma=2.0, brillos=[0.8, 0])[0] for x in f), 300.5)
        np.testing.assert_array_equal(f[:, CAPA.dev == 1], cuadros(Compositor(CANCION, CAPA), t)[:, CAPA.dev == 1])

    def test_sin_destellos(self):
        """Para alguien fotosensible: nada pasa del 60 % y ninguna pantalla se prende casi entera de golpe."""
        f = cuadros(Compositor(CANCION, CAPA, strobes=False), np.arange(0, CANCION["duration"], 0.025)).max(2)
        self.assertLessEqual(f.max(), 0.6)
        for d in (0, 1):
            llena = (f[:, CAPA.dev == d] > 0.4).mean(1) > 0.8
            self.assertEqual(int((llena[1:] & ~llena[:-1]).sum()), 0)

    def test_canciones_raras(self):
        a = CANCION
        nada = {**a, "kicks": [], "snares": [], "hats": [], "voices": {**a["voices"], "highs": [], "labels": [-1] * len(a["voices"]["labels"])}}
        corta = {**a, "sections": [{"start": 0.0, "end": 1.0, "type": "subida", "group": 0, "level": .5}, {"start": 1.0, "end": 1.3, "type": "drop", "group": 0, "level": .5},
                                   {"start": 1.3, "end": a["duration"], "type": "final", "group": 0, "level": .5}]}
        for c in (nada, corta, {**a, "paleta": None}, {**a, "partes_nuevo": {"3": {"efecto": "borrado"}}}):
            f = cuadros(Compositor(c, CAPA), np.arange(0, a["duration"], 0.7))
            self.assertTrue(np.isfinite(f).all())
            self.assertGreater(f.max(), 0.02)
        for devices in ([{"leds": 10}], [{"leds": 5, "tipo": "linea"}]):
            self.assertTrue(np.isfinite(cuadros(Compositor(a, Layout(devices)), np.arange(50, 70, 0.3))).all())

    def test_lo_dibujado_en_un_momento_reemplaza_todo(self):
        fig = [{"para": "MOMENTO", "efecto": "fijo", "desde": 60, "hasta": 62, "tiras": [{"#00ff00": "0-9"}, {}]}]
        f = Compositor({**CANCION, "figuras": fig}, CAPA).render(61)
        self.assertEqual((f[:10, 1].min(), f[10:].max()), (1, 0))


class Formato(unittest.TestCase):
    def test_basico_es_valido_y_no_se_toca_lo_guardado(self):
        antes = copy.deepcopy(CANCION)
        c = Compositor(CANCION, CAPA)
        self.assertEqual(show.limpiar(c.show, CANCION["duration"]), c.show)
        self.assertEqual(CANCION, antes)

    def test_rechaza_lo_invalido(self):
        b = {"id": "x", "desde": 1, "hasta": 2, "efecto": "cometa", "cuando": {"una": True}}
        pista = lambda *bs: {"pistas": [{"id": "p", "nombre": "P", "papel": "base", "bloques": list(bs)}]}
        self.assertEqual(len(show.limpiar(pista(b), 100)["pistas"][0]["bloques"]), 1)
        for mal in ({**b, "hasta": 1}, {**b, "cuando": {"golpe": "x"}}, {**b, "cuando": {}}, {**b, "donde": "techo"}, {**b, "color": "rojo"}, {**b, "desde": float("nan")}):
            with self.assertRaises(ValueError, msg=mal):
                show.limpiar(pista(mal), 100)


if __name__ == "__main__":
    unittest.main()
