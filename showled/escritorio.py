"""Arranque desde el ícono: sin consola, una sola copia y con los errores a la vista."""
from __future__ import annotations

import asyncio
import ctypes
import json
import os
import sys
import time
import traceback
import urllib.request
import webbrowser

MUTEX = "Local\\ShowDeLuces"
YA_EXISTE = 183  # ERROR_ALREADY_EXISTS


def buscar_abierta(puertos) -> str | None:
    for p in puertos:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/ping", timeout=0.5) as r:
                if json.load(r).get("app") == "showled":
                    return f"http://127.0.0.1:{p}"
        except (OSError, ValueError, AttributeError):
            continue
    return None


def soy_la_primera(nombre: str = MUTEX):
    """Devuelve algo que hay que conservar mientras la app viva, o None si ya hay otra copia."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    mutex = k.CreateMutexW(None, False, nombre)
    if ctypes.get_last_error() == YA_EXISTE:
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        k.CloseHandle(mutex)
        return None
    return mutex


def arrancar(a) -> None:
    puertos = list(range(a.puerto, a.puerto + 11))
    a.datos.mkdir(parents=True, exist_ok=True)
    registro = a.datos / "app.log"
    mutex = None
    try:
        # la anterior puede estar terminando de abrirse, o de cerrarse
        limite = time.monotonic() + 40
        while not (mutex := soy_la_primera()):
            if url := buscar_abierta(puertos):
                if not a.sin_navegador:
                    webbrowser.open(url)
                return
            if time.monotonic() > limite:
                raise RuntimeError("Hay otra copia de la app que no responde. Cerrala desde el Administrador de tareas "
                                   "(se llama pythonw.exe) y probá de nuevo.")
            time.sleep(0.4)
        # recién ahora: el registro es de la copia que queda abierta
        sys.stdout = sys.stderr = open(registro, "w", encoding="utf-8", buffering=1)
        print(time.strftime("%d/%m/%Y %H:%M:%S"), "Arrancando")
        from .__main__ import CERRAR_SOLO, servir
        asyncio.run(servir(a, puertos, CERRAR_SOLO))
        print(time.strftime("%d/%m/%Y %H:%M:%S"), "Cerrada")
    except Exception as e:
        if mutex:
            traceback.print_exc()
        ctypes.windll.user32.MessageBoxW(None, f"No se pudo abrir la app.\n\n{e}\n\nEl detalle está en:\n{registro}",
                                         "Show de luces", 0x10)
    sys.stdout and sys.stdout.flush()
    os._exit(0)  # un análisis a medias no tiene que dejar la app colgada
