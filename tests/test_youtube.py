import pytest

from pronounce_yt.youtube import TranscriptError, parse_video_id, pick_track

VIDEO_ID = "fa4l_jhT_zE"


@pytest.mark.parametrize("raw", [
    VIDEO_ID,
    f"https://www.youtube.com/watch?v={VIDEO_ID}",
    f"https://www.youtube.com/watch?v={VIDEO_ID}&t=30s&list=PL123",
    f"youtube.com/watch?app=desktop&v={VIDEO_ID}",
    f"https://m.youtube.com/watch?v={VIDEO_ID}",
    f"https://youtu.be/{VIDEO_ID}?si=abc",
    f"https://www.youtube.com/shorts/{VIDEO_ID}",
    f"https://www.youtube.com/embed/{VIDEO_ID}",
    f"https://www.youtube.com/live/{VIDEO_ID}?feature=share",
    f"  {VIDEO_ID}  ",
])
def test_parse_video_id_accepts_youtube_links(raw):
    assert parse_video_id(raw) == VIDEO_ID


@pytest.mark.parametrize("raw", [
    "",
    "hola",
    f"https://evil.example/watch?v={VIDEO_ID}",
    "https://www.youtube.com/watch?v=short",
    "https://www.youtube.com/@LemonadeStand",
    "http://127.0.0.1:8080/admin",
])
def test_parse_video_id_rejects_other_input(raw):
    assert parse_video_id(raw) is None


def track(lang):
    return [{"ext": "vtt", "url": f"vtt-{lang}"}, {"ext": "json3", "url": f"json3-{lang}"}]


def test_pick_track_prefers_english_original_auto_captions():
    info = {
        "subtitles": {"en": track("manual-en")},
        "automatic_captions": {"en": track("en"), "en-orig": track("en-orig"), "es": track("es")},
    }
    assert pick_track(info) == ("auto", "en-orig", "json3-en-orig")


def test_pick_track_falls_back_to_manual_english():
    info = {
        "subtitles": {"live_chat": track("chat"), "en-GB": track("en-GB"), "en": track("en")},
        "automatic_captions": {"es-orig": track("es-orig"), "en": track("en-translated")},
    }
    assert pick_track(info) == ("manual", "en", "json3-en")


def test_pick_track_rejects_machine_translations():
    info = {"subtitles": {}, "automatic_captions": {"es-orig": track("es-orig"), "en": track("en")}}
    with pytest.raises(TranscriptError):
        pick_track(info)
