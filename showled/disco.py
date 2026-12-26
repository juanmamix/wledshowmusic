"""Guardar sin dejar archivos a medias."""
from __future__ import annotations

import json
import time
from pathlib import Path


def escribir(ruta: Path, datos: dict) -> None:
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    insistir(lambda: tmp.replace(ruta))


def insistir(accion):
    """Windows puede tener un archivo tomado un instante (antivirus, explorador)."""
    for espera in (0.05, 0.1, 0.2, 0.4, 0.8, None):
        try:
            return accion()
        except PermissionError:
            if espera is None:
                raise ValueError("Windows tiene abierta esa carpeta. Cerrala y probá de nuevo.") from None
            time.sleep(espera)
