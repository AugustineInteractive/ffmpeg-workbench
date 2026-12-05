"""
tabs/all_in_one.py - the All-in-One Builder: line up any tools, in any order,
as many times as wanted, and render the lot in one go.

"+ Add a step" lists every tool that works on one video (tabs/builder/catalog.py)
and the builder's own "Quick adjustments".  Adding one opens that tool, whole,
in a window over the builder (tabs/builder/step_mode.py, set up by
tabs/builder/flow.py): set it up as usual, then "Save and return".  A step's ⚙
opens it again; ↑ ↓ move it, ⧉ copies it and ✕ removes it.  A step after the
first works on the video as the steps before it leave it - its window shows
exactly that.

Rendering joins the steps into as few FFmpeg runs as it can (core/ops/chain.py,
through tabs/builder/steps.py) and says how many above the Render button; files
passed between runs are lossless, so the picture is compressed once.  A step
list can be saved as a recipe and used again, on this video or another.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tkinter as tk
from collections.abc import Callable
from functools import partial
from tkinter import messagebox
from typing import Any

from core import encoders, paths, tasks
from core import ffmpeg as ff
from core.i18n import t
from core.ops import chain, chain_run
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, BaseTab, add_tooltip
from tabs.builder import catalog
from tabs.builder.flow import StepFlow
from tabs.builder.steps import (
    Step,
    StepList,
    decides_format,
    recipe_data,
    steps_from_recipe,
    summary,
)
from tabs.kit import dialogs
from tabs.widgets import FileRow, output_section, scroll_body

logger = logging.getLogger("crossfader.builder")

__all__ = ["AllInOneTab", "Step", "recipe_data", "steps_from_recipe"]


class AllInOneTab(BaseTab):
    accepted_kinds = ("video",)

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._info: ff.MediaInfo | None = None
        self.chain = StepList(lambda: self.src, lambda: self._info, paths.temp_dir("builder_"))
        self.flow = StepFlow(
            self,
            self.chain,
            src=lambda: self.src,
            info=lambda: self._info,
            changed=self._refresh,
            say=lambda msg: self.log(self.console, msg),
        )
        self._build_ui()
        self._refresh()

    @property
    def steps(self) -> list[Step]:
        return self.chain.steps

    @property
    def workdir(self) -> str:
        return self.chain.workdir

    # ── Building ──────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        self.make_header(self, t("tab.all_in_one"), t("builder.subtitle"), icon="🎛")
        body = scroll_body(self)
        self.src_row = FileRow(
            body, t("common.source_video"), kind="video", on_change=self._source_changed
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 4))
        box = tk.LabelFrame(body, text=f"  {t('builder.steps')}  ", padx=px(12), pady=px(8))
        box.pack(fill="x", padx=px(20), pady=px(6))
        self.rows = tk.Frame(box)
        self.rows.pack(fill="x")
        self.empty = tk.Label(
            box,
            text=t("builder.empty"),
            fg=CLR["fgdim"],
            justify="left",
            anchor="w",
            wraplength=px(640),
        )
        self._build_controls(box)
        self.plan_lbl = tk.Label(body, text="", anchor="w", justify="left", font=(UI_FONT, 9))
        self.plan_lbl.pack(fill="x", padx=px(22), pady=px(2))
        self.plan_lbl.bind(
            "<Configure>", lambda e: self.plan_lbl.config(wraplength=max(200, e.width - 10))
        )
        self.encoder, self.out_row = output_section(
            body, t("common.output_file"), ("h264", "hevc", "av1", "vp9", "prores"),
            ext=self._out_ext, suggest=self._suggest,
        )  # fmt: skip
        self.format_note = tk.Label(
            self.out_row.master, text="", fg=CLR["fgdim"], anchor="w", justify="left"
        )
        self.btn_render = self.make_render_btn(body, t("builder.render"), self._render, width=22)
        self.btn_render.pack(pady=px(8))
        self.commands = CommandsBox(body, self, lambda: self._update_plan())
        self.console = self.make_console_block(body, height=5)

    def _build_controls(self, box: tk.LabelFrame) -> None:
        """+ Add a step (a menu of every tool), Open recipe and Save recipe."""
        controls = tk.Frame(box)
        controls.pack(fill="x", pady=px(8, 0))
        self.add_btn = tk.Menubutton(
            controls, text="＋ " + t("builder.add_step"), font=(UI_FONT, 10, "bold"), bg=CLR["accent"],
            fg="white", activebackground=CLR["accent"], activeforeground="white", relief="flat",
            padx=px(12), pady=px(4), cursor="hand2",
        )  # fmt: skip
        self.add_btn.pack(side="left")
        self.add_btn.configure(menu=self._add_menu(self.add_btn))
        for text, cmd in (
            (t("builder.open_recipe"), self._open_recipe),
            (t("builder.save_recipe"), self._save_recipe),
        ):
            tk.Button(controls, text=text, relief="flat", cursor="hand2", command=cmd).pack(
                side="right", padx=px(4, 0)
            )

    def _add_menu(self, parent: tk.Misc) -> tk.Menu:
        menu = tk.Menu(parent, tearoff=False)
        menu.add_command(
            label=f"{catalog.icon(catalog.QUICK)}  {catalog.name(catalog.QUICK)}",
            command=partial(self._add, catalog.QUICK),
        )
        menu.add_separator()
        for heading, kinds in catalog.menu():
            sub = tk.Menu(menu, tearoff=False)
            for kind in kinds:
                sub.add_command(
                    label=f"{catalog.icon(kind)}  {catalog.name(kind)}",
                    command=partial(self._add, kind),
                )
            menu.add_cascade(label=heading, menu=sub)
        return menu

    # ── The source ────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        if dialogs.kind_of(path) != "video":
            return False
        self.src_row.set(path)
        self._source_changed(path)
        return True

    @property
    def src(self) -> str:
        return self.src_row.path

    def _source_changed(self, path: str) -> None:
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
            self.log(self.console, t("builder.new_video"))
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
        return (
            ".mov"
            if self.encoder.codec == "prores"
            else (".webm" if self.encoder.codec == "vp9" else ".mp4")
        )

    # ── The list ──────────────────────────────────────────────────────
    def _add(self, kind: str) -> None:
        if self.flow.can_edit():
            self.flow.open(Step(kind), len(self.steps), new=True)

    def _settings(self, step: Step) -> None:
        if self.flow.can_edit():
            self.flow.open(step, self.steps.index(step), new=False)

    def _move(self, step: Step, by: int) -> None:
        if not self.flow.busy and self.chain.move(step, by):
            self._refresh()

    def _copy(self, step: Step) -> None:
        if not self.flow.busy:
            self.chain.copy(step)
            self._refresh()

    def _remove(self, step: Step) -> None:
        if not self.flow.busy:
            self.chain.remove(step)
            self._refresh()

    def _refresh(self) -> None:
        for child in self.rows.winfo_children():
            child.destroy()
        if self.steps:
            self.empty.pack_forget()
        else:
            self.empty.pack(fill="x", before=self.rows.master.winfo_children()[-1])
        for i, step in enumerate(self.steps):
            self._step_row(i, step)
        self._update_output()
        self._update_plan()

    def _step_row(self, i: int, step: Step) -> None:
        row = tk.Frame(self.rows, pady=px(2))
        row.pack(fill="x")
        tk.Label(row, text=f"{i + 1}", width=3, font=(UI_FONT, 11, "bold"), fg=CLR["accent"]).pack(
            side="left"
        )
        tk.Label(row, text=f"{catalog.icon(step.kind)}  {catalog.name(step.kind)}", font=(UI_FONT, 10, "bold"),
                 anchor="w").pack(side="left")  # fmt: skip
        colour = CLR["red"] if step.problem else CLR["fgdim"]
        tk.Label(row, text=summary(step), fg=colour, font=(UI_FONT, 9), anchor="w").pack(
            side="left", padx=px(10)
        )
        buttons = (
            ("✕", partial(self._remove, step), t("builder.tip_remove")),
            ("⧉", partial(self._copy, step), t("builder.tip_copy")),
            ("↓", partial(self._move, step, 1), t("builder.tip_down")),
            ("↑", partial(self._move, step, -1), t("builder.tip_up")),
        )
        for text, cmd, tip in buttons:
            b = tk.Button(row, text=text, width=2, relief="flat", cursor="hand2", command=cmd)
            b.pack(side="right", padx=px(1))
            add_tooltip(b, tip)
        tk.Button(row, text="⚙ " + t("builder.settings"), relief="flat", cursor="hand2",
                  command=partial(self._settings, step)).pack(side="right", padx=px(6))  # fmt: skip
        if step.check and not step.problem:
            badge = tk.Label(
                row, text="⚠ " + t("builder.check"), fg=CLR["orange"], font=(UI_FONT, 9, "bold")
            )
            badge.pack(side="right", padx=px(6))
            add_tooltip(badge, t("builder.check_tip"))

    # ── The output and the plan ───────────────────────────────────────
    def _update_output(self) -> None:
        last = self.steps[-1] if self.steps else None
        if last is not None and decides_format(last):
            self.encoder.pack_forget()
            self.format_note.config(
                text=t("builder.format_by_last", tool=catalog.name(last.kind), ext=last.out_ext)
            )
            self.format_note.pack(anchor="w", before=self.out_row)
        else:
            self.format_note.pack_forget()
            if not self.encoder.winfo_manager():
                self.encoder.pack(anchor="w", before=self.out_row)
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

    def _passes(self, out: str) -> list[chain.Pass] | None:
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
        n = len(self.steps)
        if not n:
            self.plan_lbl.config(text="", fg=CLR["fgdim"])
            self.commands.show(self.steps, [])
            return
        out = (
            self.out_row.path
            or self._suggest()
            or os.path.join(self.workdir, "out" + self._out_ext())
        )
        passes = self._passes(out)
        if passes is None:
            self.plan_lbl.config(text=t("builder.plan_pending"), fg=CLR["fgdim"])
            self.commands.show(self.steps, [])
            return
        if len(passes) == 1:
            text = t("builder.plan_one", n=n) if n > 1 else t("builder.plan_single")
        else:
            alone = [catalog.name(self.steps[p.steps[0]].kind) for p in passes if p.note]
            text = t(
                "builder.plan_more", runs=len(passes), steps=", ".join(dict.fromkeys(alone)) or "-"
            )
        self.plan_lbl.config(text="✔ " + text, fg=CLR["green"])
        self.commands.show(self.steps, passes)

    # ── Rendering ─────────────────────────────────────────────────────
    def render(self) -> None:
        if not self.flow.busy:
            super().render()

    def _render(self) -> None:
        if self.flow.busy:
            return
        if not self.src or self._info is None:
            messagebox.showwarning(
                t("common.warning"), t("builder.choose_video_first"), parent=self
            )
            return
        if not self.steps:
            messagebox.showwarning(t("common.warning"), t("builder.no_steps"), parent=self)
            return
        bad = next((i for i, s in enumerate(self.steps) if s.problem), None)
        if bad is not None:
            s = self.steps[bad]
            messagebox.showwarning(
                t("common.warning"), t("builder.step_problem", n=bad + 1, tool=catalog.name(s.kind), problem=s.problem),
                parent=self,
            )  # fmt: skip
            return
        if any(s.check for s in self.steps) and not messagebox.askyesno(
            t("tab.all_in_one"), t("builder.render_with_checks"), parent=self
        ):
            return
        stale = [
            i for i, s in enumerate(self.steps) if not s.ready or self.chain.moved_python(i, s)
        ]
        self.flow.busy = True
        self.flow.recapture(stale, self._queue, lambda: setattr(self.flow, "busy", False))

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

        def plan(alone: set[int]) -> list[chain.Pass]:
            return self.chain.plan(steps, src, out, final, has_audio, alone)

        def work(_progress: object, _cancelled: object, ctx: Any) -> int:
            return chain_run.execute(plan, ctx, src=src, final=final, duration=duration)

        from tabs import common

        self.log(self.console, t("builder.rendering", n=len(steps)))
        common.queue_job(
            self,
            common.Job("All-in-One Builder", out, work, duration, (src,)),
            btn=self.btn_render,
            console=self.console,
        )

    # ── Recipes ───────────────────────────────────────────────────────
    def _save_recipe(self) -> None:
        if not self.steps:
            messagebox.showinfo(t("tab.all_in_one"), t("builder.no_steps"), parent=self)
            return
        base = os.path.splitext(os.path.basename(self.src))[0] if self.src else "recipe"
        path = dialogs.ask_save(
            f"{base} recipe.json", kind="recipe", defaultextension=".json", parent=self
        )
        if not path:
            return
        data = recipe_data(self.steps, self.src, self.encoder.codec)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=1, ensure_ascii=False)
        except OSError as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        self.log(self.console, t("builder.recipe_saved", path=path))

    def _open_recipe(self) -> None:
        if self.flow.busy:
            return
        path = dialogs.ask_open("recipe", parent=self)
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                steps = steps_from_recipe(json.load(fh), self.src)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(
                t("common.error"), t("builder.recipe_bad", error=str(exc)), parent=self
            )
            return
        if self.steps and not messagebox.askyesno(
            t("tab.all_in_one"), t("builder.replace_steps"), parent=self
        ):
            return
        self.chain.drop_windows()
        self.chain.steps = steps
        self._refresh()
        self.log(self.console, t("builder.recipe_opened", n=len(steps)))

    def on_app_closing(self) -> None:
        self.chain.drop_windows()
        shutil.rmtree(self.workdir, ignore_errors=True)


class CommandsBox:
    """Show commands: the FFmpeg runs the steps make, under a toggle (*changed*
    when it opens, to fill it)."""

    def __init__(self, body: tk.Misc, page: BaseTab, changed: Callable[[], object]) -> None:
        self._changed = changed
        show = tk.Frame(body)
        show.pack(fill="x", padx=px(20))
        self.btn = tk.Button(
            show, text=t("builder.show_commands"), relief="flat", command=self.toggle
        )
        self.btn.pack(side="left")
        self.box = tk.Frame(body)  # shown on request
        self.text = page.make_console_block(self.box, height=8, padx=0)
        self.text.config(wrap="word")

    def toggle(self) -> None:
        if self.box.winfo_manager():
            self.box.pack_forget()
            self.btn.config(text=t("builder.show_commands"))
        else:
            self.box.pack(fill="x", padx=px(20), pady=px(4), after=self.btn.master)
            self.btn.config(text=t("builder.hide_commands"))
        self._changed()

    def show(self, steps: list[Step], passes: list[chain.Pass]) -> None:
        if not self.box.winfo_manager():
            return
        lines: list[str] = []
        for p in passes:
            names = ", ".join(f"{k + 1}. {catalog.name(steps[k].kind)}" for k in p.steps)
            lines.append(f"# {names}")
            if p.run is not None:
                lines.append("#   " + t("builder.own_job"))
            lines += [ff.format_cmd(c) for c in p.cmds]
            lines.append("")
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "\n".join(lines))
        self.text.config(state="disabled")
