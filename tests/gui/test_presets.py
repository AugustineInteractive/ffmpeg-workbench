"""Preset Manager on the Qt window: recipes saved, found, shared and run safely."""

from __future__ import annotations

import json
import pathlib
import shutil
import sys

import pytest

from core import ffmpeg as ff
from core.ops import presets as pr

pytestmark = [pytest.mark.qt]


def _choose(page, built_in: int) -> None:
    page.select(
        next(i for i, p in enumerate(page.presets) if p["cmd"] == pr.BUILT_IN[built_in]["cmd"])
    )


def test_the_page_shows_its_parts(qt):
    page = qt.open("presets")
    texts = qt.texts("presets")
    assert "Preset Manager" in texts and "RUN NOW" in texts and "Quick Insert" in texts
    assert len(page.rows) >= len(pr.BUILT_IN)


def test_the_list_is_searched_and_filtered(qt):
    page = qt.open("presets")
    page.search_var.set("audio only")
    assert [r["name"] for r in page.rows] == [pr.BUILT_IN[5]["name"]]
    page.search_var.set("")
    page.cat_filter_var.set("Archive")
    assert all(r["category"] == "Archive" for r in page.rows) and page.rows
    page.cat_filter_var.set("All")


def test_nothing_chosen_says_so(qt):
    page = qt.open("presets")
    page._selected_idx = None
    page.quick_run()
    assert qt.messages("info")


def test_a_preset_is_saved_duplicated_and_deleted(qt):
    page = qt.open("presets")
    page.new_preset()
    page.save_preset()  # no name
    page.editor["ed_name_var"].set("Mine")
    page.cmd_text.set("-i {INPUT} -c copy {OUTPUT} && rm -rf ~")
    page.save_preset()  # a shell trick: refused
    assert len(qt.messages("warning")) == 2
    page.cmd_text.set("-i {INPUT} -c copy {OUTPUT}")
    page.save_preset()
    assert any("Mine" in m for m in qt.messages("info"))
    mine = next(i for i, p in enumerate(page.presets) if p["name"] == "Mine")
    page.select(mine)
    page.duplicate()
    assert any(p["name"] == "Mine (copy)" for p in page.presets)
    qt.answer(0, 0)  # yes, delete
    page.delete_selected()
    page.select(next(i for i, p in enumerate(page.presets) if p["name"] == "Mine (copy)"))
    page.delete_selected()
    assert not any(p["name"].startswith("Mine") for p in page.presets)
    _choose(page, 0)
    page.delete_selected()  # built in: can't
    assert any("Built-in" in m for m in qt.messages("warning"))


def test_presets_are_exported_and_imported(qt, tmp_path):
    page = qt.open("presets")
    out = tmp_path / "mine.json"
    qt.choose_file(str(out))
    page.export_presets()
    assert json.loads(out.read_text(encoding="utf-8"))
    src = tmp_path / "in.json"
    src.write_text(
        json.dumps(
            [
                {"name": "Shared one", "cmd": "-i {INPUT} {OUTPUT}"},
                {"name": "Bad", "cmd": "rm -rf /"},
            ]
        ),
        encoding="utf-8",
    )
    qt.choose_file(str(src))
    page.import_presets()
    assert any("Added 1" in m and "Skipped 1" in m for m in qt.messages("info"))
    page.select(next(i for i, p in enumerate(page.presets) if p["name"] == "Shared one"))
    qt.answer(0)
    page.delete_selected()


@pytest.mark.ffmpeg
def test_a_hostile_file_name_runs_safely(qt, media, tmp_path, outdir):
    name = 'clip"; touch wme_pwned_marker; echo $(touch wme_pwned_marker2) ".mp4'
    if sys.platform == "win32":
        name = "clip & copy nul wme_pwned_marker & echo %PATH% ^& (call wme_pwned_marker2).mp4"
    src = tmp_path / name
    shutil.copyfile(media["h264"], src)
    markers = [
        d / m
        for d in (tmp_path, pathlib.Path.cwd(), outdir)
        for m in ("wme_pwned_marker", "wme_pwned_marker2")
    ]
    page = qt.open("presets")
    _choose(page, 5)  # audio only
    page.quick.src.set(str(src))
    out = str(outdir / "preset.m4a")
    page.quick.out.set(out)
    page.render()
    qt.wait_idle()
    page.quick.src.set("")
    page.quick.out.set("")
    assert not qt.messages("error"), qt.messages("error")
    assert not any(m.exists() for m in markers)
    info = ff.probe(out, use_cache=False)
    assert info.has_audio and not info.has_video


@pytest.mark.ffmpeg
def test_a_sample_says_how_big_the_whole_file_would_be(qt, media, outdir):
    page = qt.open("presets")
    _choose(page, 2)  # H.265 quick compress
    page.quick.src.set(media["h264"])
    page.quick.out.set(str(outdir / "whole.mp4"))
    page.quick.try_sample()
    qt.wait_idle()
    page.quick.src.set("")
    page.quick.out.set("")
    assert not qt.messages("error") and not qt.messages("info")
    sample = outdir / "whole_sample.mp4"
    assert sample.exists() and not (outdir / "whole.mp4").exists()
    assert "whole_sample.mp4" in page.quick.sampleText
