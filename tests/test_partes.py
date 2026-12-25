"""Lo que se puede editar de cada sonido, visto en los cuadros que dibuja el motor."""
import unittest

import numpy as np
from apoyo import analisis, tiempos

from showled.config import DEFAULT_CONFIG
from showled.layout import Layout
from showled.score import DE_FABRICA, DONDE, FIGURAS, ScoreRenderer

CAPA = Layout(DEFAULT_CONFIG["devices"])
CANCION = analisis()
T = np.arange(50, 75, 0.043)


def cuadros(partes=None, t=T, **op):
    strobes = op.pop("strobes", True)
    r = ScoreRenderer({**CANCION, "partes": partes or {}, **op}, CAPA, strobes=strobes)
    return np.array([r.render(float(x)) for x in t])


def solo(parte, **cambios):
    """Todo apagado menos una parte."""
    return {str(i): ({**cambios} if i == parte else {"encendida": False}) for i in range(8)}


class Partes(unittest.TestCase):
    def test_poner_lo_de_fabrica_no_cambia_nada(self):
        partes = {str(i): {"figura": f, "donde": d, "intensidad": 1.0, "encendida": True, "color": None}
                  for i, (f, d) in enumerate(DE_FABRICA)}
        t = tiempos(CANCION)
        np.testing.assert_allclose(cuadros(partes, t), cuadros(None, t), atol=1e-12)

    def test_apagar_color_e_intensidad(self):
        base = cuadros()
        for i in range(8):
            r = ScoreRenderer(CANCION, CAPA)
            suena = {0: "kicks", 1: "snares", 2: "hats", 7: "highs"}
            if i in suena and not [h for h in r.hits[suena[i]] if T[0] < h[0] < T[-1]]:
                continue
            if i not in suena and i not in {r.voice(float(x))[0] for x in T}:
                continue
            self.assertGreater(np.abs(cuadros({str(i): {"encendida": False}}) - base).max(), 0.05, i)
            self.assertGreater(np.abs(cuadros({str(i): {"color": "#00ff00" if i != 3 else "#ff0000"}}) - base).max(), 0.05, i)
        bajo = cuadros(solo(0, intensidad=0.4))[:, CAPA.dev == 0].max()
        self.assertLess(bajo, cuadros(solo(0))[:, CAPA.dev == 0].max())

    def test_toda_figura_en_todo_lugar(self):
        negro = cuadros(solo(99))
        for parte in (0, 3, 7):
            for figura in FIGURAS:
                for donde in DONDE:
                    luz = np.abs(cuadros(solo(parte, figura=figura, donde=donde)) - negro).max(axis=(0, 2))
                    tv, mon = luz[CAPA.dev == 0].max(), luz[CAPA.dev == 1].max()
                    caso = (parte, figura, donde)
                    self.assertEqual((tv > 0.2, mon > 0.2), (donde != "monitor", donde != "tv"), caso)
                    self.assertTrue(donde == "las dos" or min(tv, mon) < 0.35, caso)

    def test_destellos_apagados_se_respetan(self):
        for parte in (0, 1, 2, 7):
            f = cuadros(solo(parte, figura="todo", donde="las dos", color="#ffffff"), strobes=False, sections=[
                {"start": 0.0, "end": CANCION["duration"], "type": "estrofa", "group": 0, "level": 0.5}])
            self.assertLessEqual(f.max(), 0.7, parte)  # 0,6 más lo que deja ver del fondo

    def test_un_dibujo_que_parpadea_queda_fijo_sin_destellos(self):
        fig = [{"para": "MOMENTO", "efecto": "parpadea", "desde": 50, "hasta": 75, "tiras": [{"#ffffff": "0-90"}, {}]}]
        t = np.arange(55, 58, 0.03)
        self.assertEqual(cuadros(t=t, figuras=fig)[:, 0].min(), 0)
        self.assertGreater(cuadros(t=t, figuras=fig, strobes=False)[:, 0].min(), 0.5)

    def test_dibujo_hecho_con_mas_leds(self):
        """Si cambia la cantidad de LEDs, lo que sobra del dibujo se ignora."""
        fig = [{"para": "MOMENTO", "efecto": "fijo", "desde": 50, "hasta": 75, "tiras": [{"#ffffff": "80-300"}, {"#ff0000": "400"}]}]
        f = cuadros(t=np.arange(57, 58, 0.1), figuras=fig)  # lejos del destello con que entra el drop
        self.assertEqual((f[:, :80].max(), f[:, 91:].max()), (0, 0))
        self.assertGreater(f[:, 80:91].min(), 0.9)

    def test_paleta_tine_todo(self):
        f = cuadros(paleta={"principal": "#ff0000", "tipo": "unico"}, t=tiempos(CANCION))
        self.assertLess((f[..., 2] - f[..., 0]).max(), 0.01, "con un solo color rojo nada puede ser más azul que rojo")
        g = cuadros({"3": {"color": "#0000ff"}}, paleta={"principal": "#ff0000", "tipo": "unico"}, t=tiempos(CANCION))
        self.assertGreater((g[..., 2] - g[..., 0]).max(), 0.5)

    def test_compas_y_medio_tiempo(self):
        normal, corrido = ScoreRenderer(CANCION, CAPA), ScoreRenderer({**CANCION, "compas": 2}, CAPA)
        enteros = lambda r, k: {round(h[0], 3) for h in r.hits[k] if 60 < h[0] < 75}
        self.assertTrue(normal.halftime)
        self.assertNotEqual(enteros(normal, "kicks"), enteros(corrido, "kicks"))
        sin = ScoreRenderer({**CANCION, "medio_tiempo": False}, CAPA)
        self.assertFalse(sin.halftime)
        self.assertEqual(sin.part_of, normal.part_of)
        # correr el 1 y volver deja todo igual
        self.assertEqual(ScoreRenderer({**CANCION, "compas": 0}, CAPA).hits, normal.hits)


if __name__ == "__main__":
    unittest.main()
