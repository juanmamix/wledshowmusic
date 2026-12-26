"""Los efectos que inventa cada uno: un archivo por efecto, junto a los proyectos. Sirven en todas las canciones."""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from pathlib import Path

from .efectos import GRUPOS, limpiar_receta

VERSION = 1
PROPIO = re.compile(r"^mio_[0-9a-f]{8}$")


class Propios:
    def __init__(self, carpeta: Path):
        self.carpeta, self.candado = Path(carpeta), threading.RLock()
        self._leidos: dict[str, tuple[int, dict]] = {}

    def todos(self) -> dict[str, dict]:
        """{id: {nombre, grupo, receta, creado}}, del más viejo al más nuevo. Uno que no se entiende se saltea y no se toca."""
        with self.candado:
            vistos = {}
            for r in self.carpeta.glob("mio_*.json"):
                try:
                    marca = r.stat().st_mtime_ns
                    guardado = self._leidos.get(r.stem)
                    if not guardado or guardado[0] != marca:
                        x = json.loads(r.read_text(encoding="utf-8"))
                        if not PROPIO.match(r.stem) or x["version"] != VERSION:
                            continue
                        guardado = marca, self._limpio(x["nombre"], x["grupo"], x["receta"]) | {"creado": float(x["creado"])}
                    vistos[r.stem] = guardado
                except (OSError, ValueError, KeyError, TypeError):
                    continue
            self._leidos = vistos
            return {k: e for k, (_, e) in sorted(vistos.items(), key=lambda x: (x[1][1]["creado"], x[0]))}

    @staticmethod
    def _limpio(nombre, grupo, receta) -> dict:
        nombre = nombre.strip()[:60] if isinstance(nombre, str) else ""
        if not nombre:
            raise ValueError("Poné un nombre.")
        if grupo not in GRUPOS:
            raise ValueError("Ese grupo no existe")
        return {"nombre": nombre, "grupo": grupo, "receta": limpiar_receta(receta)}

    def guardar(self, id: str | None, nombre: str, grupo: str, receta: dict) -> str:
        """Sin id, crea uno nuevo. Devuelve el id."""
        limpio = self._limpio(nombre, grupo, receta)
        with self.candado:
            antes = self.todos()
            if id is None:
                id, creado = "mio_" + uuid.uuid4().hex[:8], time.time()
            elif id in antes:
                creado = antes[id]["creado"]
            else:
                raise FileNotFoundError("Ese efecto ya no está.")
            self.carpeta.mkdir(parents=True, exist_ok=True)
            tmp = self.carpeta / f"{id}.tmp"
            tmp.write_text(json.dumps({"version": VERSION, **limpio, "creado": creado}, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.carpeta / f"{id}.json")
        return id

    def borrar(self, id: str) -> None:
        """A la papelera de los efectos; no se elimina nada."""
        with self.candado:
            if id not in self.todos():
                raise FileNotFoundError("Ese efecto ya no está.")
            papelera = self.carpeta / ".papelera"
            papelera.mkdir(exist_ok=True)
            (self.carpeta / f"{id}.json").replace(papelera / f"{id}.json")
