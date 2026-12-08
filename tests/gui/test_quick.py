"""Quick adjustments (the Builder's own step) on the Qt window: the settings keep
1.4's names, each section (and all of them) makes the command 1.4 made, and a real
render with several sections at once."""

from __future__ import annotations

import json
import os
from typing import Any

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]

GOLDEN = os.path.join(os.path.dirname(os.path.dirname(__file__)), "settings_14")

#: as tests/test_page_golden.py sets them for the Tk page (by the names recipes keep)
QUICK: dict[str, dict[str, object]] = {
    "trim": {"_sec_trim.enabled": True, "_trim_range.start.var": "1", "_trim_range.end.var": "3.5"},
    "scale": {"_sec_scale.enabled": True, "_scale_w": "854", "_scale_h": "480", "_scale_pad": True},
    "fps": {"_sec_fps.enabled": True, "_fps_val": "24"},
    "rotate": {"_sec_rotate.enabled": True, "_rotate_val": "90", "_flip_h": True},
    "speed": {"_sec_speed.enabled": True, "_speed_val": "1.25", "_speed_pitch": False},
    "colour": {
        "_sec_colour.enabled": True,
        "_bri": "0.1",
        "_con": "1.2",
        "_sat": "1.3",
        "_gam": "0.9",
        "_hue": "15",
    },
    "denoise": {"_sec_denoise.enabled": True, "_denoise_str": "Strong"},
    "sharpen": {"_sec_sharpen.enabled": True, "_sharp_lx": "7", "_sharp_la": "1.5"},
    "audio": {
        "_sec_audio.enabled": True,
        "_vol_en": True,
        "_vol_val": "0.8",
        "_norm_en": True,
        "_norm_lufs": "-16",
    },
    "text": {
        "_sec_text.enabled": True,
        "_text_val": "Hello",
        "_text_size": "36",
        "_text_colour": "yellow",
        "_text_shown.start.var": "1",
        "_text_shown.end.var": "3",
    },
    "fade": {
        "_sec_fade.enabled": True,
        "_fi_en": True,
        "_fi_dur": "1",
        "_fo_en": True,
        "_fo_dur": "1.5",
        "_fade_audio": False,
    },
}
QUICK["all"] = {k: v for values in QUICK.values() for k, v in values.items()}


def _golden(name: str) -> dict[str, Any]:
    with open(os.path.join(GOLDEN, f"{name}.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _same(a: object, b: object) -> bool:
    try:
        return float(str(a)) == float(str(b))
    except ValueError:
        return str(a) == str(b)


def test_the_settings_keep_their_1_4_names(qt):
    from gui.kit import capture
    from gui.pages.builder.quick import QuickAdjustPage

    want = _golden("quick-page")["settings"]
    got = {k: v.get() for k, v in capture.variables(QuickAdjustPage(None)).items()}
    missing = sorted(k for k in want if k not in got)
    assert not missing, missing
    differ = {
        k: (want[k], got[k])
        for k in want
        if k not in ("_src_var", "_out_var") and not _same(want[k], got[k])
    }
    assert not differ, differ


@pytest.fixture
def quick_host(qt, media, tmp_path):
    from gui.kit.step_mode import StepHost, StepStage

    host = StepHost(StepStage(), "quick", str(tmp_path), "g")
    loaded: list[int] = []
    host.load(media["h264"], lambda: loaded.append(1))
    qt.wait_for(lambda: bool(loaded), 60)
    yield host
    host.destroy()


@pytest.mark.ffmpeg
@pytest.mark.parametrize("section", list(QUICK))
def test_each_section_makes_the_command_1_4_made(qt, media, tmp_path, quick_host, section):
    from tests.settings14 import normalise_command

    host = quick_host
    host.restore({"vars": QUICK[section]})
    got: list[Any] = []
    host.capture(lambda c, msg: got.append((c, msg)), quiet=True)
    qt.wait_for(lambda: bool(got), 60)
    found, message = got[0]
    assert found is not None and found.cmds, message
    names = {media["h264"]: "<input>", str(tmp_path): "<work>", ff.ffmpeg_path(): "ffmpeg"}
    cmds = [normalise_command(c, names) for c in found.cmds]
    want = _golden(f"quick-{section}")["cmds"]
    if section in ("text", "all"):  # the caption's text file is in a folder of its own
        cmds = [[a.split("textfile=")[0] for a in c] for c in cmds]
        want = [[a.split("textfile=")[0] for a in c] for c in want]
    assert cmds == want


@pytest.mark.ffmpeg
def test_trim_speed_text_fade_and_size_together(qt, media, outdir):
    from gui.pages.builder.quick import QuickAdjustPage

    page = QuickAdjustPage(None)
    out = str(outdir / "pipeline.mp4")
    page.load_file(media["hevc10"])
    page._out_var.set(out)
    qt.wait_for(lambda: page._duration > 0, 30)
    page._sec_trim.enabled.set(True)
    page._sec_trim.range.set(1, 4)
    page._sec_speed.enabled.set(True)
    page._sec_speed.speed.set("1.5")
    page._sec_text.enabled.set(True)
    page._sec_text.text.set("It's 50% off: \\o/ {now}")
    page._sec_fade.enabled.set(True)
    page._sec_scale.enabled.set(True)
    page._sec_scale.width.set("854")
    page._sec_scale.height.set("-1")
    page._rebuild_cmd()
    cmd = page._last_cmd
    assert "-to" in cmd and cmd.index("-to") < cmd.index("-i")
    page.render()
    qt.wait_idle(240)
    assert not qt.messages("error"), qt.asked
    info = ff.probe(out, use_cache=False)
    assert info.duration == pytest.approx(3 / 1.5, abs=0.1)
    assert info.width == 854 and info.height % 2 == 0
    assert info.require_video().pix_fmt == "yuv420p"


def test_nothing_to_adjust_says_so(qt):
    from gui.pages.builder.quick import QuickAdjustPage

    page = QuickAdjustPage(None)
    page.render()
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_a_section_opens_when_ticked(qt, media):
    from gui.kit import step_view

    page = qt.open("all_in_one")
    for s in list(page.steps):
        page.remove(s.uid)
    page.load_file(media["h264"])
    qt.wait_for(lambda: page._info is not None, 30)
    page.add("quick")
    qt.wait_for(lambda: page.stage.shown is not None, 60)
    quick = page.stage.shown.page
    qt.pump(0.3)

    def speed_field_shown() -> bool:
        return any(
            step_view.kind(it) == "Field" and it.isVisible() and it.property("text") == "2.0"
            for it in qt.items(qt.item("all_in_one"))
        )

    assert not speed_field_shown()
    quick._sec_speed.enabled.set(True)  # as a recipe would
    qt.pump(0.2)
    assert speed_field_shown()
    page.stage.discard()
