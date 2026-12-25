import json
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
from apoyo import analisis

import sim_wled
from showled.config import DEFAULT_CONFIG, clean_config
from showled.motor import Motor, Sesion


class ProyectosFalsos:
    def __init__(self):
        self.cancion = {**analisis(), "id": "a" * 16, "title": "x"}

    def cargar(self, id):
        if id != "a" * 16:
            raise FileNotFoundError(id)
        return self.cancion


ID = "a" * 16


class ConfigVieja(unittest.TestCase):
    def test_retardo_general_pasa_a_cada_tira(self):
        viejo = {"devices": [{"leds": 10}, {"leds": 20, "retardo_ms": 30}], "retardo_ms": -40}
        c = clean_config(viejo)
        self.assertEqual([d["retardo_ms"] for d in c["devices"]], [-40, 30])
        self.assertNotIn("retardo_ms", c)
        self.assertEqual(clean_config(c), c)

    def test_basura(self):
        c = clean_config({"devices": [{"leds": 10, "retardo_ms": 9999, "brillo": 7, "lados": [1, "x"]}],
                          "brillo": float("nan")})
        self.assertEqual((c["devices"][0]["retardo_ms"], c["devices"][0]["brillo"]), (500, 1.0))
        self.assertIsNone(c["devices"][0]["lados"])
        self.assertEqual(c["brillo"], 0.8)
        self.assertEqual(clean_config([])["devices"], DEFAULT_CONFIG["devices"])


class ConTiras(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.socks = sim_wled.abrir([0, 0])
        self.puertos = [s.getsockname()[1] for s in self.socks]
        self.motor = Motor(ProyectosFalsos(), Path(self.tmp.name) / "config.json")
        self.configurar()
        self.motor.preparar(ID)
        self.motor.iniciar()
        self.vistos, self.avisos = [], []
        self.s = self.sesion(self.vistos, self.avisos)

    def tearDown(self):
        self.motor.parar()
        for s in self.socks:
            s.close()
        self.tmp.cleanup()

    def sesion(self, vistos=None, avisos=None):
        s = Sesion((vistos if vistos is not None else []).append, (avisos if avisos is not None else []).append)
        self.motor.sumar_sesion(s)
        return s

    def configurar(self, *cambios, **general):
        c = json.loads(json.dumps({**DEFAULT_CONFIG, **general}))
        for i, d in enumerate(c["devices"]):
            d.update(ip="127.0.0.1", puerto_ddp=self.puertos[i])
            d.update(cambios[i] if i < len(cambios) else {})
        self.motor.poner_config(c)

    def leer(self, segundos):
        out = sim_wled.leer(self.socks, segundos)
        return [out[p] for p in self.puertos]

    def reproducir(self, t0, segundos, **extra):
        """Como la página: un mensaje de reloj cada 100 ms, mientras se leen las tiras."""
        import threading
        inicio = time.perf_counter()

        def reloj():
            while (d := time.perf_counter() - inicio) < segundos:
                self.motor.mensaje(self.s, {"t": t0 + d, "playing": True, "song": ID, **extra})
                time.sleep(0.1)
        h = threading.Thread(target=reloj)
        h.start()
        out = self.leer(segundos)
        h.join()
        return out

    def regular(self, cuadros, segundos):
        ms = np.diff([c[0] for c in cuadros]) * 1000
        self.assertTrue(37 <= len(cuadros) / segundos <= 41.5, len(cuadros) / segundos)
        self.assertLessEqual(np.percentile(ms, 95), 30)

    def test_cuadros_parejos(self):
        a, b = self.reproducir(60, 3)
        self.regular(a, 3)
        self.regular(b, 3)
        self.assertEqual((len(a[5][1]), len(b[5][1])), (273, 141))
        self.assertGreater(len(self.vistos), 100)

    def test_una_tira_inalcanzable_no_frena_a_la_otra(self):
        self.configurar({"ip": "no-existe.invalid"})
        a, b = self.reproducir(60, 2)
        self.assertEqual(a, [])
        self.regular(b, 2)

    def destellos(self, cuadros):
        """Momento en que arranca cada destello."""
        luz = [(t, max(d)) for t, d in cuadros]
        return [t for (_, x), (t, y) in zip(luz, luz[1:]) if y > 60 and x < 20]

    def test_retardo_por_tira(self):
        self.configurar({"retardo_ms": 0}, {"retardo_ms": 200})
        a, b = map(self.destellos, self.reproducir(0, 2.8, song="calibrar"))
        self.assertGreaterEqual(min(len(a), len(b)), 2)
        self.assertAlmostEqual(b[0] - a[0], 0.2, delta=0.03)
        self.configurar({"retardo_ms": 0}, {"retardo_ms": -200})
        a, b = map(self.destellos, self.reproducir(0, 2.8, song="calibrar"))
        self.assertAlmostEqual(b[0] - a[0], -0.2, delta=0.03)

    def test_guardar_ajustes_no_traba_las_luces(self):
        import threading
        base = json.loads(json.dumps(self.motor.config))

        def mover_el_control():
            for ms in range(0, 60, 5):
                self.motor.poner_config({**base, "devices": [{**d, "retardo_ms": ms} for d in base["devices"]]})
                time.sleep(0.1)
        hilos = [threading.Thread(target=mover_el_control) for _ in range(2)]
        for h in hilos:
            h.start()
        a, _ = self.reproducir(60, 2)
        for h in hilos:
            h.join()
        self.regular(a, 2)
        self.assertEqual(json.loads(self.motor.config_path.read_text("utf-8")), self.motor.config)

    def test_calibrar_una_sola(self):
        a, b = self.reproducir(0, 1.5, song="calibrar", solo=1)
        self.assertEqual(max(max(d) for _, d in a), 0)
        self.assertGreater(max(max(d) for _, d in b), 60)

    def test_pausa_negro_cuadro_y_soltar(self):
        self.reproducir(60, 0.4)
        self.motor.mensaje(self.s, {"t": 60.4, "playing": False, "song": ID})
        self.leer(0.1)
        a, _ = self.leer(3.4)  # WLED vuelve a su efecto a los 2,5 s sin señal
        self.assertGreater(len(a), 100)
        self.assertEqual(max(max(d) for _, d in a), 0)
        self.motor.mensaje(self.s, {"t": 60.4, "playing": False, "song": ID, "cuadro": True})
        self.leer(0.1)
        a, _ = self.leer(0.3)
        self.assertGreater(max(a[0][1]), 0)
        self.assertEqual(a[0][1], a[-1][1])
        self.motor.mensaje(self.s, {"t": 60.4, "playing": False, "song": ID, "tiras": False})
        self.leer(0.1)
        self.assertEqual(self.leer(0.3), [[], []])

    def test_cerrar_la_pagina_apaga_y_suelta(self):
        self.reproducir(60, 0.4)
        self.leer(0.05)
        self.motor.cerrar_sesion(self.s)
        a, _ = self.leer(0.4)
        self.assertEqual(max(a[-1][1]), 0)
        self.assertLess(len(a), 6)

    def test_reloj_sin_noticias_es_pausa(self):
        self.motor.mensaje(self.s, {"t": 60, "playing": True, "song": ID})
        self.leer(3.1)
        a, _ = self.leer(0.3)
        self.assertEqual(max(max(d) for _, d in a), 0)

    def test_manda_la_ultima_que_reproduce(self):
        avisos = []
        otra = self.sesion([], avisos)
        self.motor.mensaje(self.s, {"t": 5, "playing": True, "song": ID})
        self.motor.mensaje(otra, {"t": 5, "playing": True, "song": ID})
        self.assertEqual((self.avisos, avisos), ([{"tipo": "pausar"}], []))

    def test_vista_previa_en_pausa_es_el_motor(self):
        self.configurar({"retardo_ms": 300, "brillo": 0.1}, brillo=0.1)
        t = 58.3
        self.motor.mensaje(self.s, {"t": t, "playing": False, "song": ID})
        time.sleep(0.15)
        esperado = (np.clip(self.motor.dibujo(ID).render(t), 0, 1) * 255).round().astype(np.uint8).tobytes()
        self.assertGreater(max(esperado), 0)
        self.assertEqual(self.vistos[-1], esperado)
        n = len(self.vistos)
        time.sleep(0.2)
        self.assertEqual(len(self.vistos), n, "en pausa no repite cuadros iguales")
        self.motor.preparar(ID)  # editar redibuja
        time.sleep(0.15)
        self.assertGreater(len(self.vistos), n)

    def test_brillo_por_tira_solo_afecta_a_esa(self):
        self.configurar({"brillo": 0.0}, {})
        a, b = self.reproducir(60, 0.6)
        self.assertEqual(max(max(d) for _, d in a), 0)
        self.assertGreater(max(max(d) for _, d in b), 0)

    def test_patron(self):
        self.motor.probar_patron(0.5)
        a, _ = self.leer(1.0)
        self.assertGreater(max(a[3][1]), 100)
        self.assertEqual(max(a[-1][1]), 0)
        self.assertLess(len(a), 25)

    def test_mensajes_rotos_se_ignoran(self):
        for m in ({}, {"t": "x"}, {"t": float("nan"), "playing": True}, {"t": 1, "playing": True, "song": "nada"},
                  {"t": 1, "playing": True, "rate": 0}, [], None):
            self.motor.mensaje(self.s, m)
        a, _ = self.reproducir(60, 0.5)
        self.assertGreater(len(a), 12)


if __name__ == "__main__":
    unittest.main()
