"""Genera un video de cómo se vería el show en las tiras, con el audio del tema.

    python -m showled.preview tema.mp3
    python -m showled.preview tema.mp4 --salida vista.mp4 --desde 60 --hasta 90
    python -m showled.preview tema.mp3 --foto pieza.jpg --pantalla 0.1,0.3,0.4,0.25 --pantalla 0.6,0.4,0.2,0.14

El video muestra el tiempo y la sección, así los cambios se pueden pedir con el segundo exacto.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from bisect import bisect_right
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import analysis, stems
from .layout import Layout, default_sides
from .render import THEMES, TYPES
from .score import GOLPES, PARTS, ScoreRenderer
from .server import DEFAULT_CONFIG, clean_config
from .sources import ffmpeg_path

W, H = 1280, 720
GW, GH = 320, 180  # resolución del halo
SECTION_COLORS = {"intro": (70, 70, 110), "estrofa": (40, 110, 160), "coro": (130, 60, 170),
                  "subida": (190, 130, 30), "drop": (200, 40, 80), "calma": (40, 130, 100),
                  "final": (80, 80, 80)}


def _font(size: int):
    """Una fuente con acentos; la de Pillow por defecto no trae la Í."""
    for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def screen_rects(devices: list[dict]) -> list[tuple[float, float, float, float]]:
    """Rectángulos (x, y, ancho, alto) en píxeles. Con dos tiras: TV grande a la
    izquierda y monitor a la derecha, un poco más abajo."""
    order = sorted(range(len(devices)), key=lambda i: devices[i]["orden"])
    rects = [None] * len(devices)
    if len(devices) == 2:
        boxes = [(90, 40, 500), (810, 104, 400)]
    else:
        step = (W - 140) / len(devices)
        boxes = [(70 + k * step, 120, step - 70) for k in range(len(devices))]
    for i, (x, y, w) in zip(order, boxes):
        h = min(w / devices[i]["aspecto"], 320)
        rects[i] = (x, y, h * devices[i]["aspecto"], h)
    return rects


def led_points(layout: Layout, rects, out: float = 7.0) -> np.ndarray:
    pts = []
    for i, (x, y, w, h) in enumerate(rects):
        mask = layout.dev == i
        u, v = layout.u[mask], layout.v[mask]
        px = x - out + u * (w + 2 * out)
        py = y - out + (1 - v) * (h + 2 * out)
        pts.append(np.stack([px, py], axis=1))
    return np.concatenate(pts)


def _partes(song: dict) -> list:
    """Las que puede tener ese show: el "snare 2" está solo cuando se midió la base rítmica."""
    return [p for i, p in enumerate(PARTS) if GOLPES.get(i) != "snares2" or "snares2" in song]


class Painter:
    def __init__(self, layout: Layout, devices: list[dict], rects=None, photo: str | None = None):
        self.devices = devices
        self.rects = rects or screen_rects(devices)
        self.points = led_points(layout, self.rects)
        gy, gx = np.mgrid[0:GH, 0:GW]
        gx = (gx + 0.5) * W / GW
        gy = (gy + 0.5) * H / GH
        d2 = (gx.reshape(-1, 1) - self.points[:, 0]) ** 2 + (gy.reshape(-1, 1) - self.points[:, 1]) ** 2
        # halo chico e intenso + resplandor amplio en la "pared"
        self.weights = (0.30 * np.exp(-d2 / (2 * 16.0 ** 2)) + 0.055 * np.exp(-d2 / (2 * 60.0 ** 2))).astype(np.float32)
        if photo:
            img = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
            img = ImageOps.pad(img, (W, H), color=(0, 0, 0))
            self.background = np.asarray(img, dtype=np.float32) * 0.22  # pieza a oscuras
        else:
            self.background = np.full((H, W, 3), (9, 9, 13), dtype=np.float32)
        self.photo = bool(photo)
        self.first = min(range(len(devices)), key=lambda i: devices[i]["orden"])
        self.panel = None
        self.score: ScoreRenderer | None = None
        self.font = _font(34)
        self.small = _font(18)
        self.tiny = _font(14)
        self.times: dict[str, list[float]] = {}

    def frame(self, colors: np.ndarray, t: float, song: dict, section: dict, clip=None) -> Image.Image:
        if not self.times:
            self.times = {k: [e[0] for e in song[k]] for k in ("kicks", "snares", "hats")}
        glow = (self.weights @ colors.astype(np.float32)).reshape(GH, GW, 3)
        glow = 255 * (1 - np.exp(-1.6 * glow))
        big = np.asarray(Image.fromarray(glow.astype(np.uint8)).resize((W, H), Image.BILINEAR), dtype=np.float32)
        img = Image.fromarray(np.clip(self.background + big, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img)
        for dev, (x, y, w, h) in zip(self.devices, self.rects):
            if not self.photo:
                d.rectangle([x, y, x + w, y + h], fill=(14, 14, 18), outline=(45, 45, 55), width=2)
                d.text((x, y + h + 28), f"{dev['nombre']} · {dev['leds']} LEDs", font=self.small,
                       fill=(90, 90, 105))
        if clip is not None:  # el videoclip dentro de la primera pantalla
            x, y, w, h = self.rects[self.first]
            img.paste(clip, (int(x + w / 2 - clip.width / 2), int(y + h / 2 - clip.height / 2)))
        rgb = (np.clip(colors, 0, 1) * 255).astype(np.uint8)
        for (px, py), c in zip(self.points, rgb):
            if c.max() > 14:
                d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=tuple(int(v) for v in c))
        self._hud(img, t, song, section)
        return img

    def _timeline(self, song: dict) -> Image.Image:
        """Línea de tiempo fija: secciones, curvas y golpes. Se dibuja una sola vez."""
        width, dur = W - 80, song["duration"]
        img = Image.new("RGB", (width, 190), (16, 16, 22))
        d = ImageDraw.Draw(img)
        for s in song["sections"]:
            a, b = s["start"] / dur * width, s["end"] / dur * width
            d.rectangle([a, 0, b - 2, 24], fill=SECTION_COLORS[s["type"]])
            if b - a > 44:
                d.text((a + 3, 2), f"{int(s['start'] // 60)}:{int(s['start'] % 60):02d}",
                       font=self.tiny, fill=(225, 225, 235))
        score = self.score
        step = 0.04
        times = np.arange(0, dur, step)
        rows = np.array([score.levels(float(t)) for t in times]).T
        for k, (name, _, color) in enumerate(_partes(song)):
            y = 30 + k * 20
            rgb = tuple(int(255 * c) for c in color)
            for t, v in zip(times, rows[k]):
                if v > 0.25:
                    x = int(t / dur * width)
                    d.line([(x, y + 15), (x, y + 15 - 13 * min(1.0, float(v)))], fill=rgb)
            d.text((4, y + 1), name, font=self.tiny, fill=(150, 150, 165))
        return img

    def _hud(self, img: Image.Image, t: float, song: dict, section: dict) -> None:
        if self.panel is None:
            self.panel = self._timeline(song)
        d = ImageDraw.Draw(img)
        d.text((40, 426), f"{int(t // 60)}:{t % 60:04.1f}", font=self.font, fill=(235, 235, 245))
        d.text((190, 426), section["type"].upper(), font=self.font,
               fill=tuple(min(255, c + 60) for c in SECTION_COLORS[section["type"]]))
        # leyenda: cada figura con su color, encendida cuando suena
        if self.score:
            for k, ((name, place, color), level) in enumerate(zip(_partes(song), self.score.levels(t))):
                col, row = k % 4, k // 4
                x, y = 400 + col * 212, 420 + row * 43
                level = float(np.clip(level, 0, 1))
                rgb = tuple(int(255 * c) for c in color)
                d.rectangle([x, y, x + 204, y + 38], outline=rgb, width=2,
                            fill=tuple(int(21 + (c - 21) * level) for c in rgb))
                dark = level > 0.5
                d.text((x + 102, y + 11), name, font=self.small, anchor="mm",
                       fill=(10, 10, 14) if dark else (225, 225, 235))
                d.text((x + 102, y + 28), place, font=self.tiny, anchor="mm",
                       fill=(10, 10, 14) if dark else (150, 150, 165))
        img.paste(self.panel, (40, 510))
        x = 40 + t / song["duration"] * (W - 80)
        d.rectangle([x - 1, 508, x + 1, 702], fill=(255, 255, 255))


class Clip:
    """Lee los cuadros del videoclip, achicados para que entren en la pantalla."""

    def __init__(self, media: str, ff: str, size: tuple[int, int], fps: int, start: float, duration: float):
        w, h = (size[0] // 2) * 2, (size[1] // 2) * 2
        self.size, self.last = (w, h), None
        vf = (f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,"
              f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2")
        self.proc = subprocess.Popen(
            [ff, "-v", "error", "-ss", str(start), "-t", str(duration), "-i", media, "-an",
             "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)

    def next(self) -> Image.Image | None:
        data = self.proc.stdout.read(self.size[0] * self.size[1] * 3)
        if len(data) == self.size[0] * self.size[1] * 3:
            self.last = Image.frombytes("RGB", self.size, data).point(lambda v: int(v * 0.75))
        return self.last

    def close(self):
        self.proc.kill()
        self.proc.wait()


def has_video(media: str, ff: str) -> bool:
    """True si el archivo trae imagen en movimiento (la tapa de un MP3 no cuenta)."""
    info = subprocess.run([ff, "-hide_banner", "-i", media], capture_output=True, text=True, errors="replace").stderr
    return any("Video:" in line and "attached pic" not in line for line in info.splitlines())


def apply_sections(song: dict, spec: str) -> None:
    """Reemplaza las secciones por las que indique el usuario: "0:intro 0:32:subida 1:10:drop"."""
    marks = []
    for item in spec.replace(",", " ").split():
        *clock, kind = item.split(":")
        if kind not in TYPES or not clock:
            raise ValueError(f"Sección inválida: {item} (tipos: {', '.join(TYPES)})")
        seconds = 0.0
        for part in clock:
            seconds = seconds * 60 + float(part)
        marks.append((seconds, kind))
    marks.sort()
    marks[0] = (0.0, marks[0][1])
    ends = [m[0] for m in marks[1:]] + [song["duration"]]
    groups = {k: i for i, k in enumerate(TYPES)}
    song["sections"] = [{"start": a, "end": b, "type": k, "group": groups[k], "level": 0.5}
                        for (a, k), b in zip(marks, ends) if a < b]


def make_video(media: str, out: str, config: dict, *, rects=None, photo=None, start=0.0, end=None,
               fps=30, use_stems=False, theme=None, sections=None, figures=None, progress=print) -> dict:
    ff = ffmpeg_path()
    y = analysis.decode(media, ff)
    st = stems.separate(media, ff, progress) if use_stems else None
    song = analysis.analyze(y, st, progress)
    song["theme"] = theme or ("dubstep" if 136 <= song["tempo"] <= 156 else "neon")
    if sections:
        apply_sections(song, sections)
    devices = config["devices"]
    layout = Layout(devices)
    renderer = ScoreRenderer(song, layout, strobes=config["estrobos"], figures=figures)
    pixel_rects = [(x * W, yy * H, w * W, h * H) for x, yy, w, h in rects] if rects else None
    painter = Painter(layout, devices, pixel_rects, photo)
    painter.score = renderer
    end = min(end or song["duration"], song["duration"])
    progress(f"Armando el video ({end - start:.0f} s)")
    cmd = [ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", "-ss", str(start), "-t", str(end - start), "-i", media,
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
           "-maxrate", "900k", "-bufsize", "1800k",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out]
    clip = None
    if has_video(media, ff):
        _, _, w, h = painter.rects[painter.first]
        clip = Clip(media, ff, (int(w) - 8, int(h) - 8), fps, start, end - start)
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(int((end - start) * fps)):
            t = start + i / fps
            section = song["sections"][renderer.section_at(t)]
            picture = clip.next() if clip else None
            p.stdin.write(painter.frame(renderer.render(t), t, song, section, picture).tobytes())
    finally:
        if clip:
            clip.close()
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg no pudo armar el video")
    return song


def main() -> None:
    ap = argparse.ArgumentParser(description="Video de vista previa del show")
    ap.add_argument("tema", help="mp3, wav o video con audio")
    ap.add_argument("--salida", default="vista_previa.mp4")
    ap.add_argument("--config", type=Path, help="config.json con tiras, LEDs y lados")
    ap.add_argument("--foto", help="foto de la pieza para usar de fondo")
    ap.add_argument("--pantalla", action="append", metavar="x,y,ancho,alto",
                    help="dónde está cada pantalla en la foto, en fracciones de 0 a 1 (una por tira)")
    ap.add_argument("--desde", type=float, default=0.0)
    ap.add_argument("--hasta", type=float)
    ap.add_argument("--tema-de-color", choices=list(THEMES))
    ap.add_argument("--secciones", help='corregir a mano: "0:intro 0:32:subida 1:10:drop" (tiempo:tipo)')
    ap.add_argument("--figuras", type=Path, help="dibujos hechos en static/editor.html (texto copiado, en un .json)")
    ap.add_argument("--demucs", action="store_true", help="separar instrumentos (requiere torch y demucs)")
    a = ap.parse_args()
    config = clean_config(json.loads(a.config.read_text(encoding="utf-8"))) if a.config else clean_config(DEFAULT_CONFIG)
    rects = [tuple(float(v) for v in r.split(",")) for r in a.pantalla] if a.pantalla else None
    if rects and len(rects) != len(config["devices"]):
        ap.error("poné una --pantalla por cada tira")
    song = make_video(a.tema, a.salida, config, rects=rects, photo=a.foto, start=a.desde, end=a.hasta,
                      use_stems=a.demucs, theme=a.tema_de_color, sections=a.secciones,
                      figures=json.loads(a.figuras.read_text(encoding="utf-8"))["figuras"] if a.figuras else None)
    print("Guardado", a.salida)
    for s in song["sections"]:
        print(f"  {int(s['start'] // 60)}:{s['start'] % 60:04.1f}  {s['type']}")


if __name__ == "__main__":
    main()
