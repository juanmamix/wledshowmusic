"""Configuración de las tiras: valores por defecto y validación."""
from __future__ import annotations

import math

from . import wled

DEFAULT_CONFIG = {
    "devices": [
        # IPs y lados (izquierda, arriba, derecha, abajo) como los dejó la sesión de la PC
        {"nombre": "TV", "ip": "192.168.10.174", "leds": 91, "inicio": 0, "antihorario": False,
         "aspecto": 1.7778, "lados": [16, 29, 16, 30], "orden": 0, "puerto_ddp": wled.DDP_PORT,
         "retardo_ms": 0, "brillo": 1.0},
        {"nombre": "Monitor", "ip": "192.168.10.20", "leds": 47, "inicio": 0, "antihorario": False,
         "aspecto": 1.7778, "lados": [8, 15, 8, 16], "orden": 1, "puerto_ddp": wled.DDP_PORT,
         "retardo_ms": 0, "brillo": 1.0},
    ],
    "brillo": 0.8,
    "estrobos": True,
    "gamma": 2.0,
    "pared_cm": 7,  # de las tiras a la pared: solo cambia la vista previa
}


def _num(v, minimo, maximo, defecto):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return defecto
    return max(minimo, min(maximo, float(v)))


def _lados(lados, leds):
    try:
        lados = [int(x) for x in lados]
    except (TypeError, ValueError):
        return None
    return lados if len(lados) == 4 and min(lados) >= 0 and sum(lados) == leds else None


def clean_config(raw: dict) -> dict:
    """Valida lo que llega de la interfaz; lo que falta toma el valor por defecto."""
    raw = raw if isinstance(raw, dict) else {}
    general = _num(raw.get("retardo_ms"), -500, 500, 0)  # versiones anteriores: uno para todas
    devices = []
    for i, d in enumerate((raw.get("devices") or DEFAULT_CONFIG["devices"])[:8]):
        leds = int(_num(d.get("leds"), 4, 1500, 60))
        devices.append({
            "nombre": str(d.get("nombre") or f"Tira {i + 1}")[:30],
            "ip": str(d.get("ip") or "").strip()[:80],
            "leds": leds,
            "inicio": int(_num(d.get("inicio"), 0, 1500, 0)) % leds,
            "antihorario": bool(d.get("antihorario")),
            "aspecto": _num(d.get("aspecto"), 0.3, 5, 16 / 9),
            "lados": _lados(d.get("lados"), leds),
            "orden": int(_num(d.get("orden"), 0, 8, i)),
            "puerto_ddp": int(_num(d.get("puerto_ddp"), 1, 65535, wled.DDP_PORT)),
            "retardo_ms": round(_num(d.get("retardo_ms"), -500, 500, general)),
            "brillo": _num(d.get("brillo"), 0, 1, 1.0),
        })
    return {
        "devices": devices,
        "brillo": _num(raw.get("brillo"), 0, 1, 0.8),
        "estrobos": bool(raw.get("estrobos", True)),
        "gamma": _num(raw.get("gamma"), 1, 3, 2.0),
        "pared_cm": _num(raw.get("pared_cm"), 3, 20, 7),
    }
