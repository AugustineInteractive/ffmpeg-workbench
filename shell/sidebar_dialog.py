"""
shell/sidebar_dialog.py - "Customise sidebar…": the whole sidebar in one window.

Every section and the tools in it, as the sidebar shows them, with the
favourites at the top, the pinned tools, and the hidden tools at the bottom.
Pick one and change it with the buttons beside the list: move it up or down,
rename it, move a tool to another section, star it, hide it or show it again,
make or delete a section of your own, or put the whole sidebar back as it
was.  Every change is saved and shown in the sidebar at once.
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from functools import partial
from tkinter import ttk

from core import sidebar_layout as sl
from core.i18n import t
from core.scaling import px
from core.sidebar_layout import FAVOURITES, PINNED, Arranged, Layout
from core.skins import UI_FONT, Skin
from core.tools import Key
from shell import sidebar_edits as edits
from shell import sidebar_menus
from tabs.kit.tktyped import linked_scrollbar

#: the node that holds the hidden tools
HIDDEN = "HIDDEN"


@dataclass(frozen=True, slots=True)
class Node:
    """A line of the list: a section (*key* "") or a tool in one."""

    section: str
    key: str = ""

    @property
    def is_tool(self) -> bool:
        return bool(self.key)


class CustomiseSidebar(tk.Toplevel):
    def __init__(self, master: tk.Misc, skin: Skin) -> None:
        super().__init__(master)
        self.skin = skin
        self.title(t("sidebar.customise_title"))
        self.transient(master.winfo_toplevel())
        self._nodes: dict[str, Node] = {}
        self._closed: set[str] = set()  # sections folded up in the list
        body = tk.Frame(self, padx=px(14), pady=px(12))
        body.pack(fill="both", expand=True)
        tk.Label(
            body, text=t("sidebar.customise_hint"), justify="left", anchor="w", wraplength=px(520)
        ).pack(fill="x", pady=px(0, 8))
        row = tk.Frame(body)
        row.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(row, show="tree", selectmode="browse", height=22)
        self.tree.column("#0", width=px(330))
        self.tree.tag_configure("section", font=(UI_FONT, 9, "bold"))
        bar = linked_scrollbar(row, self.tree)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_buttons())
        self.tree.bind("<<TreeviewOpen>>", lambda _e: self._folded(False))
        self.tree.bind("<<TreeviewClose>>", lambda _e: self._folded(True))
        self.tree.bind("<F2>", lambda _e: self.rename())
        self.tree.bind("<Delete>", lambda _e: self.hide_or_show())
        self.tree.bind("<Alt-Up>", lambda _e: self.move(-1))
        self.tree.bind("<Alt-Down>", lambda _e: self.move(1))
        self.buttons = self._build_buttons(row)
        tk.Button(body, text=t("sidebar.close"), command=self.destroy, width=12).pack(
            anchor="e", pady=px(10, 0)
        )
        sl.on_change(self._changed)
        self.bind("<Destroy>", self._gone, add=True)
        self.fill()
        self.tree.focus_set()

    def _build_buttons(self, row: tk.Frame) -> dict[str, tk.Button | tk.Menubutton]:
        side = tk.Frame(row)
        side.pack(side="left", fill="y", padx=px(10, 0))
        out: dict[str, tk.Button | tk.Menubutton] = {}
        for name, key, command in (
            ("up", "sidebar.move_up", partial(self.move, -1)),
            ("down", "sidebar.move_down", partial(self.move, 1)),
            ("rename", "sidebar.rename", self.rename),
            ("star", "sidebar.favourite", self.star),
            ("hide", "sidebar.hide", self.hide_or_show),
            ("new", "sidebar.new_section", self.new_section),
            ("delete", "sidebar.delete_section", self.delete_section),
        ):
            out[name] = tk.Button(side, text=t(key), command=command, width=22, anchor="w")
            out[name].pack(fill="x", pady=px(2))
            if name == "rename":
                out["move"] = self._move_button(side)
        tk.Frame(side, height=px(14)).pack()
        out["reset"] = tk.Button(side, text=t("sidebar.reset"), command=self.reset, anchor="w")
        out["reset"].pack(fill="x", pady=px(2))
        return out

    def _move_button(self, side: tk.Frame) -> tk.Menubutton:
        button = tk.Menubutton(
            side, text=f"{t('sidebar.move_to')}  ▾", relief="raised", anchor="w", width=22
        )
        menu = sidebar_menus.popup(button, self.skin)
        button.configure(menu=menu)
        button.bind("<Button-1>", lambda _e: self._fill_move_menu(menu), add=True)
        button.pack(fill="x", pady=px(2))
        return button

    # ── The list ──────────────────────────────────────────────────────────────
    def fill(self, select: Node | None = None) -> None:
        """List the sidebar as it is now (and pick *select*, or what was picked)."""
        select = select or self.chosen()
        layout = sl.load()
        now = edits.arranged(layout)
        self.tree.delete(*self.tree.get_children())
        self._nodes.clear()
        if now.favourites:
            self._add_section(FAVOURITES, now.favourites, layout)
        self._add_section(PINNED, now.pinned, layout)
        for section in now.sections:
            self._add_section(section.id, section.keys, layout)
        self._add_section(HIDDEN, now.hidden, layout)
        found = next((i for i, n in self._nodes.items() if n == select), None)
        if found is None and select is not None and select.is_tool:  # moved: wherever it is now
            found = next((i for i, n in self._nodes.items() if n.key == select.key), None)
        if found is not None:
            self.tree.selection_set(found)
            self.tree.see(found)
        self._update_buttons()

    def _add_section(self, section_id: str, keys: tuple[str, ...], layout: Layout) -> None:
        if section_id == HIDDEN:
            text = t("sidebar.hidden_count", count=len(keys))
        else:
            text = edits.heading(section_id, layout)
            text = f"★  {text}" if section_id == FAVOURITES else text
        parent = self.tree.insert(
            "", "end", text=text, open=section_id not in self._closed, tags=("section",)
        )
        self._nodes[parent] = Node(section_id)
        favourites = set(sl.favourites())
        for value in keys:
            key = edits.key_of(value)
            name = edits.tool_name(key, layout)
            own = edits.own_name(key)
            text = name if name == own else f"{name}   ({own})"
            if value in favourites and section_id != FAVOURITES:
                text = f"{text}  ★"
            node = self.tree.insert(parent, "end", text=text)
            self._nodes[node] = Node(section_id, value)

    def _folded(self, closed: bool) -> None:
        node = self._nodes.get(self.tree.focus())
        if node is not None and not node.is_tool:
            (self._closed.add if closed else self._closed.discard)(node.section)

    def chosen(self) -> Node | None:
        picked = self.tree.selection()
        return self._nodes.get(picked[0]) if picked else None

    def select(self, node: Node) -> None:
        """Pick *node*'s line (for the keyboard and tests)."""
        self.fill(node)

    def _gone(self, event: tk.Event[tk.Misc]) -> None:
        if event.widget is self:
            sl.off_change(self._changed)

    def _changed(self) -> None:
        """The layout changed (here, in the sidebar or on Home): list it again."""
        try:
            if self.winfo_exists():
                self.fill()
        except tk.TclError:  # the window is gone
            return

    # ── Which buttons apply ───────────────────────────────────────────────────
    def _update_buttons(self) -> None:
        node = self.chosen()
        for name, on in _applies(node).items():
            self.buttons[name].configure(state="normal" if on else "disabled")
        if node is not None and node.is_tool:
            starred = sl.is_favourite(node.key)
            self.buttons["star"].configure(
                text=t("sidebar.unfavourite") if starred else t("sidebar.favourite")
            )
            self.buttons["hide"].configure(
                text=t("sidebar.show_again_short") if node.section == HIDDEN else t("sidebar.hide")
            )

    @staticmethod
    def _key(node: Node | None) -> Key:
        return edits.key_of(node.key) if node is not None else ""

    # ── Changes ───────────────────────────────────────────────────────────────
    def move(self, step: int) -> None:
        node = self.chosen()
        if node is None or node.section in (PINNED, HIDDEN):
            return
        if node.is_tool:
            edits.shift_tool(self._key(node), node.section, step)
        elif node.section != FAVOURITES:
            edits.shift_section(node.section, step)

    def rename(self) -> None:
        node = self.chosen()
        if node is None or not _applies(node)["rename"]:
            return
        if node.is_tool:
            edits.rename_tool(self, self._key(node))
        else:
            edits.rename_section(self, node.section)

    def star(self) -> None:
        node = self.chosen()
        if node is not None and node.is_tool:
            edits.toggle_favourite(self._key(node))

    def hide_or_show(self) -> None:
        node = self.chosen()
        if node is None or not node.is_tool:
            return
        if node.section == HIDDEN:
            edits.show(self._key(node))
        else:
            edits.hide(self._key(node))

    def move_to(self, section_id: str) -> None:
        node = self.chosen()
        if node is not None and node.is_tool and edits.can_move(self._key(node)):
            edits.move_tool(self._key(node), section_id)

    def _fill_move_menu(self, menu: tk.Menu) -> None:
        menu.delete(0, "end")
        node = self.chosen()
        if node is None or not node.is_tool:
            return
        layout = sl.load()
        now: Arranged = edits.arranged(layout)
        here = now.section_of(node.key)
        for section_id in now.order:
            name = edits.section_name(section_id, layout)
            menu.add_command(
                label=f"✓  {name}" if section_id == here else f"     {name}",
                command=partial(self.move_to, section_id),
            )
        menu.add_separator()
        menu.add_command(label=t("sidebar.new_section"), command=self._new_section_for_tool)

    def _new_section_for_tool(self) -> None:
        node = self.chosen()
        if node is not None and node.is_tool:
            edits.new_section(self, self._key(node))

    def new_section(self) -> None:
        section_id = edits.new_section(self)
        if section_id:
            self.fill(Node(section_id))

    def delete_section(self) -> None:
        node = self.chosen()
        if node is not None and not node.is_tool:
            edits.delete_section(self, node.section)

    def reset(self) -> None:
        edits.reset(self)


def _applies(node: Node | None) -> dict[str, bool]:
    """Which buttons do something for *node* (a tool, a section, or nothing)."""
    if node is None:
        return dict.fromkeys(("up", "down", "rename", "move", "star", "hide", "delete"), False)
    tool, section = node.is_tool, node.section
    hidden, pinned = section == HIDDEN, section == PINNED
    shifts = not hidden and not pinned and (tool or section != FAVOURITES)
    return {
        "up": shifts,
        "down": shifts,
        "rename": tool or not (hidden or pinned),
        "move": tool and not hidden and edits.can_move(edits.key_of(node.key)),
        "star": tool,
        "hide": tool,
        "delete": not tool and section in sl.load().own_sections,
    }
