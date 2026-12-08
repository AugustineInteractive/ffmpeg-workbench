"""Custom tabs: the actions that make the result, run in order - one of the app's
tools, the person's own FFmpeg command, or their own Python code."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import custom_run, settings, ui
from core import custom_tabs as ct
from core import step_catalog as catalog
from core.i18n import t
from core.ops import chain
from core.step_list import Step, summary
from gui.kit.var import StringVar
from gui.pages.custom.blocks import BlockItem


def tool_choices() -> list[tuple[str, str]]:
    """Every tool that can be an action (the Builder's step tools and the custom
    tabs that can be one), as (kind, its name)."""
    out: list[tuple[str, str]] = []
    for _section, kinds in catalog.groups():
        out += [(k, catalog.name(k)) for k in kinds]
    return out


class ToolBlock(BlockItem):
    """One of the app's tools: set up on its own page, like a Builder step."""

    stateChanged = Signal()

    def build(self) -> None:
        self._state = t("custom.not_set_up")
        self._ready = False

    @property
    def tool(self) -> str:
        return str(self.option("tool"))

    def title(self) -> str:
        own = str(self.block.options.get("label", "")).strip()
        return own or catalog.name(self.tool)

    def _g_state(self) -> str:
        return self._state

    def _g_ready(self) -> bool:
        return self._ready

    def _g_tool(self) -> str:
        return self.tool

    state = Property(str, _g_state, notify=stateChanged)  # type: ignore[assignment]
    ready = Property(bool, _g_ready, notify=stateChanged)  # type: ignore[assignment]
    toolKey = Property(str, _g_tool, constant=True)  # type: ignore[assignment]

    @Slot()
    def setUp(self) -> None:
        self.ctx.set_up(self.block.uid)

    def show_step(self, step: Step | None) -> None:
        """The step as it is now: what it does, or that it needs setting up."""
        self._ready = step is not None and step.ready
        self._state = summary(step) if step is not None and step.ready else t("custom.not_set_up")
        self.stateChanged.emit()
        self.changed.emit()

    def makes(self) -> str:
        return ".gif" if self.tool == "gif_maker" else ""

    def brief(self) -> str:
        return self._state


class CommandBlock(BlockItem):
    """The person's own FFmpeg (or ffprobe) command, typed in."""

    checked = Signal()

    def build(self) -> None:
        self.text = StringVar(str(self.option("command")))
        self._status = ""
        self._ok = True
        self._job = ""
        self.text.trace_add("write", lambda *_: self._typed())
        self._check()

    def _g_text(self) -> QObject:
        return self.text

    def _g_status(self) -> str:
        return self._status

    def _g_ok(self) -> bool:
        return self._ok

    variable = Property(QObject, _g_text, constant=True)  # type: ignore[assignment]
    status = Property(str, _g_status, notify=checked)  # type: ignore[assignment]
    ok = Property(bool, _g_ok, notify=checked)  # type: ignore[assignment]

    def _typed(self) -> None:
        self.block.options["command"] = self.command()
        self.ctx.save_soon()
        if self._job:
            ui.after_cancel(self._job)
        self._job = ui.after(400, self._check)
        self.changed.emit()

    def command(self) -> str:
        return str(self.text.get()).strip()

    def brief(self) -> str:
        return self.command()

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
        self._job = ""
        try:
            filled = self._filled()
        except ct.CommandError as exc:
            self._status, self._ok = str(exc), False
        else:
            src = self.ctx.main_source() or "{source}"
            self._status, self._ok = ct.shown(filled.argv, src, "{output}")[:300], True
        self.checked.emit()

    def refresh(self) -> None:
        self._check()

    def step(self, _index: int) -> chain.Step:
        return custom_run.command_step(self.title(), self._filled())

    def makes(self) -> str:
        try:
            filled = self._filled()
        except ct.CommandError:
            return ""
        return filled.out_ext if filled.program == "ffmpeg" else ""


class PythonBlock(BlockItem):
    """The person's own Python code - only when turned on in Settings."""

    turned = Signal()

    def build(self) -> None:
        self.code = StringVar(str(self.option("code")))
        self.code.trace_add("write", lambda *_: self._typed())

    def _typed(self) -> None:
        self.block.options["code"] = str(self.code.get())
        self.ctx.save_soon()

    def brief(self) -> str:
        lines = [
            x for x in str(self.code.get()).splitlines() if x.strip() and not x.startswith("#")
        ]
        return lines[0] if lines else ""

    def _g_code(self) -> QObject:
        return self.code

    def _g_on(self) -> bool:
        return bool(settings.CUSTOM_PYTHON.get())

    def _g_hint(self) -> str:
        return t("custom.python_hint") if self._g_on() else t("custom.python_off")

    variable = Property(QObject, _g_code, constant=True)  # type: ignore[assignment]
    allowed = Property(bool, _g_on, notify=turned)  # type: ignore[assignment]
    hint = Property(str, _g_hint, notify=turned)  # type: ignore[assignment]

    def refresh(self) -> None:
        self.turned.emit()

    def step(self, _index: int) -> chain.Step:
        if not settings.CUSTOM_PYTHON.get():
            raise ct.CommandError(t("custom.python_off"))
        timeout = float(self.option("timeout") or 0) or None
        action = custom_run.PythonAction(
            str(self.code.get()), self.ctx.values(), self.makes(), timeout
        )
        return custom_run.python_step(self.title(), action)

    def makes(self) -> str:
        ext = str(self.option("ext") or ".mp4")
        return ext if ext.startswith(".") else "." + ext
