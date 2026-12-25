"""De dónde salen las canciones: formatos admitidos y descarga de YouTube."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .audio import ffmpeg_path  # noqa: F401  (lo usan preview y tools)

MEDIA_EXT = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac", ".mp4", ".webm", ".mkv"}
YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}


def origen_youtube(url: str) -> str:
    """Identifica el video aunque cambie la forma del link. Rechaza lo que no sea YouTube."""
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or u.hostname not in YT_HOSTS:
        raise ValueError("Pegá un link de YouTube (youtube.com o youtu.be).")
    partes = [p for p in u.path.split("/") if p]
    video = parse_qs(u.query).get("v", [""])[0]
    if not video and partes and (u.hostname == "youtu.be" or partes[0] in ("shorts", "live", "embed")):
        video = partes[-1]
    if not video:
        raise ValueError("Ese link no es de un video. Abrí el video y copiá su link.")
    return "yt:" + video


def motivo_youtube(error: str) -> str:
    if "Sign in to confirm" in error:
        return ("YouTube está pidiendo iniciar sesión para comprobar que no es un robot, y la app no puede hacerlo. "
                "Probá más tarde, o cargá el archivo de la canción.")
    return "YouTube no dejó bajar ese video. Detalle: " + error.removeprefix("ERROR: ")[:200]


def bajar_youtube(url: str, carpeta: Path, progreso) -> tuple[Path, str]:
    """Devuelve (archivo, título)."""
    origen_youtube(url)
    import yt_dlp

    def aviso(st):
        total = st.get("total_bytes") or st.get("total_bytes_estimate")
        if st.get("status") == "downloading" and total:
            progreso(f"Bajando de YouTube {int(100 * st['downloaded_bytes'] / total)}%")

    opciones = {
        "outtmpl": str(carpeta / "bajado.%(ext)s"),
        "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*[height<=720]+ba/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "ffmpeg_location": ffmpeg_path(),
        "progress_hooks": [aviso],
    }
    progreso("Bajando de YouTube")
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(url.strip(), download=True)
    except yt_dlp.utils.DownloadError as e:
        raise ValueError(motivo_youtube(str(e))) from e
    listos = [p for p in carpeta.iterdir() if p.stem == "bajado" and p.suffix.lower() in MEDIA_EXT]
    if not listos:
        raise ValueError("La descarga de YouTube no dejó ningún archivo.")
    return listos[0], info.get("title") or "YouTube"
