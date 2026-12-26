import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from apoyo import FIGURAS, REFERENCIA, analisis, tema_corto, tiempos

from showled import importar, ritmo, stems, visible
from showled.config import DEFAULT_CONFIG
from showled.layout import Layout
from showled.proyectos import Proyectos, nombre_de_carpeta
from showled.score import ScoreRenderer


class Nombres(unittest.TestCase):
    def test_nombres_que_windows_no_admite(self):
        casos = {'AC/DC: "Live"?': "AC-DC- -Live--", "CON": "CON_", "com1.x": "com1.x_", "...": "Canción",
                 "": "Canción", "  hola. ": "hola", ".oculto": "oculto", "a\tb\nc": "a-b-c", "ñandú 🎧": "ñandú 🎧"}
        for original, esperado in casos.items():
            self.assertEqual(nombre_de_carpeta(original), esperado, original)
        self.assertLessEqual(len(nombre_de_carpeta("x" * 300)), 80)


class Motor(unittest.TestCase):
    def test_sin_ediciones_dibuja_lo_mismo_que_antes(self):
        cancion, capa = analisis(), Layout(DEFAULT_CONFIG["devices"])
        antes = np.load(REFERENCIA / "cuadros.npz")
        for nombre, op in {"normal": {}, "suave": {"strobes": False}, "figuras": {"figures": FIGURAS}}.items():
            r = ScoreRenderer(cancion, capa, **op)
            ahora = np.array([r.render(float(t)) for t in tiempos(cancion)])
            np.testing.assert_allclose(ahora, antes[nombre], atol=1e-9, err_msg=nombre)


class ConProyectos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp())
        cls.tema = tema_corto(cls.base / "tema.wav")
        cls.modelo = Proyectos(cls.base / "modelo", cls.base / "cache")
        cls.modelo.crear(cls.tema, "Tema")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(dir=self.base)) / "proyectos"
        shutil.copytree(self.modelo.raiz, self.raiz)
        self.p = Proyectos(self.raiz, self.base / "cache")
        self.id = self.p.listar()[0]["id"]

    def visibles(self):
        return sorted(d.name for d in self.raiz.iterdir())

    def test_mide_lo_que_se_ve_una_sola_vez(self):
        with mock.patch.object(stems, "available", return_value=False):
            self.assertTrue(self.p.cargar(self.id)["falta_ritmo"])
            self.p.medir_ritmo(self.id)
            c = self.p.cargar(self.id)
            self.assertFalse(c["falta_ritmo"])
            self.assertAlmostEqual(len(c["visible"]["todo"]) / c["visible"]["fps"], c["duration"], delta=0.2)
            with mock.patch.object(visible, "VERSION", visible.VERSION + 1), mock.patch.object(ritmo, "analizar") as otra_vez:
                self.assertTrue(self.p.cargar(self.id)["falta_ritmo"])
                self.p.medir_ritmo(self.id)
                self.assertFalse(self.p.cargar(self.id)["falta_ritmo"])
                otra_vez.assert_not_called()  # el ritmo ya estaba medido: no se repite
        self.p.borrar(self.id)
        self.assertEqual([f.name for f in self.p.cache.glob("*-visible.json")], [])

    def test_crear_deja_todo_en_su_carpeta(self):
        d = self.raiz / "Tema"
        self.assertEqual(sorted(f.name for f in d.iterdir()), ["analisis.json", "cancion.wav", "proyecto.json"])
        self.assertEqual(self.visibles(), ["Tema"])
        c = self.p.cargar(self.id)
        self.assertEqual((c["id"], c["title"]), (self.id, "Tema"))
        self.assertTrue(c["reparto"])
        self.assertTrue(self.tema.exists(), "la canción original no se mueve")

    def test_nombre_repetido_y_nombre_raro(self):
        otro = self.p.crear(self.tema, "Tema")
        raro = self.p.crear(self.tema, 'AC/DC: "Live"?')
        self.assertEqual(self.visibles(), ["AC-DC- -Live--", "Tema", "Tema (2)"])
        self.assertEqual(self.p.cargar(raro)["title"], 'AC/DC: "Live"?')
        self.assertNotEqual(otro, self.id)

    def test_archivo_roto_no_deja_rastros(self):
        roto = self.base / "roto.mp3"
        roto.write_bytes(b"esto no es musica" * 100)
        with self.assertRaisesRegex(ValueError, "No pude leer el audio"):
            self.p.crear(roto, "Roto")
        corto = tema_corto(self.base / "corto.wav", 4)
        with self.assertRaisesRegex(ValueError, "10 segundos"):
            self.p.crear(corto, "Corto")
        with self.assertRaisesRegex(ValueError, "Formato"):
            self.p.crear(self.base / "x.txt", "Texto")
        self.assertEqual(self.visibles(), ["Tema"])

    def test_reanalizar_conserva_lo_corregido(self):
        self.p.guardar_edicion(self.id, {"secciones": [{"start": 0, "type": "intro"}, {"start": 9.5, "type": "drop"}]})
        antes = self.p.cargar(self.id)
        (self.raiz / "Tema" / "analisis.json").unlink()
        despues = Proyectos(self.raiz, self.base / "cache").cargar(self.id)
        self.assertEqual([(s["start"], s["type"]) for s in despues["sections"]], [(0.0, "intro"), (9.5, "drop")])
        self.assertEqual(despues["sections"][-1]["end"], despues["duration"])
        self.assertEqual(despues["reparto"], antes["reparto"])

    def test_secciones_invalidas(self):
        for malas in ([], [{"start": 0, "type": "nada"}], [{"start": 999, "type": "drop"}],
                      [{"start": float("nan"), "type": "drop"}]):
            with self.assertRaises(ValueError):
                self.p.guardar_edicion(self.id, {"secciones": malas})

    def test_renombrar_duplicar_borrar(self):
        self.p.renombrar(self.id, "Otro: nombre")
        self.assertEqual(self.visibles(), ["Otro- nombre"])
        self.p.renombrar(self.id, "OTRO: nombre")  # solo cambian mayúsculas
        self.assertEqual(self.visibles(), ["OTRO- nombre"])
        copia = self.p.duplicar(self.id)
        self.assertNotEqual(copia, self.id)
        self.assertEqual(self.p.cargar(copia)["title"], "OTRO: nombre (copia)")
        self.p.borrar(self.id)
        self.assertEqual([x["id"] for x in self.p.listar()], [copia])
        self.assertTrue((self.raiz / ".papelera" / "OTRO- nombre" / "cancion.wav").exists())

    def test_buscar_repetidas_y_carpeta_ilegible(self):
        self.assertEqual(self.p.buscar(archivo=self.tema)["id"], self.id)
        (self.raiz / "Rota").mkdir()
        (self.raiz / "Rota" / "proyecto.json").write_text("{", encoding="utf-8")
        self.assertEqual(len(self.p.listar()), 1)

    def test_id_invalido(self):
        for malo in ("../..", "", "0" * 16, "ZZ"):
            with self.assertRaises((ValueError, FileNotFoundError)):
                self.p.cargar(malo)

    def test_wav_se_genera_si_falta(self):
        w = self.p.wav(self.id)
        w.unlink()
        self.assertGreater(self.p.wav(self.id).stat().st_size, 24 * 44100 * 4 - 200000)

    def test_borrar_limpia_la_copia_de_audio_si_nadie_mas_la_usa(self):
        p = Proyectos(self.raiz, self.raiz.parent / "cache")
        w, copia = p.wav(self.id), p.duplicar(self.id)
        p.borrar(copia)
        self.assertTrue(w.exists())
        p.borrar(self.id)
        self.assertFalse(w.exists())

    def test_dos_pedidos_del_audio_a_la_vez(self):
        from concurrent.futures import ThreadPoolExecutor
        p = Proyectos(self.raiz, self.raiz.parent / "cache")

        def pedir(_):
            with open(p.wav(self.id), "rb") as f:
                return len(f.read())
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(len(set(pool.map(pedir, range(4)))), 1)

    def test_restos_de_altas_cortadas(self):
        import os
        viejo, nuevo = self.raiz / ".tmp-viejo", self.raiz / ".tmp-nuevo"
        for d in (viejo, nuevo):
            d.mkdir()
        os.utime(viejo, (0, 0))
        Proyectos(self.raiz, self.base / "cache")
        self.assertEqual((viejo.exists(), nuevo.exists()), (False, True))

    def test_importar_por_consola(self):
        with tempfile.TemporaryDirectory(dir=self.base) as t:
            importar.main([str(self.tema), "--nombre", "Desde consola", "--secciones", "0:intro 0:10:drop",
                           "--proyectos", t + "/p", "--datos", t + "/d"])
            p = Proyectos(Path(t) / "p", Path(t) / "d" / "cache")
            c = p.cargar(p.listar()[0]["id"])
            self.assertEqual(c["title"], "Desde consola")
            self.assertEqual([(s["start"], s["type"]) for s in c["sections"]], [(0.0, "intro"), (10.0, "drop")])
            json.dumps(c)


class Reparto(unittest.TestCase):
    def test_cambiar_secciones_no_baraja_los_sonidos(self):
        c, capa = analisis(), Layout(DEFAULT_CONFIG["devices"])
        original = ScoreRenderer(c, capa).part_of
        c["reparto"] = {str(k): v for k, v in original.items()}
        cambio_sin_guardar = False
        for tipo in ("calma", "drop", "intro"):
            for i in range(len(c["sections"])):
                s = {**c, "sections": [dict(x) for x in c["sections"]]}
                s["sections"][i]["type"] = tipo
                self.assertEqual(ScoreRenderer(s, capa).part_of, original)
                s.pop("reparto")
                cambio_sin_guardar |= ScoreRenderer(s, capa).part_of != original
        self.assertTrue(cambio_sin_guardar, "el caso de prueba tiene que barajar sin el reparto guardado")


if __name__ == "__main__":
    unittest.main()
