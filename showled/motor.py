"""El que dibuja y manda: un hilo propio a 40 cuadros por segundo.

Cada página abierta es una Sesion con su reloj. Todas ven su vista previa; una sola
manda en las tiras (la última que apretó reproducir).
"""
from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

import numpy as np

from . import wled
from .audio import FASE_CLIC
from .compositor import Compositor
from .config import clean_config
from .layout import Layout
from .prueba import Prueba
from .render import to_bytes
from .salida import MA_PLACA, MA_POR_LED
from .score import ScoreRenderer

FPS = 40  # las tiras de WLED refrescan a 42 como mucho
SIN_NOTICIAS = 3.0  # la página cerrada o colgada cuenta como pausa
CALIBRAR = "calibrar"
TALLER = "taller:"  # más la clave de la página: el efecto que está probando


def patron_de_prueba(L: Layout) -> np.ndarray:
    """Cada lado de un color y el LED 0 en blanco, para acomodar el inicio y el sentido."""
    C = np.zeros((L.n, 3))
    C[L.u == 0] = (1, 1, 0)   # izquierda amarillo
    C[L.u == 1] = (0, 1, 0)   # derecha verde
    C[L.v == 1] = (0, 0, 1)   # arriba azul
    C[L.v == 0] = (1, 0, 0)   # abajo rojo
    a = 0
    for c in L.counts:
        C[a] = (1, 1, 1)
        C[a + 1:a + 3] = (1, 0, 1)  # los dos siguientes en violeta: marcan el sentido
        a += c
    return C


class Clics:
    """Un destello por segundo, junto con la pista de audio.clics."""

    def __init__(self, L: Layout, strobes: bool):
        self.L, self.tope = L, 1.0 if strobes else 0.4

    def render(self, t: float) -> np.ndarray:
        dt = (t - FASE_CLIC) % 1.0
        return np.full((self.L.n, 3), self.tope * math.exp(-dt / 0.07) if dt < 0.25 else 0.0)


class Sesion:
    """Una página abierta. Las dos funciones se llaman desde el hilo del motor."""

    def __init__(self, enviar_bytes, enviar_json):
        self.enviar_bytes, self.enviar_json = enviar_bytes, enviar_json
        self.song: str | None = None
        self.t, self.marca, self.playing, self.rate = 0.0, 0.0, False, 1.0
        self.tiras, self.cuadro, self.solo = True, False, None
        self.parte: int | str | None = None  # el sonido aislado, o la pista del show nuevo
        self.redibujar = False

    def pintar(self, dibujo, t: float) -> np.ndarray:
        if self.parte is not None and hasattr(dibujo, "render_solo") and (isinstance(self.parte, int) or isinstance(dibujo, Compositor)):
            return dibujo.render_solo(t, self.parte)
        return dibujo.render(t)

    def posicion(self, ahora: float) -> float:
        return self.t + (ahora - self.marca) * self.rate if self.playing else self.t


class Motor:
    def __init__(self, proyectos, config_path: Path):
        self.proyectos, self.config_path = proyectos, Path(config_path)
        self.candado, self.candado_config = threading.RLock(), threading.Lock()
        self.sender = wled.DDPSender()
        self.canciones: dict[str, dict] = {}
        self.dibujos: dict[str, object] = {}
        self.pruebas: dict[str, dict] = {}  # lo que pidió cada taller abierto
        self._bases: dict[str, tuple] = {}  # la canción ya preparada para probar efectos
        self.topes: dict[str, dict] = {}  # por dirección
        self.sesiones: list[Sesion] = []
        self.manda: Sesion | None = None
        self.ultima: str | None = None  # para quien manda el reloj sin decir qué canción
        self.patron_hasta = 0.0
        self.encendidas = False  # si las tiras están tomadas por la app
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        self._aplicar(clean_config(raw))

    # ---------- configuración y canciones ----------
    def _aplicar(self, config: dict) -> None:
        layout = Layout(config["devices"])
        with self.candado:
            canciones = dict(self.canciones)
        # armar puede tardar: afuera del candado, así las luces siguen
        dibujos = {k: self._armar(c, config, layout) for k, c in canciones.items()}
        for k, pedido in list(self.pruebas.items()):
            try:
                dibujos[k] = self._prueba(pedido, config, layout)
            except (ValueError, OSError):  # la canción ya no está
                self.pruebas.pop(k, None)
        with self.candado:
            self.config, self.layout, self.dibujos = config, layout, dibujos
            self.dibujos[CALIBRAR] = Clics(layout, config["estrobos"])
            self._repartir_topes()
            for s in self.sesiones:
                s.redibujar = True
        hosts = [d["ip"] for d in config["devices"]]
        threading.Thread(target=self.sender.resolver, args=(hosts,), daemon=True).start()

    @staticmethod
    def _armar(cancion: dict, config: dict, layout: Layout):
        if cancion.get("show") == "nuevo":
            return Compositor(cancion, layout, strobes=config["estrobos"], gamma=config["gamma"])
        return ScoreRenderer(cancion, layout, strobes=config["estrobos"])

    def poner_topes(self, tiras: list[dict]) -> None:
        """Lo que informó cada WLED (ip, tope_ma, ma_led, brillo). Si una no contestó, sigue valiendo lo último que dijo."""
        with self.candado:
            self.topes.update({x["ip"]: x for x in tiras if "tope_ma" in x and x.get("brillo") is not None})
            self._repartir_topes()

    def _repartir_topes(self) -> None:
        limites = []
        for d in self.config["devices"]:
            x = self.topes.get(d["ip"], {})
            sirve = x.get("tope_ma", 0) > 2 * MA_PLACA and x["ma_led"] == MA_POR_LED
            brillo = 1.0 if x.get("brillo_maximo") else x.get("brillo", 0) / 255
            limites.append({"ma": x["tope_ma"] - MA_PLACA, "factor": self.config["brillo"] * d["brillo"] * brillo} if sirve else None)
        for dibujo in self.dibujos.values():
            c = dibujo.c if isinstance(dibujo, Prueba) else dibujo
            if isinstance(c, Compositor):
                c.limites = limites

    def poner_config(self, raw: dict) -> None:
        config = clean_config(raw)
        with self.candado_config:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.config_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.config_path)
            self._aplicar(config)

    def preparar(self, id: str) -> dict:
        """Carga (o recarga) una canción. Puede tardar: no llamar desde el bucle de red."""
        cancion = self.proyectos.cargar(id)
        with self.candado_config:  # que no cambien las tiras mientras se arma
            dibujo = self._armar(cancion, self.config, self.layout)
            self._poner(id, cancion, dibujo)
        return cancion

    def _poner(self, id: str, cancion: dict, dibujo) -> None:
        with self.candado:
            en_uso = {s.song for s in self.sesiones} | {id}
            for viejo in [k for k in self.canciones if k not in en_uso]:
                del self.canciones[viejo], self.dibujos[viejo]
            self.canciones[id], self.dibujos[id] = cancion, dibujo
            self._bases.pop(id, None)
            self._repartir_topes()
            self.ultima = id
            for s in self.sesiones:
                s.redibujar |= s.song == id

    # ---------- el taller de efectos ----------
    def _prueba(self, pedido: dict, config: dict, layout: Layout) -> Prueba:
        id = str(pedido["song"])
        guardada = self._bases.get(id)
        if not guardada or guardada[0] is not config:
            guardada = config, Compositor(self.proyectos.cargar(id), layout, strobes=config["estrobos"], gamma=config["gamma"], nivelar=False)
            self._bases = {**dict(list(self._bases.items())[-2:]), id: guardada}
        return Prueba(guardada[1], pedido)

    def probar(self, clave: str, pedido: dict) -> dict:
        """Deja listo un efecto suelto para la página que lo pidió. Devuelve qué se repite y cómo se ve."""
        clave = TALLER + clave
        with self.candado_config:
            prueba = self._prueba(pedido, self.config, self.layout)
            with self.candado:
                en_uso = {s.song for s in self.sesiones} | {clave}
                for vieja in [k for k in self.pruebas if k not in en_uso]:
                    del self.pruebas[vieja]
                    self.dibujos.pop(vieja, None)
                self.pruebas[clave], self.dibujos[clave] = pedido, prueba
                self._repartir_topes()
                for s in self.sesiones:
                    s.redibujar |= s.song == clave
        return prueba.datos()

    def cambio_efecto(self, efecto: str) -> None:
        """Un efecto propio cambió: las canciones abiertas que lo usan se arman de nuevo."""
        with self.candado:
            usan = [k for k, c in self.canciones.items() if any(p.get("efecto") == efecto for p in [*(c.get("partes_nuevo") or {}).values(), *(c.get("bloques") or [])])]
        for id in usan:
            try:
                self.preparar(id)
            except (ValueError, OSError):
                pass

    def olvidar(self, id: str) -> None:
        with self.candado:
            self._bases.pop(id, None)
            self.canciones.pop(id, None)
            self.dibujos.pop(id, None)

    def dibujo(self, id: str):
        return self.dibujos.get(id)

    # ---------- sesiones ----------
    def sumar_sesion(self, s: Sesion) -> None:
        with self.candado:
            self.sesiones.append(s)

    def cerrar_sesion(self, s: Sesion) -> None:
        with self.candado:
            if s in self.sesiones:
                self.sesiones.remove(s)
            if self.manda is s:
                self.manda = next((x for x in reversed(self.sesiones) if x.song), None)

    def mensaje(self, s: Sesion, m: dict) -> None:
        try:
            t, playing, rate = float(m["t"]), bool(m["playing"]), float(m.get("rate", 1.0))
            solo = m.get("solo")
            parte = m.get("parte")
            if not (math.isfinite(t) and 0.05 <= rate <= 4 and all(x is None or isinstance(x, int) for x in (solo, parte if not isinstance(parte, str) else None))):
                return
        except (KeyError, TypeError, ValueError, AttributeError):
            return
        ahora = time.perf_counter()
        with self.candado:
            song = m.get("song", s.song or self.ultima)
            seguido = s.playing and playing and s.song == song and s.rate == rate
            if seguido and abs(t - s.posicion(ahora)) <= 0.06:
                # la hora del navegador llega con algo de temblor: corregir de a poco
                previsto = s.posicion(ahora)
                t = previsto + 0.1 * (t - previsto)
            arranca = playing and not (s.playing and s.song == song)
            nuevo = (song, t, m.get("cuadro"), solo, parte)
            s.redibujar |= nuevo != (s.song, s.t, s.cuadro, s.solo, s.parte) or playing != s.playing
            s.song, s.t, s.marca, s.playing, s.rate, s.solo = song, t, ahora, playing, rate, solo
            s.parte = parte
            s.tiras, s.cuadro = bool(m.get("tiras", True)), bool(m.get("cuadro"))
            if arranca and song:
                for otra in self.sesiones:
                    if otra is not s and otra.playing:
                        otra.t, otra.playing = otra.posicion(ahora), False
                        otra.enviar_json({"tipo": "pausar"})
                self.manda = s
            elif song and (self.manda is None or not self.manda.song):
                self.manda = s
            elif not song and self.manda is s:
                self.manda = next((x for x in reversed(self.sesiones) if x.song), None)

    def avisar(self, datos: dict) -> None:
        with self.candado:
            for s in self.sesiones:
                s.enviar_json(datos)

    def probar_patron(self, segundos: float = 20.0) -> None:
        self.patron_hasta = time.perf_counter() + segundos

    # ---------- el hilo ----------
    def iniciar(self) -> None:
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, name="motor", daemon=True)
        self._hilo.start()

    def parar(self) -> None:
        self._parar.set()
        if self._hilo:
            self._hilo.join(2)
        self._soltar()
        self.sender.sock.close()

    def _bucle(self) -> None:
        proximo = time.perf_counter()
        ultimo_error = 0.0
        while not self._parar.is_set():
            proximo = max(proximo + 1 / FPS, time.perf_counter())
            # time.sleep usa el reloj preciso de Windows; asyncio.sleep salta de a 15,6 ms
            time.sleep(max(0.0, proximo - time.perf_counter()))
            try:
                with self.candado:
                    self._cuadro(time.perf_counter())
            except Exception as e:  # un cuadro con error no puede cortar el show
                if time.perf_counter() - ultimo_error > 5:
                    ultimo_error = time.perf_counter()
                    print("error en el cuadro:", repr(e))

    def _cuadro(self, ahora: float) -> None:
        for s in self.sesiones:
            if s.playing and ahora - s.marca > SIN_NOTICIAS:
                s.t, s.playing, s.redibujar = s.posicion(ahora), False, True
            dibujo = self.dibujos.get(s.song)
            if dibujo and (s.playing or s.redibujar):
                vista = np.clip(s.pintar(dibujo, s.posicion(ahora)), 0, 1)
                s.redibujar = False
                s.enviar_bytes(np.round(vista * 255).astype(np.uint8).tobytes())
        if ahora < self.patron_hasta:
            return self._mandar([patron_de_prueba(self.layout)] * len(self.layout.counts))
        s = self.manda
        dibujo = self.dibujos.get(s.song) if s else None
        if not dibujo or not s.tiras:
            return self._soltar()
        if not s.playing and not s.cuadro:
            return self._mandar([np.zeros((self.layout.n, 3))] * len(self.layout.counts))
        hechos: dict[int, np.ndarray] = {}  # las tiras con el mismo retardo comparten el dibujo
        t, cuadros = s.posicion(ahora), []
        for i, d in enumerate(self.config["devices"]):
            ms = d["retardo_ms"] if s.playing else 0
            if ms not in hechos:
                hechos[ms] = s.pintar(dibujo, t - ms / 1000 * s.rate)
            cuadros.append(hechos[ms] if s.solo in (None, i) else np.zeros((self.layout.n, 3)))
        self._mandar(cuadros)

    def _mandar(self, cuadros: list[np.ndarray]) -> None:
        """cuadros[i] es el cuadro completo del que la tira i toma su parte."""
        c, salida = self.config, []
        for i, d in enumerate(c["devices"]):
            if d["ip"]:
                parte = to_bytes(self.layout.split(cuadros[i])[i], c["brillo"] * d["brillo"], c["gamma"])
                salida.append((d["ip"], d["puerto_ddp"], parte.tobytes()))
        self.sender.send(salida)
        self.encendidas = True

    def _soltar(self) -> None:
        """Un cuadro negro y silencio: WLED vuelve solo a su efecto en 2,5 s."""
        if self.encendidas:
            self._mandar([np.zeros((self.layout.n, 3))] * len(self.layout.counts))
            self.encendidas = False
