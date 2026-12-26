"""Comunicación con WLED: consulta por HTTP, envío de cuadros por DDP y búsqueda en la red."""
from __future__ import annotations

import json
import socket
import struct
import time
import urllib.request

DDP_PORT = 4048
MAX_DATA = 1440  # 480 LEDs RGB por paquete


def ddp_packets(rgb: bytes, seq: int) -> list[bytes]:
    out = []
    for off in range(0, len(rgb), MAX_DATA):
        chunk = rgb[off:off + MAX_DATA]
        last = off + MAX_DATA >= len(rgb)
        flags = 0x40 | (0x01 if last else 0x00)  # versión 1 + "push" en el último
        out.append(struct.pack("!BBBBLH", flags, seq & 0x0F, 0x0B, 0x01, off, len(chunk)) + chunk)
    return out


class DDPSender:
    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.seq = 0
        self._addr: dict[str, str] = {}

    def resolver(self, hosts: list[str]) -> None:
        """Busca las direcciones de los nombres (wled-tv.local). Puede tardar: nunca desde el hilo que manda."""
        for host in {h.split(":")[0].strip() for h in hosts} - {""}:
            try:
                self._addr[host] = socket.gethostbyname(host)
            except (OSError, UnicodeError):
                pass

    def send(self, targets: list[tuple[str, int, bytes]]) -> None:
        """targets: (ip o ip:puerto_http, puerto_ddp, bytes RGB). Se mandan seguidos."""
        self.seq = self.seq % 15 + 1
        for ip, port, rgb in targets:
            host = ip.split(":")[0].strip()
            addr = self._addr.get(host)
            if not addr:
                continue
            try:
                for pkt in ddp_packets(rgb, self.seq):
                    self.sock.sendto(pkt, (addr, port))
            except OSError:
                pass  # red caída un instante: se pierde un cuadro y sigue


def _json(ip: str, ruta: str, timeout: float) -> dict:
    with urllib.request.urlopen(f"http://{ip.strip()}{ruta}", timeout=timeout) as r:
        return json.load(r)


def probe(ip: str, timeout: float = 2.0) -> dict:
    """Lee un WLED (cantidad de LEDs, nombre, versión, señal, brillo propio). Solo consulta."""
    si = _json(ip, "/json/si", timeout)
    info, estado = si["info"], si["state"]
    return {"ip": ip.strip(), "nombre": info.get("name", "WLED"),
            "leds": int(info["leds"]["count"]), "version": info.get("ver", "?"),
            "senal": (info.get("wifi") or {}).get("signal"), "brillo": estado.get("bri")}


def ajustes(ip: str, timeout: float = 3.0) -> dict:
    """Lo que tiene configurado: ahorro de energía del Wi-Fi y tope de corriente. La app solo lo lee, nunca lo cambia."""
    cfg = _json(ip, "/json/cfg", timeout)
    led = (cfg.get("hw") or {}).get("led") or {}
    salidas = led.get("ins") or [{}]
    return {"ahorro": bool((cfg.get("wifi") or {}).get("sleep")), "tope_ma": int(led.get("maxpwr") or 0),
            "ma_led": int(salidas[0].get("ledma") or 55), "brillo_maximo": bool(((cfg.get("if") or {}).get("live") or {}).get("maxbri"))}


def discover(seconds: float = 3.0) -> list[dict]:
    """Busca controladores WLED anunciados por mDNS (_wled._tcp)."""
    from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

    found: dict[str, str] = {}

    class Listener(ServiceListener):
        def add_service(self, zc, type_, name):
            info = zc.get_service_info(type_, name, timeout=1500)
            if info and info.parsed_addresses():
                ipv4 = [a for a in info.parsed_addresses() if ":" not in a]
                if ipv4:
                    port = "" if info.port in (80, None) else f":{info.port}"
                    found[ipv4[0] + port] = name.split(".")[0]

        def update_service(self, *a):
            pass

        def remove_service(self, *a):
            pass

    zc = Zeroconf()
    try:
        ServiceBrowser(zc, "_wled._tcp.local.", Listener())
        time.sleep(seconds)
    finally:
        zc.close()
    out = []
    for ip in found:
        try:
            out.append(probe(ip))
        except Exception:
            pass
    return out
