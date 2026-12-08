"""
core/job_run.py - one tool's settings, run on one file through the render queue.

A tool set up on a file (tabs/kit/job_runner.py does that, as the All-in-One
Builder sets up a step) says what it would queue: FFmpeg commands, or its own
Python job.  :func:`work` makes that a render-queue job writing the result
somewhere else: the commands with the result's path put in, or the Python job
run with its output pointed there (core/ops/chain_run.py runs both, as a
one-step plan).  The result is written to a ".part" name and renamed only when
the job succeeds.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from core import ffmpeg as ff
from core.ops import chain, chain_run

logger = logging.getLogger("crossfader.job_run")


@dataclass(frozen=True, slots=True)
class Captured:
    """What a tool would have queued for *src*: commands (*cmds*, with the input
    and output as chain.IN / chain.OUT) or a Python job (*run*); *made* is the file
    the tool meant to write (its extension is the kind of file it makes)."""

    src: str
    made: str
    cmds: tuple[tuple[str, ...], ...] | None = None
    run: Any = None

    @staticmethod
    def of(src: str, made: str, cmds: Sequence[Sequence[object]] | None, run: Any) -> Captured:
        """From what was captured: commands are turned into a template here."""
        if cmds is None:
            return Captured(src, made, None, run)
        tpl = chain.templated(cmds, src, made)
        return Captured(src, made, tuple(tuple(c) for c in tpl), None)

    @property
    def ext(self) -> str:
        return os.path.splitext(self.made)[1].lower() or ".mp4"

    @property
    def is_python(self) -> bool:
        return self.cmds is None


def commands_for(cap: Captured, src: str, out: str) -> list[list[str]]:
    """*cap*'s commands reading *src* and writing *out* (FFmpeg told it may replace
    *out*: it is the job's own ".part" file)."""
    assert cap.cmds is not None
    cmds = chain.filled([list(c) for c in cap.cmds], src, out)
    for c in cmds:
        if c and ff.is_ffmpeg(c[0]) and "-y" not in c:
            c.insert(1, "-y")
    return cmds


def one_pass(cap: Captured, src: str, out: str) -> chain.Pass:
    """*cap* as the only pass of a plan: its own encoding kept, nothing joined."""
    if cap.cmds is not None:
        return chain.Pass([0], src, out, commands_for(cap, src, out), final=True, own_format=True)
    return chain.Pass([0], src, out, run=cap.run, final=True, own_format=True, made=cap.made)


Worker = Callable[[object, object, Any], int]


def work(cap: Captured, src: str, out: str) -> Worker:
    """The render-queue job (``fn(progress, cancelled, ctx)``) making *out* from *src*."""
    if os.path.normcase(os.path.abspath(out)) == os.path.normcase(os.path.abspath(src)):
        raise ValueError("a result can't be written over its source")

    def job(_progress: object, _cancelled: object, ctx: Any) -> int:
        dest = ctx.output(out)  # renamed to *out* by the queue when the job succeeds
        info = ff.try_probe(src)
        duration = info.duration if info is not None and info.duration else None
        passes = [one_pass(cap, src, dest)]

        def plan(_alone: set[int]) -> list[chain.Pass]:
            return passes

        return chain_run.execute(
            plan, ctx, src=src, final=chain.LOSSLESS_ENCODE, duration=duration, check=False
        )

    return job
