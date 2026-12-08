"""gui/pages/custom/page.py - a custom tab: the person's own page, made of blocks.

The page shows its design (core/custom_tabs.py) block by block, top to bottom.
"Edit tab" opens the editor (Editor.qml, gui/pages/custom/editor.py): blocks are
dragged in from a palette and moved by dragging, the chosen block's settings and
the tab's own (name, icon, words, section) are set beside them.  The "⋯" menu
favourites, copies, shares, runs on a folder or deletes the tab.  Running the
actions is gui/pages/custom/run.py; a tool action opens on its own page over the
tab (gui/kit/step_mode.py), as a Builder step does.  A tab is opened by its id,
``custom:...`` (gui/registry.py).
"""

from __future__ import annotations

from typing import Any, cast

from PySide6.QtCore import Property, Signal, Slot

from core import custom_manage as manage
from core import custom_tabs as ct
from core import ui
from core.i18n import t
from core.tools import ToolId
from gui.kit.page import Page
from gui.kit.step_mode import StepStage
from gui.pages.custom.block_actions import ToolBlock
from gui.pages.custom.block_looks import LogBlock
from gui.pages.custom.block_values import SourceBlock
from gui.pages.custom.blocks import BlockItem, make
from gui.pages.custom.context import TabContext
from gui.pages.custom.editor import TabEditor
from gui.pages.custom.run import Actions


class CustomPage(Page):
    """The custom tab *tab_id* (an empty starter tab when it no longer exists)."""

    blocksChanged = Signal()
    editingChanged = Signal()
    tabChanged = Signal()

    def __init__(self, shell: object = None, tab_id: str = "") -> None:
        super().__init__(shell)
        self.design = manage.find(tab_id) or ct.starter(t("custom.new_tab"))
        self.ctx = TabContext(self, self.design)
        self.ctx.save_soon = self._save_soon
        self.stage = StepStage()
        self.actions = Actions(self.ctx, self.stage, self._steps_changed)
        self.ctx.set_up = self.actions.set_up
        self.ctx.run = self.actions.run
        self.ctx.try_out = self.actions.try_out
        self.ctx.commands = self.actions.commands
        self.ctx.cancel = self.cancel_render
        self.editor = TabEditor(self)
        self._editing = False
        self._items: list[BlockItem] = []
        self._gone: list[BlockItem] = []
        self._save_job = ""
        self.main_action = self._run
        self._build_blocks()

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_blocks(self) -> list[BlockItem]:
        return list(self._items)

    def _g_editing(self) -> bool:
        return self._editing

    def _g_name(self) -> str:
        return self.design.name

    def _g_blurb(self) -> str:
        return self.design.blurb or t("custom.subtitle")

    def _g_words(self) -> str:
        return self.design.blurb

    def _g_icon(self) -> str:
        return self.design.icon

    def _g_section(self) -> str:
        return self.design.category

    def _g_fav(self) -> bool:
        return manage.is_favourite(self.design.id)

    def _g_step(self) -> bool:
        return self.design.is_step

    def _g_own_log(self) -> bool:
        return not any(isinstance(v, LogBlock) for v in self._items)

    def _g_key(self) -> str:
        return self.design.id

    blocks = Property("QVariantList", _g_blocks, notify=blocksChanged)  # type: ignore[assignment]
    editing = Property(bool, _g_editing, notify=editingChanged)  # type: ignore[assignment]
    tabName = Property(str, _g_name, notify=tabChanged)  # type: ignore[assignment]
    blurb = Property(str, _g_blurb, notify=tabChanged)  # type: ignore[assignment]
    words = Property(str, _g_words, notify=tabChanged)  # type: ignore[assignment]
    tabIcon = Property(str, _g_icon, notify=tabChanged)  # type: ignore[assignment]
    section = Property(str, _g_section, notify=tabChanged)  # type: ignore[assignment]
    favourite = Property(bool, _g_fav, notify=tabChanged)  # type: ignore[assignment]
    isStep = Property(bool, _g_step, notify=blocksChanged)  # type: ignore[assignment]
    ownLog = Property(bool, _g_own_log, notify=blocksChanged)  # type: ignore[assignment]
    key = Property(str, _g_key, constant=True)  # type: ignore[assignment]

    # ── the blocks ──────────────────────────────────────────────────────────
    def _build_blocks(self) -> None:
        """Every block, top to bottom (again, after an edit: the files and values
        chosen stay as they were)."""
        kept = self.values_now()
        for view in self._items:
            view.close()
        self._gone = self._items  # kept a moment: QML lets their items go first
        ui.after(3000, self._gone.clear)
        self.ctx.forget_listeners()
        self.ctx.views = {}
        for block in self.design.blocks:
            view = make(self.ctx, block)
            self.ctx.views[block.uid] = view
            if kept.get(block.uid):
                view.set_value(kept[block.uid])
        self._items = list(self.ctx.views.values())
        self.blocksChanged.emit()
        self._steps_changed()
        src = self.ctx.main_source()
        if src:
            self.ctx.source_changed(src)

    def views(self) -> list[BlockItem]:
        return list(self._items)

    def values_now(self) -> dict[str, str]:
        """Every block's value now, by block (what a rebuild keeps)."""
        return {uid: v.value() or "" for uid, v in self.ctx.views.items() if v.value() is not None}

    def _steps_changed(self) -> None:
        for view in self._items:
            if isinstance(view, ToolBlock):
                view.show_step(self.actions.step(view.block.uid))

    # ── editing ─────────────────────────────────────────────────────────────
    @Slot()
    def toggleEdit(self) -> None:
        self._editing = not self._editing
        self.editingChanged.emit()

    def design_changed(self, rebuild: bool = True) -> None:
        """The blocks changed: keep the design (and show it)."""
        manage.put(self.design, quiet=True)
        if rebuild:
            self._build_blocks()

    def _save_soon(self) -> None:
        """A block's text was typed in: keep the design a moment later."""
        if self._save_job:
            ui.after_cancel(self._save_job)
        self._save_job = ui.after(800, self._save_now)

    def _save_now(self) -> None:
        self._save_job = ""
        manage.put(self.design, quiet=True)

    def retitle(self, *, save: bool = True) -> None:
        """The name, icon, words or section changed: show it, and tell the window."""
        if save:
            manage.put(self.design)
        self.tabChanged.emit()

    @Slot()
    def runOnFolder(self) -> None:
        """This tab on every file of a folder: the Batch Processor, with this tab chosen."""
        target = self.goto_tool(ToolId.BATCH_PROCESSOR)
        run_with = getattr(target, "run_with", None)
        if callable(run_with):
            run_with(self.design.id)

    # ── running ─────────────────────────────────────────────────────────────
    @Slot()
    def render(self) -> None:
        """Run (Ctrl+S): with a tool's page up, that tool is saved."""
        if self.stage.shown is not None:
            self.stage.save()
        else:
            super().render()

    def _run(self) -> None:
        self.actions.run()

    @Slot(str)
    def runOnly(self, uid: str) -> None:
        self.actions.run(uid)

    # ── what every page can do ──────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A dropped file is the tab's main file."""
        first = next((v for v in self._items if isinstance(v, SourceBlock)), None)
        if first is None:
            return False
        first.set(path)
        return True

    def on_show(self) -> None:
        """Shown again: a setting may have changed meanwhile (Python blocks turned on)."""
        for view in self._items:
            view.refresh()

    def on_hide(self) -> None:
        super().on_hide()
        for view in self._items:
            view.close()

    def on_app_closing(self) -> None:
        for view in self._items:
            view.close()
        self.actions.close()

    # ── as a Builder step (gui/kit/step_mode.py) ────────────────────────────
    def step_state(self) -> dict[str, object]:
        return {"values": self.values_now()}

    def set_step_state(self, state: dict[str, Any]) -> None:
        values: Any = state.get("values")
        if not isinstance(values, dict):
            return
        for uid, text in cast("dict[object, object]", values).items():
            view = self.ctx.views.get(str(uid))
            if view is not None:
                view.set_value(str(text))
