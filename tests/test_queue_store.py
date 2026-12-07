"""The render queue on disk (core/queue_store.py), what happens when it
finishes (core/power.py) and how a run of jobs is told apart (core/queue_run.py).

No test here ever starts a power command: they all go through a fake runner,
and the tests run with CROSSFADER_NO_POWER set (tests/conftest.py)."""

from __future__ import annotations

import json
import os

import pytest

from core import ffmpeg as ff
from core import power, queue_store
from core.power import WhenDone
from core.queue_manager import RenderTask, TaskStatus
from core.queue_run import QueueRun, RunOutcome

# ── core/power.py ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("action", "system", "first"),
    [
        (WhenDone.SLEEP, "linux", ["systemctl", "suspend"]),
        (WhenDone.SHUTDOWN, "linux", ["systemctl", "poweroff"]),
        (WhenDone.SHUTDOWN, "win32", ["shutdown", "/s", "/t", "0"]),
        (WhenDone.SLEEP, "darwin", ["pmset", "sleepnow"]),
        (
            WhenDone.SHUTDOWN,
            "darwin",
            ["osascript", "-e", 'tell application "System Events" to shut down'],
        ),
    ],
)
def test_each_system_has_its_own_commands(action, system, first):
    assert power.commands_for(action, system)[0] == first


def test_linux_falls_back_to_loginctl_and_windows_sleep_never_hibernates():
    assert power.commands_for(WhenDone.SLEEP, "linux")[1] == ["loginctl", "suspend"]
    assert power.commands_for(WhenDone.SHUTDOWN, "linux")[1] == ["loginctl", "poweroff"]
    win_sleep = power.commands_for(WhenDone.SLEEP, "win32")
    assert (
        win_sleep[0][0] == "powershell" and "SetSuspendState('Suspend', $false" in win_sleep[0][-1]
    )
    assert win_sleep[1][0] == "rundll32.exe"


@pytest.mark.parametrize("action", [WhenDone.NOTHING, WhenDone.QUIT])
def test_the_apps_own_choices_run_no_command(action):
    assert power.commands_for(action, "linux") == []
    with pytest.raises(ValueError):
        power.act(action, run=lambda argv: pytest.fail("ran a command"))


@pytest.mark.parametrize(
    ("action", "failed", "cancelled", "go"),
    [
        (WhenDone.NOTHING, 0, 0, False),
        (WhenDone.SHUTDOWN, 0, 0, True),
        (WhenDone.SHUTDOWN, 1, 0, False),
        (WhenDone.SLEEP, 0, 2, False),
        (WhenDone.QUIT, 0, 0, True),
        (WhenDone.QUIT, 1, 1, False),
    ],
)
def test_it_only_acts_when_every_job_succeeded(action, failed, cancelled, go):
    assert power.should_act(action, failed, cancelled) is go


def test_act_tries_the_next_command_when_one_fails():
    ran: list[list[str]] = []

    def run(argv):
        ran.append(list(argv))
        return "" if argv[0] == "loginctl" else "Access denied"

    power.act(WhenDone.SLEEP, system="linux", run=run)
    assert ran == [["systemctl", "suspend"], ["loginctl", "suspend"]]


def test_act_says_why_when_nothing_worked():
    with pytest.raises(power.PowerError, match=r"systemctl: inhibited.*loginctl: inhibited"):
        power.act(WhenDone.SHUTDOWN, system="linux", run=lambda argv: "inhibited")


def test_power_commands_are_switched_off_in_the_tests(monkeypatch):
    """The safety net: with CROSSFADER_NO_POWER set no program is started."""
    assert os.environ.get("CROSSFADER_NO_POWER")
    monkeypatch.setattr(power.proc, "run", lambda *a, **k: pytest.fail("started a program"))
    with pytest.raises(power.PowerError, match="switched off"):
        power.act(WhenDone.SHUTDOWN)


def test_run_command_reports_the_programs_answer(monkeypatch):
    """How a real run is read - with the program itself faked."""
    from core.proc import ProcResult

    monkeypatch.delenv("CROSSFADER_NO_POWER")
    monkeypatch.setattr(power.shutil, "which", lambda name: f"/fake/{name}")
    calls: list[tuple[str, ...]] = []

    def fake_run(argv, **kw):
        calls.append(tuple(argv))
        code = 0 if argv[1] == "suspend" else 1
        return ProcResult(tuple(argv), code, "", "Interactive authentication required.\n", 0.1)

    monkeypatch.setattr(power.proc, "run", fake_run)
    assert power._run_command(["systemctl", "suspend"]) == ""
    assert power._run_command(["systemctl", "poweroff"]) == "Interactive authentication required."
    assert calls == [("/fake/systemctl", "suspend"), ("/fake/systemctl", "poweroff")]
    monkeypatch.setattr(power.shutil, "which", lambda name: None)
    assert "not found" in power._run_command(["pmset", "sleepnow"])


# ── core/queue_run.py ──────────────────────────────────────────────────────


def test_a_run_counts_its_jobs_and_starts_afresh():
    run = QueueRun()
    assert run.take() is None
    for tid, status in (("a", "done"), ("b", "failed"), ("c", "cancelled"), ("d", "done")):
        run.record(tid, status)
    run.forget("b")  # run again with Retry: its failure no longer counts
    assert run.take() == RunOutcome(done=2, failed=0, cancelled=1)
    assert run.take() is None
    assert RunOutcome(1, 0, 0).clean and not RunOutcome(1, 1, 0).clean


# ── core/queue_store.py ────────────────────────────────────────────────────


def _cmd_task(name, cmds, out="", inputs=(), status=TaskStatus.PENDING, error=""):
    task = RenderTask(id=name, name=name, output_path=out, cmds=cmds, inputs=list(inputs))
    task.status, task.error = status, error
    return task


def test_files_read_are_the_inputs_not_the_outputs(tmp_path):
    src = tmp_path / "in.mp4"
    script = tmp_path / "graph.txt"
    for f in (src, script):
        f.write_text("x")
    gone = str(tmp_path / "gone.mp4")
    mid, out = str(tmp_path / "mid.mkv"), str(tmp_path / "out.mp4")
    cmds = [
        ["ffmpeg", "-i", str(src), "-i", gone, "-f", "lavfi", "-i", "color=red", mid],
        ["ffmpeg", "-i", mid, "-filter_complex_script", str(script), "-c:v", "libx264", out],
    ]
    assert queue_store.files_read(cmds, [out]) == (str(src), gone, str(script))


def test_a_saved_queue_reads_back_the_same(tmp_path):
    src = tmp_path / "in.mp4"
    src.write_text("x")
    out = str(tmp_path / "out.mp4")
    tasks = [
        _cmd_task("done", [["ffmpeg", "-i", str(src), out]], out, [str(src)], TaskStatus.DONE),
        _cmd_task("running", [["ffmpeg", "-i", str(src), out + "2"]], out + "2", [str(src)]),
        _cmd_task("bad", [["ffmpeg", "-i", str(src), "x"]], "x", [], TaskStatus.FAILED, "boom"),
    ]
    tasks[1].status = TaskStatus.ACTIVE
    worker = RenderTask(id="w", name="worker", worker_fn=lambda p, c: 0)
    shot = queue_store.snapshot([*tasks, worker])
    assert shot.left_out == 1  # a tool's own code can't be saved
    path = str(tmp_path / "q.json")
    queue_store.save(path, shot.jobs)
    jobs = queue_store.load(path)
    assert jobs == shot.jobs
    assert [j.status for j in jobs] == [TaskStatus.DONE, TaskStatus.PENDING, TaskStatus.FAILED]
    assert jobs[0].needs == (str(src),) and jobs[2].error == "boom"
    assert queue_store.snapshot(tasks, unfinished_only=True).jobs == [jobs[1]]


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        json.dumps({"kind": "something else", "jobs": []}),
        json.dumps({"kind": queue_store.KIND, "jobs": "nope"}),
        json.dumps({"kind": queue_store.KIND, "jobs": [{"name": "x", "commands": []}]}),
        json.dumps({"kind": queue_store.KIND, "jobs": [{"commands": [["ffmpeg", 3]]}]}),
        json.dumps({"kind": queue_store.KIND, "jobs": [{"commands": [["a"]], "status": "odd"}]}),
    ],
)
def test_a_file_that_is_not_a_queue_is_refused(tmp_path, content):
    path = tmp_path / "q.json"
    path.write_text(content)
    with pytest.raises(queue_store.QueueFileError):
        queue_store.load(str(path))


def test_the_program_is_looked_up_again_on_loading():
    moved = ["/old/mount/bin/ffmpeg", "-i", "a.mp4", "b.mp4"]
    assert queue_store.relocate(moved) == [ff.ffmpeg_path(), "-i", "a.mp4", "b.mp4"]
    assert queue_store.relocate(["/old/ffprobe", "x"])[0] == ff.ffprobe_path()


class _FakeQueue:
    def __init__(self):
        self.tasks: list[RenderTask] = []

    def adopt(self, task):
        self.tasks.append(task)
        return task.id


def test_restoring_keeps_done_jobs_done_and_skips_missing_sources(tmp_path):
    src = tmp_path / "here.mp4"
    src.write_text("x")
    gone = str(tmp_path / "gone.mp4")
    job = queue_store.SavedJob

    def cmd(s):
        return (("ffmpeg", "-i", s, "out.mp4"),)

    saved = [
        job("old", "o1", cmd(gone), (gone,), status=TaskStatus.DONE),  # history: stays done
        job("next", "o2", cmd(str(src)), (str(src),)),
        job("lost", "o3", cmd(gone), (gone,)),
        job("broke", "o4", cmd(str(src)), (str(src),), status=TaskStatus.FAILED, error="x"),
    ]
    fake = _FakeQueue()
    report = queue_store.restore(saved, fake)  # type: ignore[arg-type]
    assert [t.status for t in fake.tasks] == [
        TaskStatus.DONE,
        TaskStatus.PENDING,
        TaskStatus.SKIPPED,
        TaskStatus.FAILED,
    ]
    assert "gone.mp4" in fake.tasks[2].error
    assert fake.tasks[1].cmds == [[ff.ffmpeg_path(), "-i", str(src), "out.mp4"]]
    assert (report.queued, report.done, report.failed, report.skipped) == (1, 1, 1, ["lost"])


def test_the_journal_keeps_only_unfinished_jobs(tmp_path):
    journal = queue_store.Journal(str(tmp_path / "j.json"))
    assert journal.claim()
    other = queue_store.Journal(journal.path)
    assert not other.claim()  # a second window doesn't take the first one's jobs
    waiting = _cmd_task("w", [["ffmpeg", "-i", "/x.mp4", "/y.mp4"]], "/y.mp4", ["/x.mp4"])
    done = _cmd_task("d", [["ffmpeg", "-i", "/x.mp4", "/z.mp4"]], "/z.mp4", [], TaskStatus.DONE)
    journal.update([done, waiting])
    assert [j.name for j in journal.left_over()] == ["w"]
    waiting.status = TaskStatus.DONE
    journal.update([done, waiting])
    assert not os.path.exists(journal.path) and journal.left_over() == []
    journal.release()
    assert other.claim()
    other.release()
