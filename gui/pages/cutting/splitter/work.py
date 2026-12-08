"""Manual Multi-Splitter: the job - each clip cut in turn (to a .part file, renamed
when it's whole), and what to say afterwards."""

from __future__ import annotations

import os
from collections.abc import Callable

from core import ffmpeg as ff
from core.i18n import t, t_or
from core.ops.splitter import clip_command
from core.ops.trim import keyframe_at_or_before
from core.queue_manager import TaskContext, WorkerFn
from gui.kit import dialogs

Clip = tuple[float, float, str]  # start, end, output
Result = tuple[str, "str | None"]  # output, error (None: saved)


def copy_start(path: str, at: float) -> float:
    """Where a copied clip starts: the keyframe at or before *at*."""
    k = keyframe_at_or_before(path, at)
    return at if k is None else k


def make_work(src: str, jobs: list[Clip], ext: str, copy: bool, results: list[Result]) -> WorkerFn:
    """The queue's work: every clip of *jobs*, each result added to *results*."""

    def work(
        progress: Callable[[str], None], cancelled: Callable[[], bool], ctx: TaskContext
    ) -> int:
        n = len(jobs)
        for i, (ss, ee, out) in enumerate(jobs):
            if cancelled():
                return -1
            key = copy_start(src, ss) if copy else None
            cmd, seconds = clip_command(src, ss, ee, ext, keyframe=key)
            part = os.path.splitext(out)[0] + ".part" + os.path.splitext(out)[1]
            progress(
                f"▶ {i + 1}/{n}: {ff.format_time(ss)} – {ff.format_time(ee)}"
                f" → {os.path.basename(out)}"
            )
            res = ctx.span(i / n, (i + 1) / n).run([*cmd, part], duration=seconds, check=False)
            if res.ok and not res.cancelled and os.path.exists(part) and os.path.getsize(part) > 0:
                os.replace(part, out)
                results.append((out, None))
                continue
            if os.path.exists(part):
                os.remove(part)
            if res.cancelled:
                return -1
            results.append((out, res.error_summary))
        return 0 if all(err is None for _, err in results) else 1

    return work


def report(results: list[Result]) -> None:
    """Every clip saved, or which failed and why."""
    ok = [o for o, e in results if e is None]
    bad = [(o, e) for o, e in results if e is not None]
    if not bad:
        names = "\n".join(os.path.basename(o) for o in ok)
        dialogs.showinfo(t("msg.done_title"), t("msg.batch_split_done") + "\n\n" + names)
        return
    head = t_or("splitter.partial", "{ok} clip(s) saved, {bad} failed:").format(
        ok=len(ok), bad=len(bad)
    )
    lines = "\n".join(f"{os.path.basename(o)}: {_last_line(e)}" for o, e in bad)
    dialogs.showwarning(t("msg.done_title"), head + "\n\n" + lines)


def _last_line(text: str | None) -> str:
    lines = (text or "").splitlines()
    return lines[-1] if lines else ""
