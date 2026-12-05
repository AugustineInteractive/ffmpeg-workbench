"""What pages' settings mean, decided in the core (no page built): the Screen
Recorder's quality, speed and auto-stop, the TTS sliders, the Audio Converter's
typed numbers and times, and the WebM Maker's trims and size budgets."""

from __future__ import annotations

import pytest

from core import recorder
from core import tts as tts_core
from core.ops import audio_export as ae
from core.ops import webm


def test_the_recorders_crf_and_preset_become_an_encoder_setting():
    assert [recorder.quality_for_crf(c) for c in (0, 18, 19, 22, 26, 30, 31, 51)] == [
        "very_high", "very_high", "high", "high", "good", "low", "lowest", "lowest",
    ]  # fmt: skip
    assert recorder.speed_for_preset("superfast") == "fastest"
    assert recorder.speed_for_preset("medium") == "balanced"
    assert recorder.speed_for_preset("slow") == "slow"
    assert recorder.speed_for_preset("placebo") == "fastest"  # unknown: as fast as it goes


def test_the_recorders_auto_stop_time():
    assert recorder.auto_stop("00", "05", "00") == 300
    assert recorder.auto_stop("1", "", "30") == 3630
    assert recorder.auto_stop("0", "0", "0") is None  # nothing: until stopped
    with pytest.raises(ValueError):
        recorder.auto_stop("0", "five", "0")


def test_the_wayland_recorder_hears_the_computer_or_a_microphone():
    sources = ["alsa_output.pci.analog-stereo.monitor", "alsa_input.usb-mic", "monitor_of_x"]
    assert recorder.wayland_audio(sources) == ("output", "input", "output")
    assert recorder.wayland_audio([]) == ()


def test_the_tts_sliders_become_a_voice():
    v = tts_core.voice("edge", "en-GB-RyanNeural", -5, 0, 12)
    assert (v.rate, v.pitch, v.volume) == ("-5%", "+0Hz", "+12%")
    assert tts_core.preset_offsets({"rate": "-15%", "pitch": "+4Hz", "volume": "+0%"}) == (
        -15,
        4,
        0,
    )


def test_how_long_a_script_takes_to_say():
    assert tts_core.reading_time(0, 0) == "0s"
    assert tts_core.reading_time(150, 0) == "1m 00s"
    assert tts_core.reading_time(150, 100) == "30s"  # twice as fast
    assert tts_core.reading_time(60, -90) == "1m 00s"  # never slower than 60 words a minute


def test_the_converters_typed_numbers_and_times():
    assert ae.number("", "Volume", -60, 40) == 0.0
    assert ae.number("-3dB", "Volume", -60, 40) == -3.0
    with pytest.raises(ValueError, match="Volume must be a number"):
        ae.number("loud", "Volume", -60, 40)
    with pytest.raises(ValueError, match="between -60 and 40"):
        ae.number("99", "Volume", -60, 40)
    assert ae.span("", "") == (0.0, None)
    assert ae.span("1.5", "0:10") == (1.5, 10.0)
    with pytest.raises(ValueError, match="after the start"):
        ae.span("5", "2")


def test_the_webm_makers_trims_and_size_budget():
    assert webm.trimmed(1.0, None, 10.0) == 9.0  # empty end: to the end
    assert webm.trimmed(1.0, 4.0, 10.0) == 3.0
    assert webm.trimmed(5.0, 2.0, 10.0) == 5.0  # an end before the start: to the end
    with pytest.raises(ValueError, match="past the end"):
        webm.check_trim(12.0, 1.0, 10.0)
    with pytest.raises(ValueError, match="empty"):
        webm.check_trim(3.0, 0.02, 10.0)
    with pytest.raises(ValueError, match="too short"):
        webm.check_simple("6mb_audio", 0.0, 1.5, 10.0)
    with pytest.raises(ValueError, match="caps at"):
        webm.check_simple("4mb_silent", 0.0, 200.0, 300.0)
    cap, kbps, mb = webm.size_target("8", 60.0, 128)
    assert (cap, mb) == (8 * 1024 * 1024, 8.0) and 900 < kbps < 1000
    assert webm.size_target("0.001", 600.0, 320)[1] == 50  # never under the floor
    for bad in ("", "abc", "0", "-2"):
        with pytest.raises(ValueError, match="positive"):
            webm.size_target(bad, 10.0, 0)
    assert webm.video_budget(1.0, 8.0, 0) == pytest.approx(1048.576)
    assert webm.audio_kbps("96k") == 96 and webm.audio_kbps("?") == 128


def test_hiding_text_then_covering_it():
    from core.ops.region_blur import Cover, Region, blur_graph, cover_graph, hidden_graph

    boxes = [Region(0.1, 0.1, 0.3, 0.2, "blur", 0.7, 0.0, None)]
    plain = hidden_graph(boxes, 1280, 720, Cover(), "[0:v]", "[v]")
    assert plain == blur_graph(boxes, 1280, 720, "[0:v]", "[v]")
    words = Cover(text="HELLO")
    both = hidden_graph(boxes, 1280, 720, words, "[0:v]", "[v]")
    assert both == (
        blur_graph(boxes, 1280, 720, "[0:v]", "[hidden]")
        + ";"
        + cover_graph(boxes, 1280, 720, words, "[hidden]", "[v]")
    )
    assert "HELLO" in both and both.endswith("[v]")
