"""Running tools on many files from the window: the Batch Processor running a
tool (as it opens, with a person's preset or a built-in one), a job file or a
custom tab - each file its own queue job - and Watch Folder processing files
dropped into a folder while it watches."""

from __future__ import annotations

import os
import shutil
from typing import Any

import pytest

from core import custom_tabs as ct
from core import ffmpeg as ff
from core import user_presets as up
from core.queue_manager import RenderQueueManager

pytestmark = [pytest.mark.gui, pytest.mark.ffmpeg]


@pytest.fixture(scope="module")
def ui():
    from tests.gui_harness import Harness

    return Harness.instance()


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


def _batch(ui, files: list[str]) -> Any:
    from tabs.transcoder.batch import OPERATION_LIST

    ui.reset()
    tab = ui.fresh("Batch Processor")
    tab._clear()
    for f in files:
        tab.load_file(f)
    tab._op_var.set(dict(OPERATION_LIST)["tool"])
    tab._on_op_change()
    return tab


def _run_batch(ui, tab: Any, out) -> list[str]:
    tab._out_var.set(str(out))
    tab._run()
    ui.wait_for(lambda: not tab.tools.busy, 300)
    ui.wait_idle(300)
    assert not ui.dialogs.errors(), ui.dialogs.log
    assert not ui.dialogs.warnings(), ui.dialogs.log
    return sorted(os.listdir(out))


def _rotation(path: str) -> int:
    return ff.probe(path, use_cache=False).require_video().rotation


def test_batch_runs_a_tool_on_each_file_as_its_own_job(ui, media, tmp_path):
    files = _clips(media, tmp_path / "in", "a.mp4", "b.mp4")
    tab = _batch(ui, files)
    assert tab.tools.chooser.choose("rotate_flip")
    tab.tools.pattern_var.set("{n}-{name}")
    made = _run_batch(ui, tab, tmp_path / "out")
    assert made == ["001-a.mp4", "002-b.mp4"]
    assert all(abs(_rotation(str(tmp_path / "out" / m))) == 90 for m in made)
    names = [t.name for t in RenderQueueManager.get_instance().get_all_tasks()]
    assert "Rotate & Flip: a.mp4" in names and "Rotate & Flip: b.mp4" in names
    log = tab.console.get("1.0", "end")
    assert "2 of 2 file(s) done." in log


def test_batch_runs_a_persons_own_preset(ui, media, tmp_path, store):
    up.save("rotate_flip", "Turn properly", {"vars": {"lossless_var": 0, "rot_var": 90}})
    files = _clips(media, tmp_path / "in", "a.mp4")
    tab = _batch(ui, files)
    chooser = tab.tools.chooser
    chooser.choose("rotate_flip")
    chooser._fill_presets()
    values = list(chooser.preset_box.cget("values"))
    chooser.preset_box.current(values.index("★ Turn properly"))
    made = _run_batch(ui, tab, tmp_path / "out")
    info = ff.probe(str(tmp_path / "out" / made[0]), use_cache=False)
    assert (info.width, info.height) == (720, 1280) and info.require_video().rotation == 0


def test_batch_runs_a_job_file_and_skips_done_files(ui, media, tmp_path):
    job = tmp_path / "turn.ffwjob"
    up.write_job(
        up.Job("rotate_flip", {"vars": {"rot_var": 180}, "extra": {}}, name="Upside down"), str(job)
    )
    files = _clips(media, tmp_path / "in", "a.mp4", "b.mp4")
    out = tmp_path / "out"
    out.mkdir()
    (out / "a_upside_down.mp4").write_bytes(b"made before")
    tab = _batch(ui, files)
    chooser = tab.tools.chooser
    chooser.source_var.set("job")
    chooser._source_changed()
    chooser.job_row.set(str(job))
    assert "Rotate & Flip" in chooser.note.cget("text")
    tab.skip_done_var.set(True)
    made = _run_batch(ui, tab, out)
    assert made == ["a_upside_down.mp4", "b_upside_down.mp4"]
    assert (out / "a_upside_down.mp4").read_bytes() == b"made before"
    assert abs(_rotation(str(out / "b_upside_down.mp4"))) == 180
    assert "already done" in tab.console.get("1.0", "end")


def test_a_tool_that_cant_run_on_files_says_so(ui, media, tmp_path):
    job = tmp_path / "join.ffwjob"
    up.write_job(up.Job("batch_joiner", {}), str(job))
    tab = _batch(ui, _clips(media, tmp_path / "in", "a.mp4"))
    chooser = tab.tools.chooser
    chooser.source_var.set("job")
    chooser._source_changed()
    chooser.job_row.set(str(job))
    assert "can't run" in chooser.note.cget("text")
    tab._out_var.set(str(tmp_path / "out"))
    tab._run()
    ui.pump(0.2)
    assert any("can't run" in w[2] for w in ui.dialogs.warnings()), ui.dialogs.log


def test_a_tools_built_in_preset_is_listed_and_used(ui, media, tmp_path):
    from core import automation as auto
    from tabs.kit.job_runner import JobRunner, Status, What
    from tabs.kit.what_chooser import read_builtins

    names = read_builtins(ui.app, "loudness")
    assert len(names) > 1, names
    seen = []
    runner = JobRunner(ui.app, What("loudness", builtin=names[-1]), seen.append)
    src = _clips(media, tmp_path / "in", "a.mp4")[0]
    runner.add([auto.Target(src, str(tmp_path / "out"))])
    ui.wait_for(lambda: any(o.status is not Status.QUEUED for o in seen), 300)
    assert [o.status for o in seen] == [Status.QUEUED, Status.DONE], seen
    assert ff.probe(seen[-1].output, use_cache=False).has_audio
    seen.clear()
    wrong = JobRunner(ui.app, What("loudness", builtin="No such preset"), seen.append)
    wrong.add([auto.Target(src, str(tmp_path / "out"))])
    ui.wait_for(lambda: bool(seen), 120)
    assert seen[0].status is Status.FAILED and "No such preset" in seen[0].message


def test_a_custom_tab_runs_on_a_folder(ui, media, tmp_path):
    from core import custom_manage as manage

    design = ct.starter("Small grey")
    command = next(b for b in design.blocks if b.kind is ct.BlockKind.COMMAND)
    command.options["command"] = (
        "-i {source} -vf scale=160:-2,hue=s=0 -c:v libx264 -crf 30 -c:a aac {output}"
    )
    manage.put(design)
    try:
        ui.reset()
        page = ui.open(design.id)
        page.run_on_folder()  # the ⋯ menu's "Run on a folder…"
        ui.pump(0.2)
        tab = ui.app.current()
        assert type(tab).__name__ == "BatchTab"
        assert tab.tools.chooser.kind() == design.id
        tab._clear()
        tab.add_folder(os.path.dirname(_clips(media, tmp_path / "in", "a.mp4", "b.mkv")[0]))
        made = _run_batch(ui, tab, tmp_path / "out")
        assert len(made) == 2
        assert all(ff.probe(str(tmp_path / "out" / m), use_cache=False).width == 160 for m in made)
    finally:
        ui.app.show_page("home")
        manage.remove(design.id)


def test_watch_folder_processes_new_files(ui, media, tmp_path):
    watch, out = tmp_path / "watched", tmp_path / "results"
    _clips(media, watch, "there-before.mp4")
    ui.reset()
    tab = ui.fresh("Watch Folder")
    tab.watcher.settle = 0.5
    assert tab.chooser.choose("rotate_flip")
    tab.watch_dir_var.set(str(watch))
    tab.out_dir_var.set(str(out))
    tab.move_done_var.set(True)
    assert tab.start(), ui.dialogs.log
    assert "only while the app is open" in tab.status.cget("text")
    (watch / "arriving.part.mp4").write_bytes(b"half")  # being written: never used
    (watch / "notes.txt").write_text("not a video")
    _clips(media, tmp_path / "elsewhere", "new.mp4")
    shutil.move(str(tmp_path / "elsewhere" / "new.mp4"), str(watch / "new.mp4"))
    result = out / "new_rotate_flip.mp4"
    ui.wait_for(lambda: (watch / "done" / "new.mp4").exists(), 300)
    assert abs(_rotation(str(result))) == 90
    ui.pump(2.0)  # a few more looks: nothing else is taken
    tab.stop()
    ui.wait_idle(120)
    assert sorted(os.listdir(out)) == ["new_rotate_flip.mp4"]
    assert (watch / "there-before.mp4").exists() and (watch / "arriving.part.mp4").exists()
    rows = [tab.list.get(i) for i in range(tab.list.size())]
    assert any("new.mp4" in r and "✔" in r for r in rows), rows
    assert not ui.dialogs.errors(), ui.dialogs.log


def test_watch_folder_saving_into_the_watched_folder_never_loops(ui, media, tmp_path):
    watch = tmp_path / "watched"
    watch.mkdir()
    ui.reset()
    tab = ui.fresh("Watch Folder")
    tab.watcher.settle = 0.3
    tab.chooser.choose("rotate_flip")
    tab.watch_dir_var.set(str(watch))
    tab.out_dir_var.set(str(watch))  # results land where it watches
    tab.move_done_var.set(False)
    assert tab.start()
    _clips(media, tmp_path / "elsewhere", "a.mp4")
    shutil.move(str(tmp_path / "elsewhere" / "a.mp4"), str(watch / "a.mp4"))
    ui.wait_for(lambda: (watch / "a_rotate_flip.mp4").exists(), 300)
    ui.pump(3.0)
    tab.stop()
    ui.wait_idle(120)
    assert sorted(os.listdir(watch)) == ["a.mp4", "a_rotate_flip.mp4"]


def test_watch_folder_needs_its_folders(ui, tmp_path):
    ui.reset()
    tab = ui.fresh("Watch Folder")
    tab.chooser.choose("rotate_flip")
    tab.watch_dir_var.set(str(tmp_path / "missing"))
    tab.out_dir_var.set(str(tmp_path))
    assert not tab.start()
    assert any("folder to watch" in w[2] for w in ui.dialogs.warnings()), ui.dialogs.log
    assert not tab.watching
