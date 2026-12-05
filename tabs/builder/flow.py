"""All-in-One Builder: setting a step up - its tool in a window over the builder,
on the video as the steps before it leave it (a preview made and kept for that),
and steps set up again quietly from their saved settings."""

from __future__ import annotations

import contextlib
import os
import shutil
import threading
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import chain, chain_run
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.builder import catalog
from tabs.builder.step_mode import Captured, StepHost
from tabs.builder.steps import PREVIEW_ENCODE, Step, StepList, decides_format
from tabs.kit.tktyped import make_transient


class StepFlow:
    """One step window at a time for *page* (*busy* while it's open or a preview
    is made); *changed* after the list changes, *say* to the page's log."""

    def __init__(
        self,
        page: tk.Misc,
        chain_: StepList,
        *,
        src: Callable[[], str],
        info: Callable[[], ff.MediaInfo | None],
        changed: Callable[[], object],
        say: Callable[[str], object],
    ) -> None:
        self._page = page
        self._list = chain_
        self._src = src
        self._info = info
        self._changed = changed
        self._say = say
        self.busy = False
        self.previews: dict[str, str] = {}  # signature of the steps before -> preview video

    def _idle(self) -> None:
        self.busy = False

    def can_edit(self) -> bool:
        if self.busy:
            return False
        src = self._src()
        if not src or not os.path.isfile(src):
            messagebox.showinfo(
                t("tab.all_in_one"), t("builder.choose_video_first"), parent=self._page
            )
            return False
        return True

    def open(self, step: Step, index: int, *, new: bool) -> None:
        """Show *step*'s tool, on the video as the steps before it leave it."""
        self.busy = True

        def show(path: str) -> None:
            host = step.host
            if host is None:
                host = step.host = StepHost(self._page, step.kind, self._list.workdir, step.uid)
            if host.input != path:
                host.load(
                    path,
                    lambda: (step.state and host.restore(step.state), self._show(step, index, new)),
                )
            else:
                self._show(step, index, new)

        self._input_for(index, step, show, self._idle)

    def _show(self, step: Step, index: int, new: bool) -> None:
        host = step.host
        assert host is not None
        title = t("builder.step_title", n=index + 1, tool=catalog.name(step.kind))
        banner = t("builder.banner_first") if index == 0 else t("builder.banner_later", n=index)
        host.show(
            title,
            f"{catalog.icon(step.kind)}  {title}\n{banner}",
            on_save=partial(self._save, step, index, new),
            on_close=partial(self._close, step, new),
        )

    def _save(self, step: Step, index: int, new: bool) -> None:
        host = step.host
        assert host is not None
        host.busy(True)

        def captured(found: Captured | None, said: str) -> None:
            host.busy(False)
            if found is None:
                if not said:
                    messagebox.showwarning(
                        t("tab.all_in_one"), t("builder.nothing_to_do"), parent=host.win
                    )
                return
            self._take(step, index, found)
            host.hide()
            if new:
                self._list.steps.insert(index, step)
            self.busy = False
            self._list.flag_later()
            self._changed()

        host.capture(captured)

    def _take(self, step: Step, index: int, found: Captured) -> None:
        host = step.host
        assert host is not None
        step.in_path = host.input
        step.out_path = found.output
        step.out_ext = os.path.splitext(found.output)[1].lower() or ".mp4"
        if found.cmds is not None:
            step.cmds, step.run = chain.templated(found.cmds, host.input, found.output), None
        else:
            step.cmds, step.run = None, found.run
        step.state = host.snapshot()
        step.sig = self._list.sig(index)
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

    # ── The video a step works on ────────────────────────────────────
    def _input_for(
        self, index: int, step: Step, then: Callable[[str], object], failed: Callable[[], object]
    ) -> None:
        """The file step *index* reads: the video itself for the first step, else
        a preview made of the steps before it (kept, and linked as the step's own
        input so its Python job can be pointed at the real thing later)."""
        if index == 0:
            then(self._src())
            return
        sig = self._list.sig(index)
        before = self._list.steps[:index]
        ext = before[-1].out_ext if decides_format(before[-1]) else ".mkv"
        mine = os.path.join(self._list.workdir, f"{step.uid}-in{ext}")

        def link(preview: str) -> None:
            with contextlib.suppress(OSError):
                os.remove(mine)
            try:
                os.link(preview, mine)
            except OSError:
                shutil.copyfile(preview, mine)
            then(mine)

        have = self.previews.get(sig)
        if have and os.path.exists(have):
            link(have)
            return
        out = os.path.join(self._list.workdir, f"preview-{sig}{ext}")

        def made() -> None:
            self.previews[sig] = out
            link(out)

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
            self.recapture(
                stale, lambda: self._make_preview(before, out, index, done, failed), failed
            )
            return
        win = _Progress(self._page, t("builder.preparing", n=index + 1))
        src, has_audio = self._src(), self._list.has_audio()
        info = self._info()
        duration = info.duration if info else None

        def plan(alone: set[int]) -> list[chain.Pass]:
            return self._list.plan(before, src, out, PREVIEW_ENCODE, has_audio, alone)

        def work() -> int:
            ctx = chain_run.LocalContext(win.fraction, win.cancelled)
            try:
                return chain_run.execute(
                    plan, ctx, src=src, final=PREVIEW_ENCODE, duration=duration
                )
            finally:
                ctx.cleanup()

        def finished(rc: int) -> None:
            win.close()
            if rc == 0 and os.path.exists(out):
                done()
            else:
                failed()

        def broke(exc: BaseException) -> None:
            win.close()
            if not isinstance(exc, ff.CancelledError):
                messagebox.showerror(
                    t("tab.all_in_one"),
                    t("builder.preview_failed", error=str(exc)[-600:]),
                    parent=self._page,
                )
            failed()

        tasks.submit(work, on_done=finished, on_error=broke, name="builder preview")

    # ── Setting steps up again (new video, recipes, moved Python steps) ──
    def recapture(
        self, indices: list[int], done: Callable[[], object], failed: Callable[[], object]
    ) -> None:
        """Set steps *indices* up again, quietly, from their saved settings, in order."""
        if not indices:
            done()
            return
        i, rest = indices[0], indices[1:]
        step = self._list.steps[i]
        if step.problem:
            messagebox.showwarning(
                t("tab.all_in_one"), t("builder.step_problem", n=i + 1, tool=catalog.name(step.kind), problem=step.problem),
                parent=self._page,
            )  # fmt: skip
            failed()
            return
        self._say(t("builder.updating", n=i + 1, tool=catalog.name(step.kind)))

        def captured(found: Captured | None, said: str) -> None:
            if found is None:
                step.problem = said or t("builder.nothing_to_do")
                self._changed()
                self.recapture([i], done, failed)  # says what went wrong
                return
            self._take(step, i, found)
            self._changed()
            self.recapture(rest, done, failed)

        def loaded() -> None:
            host = step.host
            assert host is not None
            if step.state:
                host.restore(step.state)
            host.capture(captured, quiet=True)

        def got(path: str) -> None:
            if step.host is None:
                step.host = StepHost(self._page, step.kind, self._list.workdir, step.uid)
            step.host.load(path, loaded)

        self._input_for(i, step, got, failed)


class _Progress:
    """A small window while a step's video is made: a bar, and Cancel."""

    def __init__(self, owner: tk.Misc, text: str) -> None:
        self._stop = threading.Event()
        self.win = tk.Toplevel(owner)
        self.win.title(t("tab.all_in_one"))
        make_transient(self.win, owner)
        self.win.resizable(False, False)
        tk.Label(self.win, text=text, padx=px(16), pady=px(10), font=(UI_FONT, 10)).pack()
        self.bar = tk.Canvas(
            self.win, width=px(320), height=px(12), highlightthickness=0, bg=CLR["panel"]
        )
        self.bar.pack(padx=px(16))
        tk.Button(self.win, text=t("btn.cancel"), command=self._stop.set, relief="flat").pack(
            pady=px(10)
        )
        self.win.protocol("WM_DELETE_WINDOW", self._stop.set)
        self.win.after(30, self._grab)

    def _grab(self) -> None:
        with contextlib.suppress(tk.TclError):
            self.win.grab_set()

    def fraction(self, f: float) -> None:
        from core import ui

        ui.call_soon(self._draw, f)

    def _draw(self, f: float) -> None:
        with contextlib.suppress(tk.TclError):
            self.bar.delete("all")
            self.bar.create_rectangle(
                0, 0, px(320) * max(0.0, min(f, 1.0)), px(12), fill=CLR["accent"], outline=""
            )

    def cancelled(self) -> bool:
        return self._stop.is_set()

    def close(self) -> None:
        with contextlib.suppress(tk.TclError):
            self.win.grab_release()
            self.win.destroy()
