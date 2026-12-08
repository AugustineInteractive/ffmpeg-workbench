"""gui/kit/step_flow.py - setting a step up: its tool's page over the page that owns
the steps (the Builder, a custom tab), on the video as the steps before it leave
it (a preview made and kept for that), and steps set up again quietly from their
saved settings.  The step list itself is core/step_list.py."""

from __future__ import annotations

import contextlib
import os
import shutil
from collections.abc import Callable
from functools import partial

from core import ffmpeg as ff
from core import step_catalog as catalog
from core import tasks
from core.i18n import t
from core.ops import chain, chain_run
from core.step_list import PREVIEW_ENCODE, Step, StepList, decides_format
from gui.kit import dialogs
from gui.kit.popups import Busy
from gui.kit.step_capture import Captured
from gui.kit.step_mode import StepHost, StepStage


class StepFlow:
    """One step's tool at a time on *stage* (*busy* while it's open or a preview
    is made); *changed* after the list changes, *say* to the owner's log;
    *title* names the owner in its messages."""

    def __init__(
        self,
        stage: StepStage,
        steps: StepList,
        *,
        src: Callable[[], str],
        info: Callable[[], ff.MediaInfo | None],
        changed: Callable[[], object],
        say: Callable[[str], object],
        title: Callable[[], str] = lambda: t("tab.all_in_one"),
    ) -> None:
        self.stage = stage
        self.steps = steps
        self.src = src
        self.info = info
        self._changed = changed
        self._say = say
        self.title = title
        self.busy = False
        self.previews: dict[str, str] = {}  # signature of the steps before -> preview video

    def _idle(self) -> None:
        self.busy = False

    def host_for(self, step: Step) -> StepHost:
        if step.host is None:
            step.host = StepHost(self.stage, step.kind, self.steps.workdir, step.uid)
        host: StepHost = step.host
        return host

    def can_edit(self) -> bool:
        if self.busy:
            return False
        src = self.src()
        if not src or not os.path.isfile(src):
            dialogs.showinfo(self.title(), t("builder.choose_video_first"))
            return False
        return True

    def open(self, step: Step, index: int, *, new: bool) -> None:
        """Show *step*'s tool, on the video as the steps before it leave it."""
        self.busy = True
        self._input_for(index, step, partial(self._loaded, step, index, new), self._idle)

    def _loaded(self, step: Step, index: int, new: bool, path: str) -> None:
        try:
            host = self.host_for(step)
        except LookupError as exc:  # its page isn't in this window yet
            dialogs.showwarning(self.title(), str(exc))
            self.busy = False
            return
        if host.input != path:
            host.load(path, partial(self._restored, step, index, new))
        else:
            self._show(step, index, new)

    def _restored(self, step: Step, index: int, new: bool) -> None:
        if step.state and step.host is not None:
            step.host.restore(step.state)
        self._show(step, index, new)

    def _show(self, step: Step, index: int, new: bool) -> None:
        host = self.host_for(step)
        title = t("builder.step_title", n=index + 1, tool=catalog.name(step.kind))
        banner = t("builder.banner_first") if index == 0 else t("builder.banner_later", n=index)
        host.show(
            title,
            banner,
            on_save=partial(self._save, step, index, new),
            on_close=partial(self._close, step, new),
        )

    def _save(self, step: Step, index: int, new: bool) -> None:
        host = self.host_for(step)
        host.busy(True)
        host.capture(partial(self._saved, step, index, new))

    def _saved(self, step: Step, index: int, new: bool, found: Captured | None, said: str) -> None:
        host = self.host_for(step)
        host.busy(False)
        if found is None:
            if not said:
                dialogs.showwarning(self.title(), t("builder.nothing_to_do"))
            return
        self._take(step, index, found)
        host.hide()
        if new:
            self.steps.steps.insert(index, step)
        self.busy = False
        self.steps.flag_later()
        self._changed()

    def _take(self, step: Step, index: int, found: Captured) -> None:
        host = self.host_for(step)
        step.in_path = host.input
        step.out_path = found.output
        step.out_ext = os.path.splitext(found.output)[1].lower() or ".mp4"
        if found.cmds is not None:
            step.cmds, step.run = chain.templated(found.cmds, host.input, found.output), None
        else:
            step.cmds, step.run = None, found.run
        step.state = host.snapshot()
        step.sig = self.steps.sig(index)
        step.check = step.stale = False
        step.problem = ""

    def _close(self, step: Step, new: bool) -> None:
        host = step.host
        if host is not None:
            if new:
                host.destroy()
                step.host = None
            else:
                host.hide()
        self.busy = False

    # ── the video a step works on ──────────────────────────────────────────
    def _input_for(
        self, index: int, step: Step, then: Callable[[str], object], failed: Callable[[], object]
    ) -> None:
        """The file step *index* reads: the video itself for the first step, else
        a preview made of the steps before it (kept, and linked as the step's own
        input so its Python job can be pointed at the real thing later)."""
        if index == 0:
            then(self.src())
            return
        sig = self.steps.sig(index)
        before = self.steps.steps[:index]
        ext = before[-1].out_ext if decides_format(before[-1]) else ".mkv"
        mine = os.path.join(self.steps.workdir, f"{step.uid}-in{ext}")
        have = self.previews.get(sig)
        if have and os.path.exists(have):
            _link(have, mine)
            then(mine)
            return
        out = os.path.join(self.steps.workdir, f"preview-{sig}{ext}")

        def made() -> None:
            self.previews[sig] = out
            _link(out, mine)
            then(mine)

        self._make_preview(before, out, index, made, failed)

    def _make_preview(
        self,
        before: list[Step],
        out: str,
        index: int,
        done: Callable[[], object],
        failed: Callable[[], object],
    ) -> None:
        stale = [i for i, s in enumerate(before) if not s.ready]
        if stale:
            again = partial(self._make_preview, before, out, index, done, failed)
            self.recapture(stale, again, failed)
            return
        _Preview(self, before, out, t("builder.preparing", n=index + 1), done, failed).start()

    # ── setting steps up again (a new video, recipes, moved Python steps) ──
    def recapture(
        self, indices: list[int], done: Callable[[], object], failed: Callable[[], object]
    ) -> None:
        """Set steps *indices* up again, quietly, from their saved settings, in order."""
        if not indices:
            done()
            return
        i, rest = indices[0], indices[1:]
        step = self.steps.steps[i]
        if step.problem:
            dialogs.showwarning(
                self.title(),
                t("builder.step_problem", n=i + 1, tool=catalog.name(step.kind), problem=step.problem),
            )  # fmt: skip
            failed()
            return
        self._say(t("builder.updating", n=i + 1, tool=catalog.name(step.kind)))
        again = _Again(self, i, rest, done, failed)
        self._input_for(i, step, again.got, failed)

    # (for _Again)
    def taken(self, step: Step, index: int, found: Captured) -> None:
        self._take(step, index, found)
        self._changed()

    def problem(self, step: Step, said: str) -> None:
        step.problem = said or t("builder.nothing_to_do")
        self._changed()


class _Again:
    """Step *i* set up again from its saved settings, then the steps *rest*."""

    def __init__(
        self,
        flow: StepFlow,
        i: int,
        rest: list[int],
        done: Callable[[], object],
        failed: Callable[[], object],
    ) -> None:
        self.flow, self.i, self.rest, self.done, self.failed = flow, i, rest, done, failed
        self.step = flow.steps.steps[i]

    def got(self, path: str) -> None:
        try:
            host = self.flow.host_for(self.step)
        except LookupError as exc:
            self.flow.problem(self.step, str(exc))
            self.flow.recapture([self.i], self.done, self.failed)  # says what went wrong
            return
        host.load(path, self.loaded)

    def loaded(self) -> None:
        host = self.flow.host_for(self.step)
        if self.step.state:
            host.restore(self.step.state)
        host.capture(self.captured, quiet=True)

    def captured(self, found: Captured | None, said: str) -> None:
        if found is None:
            self.flow.problem(self.step, said)
            self.flow.recapture([self.i], self.done, self.failed)  # says what went wrong
            return
        self.flow.taken(self.step, self.i, found)
        self.flow.recapture(self.rest, self.done, self.failed)


class _Preview:
    """The video as steps *before* leave it, made into *out* (a bar and Cancel
    while it's made)."""

    def __init__(
        self,
        flow: StepFlow,
        before: list[Step],
        out: str,
        text: str,
        done: Callable[[], object],
        failed: Callable[[], object],
    ) -> None:
        self.flow, self.before, self.out, self.done, self.failed = flow, before, out, done, failed
        self.text = text
        self.busy: Busy | None = None
        self._stop = False

    def _cancel(self) -> None:
        self._stop = True

    def _cancelled(self) -> bool:
        return self._stop

    def _fraction(self, f: float) -> None:
        if self.busy is not None:
            self.busy.set(f)

    def start(self) -> None:
        flow = self.flow
        self.busy = Busy(flow.title(), self.text, on_cancel=self._cancel)
        src = flow.src()
        steps = flow.steps
        has_audio = steps.has_audio()
        info = flow.info()
        duration = info.duration if info else None
        before, out = self.before, self.out

        def plan(alone: set[int]) -> list[chain.Pass]:
            return steps.plan(before, src, out, PREVIEW_ENCODE, has_audio, alone)

        def work() -> int:
            ctx = chain_run.LocalContext(self._fraction, self._cancelled)
            try:
                return chain_run.execute(
                    plan, ctx, src=src, final=PREVIEW_ENCODE, duration=duration
                )
            finally:
                ctx.cleanup()

        tasks.submit(work, on_done=self._finished, on_error=self._broke, name="builder preview")

    def _close(self) -> None:
        if self.busy is not None:
            self.busy.close()

    def _finished(self, rc: int) -> None:
        self._close()
        if rc == 0 and os.path.exists(self.out):
            self.done()
        else:
            self.failed()

    def _broke(self, exc: BaseException) -> None:
        self._close()
        if not isinstance(exc, ff.CancelledError):
            dialogs.showerror(
                self.flow.title(),
                t("builder.preview_failed", error=str(exc)[-600:]),
            )
        self.failed()


def _link(preview: str, mine: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(mine)
    try:
        os.link(preview, mine)
    except OSError:
        shutil.copyfile(preview, mine)


__all__ = ["StepFlow"]
