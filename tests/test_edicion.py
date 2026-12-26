import json
import shutil
import tempfile
import unittest
from pathlib import Path

from apoyo import analisis

from showled import analysis, notas
from showled.edicion import VACIA, limpiar
from showled.proyectos import Proyectos

ID = "b" * 16
NOTA = {"id": "n1", "desde": 10, "hasta": 12.5, "parte": 3, "texto": "sube como cohete", "mostrar": True,
        "dibujo": {"efecto": "crece", "tiras": [{"#ff0000": "0-4,9"}, {}]}}


class Limpiar(unittest.TestCase):
    def test_vacia_y_completa(self):
        self.assertEqual(limpiar({}, 100), VACIA)
        e = {"secciones": [{"start": 0, "type": "intro"}, {"start": 50, "type": "drop"}], "compas": 1, "medio_tiempo": False,
             "paleta": {"principal": "#8a2be2", "tipo": "acento"},
             "partes": {"0": {"encendida": False, "color": "#ff0000", "intensidad": 1.5, "figura": "giro", "donde": "las dos"}},
             "notas": [NOTA]}
        self.assertEqual(limpiar(json.loads(json.dumps(limpiar(e, 100))), 100), limpiar(e, 100))
        self.assertEqual(limpiar(e, 100)["secciones"][1], {"start": 50.0, "type": "drop"})

    def test_rechaza_lo_invalido(self):
        nan = float("nan")
        malas = [{"secciones": []}, {"secciones": [{"start": nan, "type": "drop"}]}, {"compas": 4}, {"compas": "x"},
                 {"paleta": {"principal": "violeta", "tipo": "acento"}}, {"paleta": {"principal": "#8a2be2", "tipo": "x"}},
                 {"partes": {"10": {}}}, {"partes": {"0": {"figura": "x"}}}, {"partes": {"0": {"donde": "techo"}}},
                 {"partes": {"0": {"color": "red"}}}, {"partes": {"0": {"intensidad": nan}}}, {"partes": []},
                 {"notas": [{**NOTA, "hasta": 9}]}, {"notas": [{**NOTA, "parte": 10}]}, {"notas": ["x"]},
                 {"notas": [{**NOTA, "dibujo": {"efecto": "x", "tiras": []}}]},
                 {"notas": [{**NOTA, "dibujo": {"efecto": "fijo", "tiras": [{"#ff0000": "a-b"}]}}]}, [], None]
        for m in malas:
            with self.assertRaises(ValueError, msg=m):
                limpiar(m, 100)

    def test_acota(self):
        e = limpiar({"partes": {"0": {"intensidad": 9}}, "notas": [{**NOTA, "hasta": 999, "texto": "x" * 9000}]}, 100)
        self.assertEqual(e["partes"]["0"]["intensidad"], 1.5)
        self.assertEqual((e["notas"][0]["hasta"], len(e["notas"][0]["texto"])), (100, 2000))


class Guardar(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.d = self.tmp / "p" / "Tema"
        self.d.mkdir(parents=True)
        self.a = {**analisis(), "version": analysis.VERSION}
        (self.d / "analisis.json").write_text(json.dumps(self.a), encoding="utf-8")
        self.p = Proyectos(self.tmp / "p", self.tmp / "cache")
        self.escribir()

    def escribir(self, **mas):
        """Un proyecto como los dejaba la etapa 1."""
        datos = {"version": 1, "id": ID, "nombre": "Tema", "cancion": "cancion.wav", "huella": "x", "origen": None,
                 "stems": False, "creado": 1, "editado": None, "duracion": self.a["duration"],
                 "reparto": {"0": 3, "1": 4, "2": 5, "3": 6}, "reparto_de": [self.a["version"], self.a["stems"]], **mas}
        (self.d / "proyecto.json").write_text(json.dumps(datos), encoding="utf-8")

    def test_proyecto_de_la_etapa_1(self):
        self.escribir(secciones=[{"start": 0.0, "end": 30, "type": "intro", "group": 0, "level": 0.5},
                                 {"start": 30, "end": self.a["duration"], "type": "drop", "group": 0, "level": 0.5}])
        c = self.p.cargar(ID)
        self.assertEqual([s["type"] for s in c["sections"]], ["intro", "drop"])
        self.assertEqual([s["type"] for s in c["edicion"]["secciones"]], ["intro", "drop"])
        self.assertIsNone(c.get("paleta"))

    def test_guardar_y_reabrir(self):
        e = limpiar({"compas": 2, "medio_tiempo": True, "paleta": {"principal": "#8a2be2", "tipo": "unico"},
                     "partes": {"3": {"figura": "giro"}}, "notas": [NOTA]}, self.a["duration"])
        self.p.guardar_edicion(ID, e)
        c = Proyectos(self.tmp / "p", self.tmp / "cache").cargar(ID)
        self.assertEqual(c["edicion"], e)
        self.assertEqual((c["compas"], c["medio_tiempo"], c["partes"]["3"]["figura"]), (2, True, "giro"))
        self.assertEqual(c["figuras"], [{"para": "MOMENTO", "desde": 10, "hasta": 12.5, **NOTA["dibujo"]}])
        self.assertEqual(c["reparto"], {"0": 3, "1": 4, "2": 5, "3": 6})
        self.assertTrue(self.p.listar()[0]["editado"])
        self.p.guardar_edicion(ID, {**e, "notas": [{**NOTA, "mostrar": False}]})
        self.assertEqual(self.p.cargar(ID)["figuras"], [])

    def test_lo_invalido_no_toca_lo_guardado(self):
        antes = (self.d / "proyecto.json").read_bytes()
        with self.assertRaises(ValueError):
            self.p.guardar_edicion(ID, {"compas": 7})
        self.assertEqual((self.d / "proyecto.json").read_bytes(), antes)

    def test_cargar_no_comparte_el_analisis(self):
        self.p.cargar(ID)["sections"][0]["type"] = "roto"
        self.assertNotEqual(self.p.cargar(ID)["sections"][0]["type"], "roto")

    def test_notas_para_claude(self):
        self.p.guardar_edicion(ID, {"notas": [NOTA, {**NOTA, "id": "n2", "parte": None, "dibujo": None, "texto": ""}]})
        texto = notas.informe(self.p)
        for algo in ("Tema", "0:10.0", "0:12.5", "sube como cohete", "SONIDO A", "crece", "Detectó"):
            self.assertIn(algo, texto)


if __name__ == "__main__":
    unittest.main()
