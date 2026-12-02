"""Convierte subtítulos json3 de YouTube en frases cortas para practicar.

json3 es el formato de subtítulos que sirve YouTube. Cada evento trae un inicio
(tStartMs), una duración (dDurationMs) y segmentos (segs) con el texto. En los
subtítulos automáticos cada segmento es una palabra con su desfase (tOffsetMs)
respecto al inicio del evento; en los manuales suele ser una línea entera sin
tiempos por palabra, así que esos tiempos se reparten de forma aproximada.
"""

from __future__ import annotations

from dataclasses import dataclass

# Duración máxima que se asume para una palabra seguida de silencio (solo con
# tiempos por palabra: YouTube da el inicio de cada palabra, no su final).
MAX_WORD_MS = 1000
# Silencio entre dos palabras que obliga a empezar una frase nueva.
PAUSE_GAP_MS = 600
# Una frase más larga que esto se parte en trozos.
MAX_WORDS = 16
MAX_PHRASE_MS = 7000
# Tamaño mínimo de cada trozo al partir una frase larga.
MIN_WORDS = 3

SPEAKER_MARK = ">>"
_CLOSERS = "\"'”’)]»"
_SENTENCE_END = ".?!…"
_CLAUSE_END = ",;:"
_DASHES = {"-", "–", "—", "--"}
_ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "prof", "st", "jr", "sr", "vs", "e.g", "i.e"}
_CONJUNCTIONS = {
    "and", "but", "so", "because", "'cause", "cause", "or", "which", "who",
    "when", "where", "while", "if", "though", "although", "since", "until",
    "unless", "whether",
}


@dataclass
class Word:
    text: str
    start: int  # ms
    end: int = 0  # ms
    speaker_change: bool = False
    limit: int | None = None  # fin máximo conocido (fin del evento o de la línea)


def parse_json3(data: dict) -> list[Word]:
    """Extrae las palabras con su tiempo de inicio y fin (en ms)."""
    events = [e for e in data.get("events") or [] if e.get("segs")]
    word_level = any("tOffsetMs" in s for e in events for s in e["segs"])
    words: list[Word] = []
    carry_speaker = False  # un ">>" suelto marca la siguiente palabra

    for ev in events:
        ev_start = int(ev.get("tStartMs", 0))
        ev_end = ev_start + int(ev["dDurationMs"]) if "dDurationMs" in ev else None

        # Agrupa los segmentos en piezas con inicio conocido.
        pieces: list[list] = []  # [inicio_ms, texto]
        for seg in ev["segs"]:
            text = seg.get("utf8", "")
            if seg.get("isSpeakerChange") and not text.lstrip().startswith(SPEAKER_MARK):
                text = f"{SPEAKER_MARK} {text}"
            if "tOffsetMs" in seg or not pieces:
                pieces.append([ev_start + int(seg.get("tOffsetMs", 0)), text])
            else:
                pieces[-1][1] += text

        for i, (start, text) in enumerate(pieces):
            end = pieces[i + 1][0] if i + 1 < len(pieces) else ev_end
            tokens = []
            for tok in text.split():
                if tok.startswith(SPEAKER_MARK):
                    carry_speaker = True
                    tok = tok[len(SPEAKER_MARK):]
                    if not tok:
                        continue
                tokens.append((tok, carry_speaker))
                carry_speaker = False
            if not tokens:
                continue
            starts = _spread(start, end, [t for t, _ in tokens])
            for (tok, speaker), s in zip(tokens, starts):
                limit = ev_end if word_level else end
                if limit is not None and limit <= s:
                    limit = None
                words.append(Word(tok, s, speaker_change=speaker, limit=limit))

    words.sort(key=lambda w: w.start)
    for i, w in enumerate(words):
        bounds = [w.limit]
        if i + 1 < len(words):
            bounds.append(words[i + 1].start)
        if word_level or w.limit is None:
            bounds.append(w.start + MAX_WORD_MS)
        w.end = max(w.start + 100, min(b for b in bounds if b is not None))
    return words


def _spread(start: int, end: int | None, tokens: list[str]) -> list[int]:
    """Reparte el intervalo [start, end) entre los tokens según su longitud."""
    if len(tokens) == 1 or end is None or end <= start:
        return [start] * len(tokens)
    weights = [len(t) + 1 for t in tokens]
    total = sum(weights)
    starts, acc = [], 0
    for w in weights:
        starts.append(start + round((end - start) * acc / total))
        acc += w
    return starts


def build_phrases(words: list[Word]) -> list[list[Word]]:
    """Agrupa las palabras en frases: por puntuación, cambio de hablante y pausas."""
    phrases: list[list[Word]] = []
    current: list[Word] = []
    for w in words:
        if current and (w.speaker_change or w.start - current[-1].end >= PAUSE_GAP_MS):
            phrases.append(current)
            current = []
        current.append(w)
        if _ends_sentence(w.text):
            phrases.append(current)
            current = []
    if current:
        phrases.append(current)

    result: list[list[Word]] = []
    for p in phrases:
        result.extend(_split_long(p))
    return result


def _ends_sentence(text: str) -> bool:
    core = text.rstrip(_CLOSERS)
    if not core or core[-1] not in _SENTENCE_END:
        return False
    if core.endswith(".") and not core.endswith(".."):
        if core[:-1].lower().lstrip("\"'“‘([") in _ABBREVIATIONS:
            return False
    return True


def _split_long(words: list[Word]) -> list[list[Word]]:
    """Parte recursivamente una frase larga por su mejor punto de corte."""
    n = len(words)
    too_long = n > MAX_WORDS or words[-1].end - words[0].start > MAX_PHRASE_MS
    if not too_long or n < 2 * MIN_WORDS:
        return [words]
    best = max(range(MIN_WORDS - 1, n - MIN_WORDS), key=lambda k: _split_score(words, k))
    return _split_long(words[: best + 1]) + _split_long(words[best + 1:])


def _split_score(words: list[Word], k: int) -> float:
    """Puntúa cortar justo después de words[k]: comas, conjunciones, pausas y equilibrio."""
    n = len(words)
    left, right = k + 1, n - k - 1
    text = words[k].text.rstrip(_CLOSERS)
    following = words[k + 1].text.lower().strip(_CLOSERS + _CLAUSE_END + _SENTENCE_END + "\"“‘(")
    score = 0.0
    if text[-1:] in _CLAUSE_END or text in _DASHES:
        score += 2.0
    if following in _CONJUNCTIONS:
        score += 1.0
    gap_ms = words[k + 1].start - words[k].start
    score += min(gap_ms, 2000) / 1000
    score -= 2.0 * abs(left - right) / n
    return score


def phrases_payload(phrases: list[list[Word]]) -> list[dict]:
    """Formato JSON para el frontend (tiempos en segundos)."""
    return [
        {
            "start": p[0].start / 1000,
            "end": p[-1].end / 1000,
            "speakerChange": p[0].speaker_change,
            "words": [{"text": w.text, "start": w.start / 1000} for w in p],
        }
        for p in phrases
    ]
