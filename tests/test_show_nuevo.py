"""El show nuevo de punta a punta: se elige por proyecto, se edita aparte y el clásico no se entera."""
import copy
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import numpy as np
from apoyo import analisis

from showled import wled
from showled.compositor import Compositor
from showled.config import clean_config
from showled.edicion import VACIA, limpiar
from showled.motor import Motor
from showled.score import ScoreRenderer
from showled.server import make_app, pistas

ID = "a" * 16
TV = {"ip": "127.0.0.1:9"}


class Falsos:
    def __init__(self, **mas):
        self.cancion = {**analisis(), "id": ID, "title": "x", **mas}

    def cargar(self, id):
        return self.cancion


def motor(**mas):
    m = Motor(Falsos(**mas), Path(tempfile.mkdtemp()) / "config.json")
    m.poner_config({"devices": [{"nombre": "TV", "ip": "127.0.0.1:9", "leds": 91, "puerto_ddp": 9},
                                {"nombre": "Monitor", "ip": "", "leds": 47, "puerto_ddp": 9, "orden": 1}]})
    m.preparar(ID)
    return m


class Edicion(unittest.TestCase):
    def test_de_entrada_es_el_clasico(self):
        self.assertEqual((VACIA["show"], VACIA["partes_nuevo"]), ("clasico", {}))
        self.assertEqual(limpiar({}, 100), VACIA)

    def test_guarda_lo_editado_de_cada_uno_aparte(self):
        e = {"show": "nuevo", "partes": {"0": {"figura": "giro"}},
             "partes_nuevo": {"0": {"efecto": "eco", "donde": "monitor", "tamano": "fuerte", "intensidad": 9, "color": "#FF0000"}, "2": {"encendida": True}, "1": {}}}
        x = limpiar(e, 100)
        self.assertEqual(x["partes_nuevo"], {"0": {"efecto": "eco", "donde": "monitor", "tamano": "fuerte", "intensidad": 1.5, "color": "#ff0000"}, "2": {"encendida": True}})
        self.assertEqual(x["partes"], {"0": {"figura": "giro"}})
        self.assertEqual(limpiar(json.loads(json.dumps(x)), 100), x)

    def test_rechaza(self):
        for mal in ({"show": "x"}, {"partes_nuevo": {"10": {}}}, {"partes_nuevo": {"0": {"tamano": "x"}}}, {"partes_nuevo": {"0": {"efecto": "../x"}}},
                    {"partes_nuevo": []}, {"partes_nuevo": {"0": {"donde": "techo"}}}, {"partes_nuevo": {"0": {"encendida": "si"}}}):
            with self.assertRaises(ValueError, msg=mal):
                limpiar(mal, 100)


class Elegir(unittest.TestCase):
    def test_cada_show_con_su_motor(self):
        self.assertIsInstance(motor().dibujo(ID), ScoreRenderer)
        self.assertIsInstance(motor(show="nuevo").dibujo(ID), Compositor)

    def test_editar_el_nuevo_no_cambia_el_clasico(self):
        a, b = motor().dibujo(ID), motor(partes_nuevo={"0": {"encendida": False}}).dibujo(ID)
        for t in np.arange(30, 80, 1.3):
            np.testing.assert_array_equal(a.render(t), b.render(t))

    def test_pistas_para_la_pagina(self):
        p = pistas(motor(show="nuevo", partes_nuevo={"0": {"efecto": "eco"}}).dibujo(ID))
        self.assertEqual((p[0]["efecto"], p[0]["tamano"], p[0]["donde"], p[2]["encendida"]), ("eco", "normal", "tv", True))
        self.assertTrue(p[0]["golpes"] and any(x.get("tramos") for x in p))
        json.dumps(p)
        self.assertIn("figura", pistas(motor().dibujo(ID))[0])

    def test_armar_no_frena_las_luces(self):
        """Mientras se arma un show, el hilo que dibuja tiene que poder tomar el candado."""
        m, adentro, libre = motor(show="nuevo"), threading.Event(), []
        armar = m._armar

        def lento(*a):
            tomado = threading.Thread(target=lambda: libre.append(m.candado.acquire(timeout=1) and (m.candado.release() or True)))
            tomado.start(); tomado.join(); adentro.set()
            return armar(*a)

        with mock.patch.object(m, "_armar", lento):
            m.preparar(ID)
            m.poner_config(m.config)
        self.assertTrue(adentro.is_set())
        self.assertEqual(libre, [True, True])

    def test_el_nivelado_se_reusa_y_no_depende_del_orden(self):
        c = {**analisis(), "id": ID}
        L = motor().layout
        a = Compositor({**c, "partes_nuevo": {"0": {"encendida": False}}}, L).maestro
        self.assertEqual(a, Compositor(c, L).maestro)
        otro = copy.deepcopy(c)
        otro["sections"][2]["type"] = "drop"
        self.assertNotEqual(Compositor(otro, L).maestro, a)


class Limites(unittest.TestCase):
    def test_se_aplican_sin_rearmar_y_se_van(self):
        m = motor(show="nuevo")
        d = m.dibujo(ID)
        m.poner_topes([{**TV, "tope_ma": 800, "ma_led": 55, "brillo": 120}, {"ip": "", "ok": False}])
        self.assertIs(m.dibujo(ID), d)
        self.assertEqual(d.limites[1], None)
        self.assertEqual(d.limites[0]["ma"], 680)
        self.assertAlmostEqual(d.limites[0]["factor"], 0.8 * 120 / 255)
        m.poner_topes([{**TV, "ok": False}])  # un instante sin contestar no puede cambiar el brillo del show
        self.assertEqual(d.limites[0]["ma"], 680)
        m.poner_topes([{**TV, "tope_ma": 0, "ma_led": 55, "brillo": 120}])
        self.assertEqual(d.limites, [None, None])
        m.poner_topes([{**TV, "tope_ma": 800, "ma_led": 255, "brillo": 120}])
        self.assertEqual(d.limites, [None, None])

    def test_cambia_con_el_brillo_de_la_app(self):
        m = motor(show="nuevo")
        m.poner_topes([{**TV, "tope_ma": 800, "ma_led": 55, "brillo": 255}])
        m.poner_config({**m.config, "brillo": 0.5})
        self.assertAlmostEqual(m.dibujo(ID).limites[0]["factor"], 0.5)

    def test_lee_los_topes_sin_escribir_nada(self):
        pedidos = []

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                pedidos.append((self.command, self.path))
                cuerpo = json.dumps({"wifi": {"sleep": True}, "hw": {"led": {"maxpwr": 800, "ins": [{"ledma": 55}]}}, "if": {"live": {"maxbri": False}}}).encode()
                self.send_response(200); self.end_headers(); self.wfile.write(cuerpo)

            def log_message(self, *a):
                pass

        s = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        a = wled.ajustes(f"127.0.0.1:{s.server_port}")
        self.assertEqual(a, {"ahorro": True, "tope_ma": 800, "ma_led": 55, "brillo_maximo": False})
        self.assertEqual(pedidos, [("GET", "/json/cfg")])


class Config(unittest.TestCase):
    def test_distancia_a_la_pared(self):
        self.assertEqual([clean_config({"pared_cm": x})["pared_cm"] for x in (None, 1, 9, 99, "x")], [7, 3, 9, 20, 7])


class Servidor(unittest.IsolatedAsyncioTestCase):
    async def test_estado_trae_los_efectos(self):
        from aiohttp.test_utils import TestClient, TestServer
        c = TestClient(TestServer(make_app(Path(tempfile.mkdtemp()))))
        await c.start_server()
        self.addAsyncCleanup(c.close)
        e = await (await c.get("/api/state")).json()
        self.assertEqual(len(e["efectos"]["lista"]), 28)
        self.assertEqual(e["efectos"]["lista"]["cometa"], {"nombre": "Cometa", "grupo": "melodia", "propio": False})
        self.assertEqual(set(e["efectos"]["tamanos"]), {"suave", "normal", "fuerte"})


if __name__ == "__main__":
    unittest.main()
