"""Programs the app starts end with it - also when it crashes or is killed
(kill -9, Task Manager), not only on a normal exit."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import textwrap
import time

import pytest

pytestmark = pytest.mark.skipif(os.name == "nt", reason="Windows uses a job object")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    # a zombie (ended, not yet collected by its new parent) counts as gone
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(")")[-1].split()[0] != "Z"
    except OSError:
        return True


def test_a_killed_app_takes_its_programs_with_it(tmp_path):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app = textwrap.dedent(
        f"""
        import sys, time
        sys.path.insert(0, {root!r})
        from core import proc
        p = proc.spawn([sys.executable, "-c", "import time; time.sleep(120)"])
        print(p.pid, flush=True)
        time.sleep(120)
        """
    )
    env = dict(os.environ)
    for k in ("CONFIG", "DATA", "CACHE", "LOG"):
        env[f"CROSSFADER_{k}_DIR"] = str(tmp_path / k.lower())
    parent = subprocess.Popen([sys.executable, "-c", app], stdout=subprocess.PIPE, env=env)
    assert parent.stdout is not None
    child = int(parent.stdout.readline())
    assert _alive(child)
    parent.send_signal(signal.SIGKILL)
    parent.wait()
    deadline = time.monotonic() + 10
    while _alive(child) and time.monotonic() < deadline:
        time.sleep(0.1)
    try:
        assert not _alive(child), "the program outlived the app"
    finally:
        if _alive(child):
            os.kill(child, signal.SIGKILL)
