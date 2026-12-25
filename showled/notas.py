"""Las notas de todos los proyectos, junto con lo que el análisis detectó en cada tramo.

    python -m showled.notas
"""
from __future__ import annotations

import argparse
from pathlib import Path

from .config import DEFAULT_CONFIG
from .layout import Layout
from .proyectos import Proyectos
from .score import PARTS, ScoreRenderer

ROOT = Path(__file__).resolve().parent.parent
NOMBRES = {"kicks": "bombo", "snares": "redoble", "hats": "platillos", "highs": "agudo"}


def _hora(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def _detectado(r: ScoreRenderer, a: float, b: float) -> str:
    golpes = [f"{NOMBRES[k]} {n}" for k, v in r.hits.items() if (n := sum(a <= h[0] < b for h in v))]
    cuenta: dict[str, int] = {}
    for inicio, etiqueta in zip(r.slots, r.labels):
        if a - 0.05 <= inicio < b:
            parte = r.part_of.get(int(etiqueta))
            nombre = PARTS[parte][0] if parte is not None else "fondo" if etiqueta >= 0 else "silencio"
            cuenta[nombre] = cuenta.get(nombre, 0) + 1
    sonidos = [f"{k} {n}" for k, n in sorted(cuenta.items(), key=lambda x: -x[1])]
    return f"sección {r.song['sections'][r.section_at(a)]['type']}; golpes: {', '.join(golpes) or 'ninguno'}; " \
           f"medios pulsos: {', '.join(sonidos) or 'ninguno'}"


def informe(p: Proyectos) -> str:
    lineas = []
    for x in p.listar():
        c = p.cargar(x["id"])
        if not c["edicion"]["notas"]:
            continue
        r = ScoreRenderer(c, Layout(DEFAULT_CONFIG["devices"]))
        lineas.append(f"\n{x['title']} (tempo {c['tempo']}, carpeta {p.carpeta(x['id']).name})")
        for n in sorted(c["edicion"]["notas"], key=lambda n: n["desde"]):
            sonido = PARTS[n["parte"]][0] if n["parte"] is not None else "sin sonido elegido"
            lineas.append(f"  {_hora(n['desde'])} a {_hora(n['hasta'])}, {sonido}: {n['texto'] or '(sin texto)'}")
            if n["dibujo"]:
                lineas.append(f"    Dibujo, efecto {n['dibujo']['efecto']}, {'se ve' if n['mostrar'] else 'no se ve'} "
                              f"en el show: {n['dibujo']['tiras']}")
            lineas.append(f"    Detectó: {_detectado(r, n['desde'], n['hasta'])}")
    return "\n".join(lineas).strip() or "Todavía no hay notas."


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Lista las notas de los proyectos")
    ap.add_argument("--proyectos", type=Path, default=ROOT / "proyectos")
    ap.add_argument("--datos", type=Path, default=ROOT / "datos")
    a = ap.parse_args()
    print(informe(Proyectos(a.proyectos, a.datos / "cache")))
