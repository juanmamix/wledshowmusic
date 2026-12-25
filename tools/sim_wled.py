"""Receptor DDP de mentira: cuenta los cuadros que le llegan, para probar sin tiras.

    python tools/sim_wled.py 4048 4049
"""
import select
import socket
import struct
import sys
import time


def abrir(puertos):
    socks = []
    for p in puertos:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", p))
        s.setblocking(False)
        socks.append(s)
    return socks


def leer(socks, segundos):
    """Devuelve {puerto: [(momento, datos RGB), ...]}."""
    out = {s.getsockname()[1]: [] for s in socks}
    fin = time.perf_counter() + segundos
    while (resta := fin - time.perf_counter()) > 0:
        for s in select.select(socks, [], [], resta)[0]:
            pkt = s.recv(2048)
            _, _, _, _, _, largo = struct.unpack("!BBBBLH", pkt[:10])
            out[s.getsockname()[1]].append((time.perf_counter(), pkt[10:10 + largo]))
    return out


if __name__ == "__main__":
    socks = abrir([int(a) for a in sys.argv[1:]] or [4048])
    while True:
        for puerto, cuadros in leer(socks, 1.0).items():
            if cuadros:
                ult = cuadros[-1][1]
                print(f"{puerto}: {len(cuadros)} cuadros/s, {len(ult) // 3} LEDs, brillo máx {max(ult)}")
