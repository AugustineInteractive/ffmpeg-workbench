"""Custom tabs: buttons, notes and the log."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from typing import ClassVar

from core.custom_tabs import Button
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, make_console_block
from tabs.custom.blocks.base import LABEL, BlockView, Field
from tabs.widgets import FlowBar, show_in_folder

#: (button, its text key)
BUTTONS: tuple[tuple[Button, str], ...] = (
    (Button.RUN, "custom.button.run"),
    (Button.PREVIEW, "custom.button.preview"),
    (Button.RUN_ONE, "custom.button.run_one"),
    (Button.OPEN_FOLDER, "custom.button.open_folder"),
    (Button.OPEN_RESULT, "custom.button.open_result"),
    (Button.COPY_COMMANDS, "custom.button.copy_commands"),
    (Button.CANCEL, "custom.button.cancel"),
)


class Doing:
    """What the page's buttons do: given to the buttons block by the page."""

    def __init__(
        self,
        run: Callable[[str], object],
        try_out: Callable[[], object],
        commands: Callable[[], str],
        cancel: Callable[[], object],
    ) -> None:
        self.run, self.try_out, self.commands, self.cancel = run, try_out, commands, cancel


class ButtonsView(BlockView):
    TITLE: ClassVar[str] = "custom.block.buttons"
    FIELDS: ClassVar[tuple[Field, ...]] = (
        LABEL,
        Field(
            "buttons",
            "custom.field.buttons",
            "buttons",
            [Button.RUN.value, Button.OPEN_FOLDER.value],
        ),
        Field("block", "custom.field.run_one_block", "action", ""),
    )

    def build(self, box: tk.LabelFrame) -> None:
        bar = FlowBar(box, gap=6)
        bar.pack(fill="x")
        chosen: list[object] = list(self.option("buttons") or [])
        wanted = [str(b) for b in chosen]
        for button, key in BUTTONS:
            if button.value in wanted:
                bold = button is Button.RUN
                bar.add(
                    tk.Button(
                        bar,
                        text=t(key),
                        relief="flat",
                        cursor="hand2",
                        font=(UI_FONT, 10, "bold") if bold else (UI_FONT, 10),
                        command=lambda b=button: self._pressed(b),
                    )
                )

    def _pressed(self, button: Button) -> None:
        doing = self.ctx.doing
        if doing is None:
            return
        if button is Button.RUN:
            self.ctx.run_button().invoke()
        elif button is Button.RUN_ONE:
            doing.run(str(self.option("block")))
        elif button is Button.PREVIEW:
            doing.try_out()
        elif button is Button.CANCEL:
            doing.cancel()
        elif button is Button.COPY_COMMANDS:
            text = doing.commands()
            if text:
                self.frame.clipboard_clear()
                self.frame.clipboard_append(text)
                self.ctx.log(t("custom.copied"))
                self.ctx.log(text)
        else:
            self._open(button)

    def _open(self, button: Button) -> None:
        made = self.ctx.result or self.ctx.output()
        if button is Button.OPEN_FOLDER:
            if made and (os.path.exists(made) or os.path.isdir(os.path.dirname(made))):
                show_in_folder(made if os.path.exists(made) else os.path.dirname(made))
        elif made and os.path.exists(made):
            self.ctx.page.open_path(made)


class NoteView(BlockView):
    """The person's own words: how the tab is used, what it's for."""

    TITLE: ClassVar[str] = "custom.block.note"
    FIELDS: ClassVar[tuple[Field, ...]] = (LABEL, Field("text", "custom.field.text", "lines", ""))

    def build(self, box: tk.LabelFrame) -> None:
        tk.Label(
            box,
            text=str(self.option("text")) or t("custom.note_empty"),
            justify="left",
            anchor="w",
            wraplength=px(720),
            fg=CLR["fg"] if self.option("text") else CLR["fgdim"],
        ).pack(fill="x")


class LogView(BlockView):
    TITLE: ClassVar[str] = "custom.block.log"
    FIELDS: ClassVar[tuple[Field, ...]] = (LABEL, Field("lines", "custom.field.lines", "int", 8))

    def build(self, box: tk.LabelFrame) -> None:
        try:
            lines = max(2, min(40, int(self.option("lines") or 8)))
        except ValueError:
            lines = 8
        self.console = make_console_block(box, height=lines, padx=0, pady=0)
        self.ctx.console = self.console
