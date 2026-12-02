"""Servidor local: sirve la página y la API de transcripciones."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .youtube import TranscriptError, get_transcript, parse_video_id

# En Windows, mimetypes lee el registro y a veces asigna text/plain a .js,
# lo que hace que el navegador rechace los <script type="module">.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Pronounce YT", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/transcript")
def transcript(url: str = Query(..., min_length=1, max_length=500)) -> JSONResponse:
    """Recibe un link de YouTube (o un ID) y devuelve el video dividido en frases."""
    video_id = parse_video_id(url)
    if video_id is None:
        raise HTTPException(
            status_code=400,
            detail="No reconozco ese link. Pega un link de YouTube (youtube.com/watch?v=… o youtu.be/…) "
            "o el ID de 11 caracteres del video.",
        )
    try:
        data = get_transcript(video_id)
    except TranscriptError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return JSONResponse(data)
