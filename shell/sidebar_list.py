"""
shell/sidebar_list.py - the sections of the sidebar and the tools in them.

Built from the person's layout (shell/sidebar_edits.py): the favourites at the
top, then every section in their order with its tools in their order and
names, and - only while searching - the hidden tools that match, each with a
"Show" button.  Below the sections, "Hidden tabs (n)" and "Customise
sidebar…".  Searching shows the matching rows; clearing the search puts every
row back in its place.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from core.i18n import t
from core.scaling import px
from core.sidebar_layout import FAVOURITES, Arranged, Layout
from core.skins import UI_FONT, Skin
from core.tools import Key
from shell import sidebar_edits as edits

#: the section that shows the hidden tools a search finds
HIDDEN_FOUND = "HIDDEN_FOUND"

Font = tuple[str, int] | tuple[str, int, str]


@dataclass(slots=True)
class Row:
    text: str  # what the search looks in
    frame: tk.Frame


@dataclass(slots=True)
class ListSection:
    header: tk.Frame
    items: tk.Frame
    arrow: tk.Label
    rows: list[Row] = field(default_factory=list[Row])
    expanded: bool = True


@dataclass(slots=True)
class Look:
    """A tool's button and how it looks when it isn't the tool on show."""

    button: tk.Button
    mark: tk.Frame
    role: str  # its text's colour: the skin's colour of that name, or grey
    font: Font

    def fg(self, skin: Skin) -> str:
        return skin.get(self.role, "#6A6A6A")


@dataclass(frozen=True, slots=True)
class ListActions:
    """What clicks in the list do (given by the sidebar)."""

    pick: Callable[[Key], object]
    tool_menu: Callable[[tk.Event[tk.Misc], Key, str], object]
    section_menu: Callable[[tk.Event[tk.Misc], str], object]
    hidden_menu: Callable[[tk.Event[tk.Misc]], object]
    customise: Callable[[], object]
    new_tab: Callable[[], object]
    toggle: Callable[[str], object]


class ButtonSet:
    """Every tool button (a tool can have two: in its section and in the
    favourites), so the tool on show is lit wherever it is."""

    def __init__(self) -> None:
        self.main: dict[Key, tk.Button] = {}  # the button in the tool's own place
        self.marks: dict[Key, tk.Frame] = {}
        self.looks: dict[Key, list[Look]] = {}

    def add(self, key: Key, look: Look, *, main: bool = True) -> None:
        self.looks.setdefault(key, []).append(look)
        if main:
            self.main[key] = look.button
            self.marks[key] = look.mark

    def drop(self, keep: set[Key]) -> None:
        """Forget every button but those of *keep* (the list is built again)."""
        for registry in (self.main, self.marks, self.looks):
            for key in [k for k in registry if k not in keep]:
                del registry[key]

    def light(self, key: Key | None, skin: Skin, on: bool) -> None:
        for look in self.looks.get(key, []) if key is not None else []:
            look.button.config(
                bg=skin["sb_active"] if on else skin["sb_bg"],
                fg=skin["accent"] if on else look.fg(skin),
                font=(UI_FONT, 9, "bold") if on else look.font,
            )
            look.mark.config(bg=skin["accent"] if on else skin["sb_bg"])


def make_button(
    row: tk.Frame,
    skin: Skin,
    text: str,
    *,
    font: Font,
    role: str,
    pady: int,
    command: Callable[[], object],
) -> Look:
    """A tool's button in *row*, with the bar that marks it when it is on show."""
    bg = skin["sb_bg"]
    mark = tk.Frame(row, bg=bg, width=px(3))
    mark.pack(side="left", fill="y")
    mark.pack_propagate(False)
    look = Look(tk.Button(row), mark, role, font)
    btn = look.button
    btn.configure(
        text=text,
        font=font,
        bg=bg,
        fg=look.fg(skin),
        relief="flat",
        anchor="w",
        cursor="hand2",
        activebackground=skin["sb_hover"],
        activeforeground="#FFFFFF",
        command=command,
        bd=0,
        padx=0,
        pady=pady,
    )
    btn.pack(side="left", fill="x", expand=True)
    return look


class ToolList:
    """The sections inside *inner* (the sidebar's scrolling frame)."""

    def __init__(
        self, inner: tk.Frame, skin: Skin, buttons: ButtonSet, actions: ListActions
    ) -> None:
        self.inner = inner
        self.skin = skin
        self.buttons = buttons
        self.actions = actions
        self.sections: dict[str, ListSection] = {}
        self.order: list[str] = []
        self._end: list[tk.Widget] = []  # under the sections
        self.active: Callable[[], Key | None] = lambda: None

    @property
    def rows(self) -> list[Row]:
        """The tools in the sections (not the favourites' copies, nor hidden ones)."""
        return [
            r
            for sid in self.order
            if sid not in (FAVOURITES, HIDDEN_FOUND)
            for r in self.sections[sid].rows
        ]

    # ── Building ──────────────────────────────────────────────────────────────
    def fill(self, now: Arranged, layout: Layout) -> None:
        for child in self.inner.winfo_children():
            child.destroy()
        expanded = {sid: s.expanded for sid, s in self.sections.items()}
        self.sections.clear()
        self.order = []
        if now.favourites:
            self._section(FAVOURITES, now.favourites, layout)
        for section in now.sections:
            if section.keys or section.own or section.id == "CUSTOM":
                self._section(section.id, section.keys, layout, own=section.own)
        if now.hidden:
            self._section(HIDDEN_FOUND, now.hidden, layout)
        for sid, section in self.sections.items():
            section.expanded = expanded.get(sid, True)
        self._end = self._build_end(len(now.hidden))

    def _section(
        self, section_id: str, keys: tuple[str, ...], layout: Layout, *, own: bool = False
    ) -> None:
        skin, bg = self.skin, self.skin["sb_bg"]
        header = tk.Frame(self.inner, bg=bg, cursor="hand2")
        arrow = tk.Label(header, text="▾", bg=bg, fg="#484848", font=(UI_FONT, 7), cursor="hand2")
        arrow.pack(side="left", padx=px(14, 0), pady=px(2))
        title = tk.Label(
            header,
            text=self._heading(section_id, layout),
            font=(UI_FONT, 7, "bold"),
            bg=bg,
            fg=skin["accent"] if section_id == FAVOURITES else skin["sb_cat"],
            anchor="w",
            cursor="hand2",
        )
        title.pack(side="left", padx=px(5, 4), pady=px(2), fill="x", expand=True)
        tk.Label(
            header,
            text=str(len(keys)),
            bg=skin.get("input_bg", "#1E1E1E"),
            fg="#4A4A4A",
            font=(UI_FONT, 7),
            padx=px(5),
            pady=px(1),
        ).pack(side="right", padx=px(0, 12), pady=px(4))
        section = self.sections[section_id] = ListSection(
            header, tk.Frame(self.inner, bg=bg), arrow
        )
        self.order.append(section_id)
        for w in (header, title, arrow):
            w.bind("<Button-1>", lambda _e, s=section_id: self.actions.toggle(s))
            if section_id != HIDDEN_FOUND:
                w.bind("<Button-3>", lambda e, s=section_id: self.actions.section_menu(e, s))
        for key in keys:
            self._tool_row(section, section_id, edits.key_of(key), layout)
        if not keys and own:
            _note(section.items, skin, t("sidebar.empty_section"))
        if section_id == "CUSTOM":
            _new_button(section.items, skin, self.actions.new_tab)

    def _heading(self, section_id: str, layout: Layout) -> str:
        if section_id == HIDDEN_FOUND:
            return t("sidebar.hidden_found")
        text = edits.heading(section_id, layout)
        return f"★  {text}" if section_id == FAVOURITES else text

    def _tool_row(self, section: ListSection, section_id: str, key: Key, layout: Layout) -> None:
        skin = self.skin
        row = tk.Frame(section.items, bg=skin["sb_bg"])
        hidden = section_id == HIDDEN_FOUND
        name = edits.tool_name(key, layout)
        look = make_button(
            row,
            skin,
            f"    {name}",
            font=(UI_FONT, 9, "italic") if hidden else (UI_FONT, 9),
            role="dim" if hidden else "sb_btn",
            pady=px(3),
            command=partial(self.actions.pick, key),
        )
        self.buttons.add(key, look, main=section_id not in (FAVOURITES, HIDDEN_FOUND))
        self.hover(look.button, key)
        if hidden:
            _show_button(row, skin, partial(edits.show, key))
        else:
            for event in ("<Button-3>", "<Shift-F10>", "<KeyPress-Menu>"):
                look.button.bind(
                    event, lambda e, k=key, s=section_id: self.actions.tool_menu(e, k, s)
                )
        if name != edits.own_name(key):
            from tabs.base_tab import add_tooltip

            add_tooltip(look.button, edits.own_name(key))
        section.rows.append(Row(edits.search_text(key, layout), row))

    def _build_end(self, hidden: int) -> list[tk.Widget]:
        """ "Hidden tabs (n)" (when some are) and "Customise sidebar…", then a gap."""
        skin, bg = self.skin, self.skin["sb_bg"]
        end: list[tk.Widget] = []
        if hidden:
            link = _link(self.inner, skin, t("sidebar.hidden_count", count=hidden))
            link.bind("<Button-1>", lambda e: self.actions.hidden_menu(e))
            end.append(link)
        custom = _link(self.inner, skin, t("sidebar.customise"))
        custom.bind("<Button-1>", lambda _e: self.actions.customise())
        end.append(custom)
        end.append(tk.Frame(self.inner, bg=bg, height=px(20)))
        return end

    def hover(self, btn: tk.Button, key: Key) -> None:
        """Lit under the mouse; back as it was (on show, or not) when it leaves."""
        btn.bind("<Enter>", lambda _e: btn.config(bg=self.skin["sb_hover"]))
        btn.bind("<Leave>", lambda _e: btn.config(bg=self._rest(key)))

    def _rest(self, key: Key) -> str:
        return self.skin["sb_active"] if self.active() == key else self.skin["sb_bg"]

    # ── Showing ───────────────────────────────────────────────────────────────
    def show(self, query: str) -> None:
        """Lay the list out again: every section as it is (*query* ""), or only
        the rows whose search text holds *query*.  Everything is unpacked and
        packed again in order: a row packed again on its own would go last."""
        for widget in self.inner.pack_slaves():
            widget.pack_forget()
        for sid in self.order:
            section = self.sections[sid]
            for row in section.rows:
                row.frame.pack_forget()
            if query:
                found = [r for r in section.rows if query in r.text]
                visible = bool(found) and sid != FAVOURITES
            else:
                found = section.rows
                visible = sid != HIDDEN_FOUND
            if not visible:
                continue
            for row in found:
                row.frame.pack(fill="x", padx=px(6), pady=0)
            section.header.pack(fill="x", pady=px(10, 0))
            if query or section.expanded:
                section.items.pack(fill="x")
            section.arrow.config(text="▾" if query or section.expanded else "▸")
        for widget in self._end:
            widget.pack(fill="x", padx=px(6), pady=px(2, 0))


def _link(parent: tk.Misc, skin: Skin, text: str) -> tk.Label:
    """A quiet line of text under the sections that does something when clicked."""
    return tk.Label(
        parent,
        text=f"    {text}",
        font=(UI_FONT, 8),
        bg=skin["sb_bg"],
        fg="#6A6A6A",
        anchor="w",
        cursor="hand2",
        pady=px(3),
    )


def _note(parent: tk.Frame, skin: Skin, text: str) -> None:
    tk.Label(
        parent,
        text=f"      {text}",
        font=(UI_FONT, 8, "italic"),
        bg=skin["sb_bg"],
        fg="#5A5A5A",
        anchor="w",
        justify="left",
        wraplength=px(220),
    ).pack(fill="x", padx=px(6), pady=px(2))


def _show_button(row: tk.Frame, skin: Skin, command: Callable[[], object]) -> None:
    """ "Show" beside a hidden tool a search found: back in its section."""
    tk.Button(
        row,
        text=t("sidebar.show"),
        font=(UI_FONT, 8),
        bg=skin["sb_bg"],
        fg=skin["accent"],
        relief="flat",
        cursor="hand2",
        activebackground=skin["sb_hover"],
        command=command,
        bd=0,
        padx=px(6),
        pady=0,
    ).pack(side="right", padx=px(0, 6))


def _new_button(items: tk.Frame, skin: Skin, on_new: Callable[[], object]) -> None:
    """The "＋ New custom tab" button, under the person's own tabs."""
    tk.Button(
        items,
        text=f"    {t('custom.add_tab')}",
        font=(UI_FONT, 9, "italic"),
        bg=skin["sb_bg"],
        fg=skin["accent"],
        relief="flat",
        anchor="w",
        cursor="hand2",
        activebackground=skin["sb_hover"],
        command=lambda: on_new(),
        bd=0,
        padx=px(9),
        pady=px(3),
    ).pack(fill="x", padx=px(6), side="bottom")
