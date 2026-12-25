"""Servidor del spike: sirve la carpeta por HTTP y reenvía cuadros del navegador a WLED por UDP.

Uso: python server.py   -> abrir http://localhost:8765
El navegador manda por WebSocket (puerto 8766) un mensaje binario por cuadro:
  [strip_index(1 byte)] + RGB * leds
y se reenvía como paquete DRGB (protocolo realtime de WLED) al ESP correspondiente.
"""
import asyncio, json, socket, threading, http.server, functools, os
import websockets

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, "config.json")))
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
TIMEOUT_S = 2  # WLED vuelve a su efecto normal 2 s después del último paquete


def send(strip, rgb: bytes):
    ip = CFG["strips"][strip]["ip"]
    # DRGB: byte0=2 (DRGB), byte1=timeout s, luego RGB...
    sock.sendto(bytes([2, TIMEOUT_S]) + rgb, (ip, 21324))


async def handler(ws):
    async for msg in ws:
        if isinstance(msg, bytes) and len(msg) > 1:
            send(msg[0], msg[1:])


async def ws_main():
    async with websockets.serve(handler, "localhost", 8766, max_size=2**16):
        await asyncio.Future()


def http_main():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    http.server.ThreadingHTTPServer(("localhost", 8765), h).serve_forever()


if __name__ == "__main__":
    threading.Thread(target=http_main, daemon=True).start()
    print("Preview: http://localhost:8765   (WS a WLED en :8766)")
    asyncio.run(ws_main())
