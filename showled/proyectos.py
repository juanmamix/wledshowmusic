"""Proyectos en disco: una carpeta por canción, con nombre reconocible.

    proyectos/Mi tema/cancion.mp3     la canción
                      analisis.json   lo automático; se puede rehacer
                      analisis-otro.json   el que no se está usando, si se volvió a analizar
                      proyecto.json   nombre y todo lo corregido a mano
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

import numpy as np

from . import analysis, audio, paleta, ritmo, stems as separador, visible
from .config import DEFAULT_CONFIG
from .disco import escribir as _escribir, insistir as _insistir
from .edicion import CAMPOS, VACIA, armar_secciones, limpiar
from .layout import Layout
from .render import TYPES
from .score import VOCES, ScoreRenderer
from .propios import PROPIO, Propios
from .sources import MEDIA_EXT

VERSION = 1
PAPELERA = ".papelera"
OTRO = "analisis-otro.json"
# lo que habla de las letras o del pulso de un análisis: cada análisis tiene lo suyo
DEL_ANALISIS = ("stems", "reparto", "reparto_de", "reparto_manual", "compas", "partes", "partes_nuevo", "sonidos", "bloques")
ID_RE = re.compile(r"^[0-9a-f]{16}$")
RESERVADOS = {"con", "prn", "aux", "nul", *(f"{p}{n}" for p in ("com", "lpt") for n in range(1, 10))}


def nombre_de_carpeta(nombre: str) -> str:
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", nombre)[:80].strip().rstrip(". ").lstrip(". ")
    if not limpio:
        return "Canción"
    return limpio + "_" if limpio.split(".")[0].strip().lower() in RESERVADOS else limpio


def leer_secciones(texto: str) -> list[dict]:
    """"0:intro 0:32:subida 1:10.5:drop" -> [{"start", "type"}]"""
    out = []
    for item in texto.replace(",", " ").split():
        *reloj, tipo = item.split(":")
        try:
            segundos = 0.0
            for parte in reloj:
                segundos = segundos * 60 + float(parte)
        except ValueError:
            reloj = []
        if tipo not in TYPES or not reloj:
            raise ValueError(f"Sección inválida: {item} (tipos: {', '.join(TYPES)})")
        out.append({"start": segundos, "type": tipo})
    return out


def marca(analisis: dict) -> list:
    """Con qué análisis se hizo un reparto. Los del motor 1 se guardaban sin decirlo."""
    motor = analisis.get("motor", 1)
    return [analisis["version"], analisis["stems"], *([motor] if motor > 1 else [])]


def huella(archivo: Path) -> str:
    h = hashlib.sha1()
    with open(archivo, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _mismo_uno(antes: dict, nuevo: dict) -> int:
    """El corrimiento del compás que deja el "1" donde estaba, si se había corregido a mano."""
    if not antes["compas"] or abs(antes["tempo"] / nuevo["tempo"] - 1) > 0.03:
        return 0  # si cambió el tempo, los compases son otros
    k = (antes["downbeat"] + antes["compas"]) % 4
    beats = np.asarray(nuevo["beats"])
    votos = [(int(np.abs(beats - t).argmin()) - nuevo["downbeat"]) % 4 for t in antes["beats"][k::4]]
    return int(np.bincount(votos, minlength=4).argmax())


def _mismas_letras(antes: dict, nuevo: dict, reparto: dict) -> dict:
    """Le deja cada letra al sonido nuevo que más coincide en el tiempo con el que la tenía."""
    from scipy.optimize import linear_sum_assignment

    viejo = ScoreRenderer({**antes, "sonidos": []}, Layout(DEFAULT_CONFIG["devices"]))
    etiquetas = sorted(int(e) for e in reparto)
    if not etiquetas:
        return reparto
    juntos = np.zeros((len(etiquetas), len(VOCES)))
    for i, e in enumerate(etiquetas):
        juntos[i, VOCES.index(reparto[str(e)])] = 0.5  # sin coincidencias, la que le tocaría en un tema nuevo
        for t, otra in zip(nuevo["voices"]["slots"], nuevo["voices"]["labels"]):
            if otra == e and (parte := viejo.voice(t + 0.05)[0]) >= 0:
                juntos[i, VOCES.index(parte)] += 1
    return {str(etiquetas[i]): VOCES[j] for i, j in zip(*linear_sum_assignment(-juntos))}


class Proyectos:
    def __init__(self, raiz: Path, cache: Path):
        self.raiz, self.cache = Path(raiz), Path(cache)
        self._leido: tuple | None = None
        self.propios = Propios(self.raiz / ".efectos")
        self.raiz.mkdir(parents=True, exist_ok=True)
        self.candado, self.candado_wav = threading.RLock(), threading.Lock()
        for resto in self.raiz.glob(".tmp-*"):  # altas que se cortaron; las de hoy pueden estar en curso
            if time.time() - resto.stat().st_mtime > 86400:
                shutil.rmtree(resto, ignore_errors=True)

    # ---------- buscar ----------
    def _todos(self):
        """(carpeta, datos) de cada proyecto que se puede leer."""
        for d in self.raiz.iterdir():
            if d.name.startswith(".") or not d.is_dir():
                continue
            try:
                datos = json.loads((d / "proyecto.json").read_text(encoding="utf-8"))
                if ID_RE.match(datos["id"]) and datos["nombre"] and datos["cancion"] and datos["huella"]:
                    yield d, datos
            except (OSError, ValueError, KeyError, TypeError):
                continue

    def _uno(self, id: str) -> tuple[Path, dict]:
        if not ID_RE.match(id or ""):
            raise ValueError("Proyecto inválido")
        for d, datos in self._todos():
            if datos["id"] == id:
                return d, datos
        raise FileNotFoundError("Ese proyecto ya no está en la carpeta.")

    def listar(self) -> list[dict]:
        out = [{"id": x["id"], "title": x["nombre"], "duration": x.get("duracion", 0),
                "creado": x.get("creado", 0), "editado": x.get("editado")} for _, x in self._todos()]
        return sorted(out, key=lambda x: -(x["editado"] or x["creado"]))

    def usos(self) -> dict[str, list[dict]]:
        """Qué canciones usan cada efecto propio: en qué sonidos y en cuántos bloques."""
        out: dict[str, list[dict]] = {}
        for _, x in self._todos():
            suyos: dict[str, list[int]] = {}
            sueltos = [b["efecto"] for b in x.get("bloques") or [] if PROPIO.match(b.get("efecto") or "")]
            for k, p in (x.get("partes_nuevo") or {}).items():
                if PROPIO.match(p.get("efecto") or ""):
                    suyos.setdefault(p["efecto"], []).append(int(k))
            for e in {*suyos, *sueltos}:
                out.setdefault(e, []).append({"id": x["id"], "title": x["nombre"], "partes": sorted(suyos.get(e, [])), "bloques": sueltos.count(e)})
        return out

    def buscar(self, archivo: Path | None = None, origen: str | None = None) -> dict | None:
        marca = huella(archivo) if archivo else None
        for _, x in self._todos():
            if (marca and x.get("huella") == marca) or (origen and x.get("origen") == origen):
                return {"id": x["id"], "title": x["nombre"]}
        return None

    def carpeta(self, id: str) -> Path:
        return self._uno(id)[0]

    def _libre(self, base: Path, nombre: str, propia: Path | None = None) -> Path:
        limpio = nombre_de_carpeta(nombre)
        destino, n = base / limpio, 2
        while destino.exists() and not (propia and destino.samefile(propia)):
            destino, n = base / f"{limpio} ({n})", n + 1
        return destino

    # ---------- alta ----------
    def crear(self, archivo: Path, nombre: str, *, stems: bool = False, secciones: list[dict] | None = None,
              origen: str | None = None, progreso=lambda m: None) -> str:
        archivo = Path(archivo)
        ext = archivo.suffix.lower()
        if ext not in MEDIA_EXT:
            raise ValueError("Formato no soportado: " + (ext or "sin extensión"))
        id = uuid.uuid4().hex[:16]
        tmp = self.raiz / f".tmp-{id}"
        tmp.mkdir()
        try:
            cancion = tmp / ("cancion" + ext)
            shutil.copyfile(archivo, cancion)
            datos = {"version": VERSION, "id": id, "nombre": nombre.strip()[:200] or "Canción",
                     "cancion": cancion.name, "huella": huella(cancion), "origen": origen, "stems": stems,
                     "creado": time.time(), "editado": None}
            progreso("Leyendo el audio")
            audio.wav(cancion, self._ruta_wav(datos))
            analisis = self._analizar(tmp, datos, progreso)
            _escribir(tmp / "analisis.json", analisis)
            datos["duracion"] = analisis["duration"]
            principal = paleta.principal_para(analisis["note"], analisis["presence"])
            datos.update(limpiar({"secciones": secciones or None, "paleta": {"principal": principal, "tipo": "acento"}},
                                 analisis["duration"]))
            self._repartir(datos, analisis)
            _escribir(tmp / "proyecto.json", datos)
            with self.candado:
                _insistir(lambda: tmp.rename(self._libre(self.raiz, datos["nombre"])))
            return id
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise

    def _analizar(self, carpeta: Path, datos: dict, progreso=lambda m: None) -> dict:
        cancion = str(carpeta / datos["cancion"])
        try:
            y = analysis.decode(cancion, audio.ffmpeg_path())
        except RuntimeError as e:
            raise ValueError("No pude leer el audio de ese archivo.") from e
        partes = None
        if datos.get("stems") and separador.available():
            partes = separador.separate(cancion, audio.ffmpeg_path(), progreso, self.cache / datos["huella"])
        return analysis.analyze(y, partes, progreso)

    @staticmethod
    def _repartir(datos: dict, analisis: dict) -> None:
        """Fija qué sonido es A, B, C y D: editar secciones no los tiene que barajar."""
        cancion = {**analisis, "sections": Proyectos._secciones(datos, analisis)}
        parte = ScoreRenderer(cancion, Layout(DEFAULT_CONFIG["devices"])).part_of
        datos["reparto"] = {str(k): int(v) for k, v in parte.items()}
        datos["reparto_de"] = marca(analisis)
        datos["reparto_manual"] = None  # hablaba de las etiquetas del análisis anterior

    @staticmethod
    def _secciones(datos: dict, analisis: dict) -> list[dict]:
        if datos.get("secciones"):
            return armar_secciones(datos["secciones"], analisis["duration"])
        return [dict(s) for s in analisis["sections"]]

    # ---------- abrir y guardar ----------
    def _analisis(self, d: Path, datos: dict) -> dict:
        """El guardado, sin volver a leerlo mientras no cambie: se pide en cada retoque."""
        ruta = d / "analisis.json"
        try:
            marca = (str(ruta), ruta.stat().st_mtime_ns)
            if self._leido and self._leido[0] == marca:
                return self._leido[1]
            analisis = json.loads(ruta.read_text(encoding="utf-8"))
            if analisis["version"] == analysis.VERSION:
                self._leido = (marca, analisis)
                return analisis
        except (OSError, ValueError, KeyError):
            pass
        analisis = self._analizar(d, datos)
        _escribir(ruta, analisis)
        return analisis

    def cargar(self, id: str) -> dict:
        """Análisis más todo lo corregido. No modificar las listas del análisis: se comparten."""
        with self.candado:
            d, datos = self._uno(id)
            analisis = self._analisis(d, datos)
            if datos.get("reparto_de") != marca(analisis):
                self._repartir(datos, analisis)
                _escribir(d / "proyecto.json", datos)
        edicion = {k: datos.get(k, VACIA[k]) for k in CAMPOS}
        if edicion["secciones"]:
            edicion["secciones"] = [{"start": s["start"], "type": s["type"]} for s in edicion["secciones"]]
        figuras = [{"para": "MOMENTO", "desde": n["desde"], "hasta": n["hasta"], **n["dibujo"]}
                   for n in edicion["notas"] if n["mostrar"] and n["dibujo"]]
        medido, ve = self._ritmo(datos), self._visible(datos)
        return {**analisis, "id": id, "ritmo": medido and medido["ritmo"], "visible": ve and ve["visible"], "falta_ritmo": medido is None or ve is None, "efectos_propios": self.propios.todos(), "otro": (d / OTRO).exists() and "otro" in datos, "title": datos["nombre"], "reparto": edicion["reparto_manual"] or datos["reparto"], "edicion": edicion,
                "sections": self._secciones(datos, analisis), "figuras": figuras,
                **{k: edicion[k] for k in ("compas", "medio_tiempo", "paleta", "partes", "golpes", "sonidos", "show", "partes_nuevo", "armado", "bloques", "pistas")}}

    def _cambiar(self, id: str, **cambios) -> None:
        with self.candado:
            d, datos = self._uno(id)
            datos.update(cambios, editado=time.time())
            _escribir(d / "proyecto.json", datos)

    def guardar_edicion(self, id: str, edicion: dict) -> None:
        """La edición completa. Si algo no es válido, no cambia nada."""
        with self.candado:
            self._cambiar(id, **limpiar(edicion, self._uno(id)[1]["duracion"]))

    def poner_efecto(self, id: str, parte: int, efecto: str, donde: str, tamano: str) -> dict:
        """El efecto de un sonido en el show nuevo, sin tocar lo demás. Devuelve el nombre de la canción y qué show usa."""
        with self.candado:
            datos = self._uno(id)[1]
            edicion = {k: datos.get(k, VACIA[k]) for k in CAMPOS}
            partes = edicion["partes_nuevo"] or {}
            edicion["partes_nuevo"] = {**partes, str(parte): {**partes.get(str(parte), {}), "efecto": efecto, "donde": donde, "tamano": tamano}}
            self.guardar_edicion(id, edicion)
        return {"title": datos["nombre"], "show": edicion["show"]}

    def repartir(self, id: str) -> dict:
        """Qué sonidos serían A, B, C y D con las secciones de ahora. Solo lo propone."""
        with self.candado:
            d, datos = self._uno(id)
            propuesta = dict(datos)
            self._repartir(propuesta, self._analisis(d, datos))
        return propuesta["reparto"]

    # ---------- volver a analizar ----------
    def reanalizar(self, id: str, progreso=lambda m: None) -> None:
        """Analiza con el motor de ahora. Lo anterior queda guardado: ver `alternar`."""
        d, datos = self._uno(id)
        if "otro" in datos or self.cargar(id).get("motor", 1) >= analysis.MOTOR:
            raise ValueError("Esta canción ya está analizada con el motor nuevo.")
        nuevo = self._analizar(d, {**datos, "stems": separador.available()}, progreso)  # sin candado: tarda
        with self.candado:
            antes = self.cargar(id)
            d, datos = self._uno(id)
            anterior = {k: datos[k] for k in DEL_ANALISIS if k in datos}
            datos.update(stems=nuevo["stems"], reparto_manual=None, compas=_mismo_uno(antes, nuevo))
            self._repartir(datos, nuevo)
            tocadas = {int(k) for k in {**(datos.get("partes") or {}), **(datos.get("partes_nuevo") or {})}} & set(VOCES)
            if tocadas or datos.get("sonidos"):
                datos["reparto"] = _mismas_letras(antes, nuevo, datos["reparto"])
            datos["otro"], datos["editado"] = anterior, time.time()
            _escribir(d / "analisis-nuevo.json", nuevo)
            _insistir(lambda: (d / "analisis.json").replace(d / OTRO))
            _insistir(lambda: (d / "analisis-nuevo.json").replace(d / "analisis.json"))
            _escribir(d / "proyecto.json", datos)

    def alternar(self, id: str) -> None:
        """Cambia entre el análisis que se usa y el otro, cada uno con sus letras y su compás."""
        with self.candado:
            d, datos = self._uno(id)
            if "otro" not in datos or not (d / OTRO).exists():
                raise ValueError("Este proyecto tiene un solo análisis.")
            actual = {k: datos.pop(k) for k in DEL_ANALISIS if k in datos}
            datos.update({**datos["otro"], "otro": actual, "editado": time.time()})
            paso = d / "analisis-paso.json"
            _insistir(lambda: (d / OTRO).replace(paso))
            _insistir(lambda: (d / "analisis.json").replace(d / OTRO))
            _insistir(lambda: paso.replace(d / "analisis.json"))
            _escribir(d / "proyecto.json", datos)

    # ---------- pistas para escuchar ----------
    def pistas(self, id: str) -> list[str]:
        rutas = separador.rutas(self.cache / self._uno(id)[1]["huella"])
        return [p for p, r in rutas.items() if r.exists()]

    def ruta_pista(self, id: str, pista: str) -> Path:
        ruta = separador.rutas(self.cache / self._uno(id)[1]["huella"]).get(pista)
        if not ruta or not ruta.exists():
            raise ValueError("Esa pista todavía no está separada.")
        return ruta

    def separar(self, id: str, progreso=lambda m: None) -> None:
        """Deja las pistas para escuchar, sin tocar el análisis."""
        d, datos = self._uno(id)
        if len(self.pistas(id)) == len(separador.PISTAS):
            return
        if not separador.available():
            raise ValueError("Para separar las pistas falta instalar Demucs.")
        if datos["duracion"] > separador.LARGA:
            raise ValueError("La canción dura más de 15 minutos: las pistas ocuparían demasiado lugar.")
        separador.separate(str(d / datos["cancion"]), audio.ffmpeg_path(), progreso, self.cache / datos["huella"])

    # ---------- base rítmica del show nuevo ----------
    def _ruta_ritmo(self, datos: dict) -> Path:
        return self.cache / f"{datos['huella']}-ritmo.json"

    def _ruta_visible(self, datos: dict) -> Path:
        return self.cache / f"{datos['huella']}-visible.json"

    @staticmethod
    def _medido(ruta: Path, version: int) -> dict | None:
        try:
            x = json.loads(ruta.read_text(encoding="utf-8"))
            return x if x["version"] == version else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _visible(self, datos: dict) -> dict | None:
        """{"version", "visible": qué pasa el corte del espectrograma, o nada en una mezcla larga}; nada si falta medirlo."""
        return self._medido(self._ruta_visible(datos), visible.VERSION)

    def _ritmo(self, datos: dict) -> dict | None:
        """{"version", "bateria", "ritmo": lo medido o nada si no tiene un pulso parejo}; nada si falta medirlo."""
        return self._medido(self._ruta_ritmo(datos), ritmo.VERSION)

    def medir_ritmo(self, id: str, progreso=lambda m: None) -> None:
        """Lo que usa el show nuevo: tempo exacto, golpes sobre su lugar y qué se ve en el espectrograma. Va a la caché:
        el análisis y lo editado no se tocan."""
        d, datos = self._uno(id)
        if not self._visible(datos):
            progreso("Midiendo qué se ve")
            corta = datos["duracion"] <= ritmo.LARGA  # en una mezcla cada tema tiene su volumen: no hay un solo corte
            ve = visible.medir(analysis.decode(str(d / datos["cancion"]), audio.ffmpeg_path(), visible.SR)) if corta else None
            self.cache.mkdir(parents=True, exist_ok=True)
            _escribir(self._ruta_visible(datos), {"version": visible.VERSION, "visible": ve})
        if self._ritmo(datos):
            return
        cancion, bateria, voz, medido = str(d / datos["cancion"]), None, None, None
        if datos["duracion"] <= ritmo.LARGA:
            y = analysis.decode(cancion, audio.ffmpeg_path())
            guardadas = separador.rutas(self.cache / datos["huella"])
            if guardadas["bateria"].exists():
                bateria, voz = (analysis.decode(str(guardadas[k]), audio.ffmpeg_path()) if guardadas[k].exists() else None for k in ("bateria", "voz"))
            elif separador.available():
                pistas = separador.separate(cancion, audio.ffmpeg_path(), progreso)
                bateria, voz = pistas["drums"], pistas["vocals"]
            progreso("Midiendo el ritmo")
            medido = ritmo.analizar(y, bateria, voz)
        self.cache.mkdir(parents=True, exist_ok=True)
        _escribir(self._ruta_ritmo(datos), {"version": ritmo.VERSION, "bateria": bateria is not None, "ritmo": medido})

    def renombrar(self, id: str, nombre: str) -> None:
        nombre = nombre.strip()[:200]
        if not nombre:
            raise ValueError("Poné un nombre.")
        with self.candado:
            d, _ = self._uno(id)
            _insistir(lambda: d.rename(self._libre(self.raiz, nombre, propia=d)))
            self._cambiar(id, nombre=nombre)

    def duplicar(self, id: str) -> str:
        with self.candado:
            d, datos = self._uno(id)
            nuevo = uuid.uuid4().hex[:16]
            tmp = self.raiz / f".tmp-{nuevo}"
            try:
                shutil.copytree(d, tmp)
                datos.update(id=nuevo, nombre=datos["nombre"] + " (copia)", creado=time.time(), editado=None)
                _escribir(tmp / "proyecto.json", datos)
                _insistir(lambda: tmp.rename(self._libre(self.raiz, datos["nombre"])))
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
            return nuevo

    def borrar(self, id: str) -> None:
        """A la papelera; no se elimina nada."""
        with self.candado:
            d, datos = self._uno(id)
            papelera = self.raiz / PAPELERA
            papelera.mkdir(exist_ok=True)
            _insistir(lambda: d.rename(self._libre(papelera, d.name)))
            if not any(x["huella"] == datos["huella"] for _, x in self._todos()):
                for copia in (self._ruta_wav(datos), self._ruta_ritmo(datos), self._ruta_visible(datos), *separador.rutas(self.cache / datos["huella"]).values()):
                    try:
                        copia.unlink(missing_ok=True)  # se rehacen solas
                    except OSError:
                        pass  # todavía está sonando en alguna página

    # ---------- audio para el navegador ----------
    def _ruta_wav(self, datos: dict) -> Path:
        return self.cache / f"{datos['huella']}.wav"

    def wav(self, id: str) -> Path:
        d, datos = self._uno(id)
        ruta = self._ruta_wav(datos)
        with self.candado_wav:  # el navegador pide el audio varias veces a la vez
            return ruta if ruta.exists() else audio.wav(d / datos["cancion"], ruta)
