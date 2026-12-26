"""Las recetas: qué prende cada efecto, cuándo y cuánto se nota en la pared."""
import itertools
import unittest

import numpy as np
import apoyo  # noqa: F401

from showled import salida
from showled.config import DEFAULT_CONFIG
from showled.efectos import DE_FABRICA, GRUPOS, PIEZAS, Momento, limpiar_receta, pintar
from showled.layout import Layout

CAPA = Layout(DEFAULT_CONFIG["devices"])
TODO = np.ones(CAPA.n, dtype=bool)
T = 0.4
ROJO, AZUL = np.array((1., 0, 0)), np.array((0, 0, 1.))


def momento(desde=0.1, falta=9.0, golpe=True, env=0.6, n=0, **op):
    pulso = op.pop("pulso", desde / T)
    return Momento(t=op.pop("t", desde), desde=desde, falta=falta, periodo=T, pulso=pulso, n=n, golpe=golpe, env=env,
                   senal=op.pop("senal", lambda nombre: env), **op)


def alfa(id, m, L=CAPA, zona=None, **op):
    return pintar(DE_FABRICA[id]["receta"], L, np.ones(L.n, bool) if zona is None else zona, m, ROJO, AZUL, **op)[0]


def pelicula(id, L=CAPA, zona=None, **op):
    """Un efecto a lo largo de 8 pulsos: los de golpe, un golpe cada 2 pulsos; los demás, sostenidos."""
    golpe = DE_FABRICA[id]["grupo"] == "golpes"
    out = []
    for k in range(128):
        t = k / 128 * 8 * T
        desde = t % (2 * T) if golpe else t
        env = 0.5 + 0.5 * np.sin(k / 5)
        out.append(alfa(id, momento(desde, 2 * T - desde if golpe else 8 * T - t, golpe, env, n=int(t // (2 * T)), pulso=t / T, t=t, largo=8 * T), L, zona, **op))
    return np.array(out)


class Fabrica(unittest.TestCase):
    def test_son_26_validos_y_agrupados(self):
        self.assertEqual(len(DE_FABRICA), 26)
        self.assertEqual({e["grupo"] for e in DE_FABRICA.values()}, set(GRUPOS))
        for id, e in DE_FABRICA.items():
            self.assertEqual(limpiar_receta(e["receta"]), e["receta"], id)
            self.assertRegex(id, r"^[a-z_]+$")

    def test_prenden_en_su_lugar_y_nada_afuera(self):
        for id in set(DE_FABRICA) - {"apagon"}:
            for zona in (CAPA.dev == 0, CAPA.dev == 1, TODO):
                f = pelicula(id, zona=zona)
                self.assertGreater(f[:, zona].max(), 0.25, id)
                self.assertEqual(f[:, ~zona].max() if (~zona).any() else 0, 0, id)
                self.assertTrue(np.isfinite(f).all() and f.min() >= 0 and f.max() <= 1, id)

    def test_todos_distintos(self):
        fs = {id: pelicula(id) for id in DE_FABRICA}
        for a, b in itertools.combinations(fs, 2):
            self.assertGreater(np.abs(fs[a] - fs[b]).mean(), 0.02, (a, b))

    def test_se_notan_en_la_pared(self):
        """Con la luz ya difuminada, tiene que haber zonas claras y oscuras a la vez."""
        K = salida.pared(CAPA, 7)
        for id, e in DE_FABRICA.items():
            if e["grupo"] == "fondos" or id in ("estallido", "apagon"):
                continue
            w = pelicula(id) @ K.T
            luz = [(x.max() - x.min()) for f in w for x in (f[CAPA.dev == 0], f[CAPA.dev == 1]) if x.max() > 0.2]
            self.assertGreaterEqual(np.mean(luz), 0.35, id)

    def test_no_prenden_toda_la_tv_todo_el_tiempo(self):
        for id in set(DE_FABRICA) - {"apagon"}:
            self.assertLessEqual(pelicula(id)[:, CAPA.dev == 0].mean(), 0.6, id)

    def test_tamanos(self):
        for id in ("martillazo", "respiracion", "cometa"):
            s, n, f = (pelicula(id, tamano=x).mean() for x in ("suave", "normal", "fuerte"))
            self.assertTrue(s < n < f, (id, s, n, f))


class Tiempo(unittest.TestCase):
    def test_un_golpe_termina(self):
        for id, e in DE_FABRICA.items():
            if e["grupo"] == "golpes":
                self.assertEqual(alfa(id, momento(desde=20 * T, falta=20 * T)).max(), 0, id)

    def test_el_martillazo_llega_justo_al_golpe(self):
        tv = CAPA.dev == 0
        altura = lambda falta: (lambda a: (a * CAPA.v[tv]).sum() / a.sum())(alfa("martillazo", momento(desde=9, falta=falta))[tv])
        lejos, cerca, encima = altura(0.45 * T), altura(0.2 * T), altura(0.01)
        self.assertTrue(lejos > cerca > encima, (lejos, cerca, encima))
        self.assertLess(encima, 0.3)
        self.assertEqual(alfa("martillazo", momento(desde=9, falta=4 * T)).max(), 0, "todavía no empezó a caer")
        self.assertGreater(alfa("martillazo", momento(desde=0.02, falta=9))[tv & (CAPA.v == 0)].max(), 0.5, "salpica abajo")

    def test_el_apagon_apaga_todo(self):
        self.assertEqual(alfa("apagon", momento(golpe=False, largo=0.2), tamano="suave").min(), 1)

    def test_sigue_al_sonido(self):
        for id in ("respiracion", "boca", "mordida"):
            chico, grande = (alfa(id, momento(golpe=False, env=e)).sum() for e in (0.1, 0.9))
            self.assertGreater(grande, 1.5 * chico, id)

    def test_la_cinta_va_con_la_nota(self):
        tv = CAPA.dev == 0
        donde = [(lambda a: (a * CAPA.u[tv]).sum() / a.sum())(alfa("cinta", momento(golpe=False, senal=lambda s, v=v: v))[tv]) for v in (0.1, 0.5, 0.9)]
        self.assertTrue(donde[0] < donde[1] < donde[2], donde)

    def test_sin_destellos(self):
        for id in DE_FABRICA:
            f = pelicula(id, estrobos=False)
            self.assertLessEqual(f.max(), 0.6 if id != "apagon" else 1, id)
        a, b = (alfa("temblor", momento(golpe=False, desde=x, t=x), estrobos=False) for x in (1.0, 1.05))
        self.assertLess(np.abs(a - b).max(), 0.2)


class Piezas(unittest.TestCase):
    def test_toda_combinacion_dibuja(self):
        for forma, desde, mov in itertools.product(PIEZAS["forma"], PIEZAS["desde"], PIEZAS["mov"]):
            for borde, curva in itertools.product(PIEZAS["borde"], PIEZAS["curva"]):
                r = limpiar_receta({"capas": [{"forma": forma, "desde": desde, "mov": mov, "borde": borde, "curva": curva, "estela": 0.5}]})
                for m in (momento(0.1), momento(0.3, golpe=False)):
                    a, rgb = pintar(r, CAPA, TODO, m, ROJO, AZUL)
                    self.assertTrue(np.isfinite(a).all() and a.min() >= 0 and a.max() <= 1, (forma, desde, mov, borde, curva))
                    self.assertEqual(rgb.shape, (CAPA.n, 3))

    def test_otras_tiras(self):
        for devices in ([{"leds": 10}], [{"leds": 5, "tipo": "linea"}], [{"leds": 4}, {"leds": 3, "tipo": "linea"}, {"leds": 60}]):
            L = Layout(devices)
            for id in DE_FABRICA:
                f = pelicula(id, L=L)
                self.assertTrue(np.isfinite(f).all(), id)
                self.assertGreater(f.max(), 0.1, (id, devices))

    def test_rechaza_lo_invalido(self):
        nan = float("nan")
        for mala in ({}, {"capas": []}, {"capas": [{}] * 5}, {"capas": [{"forma": "x"}]}, {"capas": [{"ancho": nan}]}, {"capas": [{"ancho": "1"}]},
                     {"capas": [{"mueve": {"ancho": {"con": "x", "cuanto": 1}}}]}, {"capas": [{"mueve": {"x": {"con": "wub", "cuanto": 1}}}]}, None, []):
            with self.assertRaises(ValueError, msg=mala):
                limpiar_receta(mala)
        self.assertEqual(limpiar_receta({"capas": [{"ancho": 99}]})["capas"][0]["ancho"], 1)


class Salida(unittest.TestCase):
    def test_consumo_como_lo_estima_wled(self):
        C = np.zeros((CAPA.n, 3)); C[CAPA.dev == 0] = 1
        self.assertAlmostEqual(salida.consumo(C, CAPA, gamma=2.0, brillos=[0.8, 0.8], ma=55)[0], 91 * 55 * 0.8)
        self.assertEqual(salida.consumo(C, CAPA, gamma=2.0, brillos=[0.8, 0.8], ma=55)[1], 0)

    def test_pared_difumina_mas_de_lejos(self):
        x = np.zeros(CAPA.n); x[20:30] = 1
        cerca, lejos = (salida.pared(CAPA, cm) @ x for cm in (4, 15))
        self.assertGreater(cerca.max(), lejos.max())


if __name__ == "__main__":
    unittest.main()
