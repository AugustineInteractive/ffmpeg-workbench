"""The All-in-One Builder on the Qt window: any tool page as a step, set up over the
Builder, captured (not rendered) on "Save and return", rendered together; recipes
(1.4's too)."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from typing import Any

import pytest

from core import ffmpeg as ff

pytestmark = [pytest.mark.qt]


def builder(qt: Any, media: dict[str, str]) -> Any:
    page = qt.open("all_in_one")
    for s in list(page.steps):
        page.remove(s.uid)
    page.load_file(media["h264"])
    qt.wait_for(lambda: page._info is not None, 30)
    return page


def open_step(qt: Any, page: Any, kind: str) -> Any:
    page.add(kind)
    qt.wait_for(lambda: page.stage.shown is not None, 120)
    return page.stage.shown


def add_step(qt: Any, page: Any, kind: str, setup: Callable[[Any], object] | None = None) -> Any:
    """Add a *kind* step: its page opens over the Builder; *setup(tool page)*; Save."""
    n = len(page.steps)
    host = open_step(qt, page, kind)
    if setup is not None:
        setup(host.page)
        qt.pump(0.3)
    page.stage.save()
    qt.wait_for(lambda: len(page.steps) > n or bool(qt.messages("warning")), 60)
    assert len(page.steps) > n, qt.asked
    assert page.stage.shown is None
    return page.steps[n]


def _quiet(replacer: Any) -> None:
    replacer.mode_var.set(replacer.modeChoices[3])  # remove all sound


def _strong(sharpen: Any) -> None:
    sharpen.amount_var.set(0.85)


def test_the_page_shows_its_parts(qt, media):
    page = builder(qt, media)
    texts = qt.texts("all_in_one")
    assert "All-in-One Builder" in texts
    assert "Add a step" in texts
    assert "RENDER ALL STEPS" in texts
    assert page.planText == ""


def test_nothing_to_render_says_so(qt, media):
    page = builder(qt, media)
    page.render()
    assert qt.messages("warning") == ["Add at least one step."]
    page.src_row.set("")
    page.add("sharpen")
    assert qt.messages("info")[-1] == "Choose a video first."


@pytest.mark.ffmpeg
def test_a_step_page_hides_what_the_builder_does(qt, media):
    page = builder(qt, media)
    host = open_step(qt, page, "sharpen")
    qt.pump(0.3)
    from gui.kit import step_view

    panel_items = [
        it for it in qt.items(qt.item("all_in_one")) if step_view.kind(it) == "StepPanel"
    ]
    assert panel_items and panel_items[0].property("visible")
    shown = {step_view.kind(it): it.isVisible() for it in qt.items(panel_items[0])}
    assert shown.get("CompareView") is True  # the tool's own preview stays
    assert shown.get("RenderButton") is False
    assert shown.get("OutputSection") is False
    assert host.page.src_row.path == media["h264"]
    assert host.page.out_row.path.startswith(page.workdir)
    page.stage.discard()
    assert page.stage.shown is None and not page.steps and not page.flow.busy


@pytest.mark.ffmpeg
def test_steps_render_in_one_go(qt, media, outdir):
    page = builder(qt, media)
    sharp = add_step(qt, page, "sharpen", _strong)
    assert sharp.cmds and "cas=" in " ".join(sharp.cmds[0])
    quiet = add_step(qt, page, "replacer", _quiet)  # works on the sharpened video
    assert quiet.in_path != media["h264"] and os.path.exists(quiet.in_path)
    assert page.planText and page.planTone == "ok"
    out = str(outdir / "built.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_idle(300)
    assert not qt.messages("error"), qt.asked
    info = ff.probe(out, use_cache=False)
    assert info.has_video and not info.has_audio
    assert info.duration == pytest.approx(ff.probe(media["h264"]).duration, abs=0.3)


@pytest.mark.ffmpeg
def test_a_tool_says_what_it_needs(qt, media):
    page = builder(qt, media)
    host = open_step(qt, page, "replacer")
    host.page.audio_row.set("")
    page.stage.save()
    qt.wait_for(lambda: bool(qt.messages()), 30)
    assert page.stage.shown is host and not page.steps  # still open, to fix
    page.stage.discard()


@pytest.mark.ffmpeg
def test_discard_keeps_the_settings(qt, media):
    page = builder(qt, media)
    step = add_step(qt, page, "sharpen", _strong)
    page.settings(step.uid)
    qt.wait_for(lambda: page.stage.shown is step.host, 60)
    step.host.page.amount_var.set(0.25)
    qt.answer(0)  # yes, discard
    page.stage.discard()
    assert step.host.page.amount_var.get() == pytest.approx(0.85)
    assert not page.flow.busy


@pytest.mark.ffmpeg
def test_moving_and_copying(qt, media):
    page = builder(qt, media)
    a = add_step(qt, page, "sharpen")
    b = add_step(qt, page, "replacer", _quiet)
    page.move(b.uid, -1)
    assert [s.kind for s in page.steps] == ["replacer", "sharpen"]
    page.copy(a.uid)
    assert [s.kind for s in page.steps] == ["replacer", "sharpen", "sharpen"]
    rows = page.stepRows
    assert [r["n"] for r in rows] == [1, 2, 3] and rows[0]["name"] == "Audio Replacer"
    page.remove(rows[2]["uid"])
    assert len(page.steps) == 2


@pytest.mark.ffmpeg
def test_recipe_round_trip(qt, media, tmp_path):
    from core.step_list import recipe_data, steps_from_recipe

    page = builder(qt, media)
    add_step(qt, page, "sharpen", _strong)
    add_step(qt, page, "replacer", _quiet)
    path = tmp_path / "r.json"
    qt.choose_file(str(path))
    page.saveRecipe()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert [s["kind"] for s in data["steps"]] == ["sharpen", "replacer"]
    assert data["steps"][0]["state"]["vars"]["amount_var"] == pytest.approx(0.85)
    again = steps_from_recipe(data, page.src)
    assert not again[0].stale
    other = steps_from_recipe(data, media["h264_b"])
    assert all(s.stale for s in other)
    with pytest.raises(ValueError):
        steps_from_recipe({"version": 1, "steps": [{"kind": "nonsense"}]}, page.src)
    assert recipe_data(page.steps, page.src, "h264")["codec"] == "h264"


RECIPE_14 = {
    "recipe": "ffmpeg-workbench all-in-one",
    "version": 1,
    "video": "elsewhere.mp4",
    "video_id": "elsewhere.mp4|123",
    "codec": "h264",
    "steps": [
        {
            "kind": "sharpen",
            "state": {
                "vars": {
                    "src_var": "/old/elsewhere.mp4",
                    "method_var": "Unsharp mask (classic)",
                    "amount_var": 0.65,
                    "radius_var": 7,
                    "edges_var": False,
                    "encoder._codec_var": "H.264 / AVC (most compatible)",
                },
                "extra": {},
            },
            "cmds": [["ffmpeg", "-y", "-i", "<in>", "-vf", "unsharp=7:7:1.3", "<out>"]],
            "out_ext": ".mp4",
            "python": False,
        },
        {
            "kind": "replacer",
            "state": {
                "vars": {"mode_var": "Remove all sound", "fade_var": True, "offset_var": "0"},
                "extra": {},
            },
            "cmds": None,
            "out_ext": ".mp4",
            "python": False,
        },
    ],
}


@pytest.mark.ffmpeg
def test_a_recipe_saved_by_1_4_renders(qt, media, outdir, tmp_path):
    """A 1.4 recipe made on another video: each step is set up again from its
    saved settings (by the names 1.4 used), then rendered."""
    page = builder(qt, media)
    path = tmp_path / "old.json"
    path.write_text(json.dumps(RECIPE_14), encoding="utf-8")
    qt.choose_file(str(path))
    page.openRecipe()
    assert [s.kind for s in page.steps] == ["sharpen", "replacer"]
    assert all(s.stale for s in page.steps)
    out = str(outdir / "from_1_4.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_for(lambda: not page.flow.busy, 120)
    qt.wait_idle(300)
    assert not qt.messages("error") and not qt.messages("warning"), qt.asked
    sharp = page.steps[0]
    assert "unsharp" in " ".join(sharp.cmds[0])  # the 1.4 method came back
    assert sharp.host.page.radius_var.get() == 7
    info = ff.probe(out, use_cache=False)
    assert info.has_video and not info.has_audio


@pytest.mark.ffmpeg
def test_a_new_video_updates_the_steps(qt, media, outdir):
    page = builder(qt, media)
    add_step(qt, page, "sharpen")
    page.load_file(media["h264_b"])
    qt.wait_for(lambda: page._info is not None, 30)
    assert page.steps[0].stale
    out = str(outdir / "other.mp4")
    page.out_row.set(out)
    page.render()
    qt.wait_for(lambda: not page.flow.busy, 120)
    qt.wait_idle(300)
    assert not qt.messages("error"), qt.asked
    assert page.steps[0].in_path == media["h264_b"], page.log.lines()
    assert ff.probe(out, use_cache=False).has_video
