"""gui/pages/builder/all_in_one.py - the All-in-One Builder: line up any tools, in
any order, as many times as wanted, and render the lot in one go.

"Add a step" lists every tool that works on one video (core/step_catalog.py)
and the Builder's own "Quick adjustments".  Adding one opens that tool, whole,
over the Builder (gui/kit/step_mode.py, set up by gui/kit/step_flow.py): set it
up as usual, then "Save and return".  A step's Settings opens it again; the
arrows move it, Copy copies it and the bin removes it.  A step after the first
works on the video as the steps before it leave it - its page shows exactly that.

Rendering joins the steps into as few FFmpeg runs as it can (core/ops/chain.py,
through core/step_list.py) and says how many above the Render button; files
passed between runs are lossless, so the picture is compressed once.  A step
list can be saved as a recipe and used again, on this video or another - the
recipes 1.4 saved too (the settings keep their names).
"""

from __future__ import annotations

import logging
import os
import shutil
from functools import partial
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import encoders, filekinds, paths, tasks
from core import ffmpeg as ff
from core import step_catalog as catalog
from core.i18n import t
from core.ops import chain, chain_run
from core.step_list import Step, StepList, decides_format
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.step_flow import StepFlow
from gui.kit.step_mode import StepStage
from gui.pages.builder import plan, recipes

logger = logging.getLogger("crossfader.builder")


class AllInOnePage(Page):
    TOOL = ToolId.ALL_IN_ONE_BUILDER
    accepted_kinds = ("video",)

    stepsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._info: ff.MediaInfo | None = None
        self._loaded = ""
        self.src_row = FileBox(kind="video", on_change=self._source_changed)
        self.encoder = EncoderBox(
            codecs=("h264", "hevc", "av1", "vp9", "prores"), on_change=self._refresh
        )
        self.out_row = SaveBox(suggest=self._suggest)
        self.stage = StepStage()
        self.chain = StepList(self._src, self._get_info, paths.temp_dir("builder_"))
        self.flow = StepFlow(
            self.stage,
            self.chain,
            src=self._src,
            info=self._get_info,
            changed=self._refresh,
            say=self.log_line,
        )
        self._plan = ("", "")
        self._commands = ""
        self._show_commands = False
        self.main_action = self._render
        self._refresh()

    @property
    def steps(self) -> list[Step]:
        return self.chain.steps

    @property
    def workdir(self) -> str:
        return self.chain.workdir

    @property
    def src(self) -> str:
        return self.src_row.path

    def _src(self) -> str:
        return self.src_row.path

    def _get_info(self) -> ff.MediaInfo | None:
        return self._info

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_steps(self) -> list[dict[str, Any]]:
        return plan.rows(self.steps)

    def _g_plan(self) -> str:
        return self._plan[0]

    def _g_tone(self) -> str:
        return self._plan[1]

    def _g_note(self) -> str:
        last = self.steps[-1] if self.steps else None
        if last is not None and decides_format(last):
            return t("builder.format_by_last", tool=catalog.name(last.kind), ext=last.out_ext)
        return ""

    def _g_commands(self) -> str:
        return self._commands

    def _g_show_commands(self) -> bool:
        return self._show_commands

    stepRows = Property("QVariantList", _g_steps, notify=stepsChanged)  # type: ignore[assignment]
    planText = Property(str, _g_plan, notify=stepsChanged)  # type: ignore[assignment]
    planTone = Property(str, _g_tone, notify=stepsChanged)  # type: ignore[assignment]
    formatNote = Property(str, _g_note, notify=stepsChanged)  # type: ignore[assignment]
    commandsText = Property(str, _g_commands, notify=stepsChanged)  # type: ignore[assignment]
    commandsShown = Property(bool, _g_show_commands, notify=stepsChanged)  # type: ignore[assignment]

    @Slot(result="QVariantList")
    def addMenu(self) -> list[dict[str, Any]]:
        return plan.menu()

    # ── the source ──────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        if filekinds.kind_of(path) != "video":
            return False
        self.src_row.set(path)
        self.src_row.flush()
        return True

    def _source_changed(self, path: str) -> None:
        if path == self._loaded:  # (told twice: a drop, then the box's pause)
            return
        self._loaded = path
        self._info = None
        if path:
            tasks.submit(
                partial(ff.try_probe, path),
                on_done=partial(self._probed, path),
                name="builder probe",
            )
        if self.steps:
            for s in self.steps:
                s.stale = True
                if catalog.one_video(s.kind):
                    s.problem = t("builder.set_up_again")
            self.log_line(t("builder.new_video"))
        self.out_row.set(self._suggest())
        self._refresh()

    def _probed(self, path: str, info: ff.MediaInfo | None) -> None:
        if path == self.src:
            self._info = info
            self._refresh()

    def _suggest(self) -> str:
        return self.suggest_output(self.src, "edited", self._out_ext()) if self.src else ""

    def _out_ext(self) -> str:
        last = self.steps[-1] if self.steps else None
        if last is not None and decides_format(last):
            return last.out_ext
        codec = self.encoder.codec
        return ".mov" if codec == "prores" else (".webm" if codec == "vp9" else ".mp4")

    # ── the list ────────────────────────────────────────────────────────────
    def _step(self, uid: str) -> Step | None:
        return next((s for s in self.steps if s.uid == uid), None)

    @Slot(str)
    def add(self, kind: str) -> None:
        if self.flow.can_edit():
            self.flow.open(Step(kind), len(self.steps), new=True)

    @Slot(str)
    def settings(self, uid: str) -> None:
        step = self._step(uid)
        if step is not None and self.flow.can_edit():
            self.flow.open(step, self.steps.index(step), new=False)

    @Slot(str, int)
    def move(self, uid: str, by: int) -> None:
        step = self._step(uid)
        if step is not None and not self.flow.busy and self.chain.move(step, by):
            self._refresh()

    @Slot(str)
    def copy(self, uid: str) -> None:
        step = self._step(uid)
        if step is not None and not self.flow.busy:
            self.chain.copy(step)
            self._refresh()

    @Slot(str)
    def remove(self, uid: str) -> None:
        step = self._step(uid)
        if step is not None and not self.flow.busy:
            self.chain.remove(step)
            self._refresh()

    def _refresh(self) -> None:
        self._update_output()
        self._update_plan()
        self.stepsChanged.emit()

    # ── the output and the plan ─────────────────────────────────────────────
    def _update_output(self) -> None:
        path = self.out_row.path
        if (
            path
            and os.path.splitext(path)[1].lower() != self._out_ext()
            and path.startswith(os.path.splitext(self._suggest())[0])
        ):
            self.out_row.set(self._suggest())

    def _final_encode(self, out: str) -> chain.Encode:
        container = os.path.splitext(out)[1].lower().lstrip(".") or "mp4"
        venc = self.encoder.video_encode(container)
        audio = encoders.default_audio(container) if self.chain.has_audio() else []
        return chain.Encode((*venc.args, *audio), tuple(venc.pre_input), venc.filter_suffix)

    def passes(self, out: str) -> list[chain.Pass] | None:
        """The FFmpeg runs the steps would be (None while some aren't set up)."""
        if (
            not self.steps
            or not self.src
            or any(s.cmds is None and s.run is None for s in self.steps)
        ):
            return None
        # the encoder is only asked once the GPU test is done (it never runs here)
        encode = self._final_encode(out) if encoders.hw_known() else chain.LOSSLESS_ENCODE
        try:
            return self.chain.plan(self.steps, self.src, out, encode, self.chain.has_audio(), set())
        except Exception:  # a planning bug shows as "can't plan this", not a crash; logged
            logger.exception("planning failed")
            return None

    def _update_plan(self) -> None:
        out = (
            self.out_row.path
            or self._suggest()
            or os.path.join(self.workdir, "out" + self._out_ext())
        )
        passes = self.passes(out) if self.steps else None
        self._plan = plan.plan_text(self.steps, passes)
        self._commands = plan.commands(self.steps, passes or []) if self._show_commands else ""

    @Slot()
    def toggleCommands(self) -> None:
        self._show_commands = not self._show_commands
        self._refresh()

    # ── rendering ───────────────────────────────────────────────────────────
    @Slot()
    def render(self) -> None:
        """The big button (Ctrl+S): with a step's page up, that step is saved."""
        if self.stage.shown is not None:
            self.stage.save()
        elif not self.flow.busy:
            super().render()

    def _render(self) -> None:
        if self.flow.busy:
            return
        if not self.src or self._info is None:
            dialogs.showwarning(t("common.warning"), t("builder.choose_video_first"))
            return
        if not self.steps:
            dialogs.showwarning(t("common.warning"), t("builder.no_steps"))
            return
        bad = next((i for i, s in enumerate(self.steps) if s.problem), None)
        if bad is not None:
            s = self.steps[bad]
            dialogs.showwarning(
                t("common.warning"),
                t("builder.step_problem", n=bad + 1, tool=catalog.name(s.kind), problem=s.problem),
            )
            return
        if any(s.check for s in self.steps) and not dialogs.askyesno(
            t("tab.all_in_one"), t("builder.render_with_checks")
        ):
            return
        stale = [
            i for i, s in enumerate(self.steps) if not s.ready or self.chain.moved_python(i, s)
        ]
        self.flow.busy = True
        self.flow.recapture(stale, self._queue, self._not_busy)

    def _not_busy(self) -> None:
        self.flow.busy = False

    def _queue(self) -> None:
        self.flow.busy = False
        out = self.out_row.path or self._suggest()
        out = self.confirm_output(out, [self.src], default_ext=self._out_ext())
        if not out:
            return
        self.out_row.set(out)
        steps, src = list(self.steps), self.src
        has_audio = self.chain.has_audio()
        final = self._final_encode(out)
        duration = self._info.duration if self._info else None
        chain_ = self.chain

        def plan_(alone: set[int]) -> list[chain.Pass]:
            return chain_.plan(steps, src, out, final, has_audio, alone)

        def work(_progress: object, _cancelled: object, ctx: Any) -> int:
            return chain_run.execute(plan_, ctx, src=src, final=final, duration=duration)

        self.log_line(t("builder.rendering", n=len(steps)))
        common.queue_job(self, common.Job("All-in-One Builder", out, work, duration, (src,)))

    # ── recipes ─────────────────────────────────────────────────────────────
    @Slot()
    def saveRecipe(self) -> None:
        recipes.save(self)

    @Slot()
    def openRecipe(self) -> None:
        if self.flow.busy:
            return
        steps = recipes.ask_open(self.src)
        if steps is None:
            return
        if self.steps and not dialogs.askyesno(t("tab.all_in_one"), t("builder.replace_steps")):
            return
        self.use_steps(steps)

    def use_steps(self, steps: list[Step]) -> None:
        """The step list becomes *steps* (a recipe's)."""
        self.chain.drop_windows()
        self.chain.steps = steps
        self._refresh()
        self.log_line(t("builder.recipe_opened", n=len(steps)))

    def on_hide(self) -> None:
        super().on_hide()
        shown = self.stage.shown
        if shown is not None:
            shown.page.on_hide()

    def on_app_closing(self) -> None:
        self.chain.drop_windows()
        shutil.rmtree(self.workdir, ignore_errors=True)
