"""Custom tabs: the actions that make the result, run in order - one of the
app's tools, the person's own FFmpeg command, or their own Python code."""

from __future__ import annotations

import tkinter as tk
from typing import ClassVar

from core import custom_run, settings
from core import custom_tabs as ct
from core.i18n import t
from core.ops import chain
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.builder import catalog
from tabs.builder.steps import Step, summary
from tabs.custom.blocks.base import LABEL, BlockView, Field, changed_soon


def tool_choices() -> tuple[tuple[str, str], ...]:
    """Every tool that can be an action (the Builder's step tools and the custom
    tabs that can be one), as (kind, its name)."""
    out: list[tuple[str, str]] = []
    for _heading, kinds in catalog.menu():
        out += [(k, catalog.name(k)) for k in kinds]
    return tuple(out)


class ToolView(BlockView):
    """One of the app's tools: set up in its own window, like a Builder step."""

    TITLE: ClassVar[str] = "custom.block.tool"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field("tool", "custom.field.tool", "tool", "rotate_flip"),
    )

    @property
    def tool(self) -> str:
        return str(self.option("tool"))

    def title(self) -> str:
        own = str(self.block.options.get("label", "")).strip()
        return own or f"{catalog.icon(self.tool)}  {catalog.name(self.tool)}"

    def build(self, box: tk.LabelFrame) -> None:
        tk.Button(
            box,
            text=t("custom.set_up_tool"),
            font=(UI_FONT, 10, "bold"),
            relief="flat",
            cursor="hand2",
            command=lambda: self.ctx.set_up(self.block.uid),
        ).pack(side="left")
        self.state = tk.Label(box, text=t("custom.not_set_up"), fg=CLR["fgdim"], anchor="w")
        self.state.pack(side="left", fill="x", expand=True, padx=px(10, 0))

    def show_step(self, step: Step | None) -> None:
        """The step as it is now: what it does, or that it needs setting up."""
        if step is not None and step.ready:
            self.state.config(text="✔ " + summary(step), fg=CLR["fg"])
        else:
            self.state.config(text=t("custom.not_set_up"), fg=CLR["fgdim"])

    def step(self, _index: int) -> None:
        return None  # captured from the tool itself

    def makes(self) -> str:
        return ".gif" if self.tool == "gif_maker" else ""


class CommandView(BlockView):
    """The person's own FFmpeg (or ffprobe) command, typed in."""

    TITLE: ClassVar[str] = "custom.block.command"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field("command", "custom.field.command", "code", ct.STARTER_COMMAND),
    )

    def build(self, box: tk.LabelFrame) -> None:
        tk.Label(
            box,
            text=t("custom.command_hint"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
            anchor="w",
            justify="left",
            wraplength=px(900),
        ).pack(fill="x")
        self.text = tk.Text(box, height=3, wrap="word", font=(MONO_FONT, 10), undo=True)
        self.text.insert("1.0", str(self.option("command")))
        self.text.pack(fill="x", pady=px(4))
        self.status = tk.Label(
            box, text="", anchor="w", justify="left", font=(MONO_FONT, 8), wraplength=px(900)
        )
        self.status.pack(fill="x")
        self._typed = changed_soon(box, self._check, 400)
        self.text.bind("<<Modified>>", self._modified)
        self._check()

    def _modified(self, _e: object = None) -> None:
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.block.options["command"] = self.command()
            self.ctx.save_soon()
            self._typed()

    def command(self) -> str:
        return self.text.get("1.0", "end-1c").strip()

    def _filled(self) -> ct.Filled:
        start, end = self.ctx.times()
        return ct.fill_command(
            self.command(),
            values=self.ctx.values(),
            sources=self.ctx.extra_sources(),
            start=start,
            end=end,
            default_ext=self.ctx.default_ext(),
        )

    def _check(self) -> None:
        """Say what the command will run, or what's wrong with it."""
        try:
            filled = self._filled()
        except ct.CommandError as exc:
            self.status.config(text="✗ " + str(exc), fg=CLR["red"])
            return
        src = self.ctx.main_source() or "{source}"
        shown = ct.shown(filled.argv, src, "{output}")
        self.status.config(text="✔ " + shown[:300], fg=CLR["green"])

    def step(self, _index: int) -> chain.Step:
        return custom_run.command_step(self.title(), self._filled())

    def makes(self) -> str:
        try:
            filled = self._filled()
        except ct.CommandError:
            return ""
        return filled.out_ext if filled.program == "ffmpeg" else ""


class PythonView(BlockView):
    """The person's own Python code - only when turned on in Settings."""

    TITLE: ClassVar[str] = "custom.block.python"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field("code", "custom.field.code", "code", ct.STARTER_PYTHON),
        Field("ext", "custom.field.ext", "ext", ".mp4"),
        Field("timeout", "custom.field.timeout", "float", 0.0, hint="custom.field.timeout_hint"),
    )

    def build(self, box: tk.LabelFrame) -> None:
        self.hint = tk.Label(box, font=(UI_FONT, 8), anchor="w", justify="left", wraplength=px(640))
        self.hint.pack(fill="x")
        self.text = tk.Text(box, height=8, wrap="none", font=(MONO_FONT, 10), undo=True)
        self.text.insert("1.0", str(self.option("code")))
        self.text.pack(fill="x", pady=px(4))
        self.text.bind("<<Modified>>", self._modified)
        self.refresh()

    def refresh(self) -> None:
        on = settings.CUSTOM_PYTHON.get()
        self.hint.config(
            text=t("custom.python_hint") if on else t("custom.python_off"),
            fg=CLR["fgdim"] if on else CLR["orange"],
        )
        self.text.config(state="normal" if on else "disabled")

    def _modified(self, _e: object = None) -> None:
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.block.options["code"] = self.text.get("1.0", "end-1c")
            self.ctx.save_soon()

    def step(self, _index: int) -> chain.Step:
        if not settings.CUSTOM_PYTHON.get():
            raise ct.CommandError(t("custom.python_off"))
        timeout = float(self.option("timeout") or 0) or None
        action = custom_run.PythonAction(
            self.text.get("1.0", "end-1c"), self.ctx.values(), self.makes(), timeout
        )
        return custom_run.python_step(self.title(), action)

    def makes(self) -> str:
        ext = str(self.option("ext") or ".mp4")
        return ext if ext.startswith(".") else "." + ext
