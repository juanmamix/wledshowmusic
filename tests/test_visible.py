"""Lo que pasa el corte del espectrograma se ve; lo que queda abajo solo se oye."""
import unittest

import numpy as np
from apoyo import analisis

from showled import visible
from showled.compositor import Compositor
from showled.config import DEFAULT_CONFIG
from showled.director import ESTILOS
from showled.layout import Layout
from showled.musica import Musica

CAPA = Layout(DEFAULT_CONFIG["devices"])
CANCION = {**analisis(), "paleta": {"principal": "#8a2be2", "tipo": "acento"}}
TV_ABAJO = (CAPA.dev == 0) & (CAPA.v == 0)
CENTRO = 60.0  # adentro de un drop del tema sintético


def con(cancion=CANCION, **bandas):
    """La canción con lo visible puesto a mano: un número por banda (0 a 1), o una función del tiempo."""
    t = np.arange(int(cancion["duration"] * visible.FPS)) / visible.FPS
    curva = lambda x: [round(100 * float(v)) for v in (x(t) if callable(x) else np.full(len(t), x))]
    return {**cancion, "visible": {"fps": visible.FPS, **{b: curva(bandas.get(b, 0.0)) for b in (*visible.BANDAS, "cubre")}}}


def cuadros(cancion, t, **mas):
    c = Compositor(cancion, CAPA, **mas)
    return np.array([c.render(float(x)) for x in t])


def tono(hz, segundos, db=0.0):
    return 0.5 * 10 ** (db / 20) * np.sin(2 * np.pi * hz * np.arange(int(segundos * visible.SR)) / visible.SR).astype(np.float32)


class Medicion(unittest.TestCase):
    def banda(self, nombre, desde, hasta, m):
        return np.array(m[nombre][int(desde * visible.FPS):int(hasta * visible.FPS)])

    def test_lo_que_queda_20_db_abajo_no_se_ve(self):
        m = visible.medir(np.concatenate([tono(1000, 8), tono(1000, 4, db=-20), np.zeros(4 * visible.SR, np.float32)]))
        self.assertGreater(self.banda("medios", 1, 7, m).min(), 50)
        self.assertEqual(self.banda("medios", 9, 15, m).max(), 0)
        self.assertGreater(self.banda("cubre", 1, 7, m).min(), 0)

    def test_cada_sonido_en_su_banda(self):
        m = visible.medir(np.concatenate([tono(50, 4), tono(9000, 4, db=-25)]))  # el realce le devuelve unos 22 dB al agudo
        self.assertGreater(self.banda("sub", 1, 3, m).min(), 50)
        self.assertEqual(self.banda("aire", 1, 3, m).max(), 0)
        self.assertGreater(self.banda("aire", 5, 7, m).min(), 50)
        self.assertEqual(self.banda("sub", 5, 7, m).max(), 0)

    def test_de_a_pedazos_da_lo_mismo(self):
        y = np.random.default_rng(3).standard_normal(7 * visible.SR).astype(np.float32)
        np.testing.assert_allclose(visible.decibeles(y, trozo=2), visible.decibeles(y, trozo=60), atol=0.05)

    def test_canciones_raras(self):
        for y in (np.zeros(0, np.float32), np.zeros(100, np.float32), np.zeros(3 * visible.SR, np.float32)):
            m = visible.medir(y)
            self.assertEqual(max(max(m[b], default=0) for b in (*visible.BANDAS, "cubre")), 0)


class Golpes(unittest.TestCase):
    def test_el_que_no_pasa_el_corte_no_prende(self):
        entero = Musica(CANCION, CAPA).golpes
        m = Musica(con(bajos=lambda t: t > CENTRO, medios=1, agudos=1, aire=1), CAPA).golpes
        self.assertEqual([g for g in entero["bombo"] if g[0] > CENTRO + 0.1], [g for g in m["bombo"] if g[0] > CENTRO + 0.1])
        self.assertFalse([g for g in m["bombo"] if g[0] < CENTRO - 0.2])
        self.assertEqual(entero["redoble"], m["redoble"])

    def test_el_puesto_a_mano_queda(self):
        m = Musica(con({**CANCION, "golpes": {"kicks": {"agregados": [[30.0, 1.0]], "borrados": []}}}), CAPA)
        self.assertEqual([round(g[0], 2) for g in m.golpes["bombo"]], [30.0])


class Luces(unittest.TestCase):
    T = np.arange(CENTRO, CENTRO + 8, 0.05)

    def test_sin_nada_visible_en_un_momento_fuerte_queda_oscuro(self):
        for estilo in ESTILOS:
            f = cuadros({**con(cubre=0.1), "armado": {"estilo": estilo, "semilla": 1, "energia": "normal"}}, self.T)
            self.assertLess(f.max(), 0.02, estilo)

    def test_la_melodia_sigue_a_lo_visible(self):
        late = lambda t: (t % 1 < 0.5) * 1.0
        f = cuadros(con(medios=late, cubre=0.1), self.T).max(axis=2).mean(axis=1)
        suena = (self.T % 1 > 0.1) & (self.T % 1 < 0.5)
        calla = self.T % 1 > 0.8
        self.assertGreater(f[suena].mean(), 5 * f[calla].mean())

    def test_un_sonido_puesto_a_mano_se_ve_igual(self):
        c = con({**CANCION, "sonidos": [{"desde": CENTRO, "hasta": CENTRO + 4, "parte": 5}]}, cubre=0.1)
        self.assertGreater(cuadros(c, np.arange(CENTRO + 0.5, CENTRO + 3.5, 0.1)).max(), 0.2)

    def test_el_subgrave_tiene_su_luz_abajo_en_la_tv(self):
        f = cuadros(con(sub=lambda t: (t % 1 < 0.5) * 1.0, cubre=0.1), self.T).max(axis=2)
        suena = (self.T % 1 > 0.1) & (self.T % 1 < 0.5)
        self.assertGreater(f[suena][:, TV_ABAJO].mean(), 0.3)
        self.assertLess(f[self.T % 1 > 0.9][:, TV_ABAJO].mean(), 0.1)
        self.assertLess(f[:, ~TV_ABAJO].max(), 0.05)

    def test_el_subgrave_no_tapa_al_bombo(self):
        c = Compositor(con(sub=1, bajos=1, cubre=0.1), CAPA)
        luz = lambda t: (c.render(t)[CAPA.dev == 0].max(axis=1) ** 2).mean()
        golpes = [g[0] for g in c.golpes["bombo"] if CENTRO < g[0] < CENTRO + 20]
        sube = [max(luz(t + x) for x in (0.01, 0.05, 0.09)) / luz(t - 0.02) for t in golpes]
        self.assertGreater(np.median(sube), 5)

    def test_lo_que_apaga_el_corte_no_se_compensa_con_mas_luz(self):
        """Si no, una calma con poco a la vista terminaría igual de clara."""
        todo = {b: 1 for b in visible.BANDAS}
        np.testing.assert_allclose(Compositor(con(**{**todo, "medios": 0.1}, cubre=0.1), CAPA).maestro, Compositor(con(**todo, cubre=0.1), CAPA).maestro)

    def test_sin_medir_queda_como_estaba(self):
        c = Compositor(CANCION, CAPA)
        self.assertFalse({"velas", "sub"} & {p["id"] for p in c.pistas})


class Velas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = np.arange(CENTRO, CENTRO + 20, 0.05)
        cls.f = cuadros(con(), cls.t)
        cls.luz = cls.f.max(axis=2)

    def test_tenue_y_en_todas_partes(self):
        self.assertLess(self.luz.max(), 0.35)
        self.assertGreater(self.luz.min(), 0.05)

    def test_se_mueve_lento_y_cada_vela_a_su_ritmo(self):
        self.assertLess(np.abs(np.diff(self.luz, axis=0)).max(), 0.01, "de un cuadro al otro no se nota")
        self.assertGreater(np.ptp(self.luz, axis=0).min(), 0.03, "pero se mueve")
        self.assertLess(self.luz.mean(axis=1).std(), 0.3 * self.luz.std(), "no laten todas juntas")

    def test_con_el_color_del_tema(self):
        color = self.f.sum(axis=(0, 1))
        principal = Compositor(CANCION, CAPA).color("principal")
        np.testing.assert_allclose(color / color.max(), principal / principal.max(), atol=0.02)

    def test_entran_y_salen_de_a_poco_y_no_estan_en_los_momentos_fuertes(self):
        f = cuadros(con(cubre=lambda t: (t > CENTRO + 10) * 0.12), self.t).max(axis=2).mean(axis=1)
        self.assertGreater(f[:100].min(), 0.1)
        self.assertLess(f[-100:].max(), 0.01)
        self.assertLess(np.abs(np.diff(f)).max(), 0.01)

    def test_un_silencio_corto_no_las_prende(self):
        c = Compositor(con(cubre=lambda t: np.where(np.abs(t - CENTRO - 10) < 0.4, 0, 0.12)), CAPA)
        self.assertLess(max(c.render(float(t)).max() for t in self.t), 0.02)

    def test_sin_estado(self):
        c, orden = Compositor(con(), CAPA), np.random.default_rng(1).permutation(len(self.t))[:60]
        np.testing.assert_array_equal([c.render(float(self.t[i])) for i in orden], self.f[orden])


if __name__ == "__main__":
    unittest.main()
