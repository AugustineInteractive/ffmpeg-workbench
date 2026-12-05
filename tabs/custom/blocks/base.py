"""Custom tabs: what every block is - a box on the tab with a title, built from
its saved options, with the settings a person can change listed in
:attr:`BlockView.FIELDS` (the block's settings window is made from them)."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar

from core.custom_tabs import Block
from core.i18n import t
from core.ops import chain
from core.scaling import px
from tabs.custom.context import TabContext


@dataclass(frozen=True)
class Field:
    """One setting of a block: its key in the block's options, its label's text
    key, what kind of input it is, its starting value and, for a choice, the
    choices ((value, label text key), ...)."""

    key: str
    label: str
    kind: str = "text"  # text, lines, code, int, float, bool, choice, ext
    default: Any = ""
    choices: tuple[tuple[str, str], ...] = ()
    hint: str = ""  # a text key: a line under it


NAME = Field("name", "custom.field.name", hint="custom.field.name_hint")
LABEL = Field("label", "custom.field.label")


class BlockView:
    """A block of *ctx*'s tab, built inside *parent*.  ``frame`` is its box."""

    #: what a person can set on a block of this kind
    FIELDS: ClassVar[tuple[Field, ...]] = (LABEL,)
    #: the block's name in the "Add a block" menu and on its box (a text key)
    TITLE: ClassVar[str] = "custom.block.note"

    def __init__(self, ctx: TabContext, block: Block, parent: tk.Misc) -> None:
        self.ctx = ctx
        self.block = block
        self.frame = tk.LabelFrame(parent, text=f" {self.title()} ", padx=px(10), pady=px(6))
        self.build(self.frame)

    def option(self, key: str) -> Any:
        """The block's option *key*, or its field's starting value."""
        if key in self.block.options:
            return self.block.options[key]
        field = next((f for f in self.FIELDS if f.key == key), None)
        return field.default if field else ""

    def title(self) -> str:
        own = str(self.block.options.get("label", "")).strip()
        return own or t(self.TITLE)

    def build(self, box: tk.LabelFrame) -> None:
        """Make the block's widgets in *box*."""

    def value(self) -> str | None:
        """The block's value as text (None for blocks that have none)."""
        return None

    def set_value(self, text: str) -> None:
        """Show *text* as the block's value again (after the tab is built anew)."""

    def step(self, _index: int) -> chain.Step | None:
        """An action block's step as typed now (None: not an action, or a tool's,
        which is captured from the tool itself)."""
        return None

    def makes(self) -> str:
        """The kind of file an action block makes ("" for other blocks)."""
        return ""

    def refresh(self) -> None:
        """The tab is shown again: catch up with settings changed meanwhile."""

    def close(self) -> None:
        """The tab is closing or being rebuilt: stop what the block started."""


def changed_soon(widget: tk.Misc, then: Callable[[], object], ms: int = 300) -> Callable[[], None]:
    """A callback that runs *then()* once, *ms* after the last of a burst of calls."""
    job: list[str] = []

    def fire() -> None:
        job.clear()
        then()

    def call() -> None:
        if job:
            widget.after_cancel(job.pop())
        job.append(widget.after(ms, fire))

    return call
