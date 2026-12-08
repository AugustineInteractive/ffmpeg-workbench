"""Custom tabs: designing a tab (the Python half of Editor.qml) - blocks dragged in
from the palette at a place, dragged to another place, copied, removed; the chosen
block's settings (made from core/custom_fields.py); and the tab's own: its name,
icon, words, section, favourite, a copy, sharing and deleting."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import custom_fields as cf
from core import custom_manage as manage
from core import custom_tabs as ct
from core import sidebar_layout
from core.i18n import t
from gui.kit import dialogs
from gui.pages.custom.blocks import shown
from gui.tools import section_title

if TYPE_CHECKING:
    from gui.pages.custom.page import CustomPage

#: each kind of block's icon (Lucide)
ICONS: dict[ct.BlockKind, str] = {
    ct.BlockKind.SOURCE: "file-input",
    ct.BlockKind.OUTPUT: "file-output",
    ct.BlockKind.TIME_RANGE: "clock",
    ct.BlockKind.SLIDER: "sliders-horizontal",
    ct.BlockKind.NUMBER: "hash",
    ct.BlockKind.CHOICE: "list",
    ct.BlockKind.TEXT: "type",
    ct.BlockKind.CHECK: "square-check",
    ct.BlockKind.FILE: "paperclip",
    ct.BlockKind.TOOL: "wrench",
    ct.BlockKind.COMMAND: "terminal",
    ct.BlockKind.PYTHON: "code",
    ct.BlockKind.PREVIEW: "eye",
    ct.BlockKind.BUTTONS: "mouse-pointer-click",
    ct.BlockKind.NOTE: "sticky-note",
    ct.BlockKind.LOG: "scroll-text",
}


class TabEditor(QObject):
    """What the editor does to *page*'s design."""

    page_part = True
    selectedChanged = Signal()

    def __init__(self, page: CustomPage) -> None:
        super().__init__()
        self._page = page
        self._selected = ""

    @property
    def design(self) -> ct.TabDesign:
        return self._page.design

    # ── the palette and the canvas ──────────────────────────────────────────
    def _g_palette(self) -> list[dict[str, Any]]:
        return [
            {
                "heading": t(heading),
                "items": [
                    {"kind": k.value, "title": t(cf.TITLES[k]), "icon": ICONS[k]} for k in kinds
                ],
            }
            for heading, kinds in cf.PALETTE
        ]

    def _g_selected(self) -> str:
        return self._selected

    def _g_sections(self) -> list[dict[str, str]]:
        layout = sidebar_layout.load()
        return [{"value": s, "text": section_title(s, layout)} for s in cf.SECTIONS]

    palette = Property("QVariantList", _g_palette, constant=True)  # type: ignore[assignment]
    selected = Property(str, _g_selected, notify=selectedChanged)  # type: ignore[assignment]
    sections = Property("QVariantList", _g_sections, constant=True)  # type: ignore[assignment]

    @Slot(str, result=str)
    def icon(self, kind: str) -> str:
        return ICONS.get(ct.BlockKind(kind), "box") if kind else ""

    @Slot(str)
    def select(self, uid: str) -> None:
        self._selected = uid
        self.selectedChanged.emit()

    # ── changing the blocks ────────────────────────────────────────────────
    def _changed(self) -> None:
        self._page.design_changed()

    def _index(self, uid: str) -> int:
        return next((i for i, b in enumerate(self.design.blocks) if b.uid == uid), -1)

    @Slot(str, int, result=str)
    def add(self, kind: str, index: int = -1, options: dict[str, Any] | None = None) -> str:
        """A new *kind* block at *index* (-1: the end), chosen; its uid."""
        block_kind = ct.BlockKind(kind)
        block = ct.Block(block_kind, options={**cf.defaults(block_kind), **(options or {})})
        blocks = self.design.blocks
        blocks.insert(index if 0 <= index <= len(blocks) else len(blocks), block)
        self._changed()
        self.select(block.uid)
        return block.uid

    @Slot(str, int)
    def move(self, uid: str, index: int) -> None:
        """Block *uid* to place *index* (counted as the list is before the move)."""
        blocks = self.design.blocks
        i = self._index(uid)
        if i < 0:
            return
        index = max(0, min(index, len(blocks)))
        if index in (i, i + 1):
            return
        block = blocks.pop(i)
        blocks.insert(index - 1 if index > i else index, block)
        self._changed()

    @Slot(str, int)
    def nudge(self, uid: str, by: int) -> None:
        """Up (-1) or down (+1) one place."""
        i = self._index(uid)
        if i >= 0:
            self.move(uid, i + by + (1 if by > 0 else 0))

    @Slot(str)
    def remove(self, uid: str) -> None:
        self.design.blocks = [b for b in self.design.blocks if b.uid != uid]
        self._page.actions.forget(uid)
        if self._selected == uid:
            self.select("")
        self._changed()

    @Slot(str)
    def copy(self, uid: str) -> None:
        block = self.design.block(uid)
        if block is None:
            return
        twin = ct.Block(block.kind, options=dict(block.options))
        self.design.blocks.insert(self.design.blocks.index(block) + 1, twin)
        self._changed()
        self.select(twin.uid)

    # ── a block's settings ──────────────────────────────────────────────────
    @Slot(str, result="QVariantList")
    def fields(self, uid: str) -> list[dict[str, Any]]:
        """Block *uid*'s settings, for the inspector."""
        block = self.design.block(uid)
        if block is None:
            return []
        return [_field(f, block, self.design) for f in cf.FIELDS[block.kind]]

    @Slot(str, str, "QVariant")
    def setOption(self, uid: str, key: str, value: Any) -> None:
        block = self.design.block(uid)
        f = cf.field(block.kind, key) if block is not None else None
        if block is None or f is None:
            return
        new = cf.typed(f, value)
        if block.options.get(key, f.default) == new:
            return
        block.options[key] = new
        self._changed()

    # ── the tab itself ──────────────────────────────────────────────────────
    @Slot(str)
    def rename(self, name: str) -> None:
        if name.strip() and name.strip() != self.design.name:
            tab_id = self.design.id
            sidebar_layout.change(lambda layout: sidebar_layout.rename_tool(layout, tab_id, ""))
            self.design.name = name.strip()
            self._page.retitle()

    @Slot(str)
    def setIcon(self, icon: str) -> None:
        if icon.strip() and icon.strip()[:4] != self.design.icon:
            self.design.icon = icon.strip()[:4]
            self._page.retitle()

    @Slot(str)
    def setWords(self, words: str) -> None:
        if words.strip() != self.design.blurb:
            self.design.blurb = words.strip()
            self._page.retitle()

    @Slot(str)
    def moveTo(self, section: str) -> None:
        """Into *section*, wherever the sidebar had put it."""
        if section not in cf.SECTIONS or section == self.design.category:
            return
        tab_id = self.design.id
        sidebar_layout.change(lambda layout: sidebar_layout.forget_place(layout, tab_id))
        self.design.category = section
        self._page.retitle()

    @Slot()
    def toggleFavourite(self) -> None:
        manage.set_favourite(self.design.id, not manage.is_favourite(self.design.id))
        self._page.retitle(save=False)

    @Slot()
    def duplicate(self) -> None:
        copy = ct.duplicate(self.design, t("custom.copy_name", name=self.design.name))
        manage.put(copy)
        self._page.goto_tool(copy.id)

    @Slot()
    def exportTab(self) -> None:
        path = dialogs.ask_save(
            f"{self.design.name}.ffwtab", kind="custom_tab", defaultextension=".ffwtab"
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(ct.export_text(self.design))
        self._page.log_line(t("custom.exported", path=path))

    @Slot()
    def importTab(self) -> None:
        path = dialogs.ask_open("custom_tab")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                design = ct.import_text(fh.read())
        except (OSError, ValueError) as exc:
            dialogs.showerror(t("custom.title"), t("custom.import_failed", error=str(exc)))
            return
        manage.put(design)
        self._page.goto_tool(design.id)

    @Slot()
    def delete(self) -> None:
        if dialogs.askyesno(t("custom.title"), t("custom.delete_ask", name=self.design.name)):
            manage.remove(self.design.id)


def _field(f: cf.Field, block: ct.Block, design: ct.TabDesign) -> dict[str, Any]:
    value = block.options.get(f.key, f.default)
    return {
        "key": f.key,
        "label": shown(f.label),
        "kind": f.kind,
        "value": list(value) if f.kind == "buttons" else value,
        "hint": t(f.hint) if f.hint else "",
        "choices": _choices(f, design),
    }


def _choices(f: cf.Field, design: ct.TabDesign) -> list[dict[str, str]]:
    if f.kind == "choice":
        return [{"value": k, "text": t(label)} for k, label in f.choices]
    if f.kind == "ext":
        return [{"value": e, "text": e} for e in cf.EXTS]
    if f.kind == "tool":
        from gui.pages.custom.block_actions import tool_choices

        return [{"value": k, "text": name} for k, name in tool_choices() if k != design.id]
    if f.kind == "action":
        return [{"value": "", "text": "-"}] + [
            {
                "value": b.uid,
                "text": f"{i + 1}. {t(cf.TITLES[b.kind])} {b.options.get('label', '')}".strip(),
            }
            for i, b in enumerate(design.actions())
        ]
    if f.kind == "buttons":
        return [{"value": b.value, "text": shown(key)} for b, key in cf.BUTTONS]
    return []
