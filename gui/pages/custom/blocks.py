"""Custom tabs: what every block is on the Qt window - the Python half of one block
of the tab (its QML is the matching component in BlockView.qml), made from its
saved options (core/custom_tabs.Block).  What a person can set on each kind is
core/custom_fields.py; the kinds themselves are in block_*.py."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, QObject, Signal
from PySide6.QtQml import QQmlEngine

from core import custom_fields as cf
from core.custom_tabs import Block
from core.i18n import t
from core.ops import chain
from gui.pages.custom.context import TabContext


class BlockItem(QObject):
    """One block of *ctx*'s tab (made again whenever the tab's design changes)."""

    changed = Signal()

    def __init__(self, ctx: TabContext, block: Block) -> None:
        super().__init__()
        QQmlEngine.setObjectOwnership(self, QQmlEngine.ObjectOwnership.CppOwnership)
        self.ctx = ctx
        self.block = block
        self.build()

    def option(self, key: str) -> Any:
        """The block's option *key*, or its field's starting value."""
        return cf.option(self.block.kind, self.block.options, key)

    def title(self) -> str:
        own = str(self.block.options.get("label", "")).strip()
        return own or t(cf.TITLES[self.block.kind])

    # ── QML ─────────────────────────────────────────────────────────────────
    def _g_kind(self) -> str:
        return self.block.kind.value

    def _g_uid(self) -> str:
        return self.block.uid

    def _g_title(self) -> str:
        return self.title()

    def _g_kind_title(self) -> str:
        return t(cf.TITLES[self.block.kind])

    def _g_name(self) -> str:
        return self.block.name

    def _g_brief(self) -> str:
        return self.brief()

    kind = Property(str, _g_kind, constant=True)  # type: ignore[assignment]
    uid = Property(str, _g_uid, constant=True)  # type: ignore[assignment]
    heading = Property(str, _g_title, notify=changed)  # type: ignore[assignment]
    kindTitle = Property(str, _g_kind_title, constant=True)  # type: ignore[assignment]
    valueName = Property(str, _g_name, constant=True)  # type: ignore[assignment]
    summary = Property(str, _g_brief, notify=changed)  # type: ignore[assignment]

    def brief(self) -> str:
        """A few words on what the block holds (the editor shows them on its card)."""
        return (
            "{value:" + self.block.name + "}" if self.block.name else t(cf.TITLES[self.block.kind])
        )

    # ── what each kind decides ──────────────────────────────────────────────
    def build(self) -> None:
        """Make the block's parts."""

    def value(self) -> str | None:
        """The block's value as text (None for blocks that have none)."""
        return None

    def set_value(self, text: str) -> None:
        """Show *text* as the block's value again (after the tab is made anew)."""

    def step(self, _index: int) -> chain.Step | None:
        """An action block's step as typed now (None: not an action, or a tool's,
        which is captured from the tool itself)."""
        return None

    def makes(self) -> str:
        """The kind of file an action block makes ("" for other blocks)."""
        return ""

    def position(self) -> float | None:
        """Where a preview block is in the file (None for other blocks)."""
        return None

    def refresh(self) -> None:
        """The tab is shown again: catch up with settings changed meanwhile."""

    def close(self) -> None:
        """The tab is closing or being made again: stop what the block started."""


def shown(key: str) -> str:
    """Text key *key* as the Qt window shows it (no leading emoji or trailing colon)."""
    from gui.bridge import tidy

    return tidy(t(key))


def number(text: object, fallback: float) -> float:
    try:
        return float(str(text))
    except ValueError:
        return fallback


def plain(x: float) -> str:
    """A number as FFmpeg reads it: no ".0" on whole numbers."""
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def make(ctx: TabContext, block: Block) -> BlockItem:
    """The block item for *block*'s kind."""
    from gui.pages.custom.kinds import KINDS

    return KINDS[block.kind](ctx, block)
