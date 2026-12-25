"""Golpes y sonidos corregidos a mano, y dibujo propio de cada sonido."""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from apoyo import analisis, tiempos

from showled import analysis
from showled.config import DEFAULT_CONFIG
from showled.edicion import limpiar
from showled.layout import Layout
from showled.proyectos import Proyectos
from showled.score import ScoreRenderer
from showled.server import pistas

CAPA = Layout(DEFAULT_CONFIG["devices"])
CANCION = analisis()
CLASES = {"kicks": 0, "snares": 1, "hats": 2, "highs": 7}


def r(**op):
    strobes = op.pop("strobes", True)
    return ScoreRenderer({**CANCION, **op}, CAPA, strobes=strobes)


class Golpes(unittest.TestCase):
    def test_agregar_borrar_y_mover(self):
        antes = copy.deepcopy(CANCION)
        for clase in CLASES:
            base = r().hits[clase]
            viejo = base[len(base) // 2][0]
            nuevo = next(t for t in np.arange(20, 70, 0.011) if min(abs(h[0] - t) for h in base) > 0.1)
            x = r(golpes={clase: {"agregados": [[nuevo, 0.8]], "borrados": [round(viejo, 3)]}})
            esperado = sorted([h[0] for h in base if h[0] != viejo] + [nuevo])
            self.assertEqual([h[0] for h in x.hits[clase]], esperado, clase)
            self.assertEqual(x.hit_times[clase], esperado)
            self.assertEqual(x.perdidas, {})
            for otra in set(CLASES) - {clase}:
                self.assertEqual(x.hits[otra], r().hits[otra])
        self.assertEqual(CANCION, antes, "no debe tocar el análisis, que se comparte")

    def test_un_golpe_agregado_se_ve(self):
        t = next(t for t in np.arange(20, 70, 0.011) if min(abs(h[0] - t) for h in r().hits["kicks"]) > 0.5)
        x = r(golpes={"kicks": {"agregados": [[t, 1.0]], "borrados": []}})
        self.assertGreater(np.abs(x.render(t + 0.01) - r().render(t + 0.01))[CAPA.dev == 0].max(), 0.4)

    def test_lo_que_no_se_encuentra_se_cuenta(self):
        golpes = {"kicks": {"agregados": [], "borrados": [0.001]}}
        x = r(golpes=golpes)
        self.assertEqual((x.hits["kicks"], x.perdidas), (r().hits["kicks"], {"kicks": 1}))

    def test_sobreviven_a_cambiar_la_grilla(self):
        t = r().hits["hats"][10][0]
        g = {"hats": {"agregados": [[33.333, 1.0]], "borrados": [t]}}
        for otro in ({"medio_tiempo": False}, {"compas": 2}, {"sections": [{**CANCION["sections"][0], "end": CANCION["duration"]}]}):
            tiempos_ = r(golpes=g, **otro).hit_times["hats"]
            self.assertIn(33.333, tiempos_)
            self.assertNotIn(t, tiempos_)


class Sonidos(unittest.TestCase):
    def test_reasignar_un_tramo(self):
        base = r()
        a, b = base.slots[100], base.slots[108]
        x = r(sonidos=[{"desde": a, "hasta": b, "parte": 6}])
        self.assertEqual([x.voice(s + 0.05)[0] for s in base.slots[100:108]], [6] * 8)
        for j in [*range(80, 100), *range(108, 130)]:
            self.assertEqual(x.voice(base.slots[j] + 0.05)[0], base.voice(base.slots[j] + 0.05)[0])
        tramos = pistas(x)[6]["tramos"]
        self.assertTrue(any(i <= a and f >= b for i, f in tramos))

    def test_solo_fondo_y_gana_el_ultimo(self):
        s = r().slots
        x = r(sonidos=[{"desde": s[100], "hasta": s[110], "parte": 3}, {"desde": s[104], "hasta": s[106], "parte": None}])
        self.assertEqual([x.voice(t + 0.05)[0] for t in s[102:108]], [3, 3, -1, -1, 3, 3])

    def test_sin_correcciones_no_cambia_nada(self):
        t = tiempos(CANCION)
        a, b = r(), r(golpes={}, sonidos=[])
        np.testing.assert_array_equal([a.render(x) for x in t], [b.render(x) for x in t])


class DibujoPropio(unittest.TestCase):
    DIBUJO = {"efecto": "fijo", "tiras": [{"#00ff00": "40-45"}, {}]}

    def test_reemplaza_la_figura_en_cada_golpe(self):
        x = r(partes={"0": {"figura": "dibujo", "dibujo": self.DIBUJO}})
        base = r(partes={"0": {"encendida": False}})
        t = [h[0] + 0.01 for h in x.hits["kicks"] if h[1] > 0.6 and 55 < h[0] < 75]
        cambio = np.abs(np.array([x.render(i) - base.render(i) for i in t])).max(axis=(0, 2))
        self.assertGreater(cambio[40:46].min(), 0.3)
        self.assertLess(np.delete(cambio, range(40, 46)).max(), 1e-9)

    def test_sin_dibujo_queda_la_de_fabrica(self):
        t = tiempos(CANCION)
        a, b = r(), r(partes={"0": {"figura": "dibujo"}})
        np.testing.assert_array_equal([a.render(x) for x in t], [b.render(x) for x in t])

    def test_destellos_apagados(self):
        todo = {"efecto": "fijo", "tiras": [{"#ffffff": "0-90"}, {"#ffffff": "0-46"}]}
        partes = {str(i): ({"figura": "dibujo", "dibujo": todo} if i == 1 else {"encendida": False}) for i in range(8)}
        x = r(partes=partes, strobes=False, sections=[{**CANCION["sections"][0], "end": CANCION["duration"], "type": "estrofa"}])
        self.assertLessEqual(max(x.render(h[0] + 0.005).max() for h in x.hits["snares"][:60]), 0.7)


class Guardado(unittest.TestCase):
    def test_validacion(self):
        nan = float("nan")
        malas = [{"golpes": {"bombo": {}}}, {"golpes": {"kicks": {"agregados": [[nan, 1]]}}}, {"golpes": {"kicks": {"borrados": ["x"]}}},
                 {"golpes": {"kicks": {"agregados": [5]}}}, {"golpes": []}, {"sonidos": [{"desde": 5, "hasta": 4, "parte": 3}]},
                 {"sonidos": [{"desde": 1, "hasta": 4, "parte": 0}]}, {"sonidos": [{"desde": 1, "hasta": 4}]},
                 {"reparto_manual": {"0": 3, "1": 3}}, {"reparto_manual": {"x": 3}}, {"reparto_manual": {"0": 7}},
                 {"partes": {"0": {"dibujo": {"efecto": "x", "tiras": []}}}}]
        for m in malas:
            with self.assertRaises(ValueError, msg=m):
                limpiar(m, 100)
        bien = {"golpes": {"kicks": {"agregados": [[1, 0.5]], "borrados": [2]}, "hats": {"agregados": [], "borrados": []}},
                "sonidos": [{"desde": 1, "hasta": 2, "parte": None}], "reparto_manual": {"0": 4, "1": 3}}
        e = limpiar(bien, 100)
        self.assertEqual((list(e["golpes"]), e["sonidos"], e["reparto_manual"]), (["kicks"], bien["sonidos"], {"0": 4, "1": 3}))
        self.assertEqual(limpiar(json.loads(json.dumps(e)), 100), e)

    def test_guardar_reabrir_y_reanalizar(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        d = tmp / "p" / "Tema"
        d.mkdir(parents=True)
        a = {**CANCION, "version": analysis.VERSION}
        (d / "analisis.json").write_text(json.dumps(a), encoding="utf-8")
        reparto = {str(k): v for k, v in r().part_of.items()}
        datos = {"version": 1, "id": "c" * 16, "nombre": "Tema", "cancion": "c.wav", "huella": "x", "origen": None, "stems": False,
                 "creado": 1, "editado": None, "duracion": a["duration"], "reparto": reparto, "reparto_de": [a["version"], a["stems"]]}
        (d / "proyecto.json").write_text(json.dumps(datos), encoding="utf-8")
        p = Proyectos(tmp / "p", tmp / "cache")
        self.assertEqual(p.repartir("c" * 16), reparto)
        k = list(reparto)
        otro = {**reparto, k[0]: reparto[k[1]], k[1]: reparto[k[0]]}
        e = {"reparto_manual": otro, "golpes": {"kicks": {"agregados": [[1.0, 1.0]], "borrados": []}}}
        p.guardar_edicion("c" * 16, e)
        c = p.cargar("c" * 16)
        self.assertEqual((c["reparto"], c["golpes"]["kicks"]["agregados"]), (otro, [[1.0, 1.0]]))
        # el análisis se rehízo: las etiquetas viejas ya no significan lo mismo
        viejo = json.loads((d / "proyecto.json").read_text(encoding="utf-8"))
        (d / "proyecto.json").write_text(json.dumps({**viejo, "reparto_de": [0, False]}), encoding="utf-8")
        c = p.cargar("c" * 16)
        self.assertEqual((c["reparto"], c["edicion"]["reparto_manual"]), (reparto, None))
        self.assertEqual(c["golpes"]["kicks"]["agregados"], [[1.0, 1.0]])


if __name__ == "__main__":
    unittest.main()
