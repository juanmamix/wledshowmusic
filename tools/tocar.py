"""Reproduce un tema y manda el show v2 a las tiras reales, sincronizado con el reloj del audio.

    python tools/tocar.py [tema.mp3] [--desde S] [--retardo MS] [--brillo 0..1] [--sin-estrobos]

Sin tema usa tema.mp3 del proyecto. El análisis se guarda en datos/ y se reusa.
--retardo positivo atrasa las luces. Necesita sounddevice (pip install sounddevice)."""
import argparse, pickle, subprocess, sys, threading, time
from pathlib import Path

ap = argparse.ArgumentParser()
ROOT = Path(__file__).resolve().parent.parent
ap.add_argument("tema", nargs="?", default=str(ROOT / "tema.mp3"))
ap.add_argument("--desde", type=float, default=0.0)
ap.add_argument("--retardo", type=float, default=0.0, help="ms; positivo = luces más tarde")
ap.add_argument("--brillo", type=float, default=0.8)
ap.add_argument("--sin-estrobos", action="store_true")
a = ap.parse_args()
sys.path.insert(0, str(ROOT))

import numpy as np
import sounddevice as sd
from showled import analysis, wled
from showled.layout import Layout
from showled.preview import apply_sections
from showled.render import to_bytes
from showled.score import ScoreRenderer
from showled.server import DEFAULT_CONFIG
from showled.sources import ffmpeg_path

SECCIONES = ("0:intro 0:26:calma 0:32.4:estrofa 0:54.9:subida 1:10.5:drop 1:47.2:calma 1:48.8:drop "
             "2:17.6:drop 2:43.2:coro 2:46:calma 2:49.6:subida 2:56:drop 3:02.3:final")
ff = ffmpeg_path()
cache = ROOT / "datos" / (Path(a.tema).stem + ".analisis.pkl")
cache.parent.mkdir(exist_ok=True)
if cache.exists():
    song = pickle.loads(cache.read_bytes())
else:
    print("Analizando el tema (una sola vez)...")
    song = analysis.analyze(analysis.decode(a.tema, ff), None, print)
    cache.write_bytes(pickle.dumps(song))
song["theme"] = "dubstep" if 136 <= song["tempo"] <= 156 else "neon"
if Path(a.tema).stem == "tema":
    apply_sections(song, SECCIONES)
print(f"tempo {song['tempo']:.1f}, {len(song['sections'])} secciones, tema de color {song['theme']}")

cfg = DEFAULT_CONFIG
layout = Layout(cfg["devices"])
renderer = ScoreRenderer(song, layout, strobes=not a.sin_estrobos)

SR = 48000
raw = subprocess.run([ff, "-v", "error", "-ss", str(a.desde), "-i", a.tema, "-f", "f32le", "-ac", "2",
                      "-ar", str(SR), "-"], capture_output=True, check=True).stdout
audio = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)
pos = 0
done = threading.Event()


def cb(out, frames, tinfo, status):
    global pos
    chunk = audio[pos:pos + frames]
    out[:len(chunk)] = chunk
    out[len(chunk):] = 0
    pos += frames
    if pos >= len(audio):
        raise sd.CallbackStop


sender = wled.DDPSender()
sender.resolver([d["ip"] for d in cfg["devices"]])
stream = sd.OutputStream(samplerate=SR, channels=2, dtype="float32", callback=cb,
                         finished_callback=done.set, latency="low")
lat = stream.latency
print(f"latencia de audio {lat * 1000:.0f} ms. Ctrl+C para cortar.")
targets = cfg["devices"]
try:
    stream.start()
    t0 = time.monotonic()
    nxt = t0
    last_print = -10
    while not done.is_set():
        nxt = max(nxt + 1 / 45, time.monotonic())
        time.sleep(max(0.0, nxt - time.monotonic()))
        # posición que suena ahora: lo entregado al dispositivo menos lo que está en el buffer
        t = a.desde + pos / SR - lat - a.retardo / 1000
        if t < a.desde:
            continue
        data = to_bytes(renderer.render(t), a.brillo, cfg["gamma"])
        sender.send([(d["ip"], d["puerto_ddp"], p.tobytes()) for d, p in zip(targets, layout.split(data))])
        if t - last_print >= 10:
            last_print = t
            sec = song["sections"][renderer.section_at(t)]
            print(f"  {int(t // 60)}:{t % 60:04.1f}  {sec['type']}")
except KeyboardInterrupt:
    pass
finally:
    stream.stop(); stream.close()
    sender.send([(d["ip"], d["puerto_ddp"], bytes(3 * d["leds"])) for d in targets])
    print("Fin, tiras apagadas.")
