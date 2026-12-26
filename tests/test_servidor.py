import asyncio
import json
import shutil
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
from aiohttp import FormData, web
from aiohttp.test_utils import TestClient, TestServer
from apoyo import tema_corto

from showled import analysis, stems
from showled.proyectos import Proyectos
from showled.server import make_app


warnings.filterwarnings("ignore", category=web.NotAppKeyWarning)


class Servidor(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp())
        cls.tema = tema_corto(cls.base / "Mi tema.wav")
        cls.id = Proyectos(cls.base / "modelo", cls.base / "cache").crear(cls.tema, "Mi tema")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base, ignore_errors=True)

    async def abrir(self, **op):
        d = Path(tempfile.mkdtemp(dir=self.base))
        shutil.copytree(self.base / "modelo", d / "proyectos")
        (d / "config.json").write_text(json.dumps(  # nunca las tiras reales
            {"devices": [{"nombre": "TV", "ip": "127.0.0.1:9", "leds": 91, "puerto_ddp": 9}]}), encoding="utf-8")
        self.app = make_app(d, **op)
        self.app["carpetas_abiertas"] = []
        self.app["abrir_carpeta"] = self.app["carpetas_abiertas"].append
        self.c = TestClient(TestServer(self.app))
        await self.c.start_server()
        self.addAsyncCleanup(self.c.close)
        return self.c

    async def pedir(self, metodo, ruta, espera=200, **k):
        r = await self.c.request(metodo, ruta, **k)
        cuerpo = await r.json()
        self.assertEqual(r.status, espera, cuerpo)
        return cuerpo

    async def subir(self, archivo, **campos):
        f = FormData(quote_fields=False)  # como el navegador: el nombre va tal cual
        for k, v in campos.items():
            f.add_field(k, v)
        with open(archivo, "rb") as h:
            f.add_field("file", h.read(), filename=archivo.name)
        job = (await self.pedir("POST", "/api/upload", data=f))["job"]
        return await self.esperar({"job": job})

    async def esperar(self, trabajo):
        while not (e := await self.pedir("GET", f"/api/jobs/{trabajo['job']}"))["listo"]:
            await asyncio.sleep(0.1)
        return e

    async def test_ping_estado_y_cancion(self):
        await self.abrir()
        self.assertEqual((await self.pedir("GET", "/api/ping"))["app"], "showled")
        e = await self.pedir("GET", "/api/state")
        self.assertEqual(e["songs"][0]["title"], "Mi tema")
        c = await self.pedir("GET", f"/api/songs/{self.id}")
        self.assertEqual([p["usada"] for p in c["pistas"] if p["nombre"] == "SNARE 2"], [False])  # el clásico no lo tiene
        self.assertEqual(c["pistas"][0]["nombre"], "BOMBO")
        self.assertTrue(c["pistas"][2]["golpes"])
        self.assertTrue(any(p.get("tramos") for p in c["pistas"][3:7]))
        self.assertLessEqual(len(c["loud"]), 600)
        self.assertTrue(c["beats"])

    async def test_repetida_forzada_y_archivo_roto(self):
        await self.abrir()
        e = await self.subir(self.tema)
        self.assertEqual(e["existe"], {"id": self.id, "title": "Mi tema"})
        self.assertNotIn("id", e)
        e = await self.subir(self.tema, forzar="1")
        self.assertNotEqual(e["id"], self.id)
        titulos = {s["title"] for s in (await self.pedir("GET", "/api/state"))["songs"]}
        self.assertEqual(titulos, {"Mi tema"})
        e = await self.subir(self.tema, forzar="1", nombre="100% / ñandú")
        self.assertEqual((await self.pedir("GET", f"/api/songs/{e['id']}"))["title"], "100% / ñandú")
        roto = self.base / "roto.mp3"
        roto.write_bytes(b"nada" * 50)
        self.assertIn("No pude leer el audio", (await self.subir(roto))["error"])
        self.assertEqual(list((self.app["datos"] / "tmp").iterdir()), [])

    async def test_acciones_de_proyecto(self):
        await self.abrir()
        r = f"/api/songs/{self.id}"
        await self.pedir("POST", r + "/renombrar", json={"nombre": "Nuevo"})
        await self.pedir("POST", r + "/renombrar", json={"nombre": "  "}, espera=400)
        copia = (await self.pedir("POST", r + "/duplicar"))["id"]
        await self.pedir("POST", r + "/carpeta")
        self.assertEqual(self.app["carpetas_abiertas"][0].name, "Nuevo")
        await self.pedir("POST", r + "/borrar")
        self.assertEqual([s["id"] for s in (await self.pedir("GET", "/api/state"))["songs"]], [copia])
        await self.pedir("GET", r, espera=400)

    async def test_volver_a_analizar_y_pistas(self):
        await self.abrir()
        r = f"/api/songs/{self.id}"
        c = await self.pedir("GET", r)
        self.assertEqual((c["motor"], c["otro"], c["pistas_audio"]), (analysis.MOTOR, False, []))
        await self.pedir("POST", r + "/alternar", espera=400)
        await self.pedir("GET", f"/media/{self.id}?pista=voz", espera=400)
        self.assertIn("ya está analizada", (await self.esperar(await self.pedir("POST", r + "/reanalizar")))["error"])

        # como si fuera un proyecto de antes del motor nuevo
        carpeta = self.app["motor"].proyectos.carpeta(self.id)
        viejo = json.loads((carpeta / "analisis.json").read_text(encoding="utf-8"))
        del viejo["motor"]
        (carpeta / "analisis.json").write_text(json.dumps(viejo), encoding="utf-8")
        self.assertEqual((await self.pedir("GET", r))["motor"], 1)

        def separar(path, ffmpeg, progress=None, guardar=None):
            x = np.zeros((2, 44100), dtype="float32")
            stems._guardar({k: x for k in ("bateria", "bajo", "voz", "resto")}, 44100, guardar)
            y = analysis.decode(path, ffmpeg)
            return {"drums": y, "bass": y * 0.1, "vocals": y * 0.1, "other": y * 0.1}

        with mock.patch.object(stems, "available", return_value=True), mock.patch.object(stems, "separate", side_effect=separar):
            self.assertEqual((await self.esperar(await self.pedir("POST", r + "/reanalizar")))["id"], self.id)
        c = await self.pedir("GET", r)
        self.assertEqual((c["motor"], c["otro"], c["stems"], len(c["pistas_audio"])), (analysis.MOTOR, True, True, 5))
        async with self.c.get(f"/media/{self.id}?pista=voz", headers={"Range": "bytes=0-3"}) as x:
            self.assertEqual((x.status, await x.read(), x.headers["Content-Type"]), (206, b"fLaC", "audio/flac"))
        await self.pedir("POST", r + "/alternar")
        c = await self.pedir("GET", r)
        self.assertEqual((c["motor"], c["otro"], c["stems"]), (1, True, False))

    async def test_ritmo_del_show_nuevo(self):
        await self.abrir()
        r, motor = f"/api/songs/{self.id}", self.app["motor"]
        carpeta = motor.proyectos.carpeta(self.id)
        clasico = await self.pedir("GET", r)
        self.assertFalse(clasico["falta_ritmo"], "el clásico no lo usa")
        c = await self.pedir("POST", r, json={"edicion": {"show": "nuevo"}})
        self.assertTrue(c["falta_ritmo"])
        antes = {f.name: f.read_bytes() for f in carpeta.iterdir()}
        with mock.patch.object(stems, "available", return_value=False):
            self.assertEqual((await self.esperar(await self.pedir("POST", r + "/ritmo")))["id"], self.id)
        self.assertEqual({f.name: f.read_bytes() for f in carpeta.iterdir()}, antes, "medir no toca el proyecto")
        c = await self.pedir("GET", r)
        self.assertFalse(c["falta_ritmo"])
        medido = motor.proyectos.cargar(self.id)["ritmo"]
        self.assertEqual(c["ritmo_medido"], bool(medido))
        if medido:
            self.assertEqual((c["tempo"], c["beats"]), (round(medido["tempo"], 1), medido["beats"]))
        c = await self.pedir("POST", r, json={"edicion": {"show": "clasico"}})
        self.assertEqual((c["tempo"], c["beats"]), (clasico["tempo"], clasico["beats"]))
        self.assertEqual(set((await self.pedir("GET", "/api/state"))["estilos"]), {"concierto", "fluido", "minimo", "fiesta"})

    async def test_secciones(self):
        await self.abrir()
        r = f"/api/songs/{self.id}"
        c = await self.pedir("POST", r, json={"edicion": {"secciones": [{"start": 0, "type": "intro"}, {"start": 9, "type": "drop"}]}})
        self.assertEqual([s["type"] for s in c["sections"]], ["intro", "drop"])
        c = await self.pedir("POST", r, json={"edicion": {"secciones": None}})
        self.assertNotEqual([s["type"] for s in c["sections"]], ["intro", "drop"])
        await self.pedir("POST", r, json=[1], espera=400)
        await self.pedir("POST", r, json={"edicion": {"secciones": [{"type": "drop"}]}}, espera=400)

    async def test_editar(self):
        await self.abrir()
        r = f"/api/songs/{self.id}"
        c = await self.pedir("POST", r, json={"edicion": {"paleta": {"principal": "#8a2be2", "tipo": "acento"},
                                                          "partes": {"1": {"color": "#ff0000"}}}})
        self.assertEqual(c["pistas"][3]["color"], "#9c31ff")  # el violeta elegido, a brillo pleno
        self.assertEqual((c["pistas"][1]["color"], c["pistas"][1]["figura"]), ("#ff0000", "todo"))
        self.assertEqual((await self.pedir("GET", r))["edicion"], c["edicion"])
        await self.pedir("POST", r, json={"edicion": {"compas": 9}}, espera=400)
        self.assertEqual((await self.pedir("GET", r))["edicion"], c["edicion"])
        p = await self.pedir("GET", "/api/paletas?color=%238a2be2")
        self.assertEqual(len(p["paletas"]), 3)
        await self.pedir("GET", "/api/paletas?color=x", espera=400)

    async def test_tema_nuevo_arranca_con_paleta(self):
        await self.abrir()
        e = await self.subir(self.tema, forzar="1")
        self.assertEqual((await self.pedir("GET", f"/api/songs/{e['id']}"))["edicion"]["paleta"]["tipo"], "acento")

    async def test_audio_por_rangos(self):
        await self.abrir()
        for id in (self.id, "calibrar"):
            r = await self.c.get(f"/media/{id}", headers={"Range": "bytes=1000-1999"})
            self.assertEqual((r.status, len(await r.read())), (206, 1000))
            self.assertEqual(r.headers["Content-Type"], "audio/wav")
        await self.pedir("GET", "/media/..%2f..", espera=400)

    async def test_otra_pagina_no_puede(self):
        await self.abrir()
        for ruta in ("/api/cerrar", "/api/test"):
            r = await self.c.post(ruta, headers={"Origin": "http://otra.pagina"})
            self.assertEqual(r.status, 403)

    async def test_websocket_vista_previa_y_estado(self):
        await self.abrir()
        await self.pedir("GET", f"/api/songs/{self.id}")
        async with self.c.ws_connect("/ws") as ws:
            await ws.send_json({"song": self.id, "t": 12, "playing": False, "tiras": False})
            vistos = {}
            while set(vistos) != {"cuadro", "estado"}:
                m = await ws.receive(timeout=8)
                if isinstance(m.data, bytes):
                    vistos["cuadro"] = m.data
                else:
                    d = json.loads(m.data)
                    vistos[d["tipo"]] = d
            self.assertEqual(len(vistos["cuadro"]), 273)
            self.assertFalse(vistos["estado"]["tiras"][0]["ok"])

    async def test_se_cierra_sola_solo_si_nadie_la_usa(self):
        await self.abrir(cerrar_solo=0.6)
        fin = self.app["cerrar"]
        async with self.c.ws_connect("/ws"):
            await asyncio.sleep(1.2)
            self.assertFalse(fin.is_set())
        await self.subir(self.tema, forzar="1")  # un trabajo más largo que el plazo
        self.assertFalse(fin.is_set())
        await asyncio.wait_for(fin.wait(), 3)

    async def test_boton_cerrar(self):
        await self.abrir()
        await self.pedir("POST", "/api/cerrar")
        await asyncio.wait_for(self.app["cerrar"].wait(), 2)


if __name__ == "__main__":
    unittest.main()
