"""Batch Processor on the Qt window: one operation, or any tool, on many files -
and the kit that runs a tool on files out of sight (gui/kit/job_runner.py)."""

from __future__ import annotations

import os
import shutil
from typing import Any

import pytest

from core import automation as auto
from core import ffmpeg as ff
from core import user_presets as up
from core.queue_manager import RenderQueueManager

pytestmark = [pytest.mark.qt]


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(up, "store_path", lambda: str(tmp_path / "my_presets.json"))


def _clips(media, folder, *names: str) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for n in names:
        shutil.copyfile(media["h264"], folder / n)
        out.append(str(folder / n))
    return out


def _batch(qt, files: list[str], op: str = "tool") -> Any:
    from gui.pages.transcoder.batch import operation_list

    page = qt.open("batch")
    page.files.clear()
    for f in files:
        page.load_file(f)
    page._op_var.set(dict(operation_list())[op])
    page.skip_done_var.set(False)
    return page


def _run(qt, page, out) -> list[str]:
    page._out_var.set(str(out))
    page.render()
    qt.wait_for(lambda: not page.tools.busy, 300)
    qt.wait_idle()
    assert not qt.messages("error"), qt.asked
    assert not qt.messages("warning"), qt.asked
    return sorted(os.listdir(out))


def test_the_page_shows_its_settings(qt):
    qt.open("batch")
    texts = qt.texts("batch")
    assert "PROCESS ALL FILES" in texts and "Re-encode (H.264)" in texts


def test_no_files_says_so(qt):
    page = qt.open("batch")
    page.files.clear()
    page.render()
    assert qt.messages("warning")


def test_a_folder_with_its_subfolders(qt, media, tmp_path):
    _clips(media, tmp_path / "in", "a.mp4")
    _clips(media, tmp_path / "in" / "sub", "b.mp4")
    (tmp_path / "in" / "notes.txt").write_text("x", encoding="utf-8")
    page = _batch(qt, [])
    page.subfolders_var.set(True)
    page.add_folder(str(tmp_path / "in"))
    page.subfolders_var.set(False)
    assert sorted(os.path.basename(p) for p in page.input_files) == ["a.mp4", "b.mp4"]
    assert page.subdirs == {str(tmp_path / "in" / "sub" / "b.mp4"): "sub"}
    assert "2 files queued" in page.countText
    page.files.clear()
    assert page.subdirs == {}


@pytest.mark.ffmpeg
def test_an_operation_on_every_file(qt, media, tmp_path):
    files = _clips(media, tmp_path / "in", "a.mp4", "b.mp4")
    page = _batch(qt, files, "audio_mp3")
    made = _run(qt, page, tmp_path / "out")
    assert len(made) == 2 and all(m.endswith(".mp3") for m in made)
    assert ff.probe(str(tmp_path / "out" / made[0]), use_cache=False).has_audio


@pytest.mark.ffmpeg
def test_a_tool_on_each_file_as_its_own_job(qt, media, tmp_path):
    files = _clips(media, tmp_path / "in", "a.mp4", "b.mp4")
    page = _batch(qt, files)
    assert page.tools.chooser.choose("sharpen")
    page.tools.pattern_var.set("{n}-{name}")
    made = _run(qt, page, tmp_path / "out")
    page.tools.pattern_var.set(auto.DEFAULT_PATTERN)
    assert made == ["001-a.mp4", "002-b.mp4"]
    names = [t.name for t in RenderQueueManager.get_instance().get_all_tasks()]
    assert "Sharpen: a.mp4" in names and "Sharpen: b.mp4" in names
    assert "2 of 2 file(s) done." in page.log.text
    assert ff.probe(str(tmp_path / "out" / made[0]), use_cache=False).has_video


@pytest.mark.ffmpeg
def test_a_persons_own_preset(qt, media, tmp_path, store):
    from gui.pages.visuals.sharpen import METHODS

    up.save("sharpen", "Classic", {"vars": {"method_var": METHODS["unsharp"]}})
    page = _batch(qt, _clips(media, tmp_path / "in", "a.mp4"))
    chooser = page.tools.chooser
    chooser.choose("sharpen")
    chooser.fill_presets()
    assert "★ Classic" in chooser.presetChoices
    chooser.preset_var.set("★ Classic")
    assert chooser.what().settings["vars"] == {"method_var": METHODS["unsharp"]}
    made = _run(qt, page, tmp_path / "out")
    assert made == ["a_sharpen.mp4"]


@pytest.mark.ffmpeg
def test_a_job_file_and_files_already_done(qt, media, tmp_path):
    job = tmp_path / "sharp.ffwjob"
    up.write_job(up.Job("sharpen", {"vars": {}, "extra": {}}, name="Crisp"), str(job))
    files = _clips(media, tmp_path / "in", "a.mp4", "b.mp4")
    out = tmp_path / "out"
    out.mkdir()
    (out / "a_crisp.mp4").write_bytes(b"made before")
    page = _batch(qt, files)
    chooser = page.tools.chooser
    chooser.source_var.set("job")
    chooser.job_row.set(str(job))
    assert "Sharpen" in chooser.note
    page.skip_done_var.set(True)
    made = _run(qt, page, out)
    chooser.source_var.set("tool")
    assert made == ["a_crisp.mp4", "b_crisp.mp4"]
    assert (out / "a_crisp.mp4").read_bytes() == b"made before"
    assert "already done" in page.log.text


def test_a_tool_that_cant_run_on_files_says_so(qt, media, tmp_path):
    job = tmp_path / "join.ffwjob"
    up.write_job(up.Job("batch_joiner", {}), str(job))
    page = _batch(qt, _clips(media, tmp_path / "in", "a.mp4"))
    chooser = page.tools.chooser
    chooser.source_var.set("job")
    chooser.job_row.set(str(job))
    assert "can't run" in chooser.note
    page._out_var.set(str(tmp_path / "out"))
    page.render()
    chooser.source_var.set("tool")
    assert any("can't run" in m for m in qt.messages("warning"))


def test_a_tool_not_made_for_this_window_yet_says_so(qt, media, tmp_path):
    from gui.kit import job_runner as jr

    assert jr.why_not("sharpen") == ""
    from core.tools import ToolId

    trimmer = jr.why_not(ToolId.QUICK_TRIMMER.value)  # its Qt page may not be made yet
    assert trimmer == "" or "isn't ready" in trimmer
    assert "can't run" in jr.why_not("batch_joiner")
    assert "no tool called" in jr.why_not("no_such_thing")
