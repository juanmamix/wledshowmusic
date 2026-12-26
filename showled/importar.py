"""Da de alta una canción sin abrir la app. Aparece en la lista de proyectos.

    python -m showled.importar "tema.mp3" --nombre "Mi tema" --secciones "0:intro 0:32:subida 1:10:drop"
"""
from __future__ import annotations

import argparse
from pathlib import Path

from . import stems
from .proyectos import Proyectos, leer_secciones

ROOT = Path(__file__).resolve().parent.parent


def main(args: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Crear un proyecto a partir de una canción")
    ap.add_argument("tema", type=Path)
    ap.add_argument("--nombre")
    ap.add_argument("--secciones", help='por ejemplo "0:intro 0:32:subida 1:10:drop"')
    ap.add_argument("--sin-separar", action="store_true", help="no separar los instrumentos con Demucs")
    ap.add_argument("--proyectos", type=Path, default=ROOT / "proyectos")
    ap.add_argument("--datos", type=Path, default=ROOT / "datos")
    a = ap.parse_args(args)
    p = Proyectos(a.proyectos, a.datos / "cache")
    if repetida := p.buscar(archivo=a.tema):
        print(f"Aviso: esa canción ya está en «{repetida['title']}». Se crea otro proyecto.")
    id = p.crear(a.tema, a.nombre or a.tema.stem, stems=not a.sin_separar and stems.available(), progreso=print,
                 secciones=leer_secciones(a.secciones) if a.secciones else None)
    print("Listo:", p.carpeta(id))


if __name__ == "__main__":
    main()
