"""Obtiene los datos del video y sus subtítulos en inglés con yt-dlp.

No descarga ni el video ni el audio: la reproducción se hace con el
reproductor oficial de YouTube embebido en la página.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from urllib.parse import parse_qs, urlparse

import yt_dlp
from yt_dlp.utils import YoutubeDLError

from .transcript import build_phrases, parse_json3, phrases_payload

_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_YOUTUBE_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
    "youtube-nocookie.com", "www.youtube-nocookie.com",
}
_PATH_PREFIXES = {"embed", "shorts", "live", "v", "e"}

_YDL_OPTS = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "noplaylist": True,
}


class TranscriptError(Exception):
    """Error con un mensaje pensado para mostrárselo al usuario."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def parse_video_id(raw: str) -> str | None:
    """Saca el ID de 11 caracteres de un link de YouTube (o lo acepta tal cual)."""
    raw = raw.strip()
    if _ID_RE.fullmatch(raw):
        return raw
    if "://" not in raw:
        raw = "https://" + raw
    try:
        url = urlparse(raw)
    except ValueError:
        return None
    host = (url.hostname or "").lower()
    candidate = None
    if host in ("youtu.be", "www.youtu.be"):
        candidate = url.path.strip("/").split("/")[0]
    elif host in _YOUTUBE_HOSTS:
        parts = url.path.strip("/").split("/")
        if parts[0] == "watch":
            candidate = (parse_qs(url.query).get("v") or [""])[0]
        elif len(parts) >= 2 and parts[0] in _PATH_PREFIXES:
            candidate = parts[1]
    if candidate and _ID_RE.fullmatch(candidate):
        return candidate
    return None


def pick_track(info: dict) -> tuple[str, str, str]:
    """Elige el subtítulo en inglés: (fuente, idioma, url del json3).

    Prioridad:
    1. Automático del audio original en inglés ("en-orig"): trae el tiempo de
       cada palabra, así que los bucles son precisos.
    2. Manual en inglés: texto revisado, pero tiempos por palabra aproximados.
    Las traducciones automáticas se descartan porque no coinciden con el audio.
    """
    auto = info.get("automatic_captions") or {}
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}

    def is_english(lang: str) -> bool:
        return lang == "en" or lang.startswith("en-")

    candidates = [("auto", k) for k in auto if k.endswith("-orig") and is_english(k[: -len("-orig")])]
    candidates += [("manual", k) for k in sorted(manual, key=lambda k: (k != "en", k)) if is_english(k)]
    for source, lang in candidates:
        tracks = auto[lang] if source == "auto" else manual[lang]
        for track in tracks:
            if track.get("ext") == "json3" and track.get("url"):
                return source, lang, track["url"]
    raise TranscriptError("Este video no tiene subtítulos en inglés del audio original.")


@lru_cache(maxsize=32)
def get_transcript(video_id: str) -> dict:
    """Datos del video y su transcripción dividida en frases (cacheado en memoria)."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        with yt_dlp.YoutubeDL(_YDL_OPTS) as ydl:
            # process=False: no hace falta elegir formatos de video.
            info = ydl.extract_info(url, download=False, process=False)
            source, lang, track_url = pick_track(info)
            response = ydl.urlopen(track_url)
            try:
                raw = response.read()
            finally:
                response.close()
    except YoutubeDLError as exc:
        message = _ANSI_RE.sub("", str(exc)).removeprefix("ERROR: ").strip()
        raise TranscriptError(f"No se pudo obtener el video de YouTube: {message}", status=502) from exc

    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise TranscriptError("YouTube devolvió subtítulos en un formato inesperado.", status=502) from exc

    phrases = build_phrases(parse_json3(data))
    if not phrases:
        raise TranscriptError("Los subtítulos de este video están vacíos.")

    return {
        "videoId": video_id,
        "title": info.get("title") or "",
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration"),
        "embeddable": info.get("playable_in_embed", True),
        "source": source,
        "language": lang,
        "phrases": phrases_payload(phrases),
    }
