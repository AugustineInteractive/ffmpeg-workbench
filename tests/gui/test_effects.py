"""Special Effects on the Qt window: the browser, every one of the page's own
effects rendering a playable file, the effect labs' live preview and render."""

from __future__ import annotations

from typing import Any

import pytest

from core import ffmpeg as ff
from core.ops import fxlab as fl
from gui.pages.visuals.effects import SpecialEffectsPage

pytestmark = [pytest.mark.qt]

#: every own effect, by the name its settings were saved under ("_fi_src" -> "fi")
PREFIXES = sorted(
    old.removeprefix("_").removesuffix("_src")
    for old in SpecialEffectsPage.RECIPE_KEYS.values()
    if old.endswith("_src")
)
SOURCES = ["h264", "hevc10", "vertical_noaudio"]


def _find(page: Any, old: str) -> Any:
    """The setting a recipe saved as *old* (e.g. "_fi_src"), wherever it lives now."""
    path = next((new for new, was in type(page).RECIPE_KEYS.items() if was == old), None)
    if path is None:
        return None
    obj = page
    for part in path.split("."):
        obj = getattr(obj, part)
    return obj


def _effect(page: Any, prefix: str) -> Any:
    """The effect whose settings were saved as "_<prefix>_...": the one owning its source."""
    path = next(new for new, was in type(page).RECIPE_KEYS.items() if was == f"_{prefix}_src")
    obj = page
    for part in path.split(".")[:-1]:
        obj = getattr(obj, part)
    return obj


def _shorten_times(page: Any, prefix: str) -> None:
    # keep event times inside our 4-6 s test clips
    for attr, val in (("_start", "0.5"), ("_at", "1.0"), ("_hold", "1.0"), ("_dur", "1.0")):
        var = _find(page, f"_{prefix}{attr}")
        if var is not None and str(var.get()).replace(".", "", 1).isdigit():
            var.set(val)
    if prefix == "cd":
        _find(page, "_cd_from").set("2")
        _find(page, "_cd_start").set("0.5")
    if prefix == "lt":
        _find(page, "_lt_title").set('O\'Brien: 50% \\ "quoted"')


def _settle(qt: Any) -> None:
    """Until the previews a new source started (a moment after it's chosen) are done."""
    qt.pump(0.6)
    qt.wait_idle()


def test_found_every_effect():
    assert len(PREFIXES) == 25


def test_the_browser_shows_every_effect(qt):
    page = qt.open("effects")
    keys = [item["key"] for section in page.catalog for item in section["items"]]
    assert len(keys) == len(set(keys)) >= 25 + 60
    texts = qt.texts("effects")
    assert "Noir black & white" in texts and "Lower Third" in texts and "Speed lines" in texts


def test_choosing_an_effect_shows_its_settings(qt):
    page = qt.open("effects")
    page.choose("lower_third")
    assert not page.isLab and page.effect is page.overlays.lower_third
    labels = [f["label"] for f in page.effect.form]
    assert "Title" in labels and "Appear at (s)" in labels  # the colon is the layout's
    page.choose("lab:swirl")
    assert page.isLab and page.lab.heading == "Swirl"
    assert [p["kind"] for p in page.lab.params]
    page.choose("nonsense")
    assert page.chosen == "lab:swirl"


def test_surprise_shows_a_different_effect_each_time(qt):
    page = qt.open("effects")
    seen: set[str] = set()
    before = page.chosen
    for _ in range(25):
        page.surprise()
        assert page.chosen != before
        seen.add(page.chosen)
        before = page.chosen
    assert len(seen) > 10  # spread over the page, not stuck on a few
    assert any(k.startswith("lab:") for k in seen) and any(":" not in k for k in seen)


def test_no_source_is_explained(qt):
    page = qt.open("effects")
    page.choose("vhs")
    page.glitch.vhs.src.set("")
    page.render()
    assert qt.messages("warning")


def test_a_lab_window_that_ends_before_it_starts_is_explained(qt, media):
    page = qt.open("effects")
    page.choose("lab:noir")
    lab = page.lab
    lab.load(media["h264"])
    lab.from_var.set("3")
    lab.to_var.set("1")
    assert not lab.whole_var.get()  # typing a time means "only from"
    page.render()
    assert qt.messages("warning") == ["The effect has to end after it starts."]
    lab.whole_var.set(True)
    _settle(qt)


@pytest.mark.ffmpeg
def test_a_lab_effect_shows_live(qt, media):
    page = qt.open("effects")
    page.load_file(media["h264"])
    page.choose("lab:posterize")
    lab = page.labs["stylize"]
    after = lab.compare.view_after
    qt.wait_for(lambda: after._vf == lab.preview_chain(), 10)
    qt.wait_for(lambda: after.current_image() is not None, 30)
    assert lab.src_var.get() == media["h264"] == page.intros.fade_in.src.get()
    _settle(qt)


@pytest.mark.ffmpeg
def test_speed_lines_from_the_distort_page(qt, media, tmp_path):
    page = qt.open("effects")
    page.choose("lab:speed_lines")
    lab = page.labs["distort"]
    lab.load(media["h264"])
    lab.set_value("cx", 30)
    lab.set_value("colour", "#000000")
    assert lab.values()["cx"] == 30 and lab.values()["colour"] == "#000000"
    assert "lutrgb=r=0:g=0:b=0" in lab.preview_chain()
    out = str(tmp_path / "speed_lines.mp4")
    lab.out_row.set(out)
    page.render()
    qt.wait_idle()
    assert not qt.messages("error") and not qt.messages("warning")
    info = ff.probe(out, use_cache=False)
    assert info.has_video and info.has_audio and info.duration > 3.5
    _settle(qt)


@pytest.mark.ffmpeg
@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("prefix", PREFIXES)
def test_effect_renders(qt, media, tmp_path, prefix, source):
    page = qt.open("effects")
    effect = _effect(page, prefix)
    page.choose(effect.key)
    _find(page, f"_{prefix}_src").set(media[source])
    qt.pump(0.6)  # every effect (and its preview) takes the new source
    out = str(tmp_path / f"{prefix}_{source}.mp4")
    _find(page, f"_{prefix}_out").set(out)
    _shorten_times(page, prefix)
    page.render()
    _settle(qt)
    errs = qt.messages("error") + [m for m in qt.messages("warning")]
    if prefix == "cb" and source == "vertical_noaudio":
        return  # nothing to letterbox on a 9:16 clip
    assert not errs, errs
    info = ff.probe(out, use_cache=False)
    v = info.require_video()
    src = ff.probe(media[source])
    assert v.pix_fmt == "yuv420p", v.pix_fmt
    assert v.width % 2 == 0 and v.height % 2 == 0
    assert info.duration >= min(0.5, src.duration)
    assert info.has_audio == src.has_audio


def test_every_lab_effect_has_a_card(qt):
    page = qt.open("effects")
    keys = {item["key"] for section in page.catalog for item in section["items"]}
    lab_ids = {k.removeprefix("lab:") for k in keys if k.startswith("lab:")}
    listed = {e.id for e in fl.EFFECTS}
    assert lab_ids <= listed and len(lab_ids) >= 60
