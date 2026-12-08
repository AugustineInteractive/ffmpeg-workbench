"""Encode Queue (1.4.7): save and load the queue, last session's unfinished
jobs offered back, and what happens when the queue finishes.

Sleep and shut down are never really done: core.power.act is replaced by a
recorder in every test that gets that far (and the tests run with
CROSSFADER_NO_POWER set, so a slip would still start nothing)."""

from __future__ import annotations

import json
import os
import shutil
import threading

import pytest

from core import ffmpeg as ff
from core import power, queue_store
from core.power import WhenDone
from core.queue_manager import RenderQueueManager, TaskStatus

pytestmark = pytest.mark.gui


@pytest.fixture
def q():
    queue = RenderQueueManager.get_instance()
    queue.clear_finished()
    yield queue
    queue.set_when_done(WhenDone.NOTHING)
    queue.cancel_all()
    queue.clear_finished()


@pytest.fixture
def acted(monkeypatch):
    """What core.power.act was asked to do (and nothing is done)."""
    done: list[WhenDone] = []
    monkeypatch.setattr(power, "act", lambda action, **kw: done.append(action))
    return done


def _encode(src: str, out: str) -> tuple[tuple[str, ...], ...]:
    return (
        (
            ff.ffmpeg_path(),
            "-hide_banner",
            "-y",
            "-i",
            src,
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-an",
            out,
        ),
    )


def _names(tab) -> dict[str, str]:
    return {tab.tree.set(i, "name"): tab.tree.set(i, "status") for i in tab.tree.get_children()}


def test_a_saved_queue_loads_back_and_runs(ui, q, media, tmp_path):
    """Done stays done, a missing source is skipped and shown, a waiting job runs
    for real; saving again keeps every job."""
    src = str(tmp_path / "clip.mp4")
    shutil.copyfile(media["h264"], src)
    gone = str(tmp_path / "deleted.mp4")
    out = str(tmp_path / "clip_encoded.mp4")
    job = queue_store.SavedJob
    path = str(tmp_path / "saved.json")
    queue_store.save(
        path,
        [
            job(
                "old one",
                str(tmp_path / "old.mp4"),
                _encode(src, "x"),
                (src,),
                status=TaskStatus.DONE,
            ),
            job("clip", out, _encode(src, out), (src,)),
            job("lost", str(tmp_path / "l.mp4"), _encode(gone, "y"), (gone,)),
        ],
    )
    tab = ui.fresh("Encode Queue")
    report = tab.files.load(path)
    assert report is not None and report.skipped == ["lost"]
    ui.wait_idle(60)
    assert _names(tab) == {"old one": "DONE", "clip": "DONE", "lost": "SKIPPED"}
    lost = next(t for t in q.get_all_tasks() if t.name == "lost")
    assert "deleted.mp4" in tab.tree.set(lost.id, "progress")
    kind, _title, message = ui.dialogs.log[-1]
    assert kind == "showwarning" and "lost" in message
    assert ui.probe(out)["streams"][0]["codec_name"] == "h264"

    again = str(tmp_path / "again.json")
    ui.answer_save_as(again)
    assert tab.files.ask_save() == again
    with open(again, encoding="utf-8") as fh:
        saved = json.load(fh)["jobs"]
    # the skipped job is saved to run next time (if its file is back by then)
    assert [(j["name"], j["status"]) for j in saved] == [
        ("old one", "done"),
        ("clip", "done"),
        ("lost", "pending"),
    ]


def test_saving_says_which_jobs_could_not_be_saved(ui, q, tmp_path):
    gate = threading.Event()
    q.enqueue("step by step", work=lambda progress_cb, cancel_fn: gate.wait(20) and 0)
    tab = ui.fresh("Encode Queue")
    assert tab.files.ask_save() == ""  # nothing that can be saved
    assert ui.dialogs.log[-1][0] == "showinfo" and "1" in ui.dialogs.log[-1][2]
    gate.set()
    ui.wait_idle(30)


def test_a_damaged_file_is_refused(ui, q, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    tab = ui.fresh("Encode Queue")
    assert tab.files.load(str(bad)) is None
    assert ui.dialogs.log[-1][0] == "showerror"


def _finish_one(q, ok: bool = True) -> None:
    q.enqueue("job", work=lambda progress_cb, cancel_fn: 0 if ok else 1)


def test_shut_down_waits_for_a_countdown_then_acts(ui, q, acted):
    tab = ui.fresh("Encode Queue")
    tab.when_done.choose(WhenDone.SHUTDOWN)
    watch = ui.app.queue_watch
    _finish_one(q)
    ui.wait_idle(30)
    ui.wait_for(lambda: watch.countdown is not None, 10)
    countdown = watch.countdown
    assert countdown.seconds_left > power.COUNTDOWN_SECONDS - 5 and acted == []
    assert "shut down" in countdown.text.cget("text")
    countdown.finish()  # "Shut down now"
    ui.wait_for(lambda: acted == [WhenDone.SHUTDOWN], 10)
    ui.pump(0.2)
    assert q.run.when_done is WhenDone.NOTHING  # used once
    assert tab.when_done.box.value is WhenDone.NOTHING


def test_the_countdown_can_be_cancelled(ui, q, acted):
    tab = ui.fresh("Encode Queue")
    tab.when_done.choose(WhenDone.SLEEP)
    _finish_one(q)
    ui.wait_idle(30)
    watch = ui.app.queue_watch
    ui.wait_for(lambda: watch.countdown is not None, 10)
    watch.countdown.cancel_button.invoke()
    ui.pump(0.2)
    assert watch.countdown is None and acted == []
    assert q.run.when_done is WhenDone.NOTHING


def test_choosing_do_nothing_stops_the_countdown(ui, q, acted):
    tab = ui.fresh("Encode Queue")
    tab.when_done.choose(WhenDone.SHUTDOWN)
    _finish_one(q)
    ui.wait_idle(30)
    watch = ui.app.queue_watch
    ui.wait_for(lambda: watch.countdown is not None, 10)
    tab.when_done.choose(WhenDone.NOTHING)
    ui.wait_for(lambda: watch.countdown is None, 5)
    assert acted == []


def test_nothing_happens_when_a_job_failed(ui, q, acted):
    tab = ui.fresh("Encode Queue")
    tab.when_done.choose(WhenDone.SHUTDOWN)
    both_queued = threading.Event()  # one run with both jobs (not two runs, one each)

    def first(progress_cb, cancel_fn) -> int:
        both_queued.wait(10)
        return 0

    q.enqueue("job", work=first)
    _finish_one(q, ok=False)
    both_queued.set()
    ui.wait_idle(30)
    ui.pump(0.3)
    assert ui.app.queue_watch.countdown is None and acted == []
    held = [m for kind, _t, m in ui.dialogs.log if kind == "showwarning"]
    assert held and "1 failed" in held[-1] and "not shut down" in held[-1]
    assert q.run.when_done is WhenDone.NOTHING


def test_quit_the_app_counts_down_too(ui, q, monkeypatch):
    quits: list[int] = []
    watch = ui.app.queue_watch
    monkeypatch.setattr(watch, "_quit", lambda: quits.append(1))
    ui.fresh("Encode Queue").when_done.choose(WhenDone.QUIT)
    _finish_one(q)
    ui.wait_idle(30)
    ui.wait_for(lambda: watch.countdown is not None, 10)
    assert quits == []
    watch.countdown.finish()
    assert quits == [1]


def test_the_countdown_acts_on_its_own_at_zero(ui):
    from tabs.kit.countdown import Countdown

    happened: list[str] = []
    box = Countdown(
        ui.app,
        title="t",
        message=lambda s: f"{s} s",
        now_label="now",
        seconds=1,
        on_done=lambda: happened.append("done"),
        on_cancel=lambda: happened.append("cancel"),
    )
    assert box.text.cget("text") == "1 s"
    ui.wait_for(lambda: happened == ["done"], 5)
    assert not box.win.winfo_exists()


def _watch(tmp_path, ui, journal_path=None):
    from shell.queue_watch import QueueWatch

    shown: list[int] = []
    journal = queue_store.Journal(journal_path or str(tmp_path / "unfinished.json"))
    watch = QueueWatch(
        ui.app,
        quit_app=lambda: None,
        show_queue=lambda: shown.append(1),
        set_status=lambda text: None,
        journal=journal,
        start_after=None,
    )
    return watch, shown


def test_last_sessions_unfinished_jobs_are_offered_back(ui, q, media, tmp_path):
    src = str(tmp_path / "left.mp4")
    shutil.copyfile(media["h264"], src)
    out = str(tmp_path / "left_encoded.mp4")
    path = str(tmp_path / "unfinished.json")
    queue_store.save(path, [queue_store.SavedJob("left", out, _encode(src, out), (src,))])
    watch, shown = _watch(tmp_path, ui, path)
    ui.answer("askyesno", True)
    watch.start()
    assert shown == [1]
    ui.wait_idle(60)
    assert ui.probe(out)["streams"][0]["codec_name"] == "h264"
    assert not os.path.exists(path)  # nothing unfinished any more
    watch.closing()
    watch.journal.release()


def test_unfinished_jobs_refused_are_forgotten(ui, q, tmp_path):
    path = str(tmp_path / "unfinished.json")
    queue_store.save(path, [queue_store.SavedJob("left", "o.mp4", _encode("/a.mp4", "o.mp4"))])
    watch, shown = _watch(tmp_path, ui, path)
    ui.answer("askyesno", False)
    watch.start()
    assert shown == [] and not os.path.exists(path) and not q.get_all_tasks()
    watch.closing()
    watch.journal.release()


def test_closing_the_app_keeps_the_waiting_jobs(ui, q, media, tmp_path):
    """Jobs stopped because the app closes are offered again next time."""
    watch, _shown = _watch(tmp_path, ui)
    watch.start()
    gate = threading.Event()
    q.enqueue("blocker", work=lambda progress_cb, cancel_fn: gate.wait(20) and 0)
    out = str(tmp_path / "o.mp4")
    q.enqueue("waiting", out, work=[list(_encode(media["h264"], out)[0])], inputs=[media["h264"]])
    ui.pump(0.3)
    watch.closing()  # what quitting does before it stops the jobs
    q.cancel_all()
    gate.set()
    ui.wait_idle(30)
    assert [j.name for j in watch.journal.left_over()] == ["waiting"]
    assert all(t.status is TaskStatus.CANCELLED for t in q.get_all_tasks())
    watch.journal.release()


def test_a_second_window_leaves_the_first_ones_jobs_alone(ui, q, tmp_path):
    path = str(tmp_path / "unfinished.json")
    queue_store.save(path, [queue_store.SavedJob("left", "o.mp4", _encode("/a.mp4", "o.mp4"))])
    first = queue_store.Journal(path)
    assert first.claim()
    watch, _shown = _watch(tmp_path, ui, path)
    watch.start()
    assert not ui.dialogs.log and os.path.exists(path)
    watch.closing()
    first.release()


def test_quitting_before_the_offer_keeps_last_sessions_jobs(ui, q, tmp_path):
    path = str(tmp_path / "unfinished.json")
    queue_store.save(path, [queue_store.SavedJob("left", "o.mp4", _encode("/a.mp4", "o.mp4"))])
    watch, _shown = _watch(tmp_path, ui, path)
    watch.closing()  # the app closed before the offer was made
    assert [j.name for j in queue_store.load(path)] == ["left"]
    watch.journal.release()
