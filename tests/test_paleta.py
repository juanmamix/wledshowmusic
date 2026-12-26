import colorsys
import unittest

import apoyo  # noqa: F401
from showled.score import PARTS
from showled.paleta import TIPOS, colores, principal_para, sugerir


def tono(c):
    h, s, _ = colorsys.rgb_to_hsv(*c)
    return h * 360, s


def familia(c):
    h, s = tono(c)
    if s < 0.2:
        return "blanco"
    return next(n for n, hasta in (("rojo", 14), ("naranja", 40), ("amarillo", 68), ("verde", 165), ("celeste", 200),
                                   ("azul", 250), ("violeta", 292), ("rosa", 338), ("rojo", 361)) if h <= hasta)


class Paleta(unittest.TestCase):
    def test_el_ejemplo_de_juan(self):
        """Violeta: blanco, azul y algún rojo; ni verde ni amarillo."""
        fam = {familia(c) for c in colores("#8a2be2", "acento")["partes"]}
        self.assertLessEqual({"violeta", "blanco", "azul", "rojo"}, fam)
        for t in TIPOS:
            fam = {familia(c) for c in colores("#8a2be2", t)["partes"]}
            self.assertFalse(fam & {"verde", "amarillo", "naranja"}, (t, fam))

    def test_verde_y_amarillo_solo_si_el_principal_es_de_esa_zona(self):
        for h in range(0, 360, 5):
            hexa = "#" + "".join(f"{round(255 * v):02x}" for v in colorsys.hsv_to_rgb(h / 360, 0.9, 0.9))
            for t in TIPOS:
                fam = {familia(c) for c in colores(hexa, t)["partes"]}
                if not 40 <= h <= 170:
                    self.assertFalse(fam & {"verde", "amarillo"}, (h, t, fam))

    def test_siempre_ocho_colores_validos(self):
        for c in ("#000000", "#ffffff", "#808080", "#ff0000", "#00ff00", "#0a0a0b"):
            for t in TIPOS:
                p = colores(c, t)
                self.assertEqual(len(p["partes"]), len(PARTS))
                for rgb in [*p["partes"], p["fondo"]]:
                    self.assertTrue(all(0 <= v <= 1 for v in rgb))
                self.assertTrue(all(max(rgb) > 0.4 for rgb in p["partes"]), (c, t))

    def test_el_principal_manda(self):
        for t in TIPOS:
            self.assertAlmostEqual(tono(colores("#3366ff", t)["partes"][3])[0], tono((0.2, 0.4, 1))[0], delta=1)

    def test_sugerencias(self):
        s = sugerir("#8a2be2")
        self.assertEqual([x["tipo"] for x in s], ["acento", "unico", "contraste"])
        self.assertRegex(s[0]["partes"][0], r"^#[0-9a-f]{6}$")
        for malo in ("", "violeta", "#12", None, "#gggggg"):
            with self.assertRaises(ValueError):
                sugerir(malo)

    def test_principal_para_un_tema_nuevo(self):
        self.assertRegex(principal_para([3, 3, 5, 1], [1, 1, 0.1, 0.1]), r"^#[0-9a-f]{6}$")
        self.assertEqual(principal_para([], []), principal_para([], []))


if __name__ == "__main__":
    unittest.main()
