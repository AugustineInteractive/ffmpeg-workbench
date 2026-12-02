"""core/awake.py: the computer is kept awake while any job runs, and let go after."""

from __future__ import annotations

import shutil
import subprocess
import threading

import pytest

from core import APP_NAME, awake, proc


def test_held_by_many_jobs_and_let_go_by_the_last(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[int] = []
    released: list[int] = []
    monkeypatch.setattr(awake, "_start", lambda: (started.append(1), lambda: released.append(1))[1])

    with awake.held():
        assert awake.holding()
        with awake.held():
            pass
        assert awake.holding() and not released
    assert not awake.holding()
    assert started == [1] and released == [1]


def test_a_failing_job_still_lets_go(monkeypatch: pytest.MonkeyPatch) -> None:
    released: list[int] = []
    monkeypatch.setattr(awake, "_start", lambda: lambda: released.append(1))
    with pytest.raises(ValueError), awake.held():
        raise ValueError
    assert released == [1] and not awake.holding()


def test_jobs_on_several_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        awake, "_start", lambda: (calls.append("on"), lambda: calls.append("off"))[1]
    )
    inside = threading.Barrier(4)

    def job() -> None:
        with awake.held():
            inside.wait(timeout=10)

    threads = [threading.Thread(target=job) for _ in range(4)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=10)
    assert calls == ["on", "off"]


def test_nothing_to_hold_with_is_fine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(awake.shutil, "which", lambda _name: None)
    monkeypatch.setattr(awake.sys, "platform", "linux")
    with awake.held():
        assert not awake.holding()


def _blocks() -> str | None:
    """systemd-inhibit's list, or None where this user may not block sleep (no
    logind, or no desktop session to allow it - CI)."""
    tool = shutil.which("systemd-inhibit")
    true = shutil.which("true")
    if tool is None or true is None:
        return None
    allowed = subprocess.run(
        [tool, "--what=sleep", "--mode=block", true], capture_output=True, timeout=10
    )
    if allowed.returncode != 0:
        return None
    res = subprocess.run([tool, "--list", "--no-pager"], capture_output=True, text=True, timeout=10)
    return res.stdout if res.returncode == 0 else None


def test_linux_sleep_block_comes_and_goes() -> None:
    before = _blocks()
    if before is None:
        pytest.skip("this user may not block sleep here")
    assert APP_NAME not in (before or "")
    now = ""
    with awake.held():
        for _ in range(50):  # systemd-inhibit takes a moment to register
            now = _blocks() or ""
            if APP_NAME in now:
                break
            threading.Event().wait(0.1)
        assert APP_NAME in now and "sleep" in now
        assert proc.active_count() == 0  # not a job: Stop and "jobs running" ignore it
    for _ in range(50):
        if APP_NAME not in (_blocks() or ""):
            break
        threading.Event().wait(0.1)
    assert APP_NAME not in (_blocks() or "")
