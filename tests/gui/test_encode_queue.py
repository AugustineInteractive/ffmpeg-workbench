"""Encode Queue on the Qt window: the render queue as a list - cancel, retry,
reorder, save and load, "when done" - and encode jobs of one's own."""

from __future__ import annotations

import json
import shutil
import threading

import pytest

from core import ffmpeg as ff
from core import queue_store
from core.power import WhenDone
from core.queue_manager import RenderQueueManager, TaskStatus

pytestmark = [pytest.mark.qt]


@pytest.fixture
def q():
    queue = RenderQueueManager.get_instance()
    queue.clear_finished()
    yield queue
    queue.set_when_done(WhenDone.NOTHING)
    queue.cancel_all()
    queue.clear_finished()


def _encode(src: str, out: str) -> tuple[tuple[str, ...], ...]:
    return (
        (
            ff.ffmpeg_path(), "-hide_banner", "-y", "-i", src, "-t", "1",
            "-c:v", "libx264", "-preset", "ultrafast", "-an", out,
        ),
    )  # fmt: skip


def _statuses(page) -> dict[str, str]:
    return {r["name"]: r["status"] for r in (page.rows.row(i) for i in page.rows.ids())}


def test_the_page_shows_its_parts(qt):
    qt.open("encode_queue")
    texts = qt.texts("encode_queue")
    for text in (
        "Retry",
        "Save queue…",
        "Do nothing",
        "Add to Queue",
        "Add Entire Folder to Queue",
    ):
        assert text in texts, text


def test_no_source_says_so(qt, q):
    page = qt.open("encode_queue")
    page.job_editor.src.set("")
    page.add_to_queue()
    page.cancel_selected()
    assert qt.messages("warning") and qt.messages("info")


@pytest.mark.ffmpeg
def test_a_job_of_ones_own_runs(qt, q, media, tmp_path):
    src = str(tmp_path / "clip.mp4")
    shutil.copyfile(media["h264"], src)
    page = qt.open("encode_queue")
    page.load_file(src)
    assert page.job_editor.out.get().endswith("clip_encoded.mp4")
    page.job_editor.editor["ed_preset_var"].set("ultrafast")
    page.job_editor.editor["ed_res_var"].set("640x360")
    page.add_to_queue()
    qt.pump(0.2)
    assert "clip.mp4" in page.rows.names()
    qt.wait_idle()
    page.job_editor.src.set("")
    page.job_editor.out.set("")
    page.job_editor.editor["ed_preset_var"].set("fast")
    page.job_editor.editor["ed_res_var"].set("Source")
    assert not qt.messages("error"), qt.messages("error")
    assert _statuses(page)["clip.mp4"] == "done"
    v = ff.probe(str(tmp_path / "clip_encoded.mp4"), use_cache=False).require_video()
    assert (v.width, v.height) == (640, 360)


def test_a_bad_combination_is_refused(qt, q, media):
    page = qt.open("encode_queue")
    page.job_editor.editor["ed_vcodec_var"].set("copy")
    page.job_editor.editor["ed_res_var"].set("1280x720")
    assert not page._queue_job(media["h264"], "/nonexistent/out.mp4")
    page.job_editor.editor["ed_vcodec_var"].set("libx264")
    page.job_editor.editor["ed_res_var"].set("Source")
    assert qt.messages("warning")


@pytest.mark.ffmpeg
def test_a_saved_queue_loads_back_and_runs(qt, q, media, tmp_path):
    src = str(tmp_path / "clip.mp4")
    shutil.copyfile(media["h264"], src)
    gone = str(tmp_path / "deleted.mp4")
    out = str(tmp_path / "clip_encoded.mp4")
    job = queue_store.SavedJob
    path = str(tmp_path / "saved.json")
    queue_store.save(
        path,
        [
            job("old one", str(tmp_path / "old.mp4"), _encode(src, "x"), (src,), status=TaskStatus.DONE),
            job("clip", out, _encode(src, out), (src,)),
            job("lost", str(tmp_path / "l.mp4"), _encode(gone, "y"), (gone,)),
        ],
    )  # fmt: skip
    page = qt.open("encode_queue")
    report = page.files.load(path)
    assert report is not None and report.skipped == ["lost"]
    qt.wait_idle()
    assert _statuses(page) == {"old one": "done", "clip": "done", "lost": "skipped"}
    lost = next(t for t in q.get_all_tasks() if t.name == "lost")
    assert "deleted.mp4" in page.rows.row(lost.id)["progress"]
    assert any("lost" in m for m in qt.messages("warning"))
    again = str(tmp_path / "again.json")
    qt.choose_file(again)
    assert page.files.ask_save() == again
    with open(again, encoding="utf-8") as fh:
        saved = json.load(fh)["jobs"]
    assert [(j["name"], j["status"]) for j in saved] == [
        ("old one", "done"),
        ("clip", "done"),
        ("lost", "pending"),
    ]


def test_a_damaged_queue_file_is_refused(qt, q, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    page = qt.open("encode_queue")
    assert page.files.load(str(bad)) is None
    assert qt.messages("error")


def test_a_failed_job_is_retried_in_place(qt, q):
    page = qt.open("encode_queue")
    tries: list[int] = []

    def flaky(progress_cb, cancel_fn):
        tries.append(1)
        return 1 if len(tries) == 1 else 0

    bad = q.enqueue("flaky job", work=flaky)
    qt.wait_idle()
    assert q.get_task(bad).status == "failed"
    qt.reset()
    assert page.retry() == 1  # nothing chosen: every failed job
    qt.wait_idle()
    assert page.rows.names().count("flaky job") == 1 and len(tries) == 2
    assert page.retry() == 0 and qt.messages("info")  # nothing failed now


def test_waiting_jobs_are_reordered(qt, q):
    if q._parallel() != 1:
        pytest.skip("one job at a time decides the order")
    page = qt.open("encode_queue")
    gate, ran = threading.Event(), []

    def blocker(progress_cb, cancel_fn):
        gate.wait(20)
        return 0

    def job(name):
        return lambda progress_cb, cancel_fn: ran.append(name) and 0

    q.enqueue("blocker", work=blocker)
    ids = [q.enqueue(n, work=job(n)) for n in ("one", "two", "three")]
    qt.pump(0.3)
    page.select(ids[2])
    page.move_up()
    page.move_up()
    qt.pump(0.2)
    assert page.rows.names()[-3:] == ["three", "one", "two"]
    page.move_down()
    qt.pump(0.2)
    assert page.rows.names()[-3:] == ["one", "three", "two"]
    gate.set()
    qt.wait_idle()
    assert ran == ["one", "three", "two"]


def test_when_done_is_the_queues_choice(qt, q):
    page = qt.open("encode_queue")
    page.when_done.choose(WhenDone.SLEEP)
    assert q.run.when_done is WhenDone.SLEEP
    page.when_done.box.value = WhenDone.SHUTDOWN  # as the drop-down sets it
    assert q.run.when_done is WhenDone.SHUTDOWN
    q.set_when_done(WhenDone.NOTHING)  # used once: back to nothing
    page._refresh()
    assert page.when_done.box.value is WhenDone.NOTHING


def test_low_priority_is_remembered(qt):
    from core import settings

    page = qt.open("encode_queue")
    page.low_var.set(True)
    assert settings.LOW_PRIORITY_JOBS.get() is True
    page.low_var.set(False)
    assert settings.LOW_PRIORITY_JOBS.get() is False
