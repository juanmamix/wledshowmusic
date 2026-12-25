"""Corre todas las pruebas en paralelo, cada grupo en su proceso.   python tests/correr.py [filtro]"""
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))


def grupos():
    """Una prueba por proceso, salvo las clases que comparten una preparación cara."""
    out = set()
    for f in sorted(AQUI.glob("test_*.py")):
        for suite in unittest.defaultTestLoader.loadTestsFromName(f.stem):
            for t in suite:
                caro = "setUpClass" in vars(type(t))
                out.add(t.id().rsplit(".", 1)[0] if caro else t.id())
    return sorted(out)


def correr(nombre):
    cmd = [sys.executable, str(AQUI / "probar.py")] if nombre == "probar" else [sys.executable, "-m", "unittest", nombre]
    t = time.perf_counter()
    p = subprocess.run(cmd, cwd=AQUI, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return nombre, p.returncode, time.perf_counter() - t, p.stdout + p.stderr


if __name__ == "__main__":
    filtro = sys.argv[1] if len(sys.argv) > 1 else ""
    lista = [g for g in [*grupos(), "probar"] if filtro in g]
    with ThreadPoolExecutor(5) as pool:
        res = list(pool.map(correr, lista))
    for nombre, codigo, seg, salida in res:
        if codigo:
            print(f"===== FALLA {nombre} ({seg:.1f} s)\n{salida[-3000:]}")
    mal = sum(1 for r in res if r[1])
    print(f"{len(res) - mal} grupos bien, {mal} con fallas")
    sys.exit(bool(mal))
