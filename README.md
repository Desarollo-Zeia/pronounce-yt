# Pronounce YT

Practica pronunciación en inglés con videos de YouTube, frase por frase. Pegas un
link, la app trae los subtítulos y los divide en frases cortas. Cada frase se puede
escuchar una vez, repetir en bucle o a menor velocidad, y tiene un cuadro para
escribir lo que oyes.

El video se reproduce con el reproductor oficial de YouTube embebido. No se
descarga ni el video ni el audio.

## Puesta en marcha (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pronounce_yt
```

Después abre <http://127.0.0.1:8765>. Para parar el servidor pulsa `Ctrl+C`.
Con `--port 8080` cambias el puerto y con `--reload` se reinicia al editar el código.

## Cómo se usa

- Clic en una frase de la transcripción: suena una vez y se pausa al terminar.
- **Bucle**: repite la frase actual hasta que lo apagues.
- **Ocultar texto**: difumina el texto para practicar solo de oído.
- El cuadro de dictado guarda lo que escribes en cada frase (en el navegador, `localStorage`).

| Tecla | Acción |
| --- | --- |
| `Espacio` | reproducir / pausar (sigue el video de corrido) |
| `R` | escuchar la frase actual desde el principio |
| `←` / `→` | frase anterior / siguiente |
| `B` | bucle |
| `O` | ocultar / mostrar texto |
| `Ctrl+Enter` | escuchar la frase otra vez, también mientras escribes |

Los atajos no responden mientras el foco está dentro del video; haz clic fuera de él.

## Subtítulos

Se usan los subtítulos automáticos de YouTube del audio original en inglés, porque
traen el tiempo de cada palabra y los bucles quedan precisos. Pueden tener errores
de transcripción. Si el video no los tiene, se usan los manuales en inglés (con el
tiempo de cada palabra estimado). Las traducciones automáticas se descartan.

Si YouTube cambia algo y los subtítulos dejan de cargar, actualiza yt-dlp:

```powershell
.\.venv\Scripts\python.exe -m pip install -U "yt-dlp[default]"
```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

## Estructura

- `pronounce_yt/youtube.py`: valida el link, elige la pista de subtítulos y la descarga con yt-dlp.
- `pronounce_yt/transcript.py`: convierte el formato json3 de YouTube en frases (puntuación, cambio de hablante, pausas, corte de frases largas).
- `pronounce_yt/main.py`: servidor FastAPI (`/` y `/api/transcript?url=…`).
- `pronounce_yt/static/`: la página (HTML, CSS y JavaScript sin frameworks).
