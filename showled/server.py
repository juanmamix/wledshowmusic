"""Servidor local: rutas, trabajos en segundo plano y WebSocket. El show lo dibuja motor.py."""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from aiohttp import WSMsgType, web

from . import audio, paleta, sources, stems, wled
from .config import DEFAULT_CONFIG, clean_config  # noqa: F401  (los usan preview y tools)
from .efectos import DE_FABRICA, GRUPOS, LLAVES, MAX_CAPAS, NUMEROS, PIEZAS, SENALES, TAMANOS
from .layout import default_sides
from .director import ESTILOS
from .motor import CALIBRAR, Motor, Sesion
from .proyectos import Proyectos
from .render import TYPES
from .score import DIBUJO, DONDE, FIGURAS, GOLPES, PARTS, VOCES

ROOT = Path(__file__).resolve().parent.parent
CADA_CUANTO_CONSULTAR = 10.0


def pistas(dibujo) -> list[dict]:
    """Cómo se ve cada parte y qué hace a lo largo del tema, para el panel y la línea de tiempo."""
    zona = lambda p: next(k for k, z in dibujo.zonas.items() if z is p["zona"])
    r = getattr(dibujo, "partitura", dibujo)  # de dónde salen los golpes y los sonidos
    out = [{"nombre": PARTS[i][0], "color": paleta.hexa(p["color"]), "encendida": p["encendida"],
            **{k: p[k] for k in ("figura", "efecto", "tamano") if k in p}, "donde": zona(p), "intensidad": p["intensidad"], "pista": "bateria" if i < 3 else "voz" if GOLPES.get(i) == "snares2" else "musica",
            "usada": GOLPES.get(i) != "snares2" or "snares2" in r.song}
           for i, p in enumerate(dibujo.partes)]
    for i, clase in GOLPES.items():
        out[i]["perdidas"] = r.perdidas.get(clase, 0)
        out[i]["golpes"] = [[round(float(t), 3), round(float(f), 2)] for t, f in r.hits[clase]]
    con_letra = set(r.part_of.values()) | set(r.suena)
    for i in VOCES:
        out[i].update(tramos=[], usada=i in con_letra)
    for inicio, fin, parte in getattr(dibujo, "tramos", None) or zip(r.slots, [*r.slots[1:], r.song["duration"]], r.suena):
        if parte < 0:
            continue
        tramos = out[parte]["tramos"]
        if tramos and tramos[-1][1] == inicio:
            tramos[-1][1] = fin
        else:
            tramos.append([inicio, fin])
    return out


def resumen(curva: list[float], puntos: int = 600) -> list[float]:
    return [round(float(p.max()), 3) for p in np.array_split(np.asarray(curva), min(puntos, len(curva)))]


class Pagina:
    """Lleva lo que produce el hilo del motor hasta el WebSocket, sin acumular cuadros viejos."""

    def __init__(self, ws: web.WebSocketResponse, loop: asyncio.AbstractEventLoop):
        self.ws, self.loop = ws, loop
        self.cuadro: bytes | None = None
        self.textos: list[dict] = []
        self.hay = asyncio.Event()
        self.sesion = Sesion(lambda b: self._pasar(self._cuadro, b), lambda d: self._pasar(self._texto, d))

    def _pasar(self, fn, dato):
        try:
            self.loop.call_soon_threadsafe(fn, dato)
        except RuntimeError:
            pass  # el servidor se está cerrando

    def _cuadro(self, b):
        self.cuadro = b
        self.hay.set()

    def _texto(self, d):
        self.textos.append(d)
        self.hay.set()

    async def mandar(self):
        while not self.ws.closed:
            await self.hay.wait()
            self.hay.clear()
            textos, self.textos = self.textos, []
            cuadro, self.cuadro = self.cuadro, None
            try:
                for d in textos:
                    await self.ws.send_json(d)
                if cuadro is not None:
                    await self.ws.send_bytes(cuadro)
            except (ConnectionError, RuntimeError):
                return


def make_app(data_dir: Path, lan: bool = False, proyectos: Path | None = None,
             cerrar_solo: float | None = None) -> web.Application:
    """cerrar_solo: segundos sin páginas ni trabajos para pedir el cierre (app["cerrar"])."""
    data_dir = Path(data_dir)
    cache, subidas = data_dir / "cache", data_dir / "tmp"
    biblioteca = Proyectos(proyectos or data_dir / "proyectos", cache)
    motor = Motor(biblioteca, data_dir / "config.json")
    jobs: dict[str, dict] = {}
    pool = ThreadPoolExecutor(max_workers=1)
    paginas: set[Pagina] = set()
    estado_tiras: list[dict] = []
    shutil.rmtree(subidas, ignore_errors=True)  # restos de subidas cortadas
    subidas.mkdir(parents=True)

    @web.middleware
    async def guard(request, handler):
        # Que otra página abierta en el navegador no pueda manejar la app
        host = request.host.rsplit(":", 1)[0]
        if not lan and host not in ("127.0.0.1", "localhost"):
            raise web.HTTPForbidden()
        origin = request.headers.get("Origin")
        if origin and origin.split("//", 1)[-1] != request.host:
            raise web.HTTPForbidden()
        try:
            return await handler(request)
        except KeyError as e:
            return web.json_response({"error": f"Falta un dato: {e}"}, status=400)
        except (ValueError, TypeError, OSError) as e:
            return web.json_response({"error": str(e)}, status=400)

    app = web.Application(middlewares=[guard], client_max_size=1024 ** 3)
    app["motor"], app["datos"], app["cerrar"] = motor, data_dir, asyncio.Event()
    app["abrir_carpeta"] = os.startfile if hasattr(os, "startfile") else print
    revisar = asyncio.Event()

    async def cuerpo(request) -> dict:
        datos = await request.json()
        if not isinstance(datos, dict):
            raise ValueError("Pedido inválido")
        return datos

    def layout_info():
        L = motor.layout
        return {"leds": L.n, "tiras": [
            {"nombre": d["nombre"], "aspecto": d["aspecto"], "orden": d["orden"],
             "uv": [[round(float(u), 4), round(float(v), 4)]
                    for u, v in zip(L.u[L.dev == i], L.v[L.dev == i])],
             "lados": d["lados"] or default_sides(d["leds"], d["aspecto"])}
            for i, d in enumerate(motor.config["devices"])]}

    def catalogo() -> dict:
        todos = {**DE_FABRICA, **biblioteca.propios.todos()}
        return {"lista": {k: {"nombre": e["nombre"], "grupo": e["grupo"], "propio": k not in DE_FABRICA} for k, e in todos.items()}, "grupos": GRUPOS, "tamanos": TAMANOS}

    async def state():
        return {"config": motor.config, "layout": layout_info(), "tiras": estado_tiras,
                "songs": await asyncio.to_thread(biblioteca.listar),
                "tipos": TYPES, "figuras": {**FIGURAS, DIBUJO: "Dibujo propio"}, "donde": DONDE,
                "efectos": await asyncio.to_thread(catalogo),
                "estilos": {k: {"nombre": e["nombre"], "descripcion": e["descripcion"]} for k, e in ESTILOS.items()},
                "demucs": stems.available()}

    async def index(_):
        return web.FileResponse(ROOT / "static" / "index.html")

    async def ping(_):
        return web.json_response({"app": "showled"})

    async def get_state(_):
        return web.json_response(await state())

    # ---------- tiras ----------
    async def post_config(request):
        await asyncio.to_thread(motor.poner_config, await cuerpo(request))
        revisar.set()
        return web.json_response(await state())

    async def post_probe(request):
        ip = str((await cuerpo(request)).get("ip", "")).strip()
        try:
            return web.json_response(await asyncio.to_thread(wled.probe, ip))
        except Exception:
            return web.json_response({"error": f"No respondió {ip or 'la tira: falta la IP'}."}, status=400)

    async def post_discover(_):
        try:
            return web.json_response({"wled": await asyncio.to_thread(wled.discover)})
        except Exception as e:
            return web.json_response({"error": f"No pude buscar en la red: {e}"}, status=400)

    async def post_test(_):
        motor.probar_patron(20)
        return web.json_response({"ok": True})

    async def vigilar_tiras():
        """Consulta cada tira cada 10 s mientras haya una página abierta. Solo lee."""
        ajustes: dict[str, dict] = {}

        def consultar(d):
            try:
                info = wled.probe(d["ip"])
            except Exception:
                return {"nombre": d["nombre"], "ip": d["ip"], "ok": False}
            if d["ip"] not in ajustes:
                try:
                    ajustes[d["ip"]] = wled.ajustes(d["ip"])
                except Exception:
                    pass
            return {**info, "nombre": d["nombre"], "ok": True, **ajustes.get(d["ip"], {})}

        while True:
            if paginas:
                devices = motor.config["devices"]
                await asyncio.to_thread(motor.sender.resolver, [d["ip"] for d in devices])
                estado_tiras[:] = await asyncio.gather(*(asyncio.to_thread(consultar, d) for d in devices))
                motor.poner_topes(estado_tiras)
                motor.avisar({"tipo": "estado", "tiras": list(estado_tiras)})
            try:
                await asyncio.wait_for(revisar.wait(), CADA_CUANTO_CONSULTAR)
            except asyncio.TimeoutError:
                pass
            revisar.clear()

    # ---------- alta de canciones ----------
    def start_job(fn) -> web.Response:
        """fn(progreso) devuelve lo que hay que sumar al resultado: {"id"} o {"existe"}."""
        job = uuid.uuid4().hex
        jobs[job] = {"estado": "En cola", "listo": False}

        def run():
            try:
                jobs[job].update({**fn(lambda m: jobs[job].update(estado=m)), "estado": "Listo", "listo": True})
            except ValueError as e:
                jobs[job].update(estado="Error", error=str(e), listo=True)
            except Exception as e:
                print("error en un trabajo:", repr(e))
                jobs[job].update(estado="Error", error=f"Algo falló: {str(e)[-300:]}", listo=True)

        pool.submit(run)
        return web.json_response({"job": job})

    async def post_upload(request):
        campos, tmp, nombre = {}, None, ""
        try:
            async for part in await request.multipart():
                if part.name == "file":
                    nombre = Path(part.filename or "tema.mp3").name
                    with tempfile.NamedTemporaryFile(delete=False, dir=subidas, suffix=Path(nombre).suffix) as f:
                        tmp = Path(f.name)
                        while chunk := await part.read_chunk(1 << 20):
                            f.write(chunk)
                else:
                    campos[part.name] = await part.text()
        except BaseException:
            if tmp:
                tmp.unlink(missing_ok=True)
            raise
        if not tmp:
            raise ValueError("No llegó ningún archivo.")

        def work(progreso):
            try:
                if campos.get("forzar") != "1" and (ya := biblioteca.buscar(archivo=tmp)):
                    return {"existe": ya}
                return {"id": biblioteca.crear(tmp, campos.get("nombre") or Path(nombre).stem, stems=campos.get("stems") == "1",
                                               progreso=progreso)}
            finally:
                tmp.unlink(missing_ok=True)

        return start_job(work)

    async def post_youtube(request):
        body = await cuerpo(request)
        url = str(body.get("url", ""))

        def work(progreso):
            origen = sources.origen_youtube(url)
            if not body.get("forzar") and (ya := biblioteca.buscar(origen=origen)):
                return {"existe": ya}
            with tempfile.TemporaryDirectory(dir=subidas, ignore_cleanup_errors=True) as d:
                archivo, titulo = sources.bajar_youtube(url, Path(d), progreso)
                return {"id": biblioteca.crear(archivo, titulo, stems=bool(body.get("stems")), origen=origen,
                                               progreso=progreso)}

        return start_job(work)

    async def get_job(request):
        return web.json_response(jobs.get(request.match_info["job"], {"estado": "?", "listo": True,
                                                                      "error": "Ese trabajo ya no existe."}))

    # ---------- proyectos ----------
    def abrir(id: str) -> dict:
        song = motor.preparar(id)
        datos = {k: song[k] for k in ("id", "title", "duration", "tempo", "sections", "stems", "beats", "edicion")}
        dibujo = motor.dibujo(id)
        dibujo, muestra = getattr(dibujo, "partitura", dibujo), dibujo
        datos.update(tempo=dibujo.song["tempo"], beats=dibujo.song["beats"])  # los del show elegido
        armado = [{**p, "bloques": [{k: v for k, v in b.items() if k != "trabado"} for b in p["bloques"]]} for p in muestra.auto] if hasattr(muestra, "auto") else None
        return {**datos, "auto": armado, "falta_ritmo": song.get("show") == "nuevo" and song["falta_ritmo"], "ritmo_medido": bool(song["ritmo"]), "downbeat": dibujo.downbeat, "medio_tiempo": dibujo.halftime, "loud": resumen(song["loud"]), "pistas": pistas(muestra),
                "slots": [round(float(t), 3) for t in dibujo.slots], "motor": song.get("motor", 1),
                "otro": song["otro"], "pistas_audio": biblioteca.pistas(id)}

    async def get_song(request):
        return web.json_response(await asyncio.to_thread(abrir, request.match_info["id"]))

    async def post_song(request):
        """Guarda la edición completa y devuelve cómo quedó el show."""
        id, body = request.match_info["id"], await cuerpo(request)
        await asyncio.to_thread(biblioteca.guardar_edicion, id, body["edicion"])
        return web.json_response(await asyncio.to_thread(abrir, id))

    async def get_luces(request):
        """La luz de cada pista a lo largo de un pedazo, para dibujar los bloques."""
        q, dibujo = request.query, motor.dibujo(request.match_info["id"])
        ids, desde, hasta, n = q["pistas"].split(",")[:40], float(q["desde"]), float(q["hasta"]), int(q["n"])
        if not hasattr(dibujo, "luces"):
            raise ValueError("Esa canción no está abierta en el show nuevo.")
        if not (0 <= desde < hasta <= 36000 and 1 <= n <= 1000):
            raise ValueError("Pedazo inválido")
        return web.Response(body=(await asyncio.to_thread(dibujo.luces, ids, desde, hasta, n, 0.001)).tobytes())

    async def get_reparto(request):
        return web.json_response({"reparto": await asyncio.to_thread(biblioteca.repartir, request.match_info["id"])})

    async def get_paletas(request):
        return web.json_response({"paletas": paleta.sugerir(request.query.get("color", ""))})

    async def post_accion(request):
        id, accion = request.match_info["id"], request.match_info["accion"]
        if accion == "renombrar":
            await asyncio.to_thread(biblioteca.renombrar, id, str((await cuerpo(request)).get("nombre", "")))
        elif accion == "duplicar":
            id = await asyncio.to_thread(biblioteca.duplicar, id)
        elif accion == "alternar":
            await asyncio.to_thread(biblioteca.alternar, id)
        elif accion == "borrar":
            await asyncio.to_thread(biblioteca.borrar, id)
            motor.olvidar(id)
        else:
            app["abrir_carpeta"](await asyncio.to_thread(biblioteca.carpeta, id))
        return web.json_response({"ok": True, "id": id})

    # ---------- taller de efectos ----------
    def efectos() -> dict:
        usos, propios = biblioteca.usos(), biblioteca.propios.todos()
        lista = {k: {"nombre": e["nombre"], "grupo": e["grupo"], "receta": e["receta"], "propio": k in propios, "usos": usos.get(k, [])}
                 for k, e in {**DE_FABRICA, **propios}.items()}
        return {"lista": lista, "piezas": PIEZAS, "numeros": NUMEROS, "senales": SENALES, "llaves": LLAVES, "grupos": GRUPOS, "tamanos": TAMANOS, "max_capas": MAX_CAPAS}

    def cambiar_efecto(hacer, *datos) -> dict:
        id = hacer(*datos) or datos[0]
        motor.cambio_efecto(id)
        motor.avisar({"tipo": "efectos"})
        return {"id": id}

    async def get_efectos(_):
        return web.json_response(await asyncio.to_thread(efectos))

    async def post_efecto(request):
        e = await cuerpo(request)
        return web.json_response(await asyncio.to_thread(cambiar_efecto, biblioteca.propios.guardar, request.match_info.get("id"), e["nombre"], e["grupo"], e["receta"]))

    async def post_borrar_efecto(request):
        return web.json_response(await asyncio.to_thread(cambiar_efecto, biblioteca.propios.borrar, request.match_info["id"]))

    async def post_usar_efecto(request):
        """Se lo pone a un sonido de una canción, con el lugar y el tamaño con que se probó."""
        efecto, e = request.match_info["id"], await cuerpo(request)

        def usar():
            if efecto not in catalogo()["lista"]:
                raise ValueError("Ese efecto ya no está.")
            cancion = biblioteca.poner_efecto(e["song"], e["parte"], efecto, e["donde"], e["tamano"])
            if e["song"] in motor.canciones:
                motor.preparar(e["song"])
            return cancion

        return web.json_response(await asyncio.to_thread(usar))

    async def post_prueba(request):
        e = await cuerpo(request)
        if not re.fullmatch(r"[0-9a-z-]{1,40}", str(e["clave"])):
            raise ValueError("Pedido inválido")

        def probar():
            return {**motor.probar(e["clave"], e), "pistas_audio": biblioteca.pistas(e["song"])}

        return web.json_response(await asyncio.to_thread(probar))

    async def post_trabajo(request):
        """Tareas largas sobre un proyecto: separar las pistas para escucharlas, analizarlo de nuevo o medir su ritmo."""
        id, hacer = request.match_info["id"], {"separar": biblioteca.separar, "reanalizar": biblioteca.reanalizar, "ritmo": biblioteca.medir_ritmo}

        def work(progreso):
            hacer[request.match_info["trabajo"]](id, progreso)
            return {"id": id}

        return start_job(work)

    async def get_media(request):
        id = request.match_info["id"]
        if pista := request.query.get("pista"):
            ruta = await asyncio.to_thread(biblioteca.ruta_pista, id, pista)
            return web.FileResponse(ruta, headers={"Content-Type": "audio/flac"})
        ruta = await (asyncio.to_thread(audio.clics, cache / "clics.wav") if id == CALIBRAR
                      else asyncio.to_thread(biblioteca.wav, id))
        return web.FileResponse(ruta, headers={"Content-Type": "audio/wav"})

    # ---------- página ----------
    async def websocket(request):
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        pagina = Pagina(ws, asyncio.get_running_loop())
        paginas.add(pagina)
        motor.sumar_sesion(pagina.sesion)
        revisar.set()
        tarea = asyncio.create_task(pagina.mandar())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        motor.mensaje(pagina.sesion, json.loads(msg.data))
                    except ValueError:
                        pass
        finally:
            tarea.cancel()
            paginas.discard(pagina)
            motor.cerrar_sesion(pagina.sesion)
        return ws

    async def post_cerrar(_):
        asyncio.get_running_loop().call_later(0.3, app["cerrar"].set)  # que llegue la respuesta
        return web.json_response({"ok": True})

    async def vigilar_cierre():
        desde = time.perf_counter()
        while True:
            await asyncio.sleep(min(5.0, cerrar_solo / 5))
            if paginas or any(not j["listo"] for j in jobs.values()):
                desde = time.perf_counter()
            elif time.perf_counter() - desde > cerrar_solo:
                app["cerrar"].set()
                return

    app.add_routes([
        web.get("/", index), web.get("/api/ping", ping),
        web.get("/api/state", get_state), web.post("/api/config", post_config),
        web.post("/api/probe", post_probe), web.post("/api/discover", post_discover),
        web.post("/api/test", post_test), web.post("/api/upload", post_upload),
        web.post("/api/youtube", post_youtube), web.get("/api/jobs/{job}", get_job),
        web.get("/api/songs/{id}", get_song), web.post("/api/songs/{id}", post_song),
        web.post("/api/songs/{id}/{accion:renombrar|duplicar|borrar|carpeta|alternar}", post_accion),
        web.post("/api/songs/{id}/{trabajo:separar|reanalizar|ritmo}", post_trabajo),
        web.get("/api/efectos", get_efectos), web.post("/api/efectos", post_efecto), web.post("/api/efectos/{id}", post_efecto),
        web.post("/api/efectos/{id}/borrar", post_borrar_efecto), web.post("/api/efectos/{id}/usar", post_usar_efecto), web.post("/api/prueba", post_prueba),
        web.get("/api/songs/{id}/luces", get_luces), web.get("/api/songs/{id}/reparto", get_reparto), web.get("/api/paletas", get_paletas), web.get("/media/{id}", get_media), web.get("/ws", websocket), web.post("/api/cerrar", post_cerrar),
    ])
    app.router.add_static("/static", ROOT / "static")

    async def sin_cache(_, response):
        response.headers.setdefault("Cache-Control", "no-cache")

    async def background(app):
        motor.iniciar()
        tareas = [asyncio.create_task(vigilar_tiras())]
        if cerrar_solo:
            tareas.append(asyncio.create_task(vigilar_cierre()))
        yield
        for t in tareas:
            t.cancel()
        await asyncio.to_thread(motor.parar)
        pool.shutdown(wait=False, cancel_futures=True)

    async def al_cerrar(_):
        for p in list(paginas):
            await p.ws.close(code=1001)

    app.on_response_prepare.append(sin_cache)
    app.on_shutdown.append(al_cerrar)
    app.cleanup_ctx.append(background)
    return app
