"""python -m showled  -> abre la app en http://127.0.0.1:8765

Con --escritorio (lo usa el ícono) corre sin consola, con registro en datos/app.log.
"""
from __future__ import annotations

import argparse
import asyncio
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUERTO = 8765
CERRAR_SOLO = 600.0  # segundos sin ninguna página abierta


async def servir(a, puertos, cerrar_solo=None) -> None:
    from aiohttp import web

    from .server import make_app

    def sin_ruido(loop, contexto):
        # Windows avisa así cada vez que el navegador corta una conexión: no es un error de la app
        if not isinstance(contexto.get("exception"), ConnectionResetError):
            loop.default_exception_handler(contexto)

    asyncio.get_running_loop().set_exception_handler(sin_ruido)
    app = make_app(a.datos, a.lan, a.proyectos, cerrar_solo)
    runner = web.AppRunner(app, shutdown_timeout=2.0)
    await runner.setup()
    try:
        for puerto in puertos:
            try:
                await web.TCPSite(runner, "0.0.0.0" if a.lan else "127.0.0.1", puerto).start()
                break
            except OSError as e:  # lo está usando otro programa
                error = e
        else:
            raise RuntimeError(f"No hay ningún puerto libre entre {puertos[0]} y {puertos[-1]}.") from error
        url = f"http://127.0.0.1:{puerto}"
        print("Abierta en", url, flush=True)
        if not a.sin_navegador:
            webbrowser.open(url)
        await app["cerrar"].wait()
    finally:
        await runner.cleanup()


def main(args: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Show de luces para tiras WLED")
    ap.add_argument("--puerto", type=int, default=PUERTO)
    ap.add_argument("--datos", type=Path, default=ROOT / "datos", help="configuración, registro y archivos temporales")
    ap.add_argument("--proyectos", type=Path, default=ROOT / "proyectos", help="carpeta de los proyectos")
    ap.add_argument("--lan", action="store_true", help="permitir abrirla desde otro equipo de la red")
    ap.add_argument("--sin-navegador", action="store_true")
    ap.add_argument("--escritorio", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(args)
    if a.escritorio:
        from .escritorio import arrancar
        return arrancar(a)
    try:
        asyncio.run(servir(a, [a.puerto]))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
