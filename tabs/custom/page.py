"""
tabs/custom/page.py - a custom tab: the person's own page, made of blocks.

The page shows its design (core/custom_tabs.py) block by block, top to
bottom.  "✏ Edit tab" shows each block's own bar - its settings, moving it up
or down, a copy, removing it - and "＋ Add a block" under the last one; the
"⋯" menu renames the tab, changes its icon, moves it to another section,
favourites, copies, shares or deletes it.  The blocks are tabs/custom/blocks/;
running the actions is tabs/custom/run.py.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog
from typing import Any, cast

from core import custom_manage as manage
from core import custom_tabs as ct
from core import sidebar_layout
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, BaseTab, make_console_block
from tabs.custom.blocks import MENU, VIEWS, BlockView, Doing
from tabs.custom.blocks.actions import ToolView
from tabs.custom.context import TabContext
from tabs.custom.editor import BlockSettings, TabMenu
from tabs.custom.run import Actions
from tabs.widgets import scroll_body


class CustomTab(BaseTab):
    """The custom tab *tab_id* (an empty starter tab when it no longer exists)."""

    def __init__(self, parent: tk.Misc, tab_id: str) -> None:
        super().__init__(parent)
        self.design = manage.find(tab_id) or ct.starter(t("custom.new_tab"))
        self.ctx = TabContext(self, self.design)
        self.ctx.save_soon = self._save_soon
        self.actions = Actions(self.ctx, self._steps_changed)
        self.ctx.set_up = self.actions.set_up
        self.ctx.doing = Doing(
            run=self.actions.run,
            try_out=self.actions.try_out,
            commands=self.actions.commands,
            cancel=self.cancel_render,
        )
        self.editing = False
        self._save_job: str | None = None
        self._navigate: Callable[[str], object] = lambda _key: None
        self._build_ui()

    # ── building ─────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        d = self.design
        self.header = self.make_header(self, d.name, d.blurb or t("custom.subtitle"), icon=d.icon)
        self.bar = bar = tk.Frame(self)
        bar.pack(fill="x", padx=px(20), pady=px(0, 4))
        self.btn_render = self.make_render_btn(
            bar, t("custom.button.run"), lambda: self.actions.run(), width=16
        )
        self.btn_render.pack(side="left")
        self.edit_btn = tk.Button(
            bar, text=t("custom.edit"), relief="flat", cursor="hand2", command=self.toggle_edit
        )
        self.edit_btn.pack(side="left", padx=px(10, 0))
        self.menu = TabMenu(self, bar)
        self.body = scroll_body(self)
        self.blocks = tk.Frame(self.body)
        self.blocks.pack(fill="both", expand=True, padx=px(20))
        self.adder = tk.Frame(self.body)
        self.own_log = tk.Frame(self)  # the page's own log, when no block is a log
        self._build_blocks()

    def _build_blocks(self) -> None:
        """Every block, top to bottom (again, after an edit: the files and values
        chosen stay as they were)."""
        kept = self.values_now()
        for view in self.ctx.views.values():
            view.close()
        for child in self.blocks.winfo_children():
            child.destroy()
        self.ctx.views.clear()
        self.ctx.console = None
        for block in self.design.blocks:
            holder = tk.Frame(self.blocks)
            holder.pack(fill="x", pady=px(4))
            if self.editing:
                self._edit_bar(holder, block)
            view = VIEWS[block.kind](self.ctx, block, holder)
            view.frame.pack(fill="x")
            self.ctx.views[block.uid] = view
            if kept.get(block.uid):
                view.set_value(kept[block.uid])
        self._build_own_log()
        self._build_adder()
        self._steps_changed()
        src = self.ctx.main_source()
        if src:
            self.ctx.source_changed(src)

    def _build_own_log(self) -> None:
        for child in self.own_log.winfo_children():
            child.destroy()
        if self.ctx.console is None:
            self.own_log.pack(fill="x", side="bottom")
            self.ctx.console = make_console_block(self.own_log, height=4)
        else:
            self.own_log.pack_forget()
        self.console = self.ctx.console

    def _edit_bar(self, holder: tk.Frame, block: ct.Block) -> None:
        bar = tk.Frame(holder, bg=CLR["panel"])
        bar.pack(fill="x")
        tk.Label(
            bar,
            text=t(VIEWS[block.kind].TITLE),
            bg=CLR["panel"],
            fg=CLR["fgdim"],
            font=(UI_FONT, 8, "bold"),
        ).pack(side="left", padx=px(6))
        for text, then in (
            ("✕", lambda: self.remove_block(block.uid)),
            ("⧉", lambda: self.copy_block(block.uid)),
            ("↓", lambda: self.move_block(block.uid, 1)),
            ("↑", lambda: self.move_block(block.uid, -1)),
            (t("custom.block_settings"), lambda: self.block_settings(block.uid)),
        ):
            tk.Button(
                bar, text=text, relief="flat", cursor="hand2", bg=CLR["panel"], command=then
            ).pack(side="right", padx=px(2))

    def _build_adder(self) -> None:
        for child in self.adder.winfo_children():
            child.destroy()
        if not self.editing:
            self.adder.pack_forget()
            return
        self.adder.pack(fill="x", padx=px(20), pady=px(8, 16))
        add = tk.Menubutton(
            self.adder,
            text=t("custom.add_block"),
            relief="raised",
            cursor="hand2",
            font=(UI_FONT, 10, "bold"),
        )
        menu = tk.Menu(add, tearoff=False)
        for heading, kinds in MENU:
            menu.add_command(label=t(heading), state="disabled")
            for kind in kinds:
                menu.add_command(
                    label="    " + t(VIEWS[kind].TITLE), command=lambda k=kind: self.add_block(k)
                )
        add.configure(menu=menu)
        add.pack(side="left")
        tk.Label(self.adder, text=t("custom.edit_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8)).pack(
            side="left", padx=px(10)
        )

    # ── editing ──────────────────────────────────────────────────────
    def toggle_edit(self) -> None:
        self.editing = not self.editing
        self.edit_btn.config(text=t("custom.done_editing") if self.editing else t("custom.edit"))
        self._build_blocks()

    def _changed(self, rebuild: bool = True) -> None:
        manage.put(self.design, quiet=True)
        if rebuild:
            self._build_blocks()

    def add_block(self, kind: ct.BlockKind, options: dict[str, Any] | None = None) -> ct.Block:
        defaults = {f.key: f.default for f in VIEWS[kind].FIELDS if f.default not in ("", None)}
        block = ct.Block(kind, options={**defaults, **(options or {})})
        self.design.blocks.append(block)
        self._changed()
        return block

    def remove_block(self, uid: str) -> None:
        self.design.blocks = [b for b in self.design.blocks if b.uid != uid]
        self.actions.forget(uid)
        self._changed()

    def copy_block(self, uid: str) -> None:
        block = self.design.block(uid)
        if block is None:
            return
        twin = ct.Block(block.kind, options=dict(block.options))
        self.design.blocks.insert(self.design.blocks.index(block) + 1, twin)
        self._changed()

    def move_block(self, uid: str, by: int) -> None:
        blocks = self.design.blocks
        i = next((k for k, b in enumerate(blocks) if b.uid == uid), -1)
        j = i + by
        if i < 0 or not 0 <= j < len(blocks):
            return
        blocks[i], blocks[j] = blocks[j], blocks[i]
        self._changed()

    def block_settings(self, uid: str) -> None:
        block = self.design.block(uid)
        if block is not None:
            BlockSettings(self, block, VIEWS[block.kind], self.design, lambda: self._changed())

    def _save_soon(self) -> None:
        """A block's text was typed in: keep the design a moment later."""
        if self._save_job is not None:
            self.after_cancel(self._save_job)
        self._save_job = self.after(800, lambda: self._changed(rebuild=False))

    # ── the tab itself ───────────────────────────────────────────────
    def retitle(self) -> None:
        """The name, icon or section changed: show it, and tell the window."""
        manage.put(self.design)
        _box(self.header).destroy()  # make_header gives its text column
        d = self.design
        self.header = self.make_header(self, d.name, d.blurb or t("custom.subtitle"), icon=d.icon)
        _box(self.header).pack(fill="x", before=self.bar)

    def ask_delete(self) -> bool:
        if not messagebox.askyesno(
            t("custom.title"), t("custom.delete_ask", name=self.design.name), parent=self
        ):
            return False
        manage.remove(self.design.id)
        return True

    def run_on_folder(self) -> None:
        """This tab on every file of a folder: the Batch Processor, with this tab chosen."""
        from core.tools import ToolId
        from tabs.kit.contracts import RunsOnFiles

        target = self.goto_tool(ToolId.BATCH_PROCESSOR)
        if isinstance(target, RunsOnFiles):
            target.run_with(self.design.id)

    def rename(self) -> None:
        name = simpledialog.askstring(
            t("custom.title"), t("custom.rename_ask"), initialvalue=self.design.name, parent=self
        )
        if name and name.strip():
            tab_id = self.design.id
            sidebar_layout.change(lambda layout: sidebar_layout.rename_tool(layout, tab_id, ""))
            self.design.name = name.strip()
            self.retitle()

    def _steps_changed(self) -> None:
        for view in self.ctx.views.values():
            if isinstance(view, ToolView):
                view.show_step(self.actions.step(view.block.uid))

    def set_navigator(self, navigate: Callable[[str], object]) -> None:
        self._navigate = navigate

    def open_tab(self, tab_id: str) -> None:
        """Show another custom tab (Home when *tab_id* is "")."""
        self._navigate(tab_id or "home")

    # ── what every page can do ───────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A dropped file is the tab's main file."""
        from tabs.custom.blocks.inputs import SourceView

        first = next((v for v in self.ctx.views.values() if isinstance(v, SourceView)), None)
        if first is None:
            return False
        first.set(path)
        return True

    def on_app_closing(self) -> None:
        for view in self.ctx.views.values():
            view.close()
        self.actions.close()

    def destroy(self) -> None:
        """The tab was deleted or built anew: its tools' step windows go too."""
        self.on_app_closing()
        super().destroy()

    def views(self) -> list[BlockView]:
        return list(self.ctx.views.values())

    def values_now(self) -> dict[str, str]:
        """Every block's value now, by block (what a rebuild keeps)."""
        return {uid: v.value() or "" for uid, v in self.ctx.views.items() if v.value() is not None}

    def on_show(self) -> None:
        """Shown again: a setting may have changed meanwhile (Python blocks turned on)."""
        for view in self.ctx.views.values():
            view.refresh()

    # ── as a Builder step (tabs/builder/step_mode.py) ─────────────────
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


def _box(column: tk.Frame) -> tk.Frame:
    """The header's own frame, from the text column make_header returns."""
    box = column.master.master
    assert isinstance(box, tk.Frame)
    return box
