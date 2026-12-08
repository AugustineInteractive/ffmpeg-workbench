"""gui/kit/common.py - what most tool pages do on the way to a render: check the
source file, settle where the result goes, queue the job (each step explaining
itself to the person when something's wrong)."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from core import ffmpeg as ff
from core.i18n import t
from core.ops.shared import RenderJob
from core.queue_manager import Hooks, WorkerFn
from gui.kit import dialogs
from gui.kit.page import FileBox, Page


def container_of(path: str) -> str:
    return os.path.splitext(path)[1].lower().lstrip(".") or "mp4"


def check_source(
    page: Page | None, path: str, *, need_video: bool = True, what: str = ""
) -> ff.MediaInfo | None:
    """*path* probed; when it can't be used, why is said and None comes back."""
    label = what or t("common.source_video")
    if not path:
        dialogs.showwarning(t("common.warning"), t("common.no_input"))
        return None
    if not os.path.isfile(path):
        dialogs.showwarning(
            t("common.warning"), t("common.label_file_not_found_path", label=label, path=path)
        )
        return None
    info = ff.try_probe(path)
    if info is None or (need_video and not info.has_video):
        dialogs.showerror(
            t("common.error"),
            t("common.label_this_file_has_no_readable_video", label=label, path=path),
        )
        return None
    return info


def number(value: str, label: str, lo: float | None = None, hi: float | None = None) -> float:
    """A number typed by the person ('1,5' too); ValueError names the field."""
    try:
        val = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"'{label}' must be a number.") from None
    if (lo is not None and val < lo) or (hi is not None and val > hi):
        raise ValueError(f"'{label}' must be between {lo:g} and {hi:g}.")
    return val


def even_size(info: ff.MediaInfo) -> tuple[int, int]:
    w, h = info.require_video().display_size
    return max(2, w // 2 * 2), max(2, h // 2 * 2)


def output_for(
    page: Page, out_box: FileBox, src: str, suffix: str, inputs: Sequence[str] = ()
) -> str | None:
    """Where the result goes: the output box (a name is suggested when it's empty),
    checked so nothing is overwritten unasked; None if the person backed out."""
    out = out_box.path or page.suggest_output(src, suffix, ".mp4")
    out = page.confirm_output(out, [src, *inputs])
    if out:
        out_box.set(out)
    return out


def render(
    page: Page, job: RenderJob, *, encoder: Any, on_done: Callable[[int], object] | None = None
) -> None:
    """Queue *job*, encoded with *encoder* (an encoder panel, or a ready
    core.encoders.VideoEncode); then *on_done(rc)*, or the result shown."""
    venc = (
        encoder.video_encode(container_of(job.out)) if hasattr(encoder, "video_encode") else encoder
    )
    page.log_line(
        t("common.rendering_out_with_label", out=os.path.basename(job.out), label=venc.label)
    )

    def _done(rc: int) -> None:
        if on_done is not None:
            on_done(rc)
        else:
            page.show_result(rc, job.out)

    page.run_ffmpeg(
        job.command(venc),
        on_done=_done,
        duration=job.duration or job.info.duration or None,
        output=job.out,
        inputs=[job.src, *job.inputs],
        name=job.name,
    )


@dataclass(frozen=True, slots=True)
class Job:
    """A job of several steps: *work(progress, cancelled, ctx)* writes *out*."""

    name: str
    out: str
    work: WorkerFn
    duration: float | None = None
    inputs: Sequence[str] = ()


def queue_job(page: Page, job: Job, *, hooks: Hooks | None = None) -> str:
    """Queue *job*; its progress shows on the page's button, the result afterwards,
    then *hooks.on_complete* runs."""
    hooks = hooks or Hooks()

    def on_complete(tid: str, rc: int) -> None:
        page.show_result(rc, job.out)
        if hooks.on_complete is not None:
            hooks.on_complete(tid, rc)

    page.log_line(t("common.queued_out", out=os.path.basename(job.out)))
    return _queue(page, job, hooks, on_complete)


def _queue(page: Page, job: Job, hooks: Hooks, on_complete: Callable[[str, int], None]) -> str:
    from gui.kit.page import _JobReport

    report = _JobReport(page, page.log, lambda _rc: None, page.job)
    base = report.hooks()

    def started(tid: str) -> None:
        if base.on_start:
            base.on_start(tid)
        if hooks.on_start:
            hooks.on_start(tid)

    def done(tid: str, rc: int) -> None:
        if base.on_complete:
            base.on_complete(tid, rc)
        on_complete(tid, rc)

    report.task_id = page.enqueue_render(
        job.name,
        job.out,
        work=job.work,
        expected_duration=job.duration,
        inputs=job.inputs,
        hooks=Hooks(on_start=started, on_progress=base.on_progress, on_complete=done),
    )
    page.job.queued(report.task_id)
    return report.task_id
