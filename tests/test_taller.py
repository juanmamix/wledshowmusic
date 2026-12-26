"""El taller: efectos propios guardados, probados sobre un sonido y usados en cualquier canción."""
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from apoyo import analisis
from test_efectos import CAPA, TODO, momento, pelicula  # noqa: F401
import test_servidor

from showled.compositor import Compositor
from showled.efectos import DE_FABRICA, NUMEROS, PIEZAS, limpiar_receta, pintar
from showled.motor import TALLER
from showled.propios import Propios
from showled.score import PARTS
from showled.prueba import Prueba, pedazos

RECETA = {"capas": [{"forma": "horizontal", "mov": "crece", "ancho": 0.6, "apaga": True}]}
TODA = {"capas": [{"forma": "espejo", "mov": "quieto", "ancho": 1, "pulsos": 0.5, "borde": "neto"}]}


class Carpeta(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.p = Propios(self.d / ".efectos")

    def test_guardar_cambiar_y_borrar(self):
        self.assertEqual(self.p.todos(), {})
        a = self.p.guardar(None, " Mi golpe ", "golpes", RECETA)
        b = self.p.guardar(None, "Otro", "melodia", RECETA)
        self.assertEqual([e["nombre"] for e in self.p.todos().values()], ["Mi golpe", "Otro"])
        self.assertEqual(self.p.todos()[a]["receta"], limpiar_receta(RECETA))
        self.assertEqual(self.p.guardar(a, "Con otro nombre", "wubs", TODA), a)
        self.assertEqual(list(self.p.todos()), [a, b])  # no cambia de lugar
        self.p.borrar(a)
        self.assertEqual(list(Propios(self.d / ".efectos").todos()), [b])
        self.assertTrue((self.d / ".efectos" / ".papelera" / f"{a}.json").exists())
        for mal in (a, "explosion", "../x"):
            with self.assertRaises(FileNotFoundError):
                self.p.guardar(mal, "x", "golpes", RECETA)
            with self.assertRaises(FileNotFoundError):
                self.p.borrar(mal)

    def test_lo_invalido_no_entra(self):
        for nombre, grupo, receta in ((" ", "golpes", RECETA), (None, "golpes", RECETA), ("x", "otros", RECETA), ("x", "golpes", {"capas": []}), ("x", "golpes", None)):
            with self.assertRaises(ValueError):
                self.p.guardar(None, nombre, grupo, receta)

    def test_espera_si_windows_tiene_tomado_el_archivo(self):
        a, veces, de_veras = self.p.guardar(None, "x", "golpes", RECETA), [], Path.replace

        def tomado(ruta, destino):
            veces.append(1)
            if len(veces) < 3:
                raise PermissionError
            return de_veras(ruta, destino)
        with mock.patch.object(Path, "replace", tomado):
            self.p.guardar(a, "y", "golpes", RECETA)
        self.assertEqual((self.p.todos()[a]["nombre"], len(veces)), ("y", 3))

    def test_un_archivo_roto_no_arrastra_a_los_demas(self):
        a = self.p.guardar(None, "Bueno", "golpes", RECETA)
        dentro = self.d / ".efectos"
        (dentro / "mio_00000001.json").write_text("{", encoding="utf-8")
        (dentro / "mio_00000002.json").write_text(json.dumps({"version": 9, "nombre": "Del futuro"}), encoding="utf-8")
        (dentro / "mio_00000003.json").write_text(json.dumps({"version": 1, "nombre": "x", "grupo": "golpes", "receta": {"capas": 3}, "creado": 1}), encoding="utf-8")
        self.assertEqual(list(self.p.todos()), [a])
        self.assertTrue((dentro / "mio_00000002.json").exists())


class Piezas(unittest.TestCase):
    def test_dibujo(self):
        r = limpiar_receta({"capas": [{"forma": "espejo", "mov": "quieto", "ancho": 1, "borde": "neto", "lados": "dibujo", "dibujo": ["0-9,20", ""]}]})
        a = pintar(r, CAPA, TODO, momento(golpe=False), (1, 0, 0), (0, 0, 1))[0]
        self.assertEqual(np.flatnonzero(a > 0.1).tolist(), [*range(10), 20])
        largo = limpiar_receta({"capas": [{"lados": "dibujo", "dibujo": ["80-900", "0-3", "1"]}]})  # de una tira más larga, o que ya no está
        pintar(largo, CAPA, TODO, momento(), (1, 0, 0), (0, 0, 1))
        for mal in (["x"], "0-3", [3], ["1;2"]):
            with self.assertRaises(ValueError):
                limpiar_receta({"capas": [{"dibujo": mal}]})

    def test_todas_las_piezas_dibujan(self):
        """Cualquier combinación que se pueda armar en la página da un cuadro sano."""
        azar = np.random.default_rng(3)
        for _ in range(400):
            capa = {k: str(azar.choice(list(v))) for k, v in PIEZAS.items()} | {k: float(azar.uniform(a, b)) for k, (a, b, _) in NUMEROS.items()}
            capa |= {k: bool(azar.integers(2)) for k in ("llega", "alterna", "apaga", "apura")} | {"dibujo": ["0-30", "5"]}
            capa["mueve"] = {"ancho": {"con": "wub", "cuanto": float(azar.uniform(-1, 1)), "suave": 0.5}}
            m = momento(float(azar.uniform(0, 3)), golpe=bool(azar.integers(2)), senal=lambda *a: 0.5, n=3)
            a, rgb = pintar(limpiar_receta({"capas": [capa]}), CAPA, TODO, m, (1, 0, 0), (0, 0, 1), estrobos=bool(azar.integers(2)))
            self.assertTrue(np.isfinite(a).all() and np.isfinite(rgb).all() and a.min() >= 0 and a.max() <= 1, capa)


class EnElShow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cancion = {**analisis(), "show": "nuevo"}
        cls.c = Compositor(cls.cancion, CAPA, nivelar=False)

    def test_sin_efectos_propios_da_lo_mismo(self):
        a, b = Compositor(self.cancion, CAPA), Compositor({**self.cancion, "efectos_propios": {"mio_1": {"nombre": "x", "grupo": "golpes", "receta": limpiar_receta(TODA)}}}, CAPA)
        for t in np.arange(1, self.cancion["duration"], 2.3):
            np.testing.assert_array_equal(a.render(t), b.render(t))

    def test_se_usa_y_si_falta_queda_el_automatico(self):
        mio = {"mio_1": {"nombre": "x", "grupo": "golpes", "receta": limpiar_receta(TODA)}}
        con = {**self.cancion, "partes_nuevo": {"0": {"efecto": "mio_1"}}}
        a, b, c = (Compositor(x, CAPA, nivelar=False) for x in ({**con, "efectos_propios": mio}, con, self.cancion))
        self.assertEqual((a.partes[0]["efecto"], b.partes[0]["efecto"]), ("mio_1", c.partes[0]["efecto"]))
        t = a.golpes["bombo"][8][0] + 0.03
        self.assertGreater(np.abs(a.render_solo(t, 0) - b.render_solo(t, 0)).max(), 0.2)
        np.testing.assert_array_equal(b.render(t), c.render(t))

    def test_prueba_repite_donde_suena(self):
        for parte in (0, 1, 3):
            p = Prueba(self.c, {"receta": RECETA, "parte": parte})
            self.assertTrue(3.5 <= p.hasta - p.desde <= 9, (p.desde, p.hasta))
            luz = [p.render(t).max() for t in np.arange(p.desde, p.hasta, 0.05)]
            self.assertGreater(max(luz), 0.3, parte)
            np.testing.assert_array_equal(p.render(p.desde + 0.4), p.render(p.hasta + 0.4))  # la vuelta no se corta
            otro = Prueba(self.c, {"receta": RECETA, "parte": parte, "lugar": 1})
            self.assertTrue(p.datos()["lugares"] == 1 or otro.desde != p.desde)
        self.assertTrue(pedazos(self.c, None))

    def test_avisa_lo_que_no_se_nota_y_lo_que_encandila(self):
        parejo = Prueba(self.c, {"receta": TODA, "parte": 0, "donde": "las dos", "tamano": "fuerte"}).medir()
        self.assertGreater(parejo["destellos"], 0)
        self.assertIn(parejo["nota"], ("poco", "apenas"))
        bueno = Prueba(self.c, {"receta": DE_FABRICA["chasquido"]["receta"], "parte": 0, "donde": "las dos"}).medir()
        self.assertEqual((bueno["nota"], bueno["destellos"]), ("bien", 0))
        nada = Prueba(self.c, {"receta": {"capas": [{"fuerza": 0}]}, "parte": 0}).medir()
        self.assertEqual((nada["nota"], nada["destellos"]), ("nada", 0))

    def test_pedidos_invalidos(self):
        for mal in ({"parte": 99}, {"parte": "0"}, {"parte": True}, {"donde": "el techo"}, {"tamano": "enorme"}, {"lugar": "x"}, {"receta": {}}):
            with self.assertRaises(ValueError):
                Prueba(self.c, {"receta": RECETA, "parte": 0, **mal})


class Servidor(test_servidor.Servidor):
    async def test_ida_y_vuelta(self):
        await self.abrir()
        motor, id = self.app["motor"], self.id
        nuevo = (await self.pedir("POST", "/api/efectos", json={"nombre": "Mío", "grupo": "golpes", "receta": RECETA}))["id"]
        self.assertTrue((await self.pedir("GET", "/api/state"))["efectos"]["lista"][nuevo]["propio"])
        pedido = {"clave": "abc-1", "song": id, "parte": 0, "receta": RECETA}
        r = await self.pedir("POST", "/api/prueba", json=pedido)
        self.assertLess(r["desde"], r["hasta"])
        self.assertEqual(len(r["sonidos"]), len(PARTS))
        self.assertIsInstance(motor.dibujo(TALLER + "abc-1"), Prueba)
        await self.pedir("POST", f"/api/efectos/{nuevo}/usar", json={"song": id, "parte": 0, "donde": "las dos", "tamano": "fuerte"})
        c = await self.pedir("GET", f"/api/songs/{id}")
        self.assertEqual(c["edicion"]["partes_nuevo"]["0"], {"efecto": nuevo, "donde": "las dos", "tamano": "fuerte"})
        c["edicion"]["show"] = "nuevo"
        c = await self.pedir("POST", f"/api/songs/{id}", json={"edicion": c["edicion"]})
        self.assertEqual(c["pistas"][0]["efecto"], nuevo)
        e = (await self.pedir("GET", "/api/efectos"))["lista"]
        self.assertEqual(e[nuevo]["usos"], [{"id": id, "title": "Mi tema", "partes": [0], "bloques": 0}])
        self.assertEqual((e["explosion"]["propio"], e["explosion"]["usos"]), (False, []))
        antes = motor.dibujo(id)
        await self.pedir("POST", f"/api/efectos/{nuevo}", json={"nombre": "Mío", "grupo": "golpes", "receta": TODA})
        self.assertIsNot(motor.dibujo(id), antes)  # la canción abierta ya usa lo nuevo
        await self.pedir("POST", f"/api/efectos/{nuevo}/borrar", json={})
        self.assertNotEqual((await self.pedir("GET", f"/api/songs/{id}"))["pistas"][0]["efecto"], nuevo)

    async def test_lo_que_no_corresponde(self):
        await self.abrir()
        bien = {"nombre": "x", "grupo": "golpes", "receta": RECETA}
        await self.pedir("POST", "/api/efectos/explosion", 400, json=bien)  # los de fábrica no se pisan
        await self.pedir("POST", "/api/efectos/explosion/borrar", 400, json={})
        await self.pedir("POST", "/api/efectos", 400, json={**bien, "receta": {"capas": [{"forma": "x"}]}})
        await self.pedir("POST", "/api/prueba", 400, json={"clave": "../x", "song": self.id, "receta": RECETA})
        await self.pedir("POST", "/api/prueba", 400, json={"clave": "a", "song": "f" * 16, "receta": RECETA})
        await self.pedir("POST", "/api/efectos/mio_00000000/usar", 400, json={"song": self.id, "parte": 0, "donde": "las dos", "tamano": "normal"})
        await self.pedir("POST", "/api/efectos/explosion/usar", 400, json={"song": self.id, "parte": 12, "donde": "las dos", "tamano": "normal"})

    async def test_se_ve_en_la_pagina_y_sigue_al_cambiar_las_tiras(self):
        await self.abrir()
        motor = self.app["motor"]
        r = await self.pedir("POST", "/api/prueba", json={"clave": "w1", "song": self.id, "parte": 0, "receta": TODA, "tamano": "fuerte"})
        ws = await self.c.ws_connect("/ws")
        antes = motor.dibujo(TALLER + "w1")
        config = (await self.pedir("GET", "/api/state"))["config"]
        config["devices"][0]["leds"] = 40
        config["devices"][0]["lados"] = None
        await self.pedir("POST", "/api/config", json=config)
        self.assertIsNot(motor.dibujo(TALLER + "w1"), antes)
        self.assertEqual(motor.dibujo(TALLER + "w1").render(r["desde"]).shape, (40, 3))
        await ws.send_json({"song": TALLER + "w1", "t": r["desde"], "playing": True, "rate": 1})
        hasta, vistos = time.perf_counter() + 2, []
        while time.perf_counter() < hasta:
            m = await ws.receive()
            if isinstance(m.data, bytes):
                vistos.append(max(m.data))
        self.assertGreater(len(vistos), 30)
        self.assertGreater(max(vistos), 60)
        await ws.close()


for heredada in [n for n in dir(test_servidor.Servidor) if n.startswith("test_")]:
    setattr(Servidor, heredada, None)  # acá van solo las del taller

if __name__ == "__main__":
    unittest.main()
