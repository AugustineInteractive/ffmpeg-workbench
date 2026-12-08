"""
shell/sidebar.py - the tool list down the left of the window.

The wordmark, the pinned Timeline Editor and All-in-One Builder, a search box,
then the sections (shell/sidebar_list.py) as the person laid them out: their
favourites first, their names, order and sections, without the tools they hid
(core/sidebar_layout.py).  Right-click a tool or a heading to change it
(shell/sidebar_menus.py), or use "Customise sidebar…" (shell/sidebar_dialog.py).
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial

from core import APP_VERSION
from core import sidebar_layout as sl
from core.i18n import t
from core.paths import resource_path
from core.scaling import px
from core.sidebar_layout import Layout
from core.skins import UI_FONT, Skin
from core.tools import Category, Key, ToolId, spec
from shell import sidebar_edits as edits
from shell import sidebar_menus
from shell.sidebar_list import ButtonSet, ListActions, ToolList, make_button
from shell.wheel import yview
from tabs.kit.tktyped import draw_image, lift_above, linked_scrollbar

WIDTH = 272  # design pixels
_SEARCH_DELAY_MS = 80


PINNED_TOOLS = edits.PINNED_TOOLS


class Sidebar(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        skin: Skin,
        *,
        on_select: Callable[[Key], object],
        debug_mode: tk.BooleanVar,
        on_new: Callable[[], object] = lambda: None,
    ) -> None:
        super().__init__(master, bg=skin["sb_bg"], width=px(WIDTH))
        self.pack_propagate(False)
        self.skin = skin
        self._on_select = on_select
        self._on_new = on_new  # "＋ New custom tab"
        self._buttons = ButtonSet()
        self._active: Key | None = None
        self._search_job: str | None = None
        self._dialog: tk.Toplevel | None = None
        self._build_header()
        self._build_list()
        _footer(self, self.skin, debug_mode)
        sl.on_change(self.refresh)

    @property
    def buttons(self) -> dict[Key, tk.Button]:
        """Each tool's button in its own place (the pinned ones and the sections)."""
        return self._buttons.main

    @property
    def indicators(self) -> dict[Key, tk.Frame]:
        return self._buttons.marks

    @property
    def _rows(self) -> list[tuple[str, tk.Frame]]:
        """(search text, row) of every tool in the sections."""
        return [(r.text, r.frame) for r in self._list.rows]

    # ── Building ──────────────────────────────────────────────────────────────
    def _build_header(self) -> None:
        top = tk.Frame(self, bg=self.skin["sb_bg"])
        top.pack(side="top", fill="x")
        self._badge = _logo(top, self.skin)
        self._pinned = tk.Frame(top, bg=self.skin["sb_bg"])
        self._pinned.pack(fill="x", padx=px(6), pady=px(8, 5))
        border = self.skin.get("border", "#2C2C2C")
        tk.Frame(top, bg=border, height=px(1)).pack(fill="x", padx=px(14), pady=px(4, 0))
        self._build_search(top)

    def _fill_pinned(self, pinned: tuple[str, ...], layout: Layout) -> None:
        """The flagship tools, above everything: Timeline Editor, All-in-One."""
        for child in self._pinned.winfo_children():
            child.destroy()
        for value in pinned:
            tool = edits.key_of(value)
            row = tk.Frame(self._pinned, bg=self.skin["sb_bg"])
            row.pack(fill="x")
            icon = spec(tool).icon if isinstance(tool, ToolId) else ""
            look = make_button(
                row,
                self.skin,
                f"   {icon}  {edits.tool_name(tool, layout)}",
                font=(UI_FONT, 10, "bold"),
                role="accent",
                pady=px(5),
                command=partial(self._picked, tool),
            )
            self._buttons.add(tool, look)
            self._list.hover(look.button, tool)
            for event in ("<Button-3>", "<Shift-F10>", "<KeyPress-Menu>"):
                look.button.bind(event, lambda e, k=tool: self._tool_menu(e, k, sl.PINNED))
        self._pinned.configure(height=1)  # shrinks to nothing when both are hidden

    def _build_search(self, top: tk.Frame) -> None:
        """The tool search box."""
        skin = self.skin
        bg = self.skin["sb_bg"]
        border = self.skin.get("border", "#2C2C2C")
        box = tk.Frame(top, bg=bg)
        box.pack(fill="x", padx=px(12), pady=px(10, 8))
        field_bg = skin.get("input_bg", "#1E1E1E")
        edge = tk.Frame(box, bg=border)
        edge.pack(fill="x")
        inner = tk.Frame(edge, bg=field_bg)
        inner.pack(fill="x", padx=px(1), pady=px(1))
        tk.Label(inner, text="⌕", bg=field_bg, fg="#484848", font=(UI_FONT, 11)).pack(
            side="left", padx=px(7, 0), pady=px(3)
        )
        self.search_var = tk.StringVar()
        self._search = tk.Entry(
            inner,
            textvariable=self.search_var,
            bg=field_bg,
            fg="#808080",
            insertbackground=skin["accent"],
            relief="flat",
            bd=0,
            font=(UI_FONT, 9),
            highlightthickness=0,
        )
        self._search.pack(side="left", fill="x", expand=True, padx=px(4, 6), pady=px(4))
        self._placeholder = t("app.search_placeholder")
        self._search.insert(0, self._placeholder)
        self._search.bind("<FocusIn>", self._search_focus)
        self._search.bind("<FocusOut>", self._search_blur)
        self.search_var.trace_add("write", self._search_changed)
        self._clear = tk.Label(
            inner, text="✕", bg=field_bg, fg="#484848", font=(UI_FONT, 8), cursor="hand2"
        )
        self._clear.bind("<Button-1>", lambda _e: self.clear_search())
        tk.Frame(top, bg=border, height=px(1)).pack(fill="x", padx=px(14))

    def _build_list(self) -> None:
        bg = self.skin["sb_bg"]
        holder = tk.Frame(self, bg=bg)
        holder.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(holder, bg=bg, highlightthickness=0, yscrollincrement=px(20))
        bar = linked_scrollbar(holder, self.canvas)
        self.inner = tk.Frame(self.canvas, bg=bg)
        window = self.canvas.create_window(
            (0, 0), window=self.inner, anchor="nw", width=px(WIDTH - 18)
        )
        # the list is exactly as wide as the visible canvas, whatever the scrollbar's width
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width), add=True
        )
        self.inner.bind("<Configure>", lambda _e: self._update_scrollregion())
        self.canvas.unbind_class("Canvas", "<<FocusIn>>")
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self._list = ToolList(
            self.inner,
            self.skin,
            self._buttons,
            ListActions(
                pick=self._picked,
                tool_menu=self._tool_menu,
                section_menu=self._section_menu,
                hidden_menu=self._hidden_menu,
                customise=self.customise,
                new_tab=self._on_new,
                toggle=self.toggle,
            ),
        )
        self._list.active = lambda: self._active
        self._fill_list()

    def _fill_list(self) -> None:
        """The pinned tools and the sections, as the person laid them out - the
        app's tools and their custom tabs (built again after every change)."""
        layout = sl.load()
        now = edits.arranged(layout)
        self._buttons.drop(set())
        self._fill_pinned(now.pinned, layout)
        self._list.fill(now, layout)
        self._list.show(self._query())
        self.after_idle(self._update_scrollregion)  # once laid out: bbox() is empty before

    def refresh(self) -> None:
        """The layout, the favourites or a custom tab changed: list them again."""
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:  # the window was closed (a test's earlier window)
            return
        self._fill_list()
        self.set_active(self._active)

    # ── Right-click menus and the Customise window ────────────────────────────
    def _tool_menu(self, event: tk.Event[tk.Misc], tool: Key, section_id: str) -> str:
        menu = sidebar_menus.tool_menu(self, self.skin, tool, section_id, self.customise)
        self._post(menu, event)
        return "break"

    def _section_menu(self, event: tk.Event[tk.Misc], section_id: str) -> str:
        self._post(sidebar_menus.section_menu(self, self.skin, section_id, self.customise), event)
        return "break"

    def _hidden_menu(self, event: tk.Event[tk.Misc]) -> str:
        self._post(sidebar_menus.hidden_menu(self, self.skin, self.customise), event)
        return "break"

    def _post(self, menu: tk.Menu, event: tk.Event[tk.Misc]) -> None:
        """At the pointer - or, opened from the keyboard, under the widget."""
        widget = event.widget
        if str(event.type) == str(tk.EventType.KeyPress):
            x, y = widget.winfo_rootx() + px(24), widget.winfo_rooty() + widget.winfo_height()
        else:
            x, y = event.x_root, event.y_root
        sidebar_menus.post(menu, x, y)

    def customise(self) -> None:
        """ "Customise sidebar…": one window, brought forward if it is open."""
        from shell.sidebar_dialog import CustomiseSidebar

        if self._dialog is not None and self._dialog.winfo_exists():
            lift_above(self._dialog, self.winfo_toplevel())
            self._dialog.focus_set()
            return
        self._dialog = CustomiseSidebar(self.winfo_toplevel(), self.skin)

    # ── The active tool ───────────────────────────────────────────────────────
    def set_active(self, tool: Key | None) -> None:
        self._buttons.light(self._active, self.skin, False)
        self._active = tool
        self._buttons.light(tool, self.skin, True)  # wherever it is listed
        if tool is not None:
            self.scroll_to(tool)

    def scroll_to(self, tool: Key) -> None:
        """Bring *tool*'s button into view if it is scrolled out of sight."""
        btn = self.buttons.get(tool)
        if btn is None:
            return
        self.canvas.update_idletasks()  # the list's real size, before measuring it
        box = self.canvas.bbox("all")
        if not box or not box[3]:
            return
        total = box[3]
        frac = (btn.winfo_rooty() - self.inner.winfo_rooty()) / max(total, 1)
        top, bottom = yview(self.canvas)
        if frac < top:
            self.canvas.yview_moveto(max(0.0, frac - 0.05))
        elif frac + 30 / total > bottom:
            self.canvas.yview_moveto(min(1.0, frac - self.canvas.winfo_height() / total + 0.05))

    def scroll_top(self) -> None:
        self.canvas.yview_moveto(0)

    # ── Sections ──────────────────────────────────────────────────────────────
    def expand(self, section: Category | str, expanded: bool) -> None:
        """Open or close a section (a Category, or a section's id)."""
        found = self._list.sections.get(section.name if isinstance(section, Category) else section)
        if found is not None:
            found.expanded = expanded
            self.filter()

    def toggle(self, section_id: str) -> None:
        found = self._list.sections.get(section_id)
        if found is not None:
            self.expand(section_id, not found.expanded)

    def expand_all(self, expanded: bool) -> None:
        for section in self._list.sections.values():
            section.expanded = expanded
        self.filter()

    def _update_scrollregion(self) -> None:
        self.inner.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    # ── Search ────────────────────────────────────────────────────────────────
    def _search_focus(self, _event: object) -> None:
        if self._search.get() == self._placeholder:
            self._search.delete(0, tk.END)
            self._search.config(fg=self.skin.get("input_fg", "#E2E2E2"))

    def _search_blur(self, _event: object) -> None:
        if not self._search.get():
            self._search.insert(0, self._placeholder)
            self._search.config(fg="#808080")
            self._clear.pack_forget()

    def typing_in_search(self) -> bool:
        """The search box has the keyboard."""
        try:
            return self.focus_get() is self._search
        except (tk.TclError, KeyError):
            return False

    def focus_search(self) -> None:
        """Ctrl+F: into the search box, ready to type."""
        self._search.focus_set()
        self._search.select_range(0, tk.END)

    def searching(self) -> bool:
        """Something is typed in the search box (the list is filtered)."""
        text = self.search_var.get().strip()
        return bool(text) and text != self._placeholder

    def _picked(self, tool: Key) -> None:
        """A tool chosen from the list: a search that found it has done its job,
        so the whole list comes back (the tool is then shown in its place)."""
        if self.searching():
            self.clear_search()
        self._on_select(tool)

    def clear_search(self) -> None:
        self._search.delete(0, tk.END)
        self._search_blur(None)
        self.filter()

    def _search_changed(self, _name: str, _index: str, _mode: str) -> None:
        self._search_soon()

    def _search_soon(self) -> None:
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(_SEARCH_DELAY_MS, self.filter)

    def _query(self) -> str:
        """What the search box holds, ready to compare ("" when nothing is typed)."""
        query = self.search_var.get().strip().casefold()
        return "" if query == self._placeholder.casefold() else query

    def filter(self) -> None:
        """Show only the tools whose names contain what was typed."""
        self._search_job = None
        query = self._query()
        if query:
            self._clear.pack(side="right", padx=px(0, 6))
        else:
            self._clear.pack_forget()
        self._list.show(query)
        self._update_scrollregion()

    # ── Theme ─────────────────────────────────────────────────────────────────
    def recolour(self, skin: Skin) -> None:
        """A new skin (the window has recoloured every widget): the tools' own looks."""
        self.skin = skin
        self._list.skin = skin
        for tool in self._buttons.looks:
            self._buttons.light(tool, skin, tool == self._active)


def _logo(top: tk.Frame, skin: Skin) -> tk.PhotoImage | None:
    """The app's badge and name."""
    bg = skin["sb_bg"]
    border = skin.get("border", "#2C2C2C")
    logo = tk.Frame(top, bg=bg)
    logo.pack(fill="x", padx=px(16), pady=px(20, 0))
    badge = tk.Canvas(logo, width=px(38), height=px(34), bg=bg, highlightthickness=0)
    badge.pack(side="left", padx=px(0, 12))
    try:
        size = min((32, 48, 64, 128), key=lambda n: (abs(n - px(32)), n))  # sharpest at this scale
        badge_img = tk.PhotoImage(
            master=top, file=resource_path("assets", "icons", f"app_{size}.png")
        )
        draw_image(badge, px(19), px(17), badge_img)
    except tk.TclError:
        badge.create_rectangle(0, 0, px(38), px(34), fill=skin["accent"], outline="")
        badge_img = None
    names = tk.Frame(logo, bg=bg)
    names.pack(side="left", anchor="w")
    # the app's name is a name: the same in every language
    tk.Label(names, text=t("adv.tab.ffmpeg"), font=(UI_FONT, 11, "bold"), bg=bg, fg="#CCCCCC").pack(
        anchor="w"
    )
    tk.Label(names, text=t("sidebar.workbench"), font=(UI_FONT, 8), bg=bg, fg="#5A5A5A").pack(
        anchor="w"
    )
    tk.Frame(top, bg=border, height=px(1)).pack(fill="x", padx=px(14), pady=px(16, 0))
    return badge_img


def _footer(owner: tk.Frame, skin: Skin, debug_mode: tk.BooleanVar) -> None:
    bg, border = skin["sb_bg"], skin.get("border", "#2C2C2C")
    footer = tk.Frame(owner, bg=bg)
    footer.pack(side="bottom", fill="x")
    tk.Frame(footer, bg=border, height=px(1)).pack(fill="x")
    inner = tk.Frame(footer, bg=bg)
    inner.pack(fill="x", padx=px(14), pady=px(7))
    tk.Label(inner, text=f"v{APP_VERSION}", bg=bg, fg="#343434", font=(UI_FONT, 8)).pack(
        side="left"
    )
    tk.Checkbutton(
        inner,
        text="DEBUG",
        variable=debug_mode,
        bg=bg,
        fg="#343434",
        selectcolor=bg,
        activebackground=bg,
        font=(UI_FONT, 8),
        cursor="hand2",
    ).pack(side="right")
