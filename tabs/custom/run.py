"""Custom tabs: the actions, run.  Each action block is a step of the
All-in-One Builder's kind (tabs/builder/steps.py): a tool is set up in its own
window and captured exactly as a Builder step is (tabs/builder/flow.py), the
person's own command and code are made into steps from what's typed now
(core/custom_run.py) - and the steps run in order, through the render queue."""

from __future__ import annotations

import os
import shlex
from collections.abc import Callable
from tkinter import messagebox
from typing import Any

from core import encoders
from core.custom_tabs import BlockKind, CommandError
from core.i18n import t
from core.ops import chain, chain_run
from tabs import common
from tabs.builder import catalog
from tabs.builder.flow import StepFlow
from tabs.builder.steps import Step, StepList
from tabs.custom.blocks.inputs import OutputView
from tabs.custom.context import TabContext


class Actions:
    """The tab's actions as steps, set up and run for *ctx*'s page; *changed()*
    after a step was set up (its summary may read differently)."""

    def __init__(self, ctx: TabContext, changed: Callable[[], object]) -> None:
        self.ctx = ctx
        self._changed = changed
        self.list = StepList(ctx.main_source, ctx.info, ctx.workdir)
        self.flow = StepFlow(
            ctx.page,
            self.list,
            src=ctx.main_source,
            info=ctx.info,
            changed=self._after_setup,
            say=ctx.log,
        )
        self._by_uid: dict[str, Step] = {}

    # ── the steps, from the blocks ───────────────────────────────────
    def sync(self) -> list[str]:
        """The steps, in the blocks' order, with each command and piece of code as
        typed now; returns what's wrong with any of them (said to the person)."""
        problems: list[str] = []
        steps: list[Step] = []
        for view in self.ctx.views.values():
            block = view.block
            if block.kind not in (BlockKind.TOOL, BlockKind.COMMAND, BlockKind.PYTHON):
                continue
            step = self._step_for(block.uid, self._kind(block.kind, view))
            try:
                made = view.step(len(steps))
            except CommandError as exc:
                problems.append(f"{view.title()}: {exc}")
                continue
            if made is not None:  # a command or code: its step as typed now
                step.cmds, step.run, step.out_ext = made.cmds, made.run, made.out_ext
                step.stale, step.problem = False, ""
            steps.append(step)
        self.list.steps = steps
        return problems

    def _kind(self, kind: BlockKind, view: Any) -> str:
        if kind is BlockKind.COMMAND:
            return catalog.OWN_COMMAND
        if kind is BlockKind.PYTHON:
            return catalog.OWN_PYTHON
        return str(view.tool)

    def _step_for(self, uid: str, kind: str) -> Step:
        step = self._by_uid.get(uid)
        if step is None or step.kind != kind:
            if step is not None and step.host is not None:
                step.host.destroy()
            step = self._by_uid[uid] = Step(kind, uid=uid)
        return step

    def step(self, uid: str) -> Step | None:
        return self._by_uid.get(uid)

    # ── setting a tool up ────────────────────────────────────────────
    def set_up(self, uid: str) -> None:
        """Open the tool of block *uid* in its window, on the file as the actions
        before it leave it."""
        problems = self.sync()
        step = self._by_uid.get(uid)
        if step is None or not self.flow.can_edit():
            return
        if problems:
            messagebox.showwarning(t("custom.title"), "\n".join(problems), parent=self.ctx.page)
            return
        self.flow.open(step, self.list.steps.index(step), new=False)

    def _after_setup(self) -> None:
        self._changed()

    def forget(self, uid: str) -> None:
        step = self._by_uid.pop(uid, None)
        if step is not None and step.host is not None:
            step.host.destroy()

    def close(self) -> None:
        self.list.drop_windows()

    # ── running ──────────────────────────────────────────────────────
    def _final(self, out: str) -> chain.Encode:
        """How a tool's result is encoded when it's the last action (the output
        block's encoder, else the app's default for the kind of file)."""
        container = os.path.splitext(out)[1].lower().lstrip(".") or "mp4"
        encoder = next(
            (v.encoder for v in self.ctx.views.values() if isinstance(v, OutputView)), None
        )
        has_audio = self.list.has_audio()
        audio = encoders.default_audio(container) if has_audio else []
        venc = (
            encoder.video_encode(container)
            if encoder is not None
            else encoders.video("h264", container=container, hw="off")
        )
        return chain.Encode((*venc.args, *audio), tuple(venc.pre_input), venc.filter_suffix)

    def _ready(self) -> bool:
        src = self.ctx.main_source()
        if not src or not os.path.isfile(src):
            messagebox.showwarning(
                t("common.warning"), t("custom.choose_file_first"), parent=self.ctx.page
            )
            return False
        problems = self.sync()
        if not self.list.steps and not problems:
            messagebox.showwarning(
                t("common.warning"), t("custom.no_actions"), parent=self.ctx.page
            )
            return False
        bad = next((s for s in self.list.steps if s.problem), None)
        if bad is not None:
            problems.append(f"{catalog.name(bad.kind)}: {bad.problem}")
        if problems:
            messagebox.showwarning(t("common.warning"), "\n".join(problems), parent=self.ctx.page)
            return False
        return True

    def run(self, only: str = "") -> None:
        """Every action, in order, into the output (*only*: just that block's action)."""
        if self.flow.busy or not self._ready():
            return
        steps = list(self.list.steps)
        if only:
            steps = [s for s in steps if s.uid == only]
        stale = [self.list.steps.index(s) for s in steps if not s.ready]
        self.flow.busy = True
        self.flow.recapture(stale, lambda: self._queue(steps), self._idle)

    def _idle(self) -> None:
        self.flow.busy = False

    def _queue(self, steps: list[Step]) -> None:
        self.flow.busy = False
        page, src = self.ctx.page, self.ctx.main_source()
        out = page.confirm_output(self.ctx.output(), [src], default_ext=self.ctx.out_ext())
        if not out:
            return
        for view in self.ctx.views.values():
            if view.block.kind is BlockKind.OUTPUT:
                view.set(out)  # type: ignore[attr-defined]
        final, has_audio = self._final(out), self.list.has_audio()
        info = self.ctx.info()
        duration = info.duration if info else None

        def work(_progress: object, _cancelled: object, ctx: Any) -> int:
            # written where the job is told (in the Builder, the file it hands the next step)
            dest = ctx.output(out)

            def plan(alone: set[int]) -> list[chain.Pass]:
                return self.list.plan(steps, src, dest, final, has_audio, alone)

            return chain_run.execute(plan, ctx, src=src, final=final, duration=duration)

        self.ctx.log(t("custom.running", n=len(steps), tab=self.ctx.design.name))
        common.queue_job(
            page,
            common.Job(self.ctx.design.name, out, work, duration, (src,)),
            btn=self.ctx.run_button(),
            console=self.ctx.log_box(),
            hooks=common.Hooks(on_complete=lambda _tid, rc: rc == 0 and self._made(out)),
        )

    def _made(self, out: str) -> None:
        self.ctx.result_from = 0.0  # the whole file
        self.ctx.made(out)

    def commands(self) -> str:
        """The FFmpeg commands a run would use, one a line, to paste elsewhere."""
        if not self._ready():
            return ""
        src, out = self.ctx.main_source(), self.ctx.output()
        try:
            passes = self.list.plan(
                self.list.steps, src, out, self._final(out), self.list.has_audio(), set()
            )
        except chain.Unjoinable as exc:
            return str(exc)
        lines: list[str] = []
        for p in passes:
            if p.run is not None:
                lines.append(f"# {t('custom.python_step')}")
            lines += [shlex.join(c) for c in p.cmds]
        return "\n".join(lines)

    def try_out(self, seconds: float = 5.0) -> None:
        """The actions on a few seconds from the start, shown in the previews (not saved)."""
        if self.flow.busy or not self._ready():
            return
        steps = list(self.list.steps)
        stale = [self.list.steps.index(s) for s in steps if not s.ready]
        self.flow.busy = True
        self.flow.recapture(stale, lambda: self._try(steps, seconds), self._idle)

    def _try(self, steps: list[Step], seconds: float) -> None:
        from core import tasks

        self.flow.busy = False
        src = self.ctx.main_source()
        info = self.ctx.info()
        length = info.duration if info else 0.0
        start = max(0.0, min(self.ctx.moment, length - seconds))  # where the previews are
        clip = os.path.join(self.ctx.workdir, "try-in.mkv")
        out = os.path.join(self.ctx.workdir, "try-out" + self.ctx.out_ext())
        encode = chain.Encode(tuple(chain.PREVIEW))
        has_audio = self.list.has_audio()

        def plan(alone: set[int]) -> list[chain.Pass]:
            return self.list.plan(steps, clip, out, encode, has_audio, alone)

        def work() -> int:
            from core import custom_run
            from core import ffmpeg as ff

            ff.run(custom_run.clip_cmd(src, seconds, clip, start), timeout=120)
            ctx = chain_run.LocalContext(lambda _f: None, lambda: False)
            try:
                return chain_run.execute(plan, ctx, src=clip, final=encode, duration=seconds)
            finally:
                ctx.cleanup()

        def done(rc: int) -> None:
            if rc == 0 and os.path.exists(out):
                self.ctx.result_from = start
                self.ctx.made(out)
                self.ctx.log(t("custom.tried"))

        def broke(exc: BaseException) -> None:
            self.ctx.log(t("custom.try_failed", error=str(exc)[-400:]))

        self.ctx.log(t("custom.trying", seconds=f"{seconds:g}"))
        tasks.submit(work, on_done=done, on_error=broke, name="CustomTry")
