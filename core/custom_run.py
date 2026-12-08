"""
core/custom_run.py - running a custom tab's actions (core/custom_tabs.py).

Each action becomes a step of the All-in-One Builder's planner
(core/ops/chain.py), so a custom tab's actions run exactly as Builder steps
do - one after another, each reading what the one before it made, through
the render queue (core/ops/chain_run.py):

* the person's own FFmpeg command runs as written (its own encoding kept,
  never joined with another), with {source}/{output} pointed at the plan's
  files;
* an ffprobe command shows what it finds in the log and passes the file on
  unchanged;
* the person's own Python code runs in a Python of its own (never inside the
  app), given the file to read, the file to write and the tab's values;
* a tool of the app is a step captured from the tool itself (gui/pages/custom/).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from core import ffmpeg as ff
from core import proc, tasks
from core.custom_tabs import Filled, progress_of, python_runner
from core.ops import chain

Log = Callable[[str], object]
Cancelled = Callable[[], bool]


def command_step(name: str, filled: Filled) -> chain.Step:
    """The person's FFmpeg command (or a look with ffprobe) as a planner step."""
    if filled.program == "ffprobe":
        return chain.Step(name, run=_probe_job(filled.argv), out_ext=".mkv", own_format=True)
    argv = [ff.ffmpeg_path(), *filled.argv[1:]]
    if "-y" not in argv:
        argv.insert(1, "-y")  # the plan's files are new or the plan's own to replace
    return chain.Step(name, [argv], out_ext=filled.out_ext, alone=True, own_format=True)


def _probe_job(argv: Sequence[str]) -> Callable[[Log, Cancelled, Any], int]:
    """ffprobe on the file the plan hands this step; the file goes on as it is."""

    def job(log: Log, cancelled: Cancelled, ctx: Any) -> int:
        reads = getattr(ctx, "reads", "")
        cmd = [ff.ffprobe_path(), *(reads if a == chain.IN else a for a in argv[1:])]
        res = proc.run(cmd, timeout=120)
        for line in (res.stdout or "").splitlines() + (res.stderr or "").splitlines():
            log(line)
        if cancelled():
            return -1
        out = ctx.output()
        _pass_on(reads, out)
        return 0 if res.returncode == 0 else res.returncode

    return job


def _pass_on(src: str, dst: str) -> None:
    """*dst* is *src* (a link where the disk allows, else a copy)."""
    with contextlib.suppress(OSError):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


@dataclass(frozen=True)
class PythonAction:
    """The person's Python code, with the tab's values (by name) and the kind of
    file it makes."""

    code: str
    values: Mapping[str, str]
    out_ext: str = ".mp4"
    timeout: float | None = None  # seconds; None waits as long as it takes


def python_step(name: str, action: PythonAction) -> chain.Step:
    return chain.Step(name, run=_python_job(action), out_ext=action.out_ext, own_format=True)


def _python_job(action: PythonAction) -> Callable[[Log, Cancelled, Any], int]:
    def job(log: Log, cancelled: Cancelled, ctx: Any) -> int:
        out = ctx.output()
        return run_python(action, getattr(ctx, "reads", ""), out, log, cancelled, ctx.progress)

    return job


def run_python(
    action: PythonAction,
    source: str,
    output: str,
    log: Log,
    cancelled: Cancelled,
    progress: Callable[[float | None], object] | None = None,
) -> int:
    """Run *action*'s code in a Python of its own: 0 when it finished, -1 when
    cancelled, else its exit code (what it printed goes to *log*)."""
    folder = tempfile.mkdtemp(prefix="custom_py_")
    try:
        code_path = os.path.join(folder, "code.py")
        args_path = os.path.join(folder, "args.json")
        with open(code_path, "w", encoding="utf-8") as fh:
            fh.write(action.code)
        with open(args_path, "w", encoding="utf-8") as fh:
            json.dump(
                {
                    "source": source,
                    "output": output,
                    "values": dict(action.values),
                    "ffmpeg": ff.ffmpeg_path(),
                    "ffprobe": ff.ffprobe_path(),
                },
                fh,
            )
        argv = [sys.executable, "-I", "-c", python_runner(), code_path, args_path]
        return _follow(argv, log, cancelled, progress, action.timeout)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _follow(
    argv: list[str],
    log: Log,
    cancelled: Cancelled,
    progress: Callable[[float | None], object] | None,
    timeout: float | None,
) -> int:
    """Run *argv*, its lines to *log* (progress lines to *progress*), stopping it
    when *cancelled()* or after *timeout* seconds."""
    import threading
    import time

    child = proc.spawn(argv, stdout=proc.PIPE, stderr=proc.STDOUT, text=True)
    stop = threading.Event()

    def watch() -> None:
        started = time.monotonic()
        while not stop.wait(0.2):
            late = timeout is not None and time.monotonic() - started > timeout
            if cancelled() or late:
                if late:
                    log(f"(stopped after {timeout:g} seconds)")
                proc.kill_tree(child, grace=1.0)
                return

    watcher = tasks.start_service(watch, name="CustomPythonWatch")
    try:
        assert child.stdout is not None
        for line in child.stdout:
            line = line.rstrip("\n")
            fraction = progress_of(line)
            if fraction is None:
                log(line)
            elif progress is not None:
                progress(fraction)
        rc = child.wait()
    finally:
        stop.set()
        watcher.join(timeout=2)
    return -1 if cancelled() else rc


def clip_cmd(src: str, seconds: float, out: str, start: float = 0.0) -> list[str]:
    """*seconds* of *src* from *start*, losslessly (what "Try it" runs the actions on)."""
    return [
        ff.ffmpeg_path(),
        "-y",
        "-v",
        "error",
        "-ss",
        f"{max(0.0, start):.3f}",
        "-t",
        f"{seconds:g}",
        "-i",
        src,
        *chain.LOSSLESS,
        out,
    ]


def plan(
    steps: Sequence[chain.Step],
    src: str,
    out: str,
    final: chain.Encode,
    *,
    has_audio: bool,
    workdir: str,
) -> list[chain.Pass]:
    """The passes that run *steps* on *src* into *out* (core.ops.chain.plan)."""
    return chain.plan(list(steps), src, out, final=final, has_audio=has_audio, workdir=workdir)
