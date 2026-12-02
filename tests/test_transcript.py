from pronounce_yt.transcript import (
    MAX_WORDS,
    MIN_WORDS,
    build_phrases,
    parse_json3,
    phrases_payload,
)


def auto_event(start, words, step=300):
    """Evento json3 como los automáticos: una palabra por segmento con su desfase."""
    segs = [{"utf8": words[0]}] + [{"utf8": f" {w}", "tOffsetMs": i * step} for i, w in enumerate(words) if i]
    return {"tStartMs": start, "dDurationMs": len(words) * step + 500, "segs": segs}


def texts(phrases):
    return [" ".join(w.text for w in p) for p in phrases]


def test_word_times_and_line_breaks():
    last_line = auto_event(1000, ["a", "confession."])
    last_line["dDurationMs"] = 5000  # la línea sigue en pantalla después de hablar
    data = {"events": [
        {"tStartMs": 0, "dDurationMs": 9000, "id": 1},  # definición de ventana, sin texto
        auto_event(100, ["Okay,", "I", "have"]),
        {"tStartMs": 900, "dDurationMs": 10, "aAppend": 1, "segs": [{"utf8": "\n"}]},
        last_line,
    ]}
    words = parse_json3(data)
    assert [w.text for w in words] == ["Okay,", "I", "have", "a", "confession."]
    assert [w.start for w in words] == [100, 400, 700, 1000, 1300]
    assert words[0].end == 400  # termina cuando empieza la siguiente
    assert words[-1].end == 2300  # última palabra: duración máxima asumida (1000 ms)


def test_speaker_marker_is_removed_and_starts_new_phrase():
    data = {"events": [
        auto_event(0, ["so", "what", "do", "you", "think"]),
        {"tStartMs": 1600, "dDurationMs": 900,
         "segs": [{"utf8": ">> Yeah", "isSpeakerChange": 1}, {"utf8": " totally", "tOffsetMs": 300}]},
    ]}
    phrases = build_phrases(parse_json3(data))
    assert texts(phrases) == ["so what do you think", "Yeah totally"]
    assert phrases[1][0].speaker_change is True
    assert phrases[0][0].speaker_change is False


def test_splits_on_sentence_end_but_not_on_abbreviations():
    data = {"events": [auto_event(0, ["I", "met", "Mr.", "Smith.", "Really?", "Yes!", '"Sure."', "Ok"])]}
    assert texts(build_phrases(parse_json3(data))) == ["I met Mr. Smith.", "Really?", "Yes!", '"Sure."', "Ok"]


def test_long_pause_starts_new_phrase():
    data = {"events": [auto_event(0, ["well", "I", "guess"]), auto_event(5000, ["anyway", "moving", "on"])]}
    assert texts(build_phrases(parse_json3(data))) == ["well I guess", "anyway moving on"]


def test_long_sentence_is_split_at_comma():
    first = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten,"]
    second = ["eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "end."]
    phrases = build_phrases(parse_json3({"events": [auto_event(0, first + second, step=200)]}))
    assert texts(phrases) == [" ".join(first), " ".join(second)]
    assert all(MIN_WORDS <= len(p) <= MAX_WORDS for p in phrases)


def test_manual_captions_spread_word_times_inside_the_line():
    data = {"events": [
        {"tStartMs": 1000, "dDurationMs": 2000, "segs": [{"utf8": "Hello there, my friend."}]},
        {"tStartMs": 3500, "dDurationMs": 1000, "segs": [{"utf8": "How are you?"}]},
    ]}
    words = parse_json3(data)
    assert [w.text for w in words] == ["Hello", "there,", "my", "friend.", "How", "are", "you?"]
    starts = [w.start for w in words[:4]]
    assert starts[0] == 1000 and starts == sorted(starts) and starts[-1] < 3000
    assert words[3].end == 3000  # termina con la línea, no con la siguiente
    phrases = phrases_payload(build_phrases(words))
    assert [p["start"] for p in phrases] == [1.0, 3.5]
    assert phrases[1]["end"] == 4.5


def test_empty_or_textless_events():
    assert parse_json3({}) == []
    assert parse_json3({"events": [{"tStartMs": 0, "segs": [{"utf8": "\n"}]}]}) == []
    assert build_phrases([]) == []
