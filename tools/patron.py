"""Patrón de prueba por lado en las tiras reales, con el código de la v2.

    python tools/patron.py [segundos]

Izquierda amarillo, arriba azul, derecha verde, abajo rojo; LED 0 blanco y los dos
siguientes violeta (marcan el sentido). Usa las tiras de DEFAULT_CONFIG en showled/server.py."""
import sys, time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30
sys.path.insert(0, str(root))
import numpy as np
from showled.config import DEFAULT_CONFIG
from showled.layout import Layout
from showled.render import to_bytes
from showled import wled
from showled.motor import patron_de_prueba

cfg = DEFAULT_CONFIG
L = Layout(cfg["devices"])
frame = patron_de_prueba(L)
data = to_bytes(frame, 0.5, cfg["gamma"])
sender = wled.DDPSender()
sender.resolver([d["ip"] for d in cfg["devices"]])
end = time.monotonic() + secs
print(f"Mandando patrón {secs:.0f}s a", [d["ip"] for d in cfg["devices"]])
while time.monotonic() < end:
    sender.send([(d["ip"], d["puerto_ddp"], p.tobytes()) for d, p in zip(cfg["devices"], L.split(data))])
    time.sleep(1 / 30)
sender.send([(d["ip"], d["puerto_ddp"], bytes(3 * d["leds"])) for d in cfg["devices"]])
print("Listo, apagado.")
