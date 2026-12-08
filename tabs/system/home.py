"""
tabs/system/home.py  ─  Home / launch screen

A landing page that shows every tab as a clickable card, organised by the
same category structure used in the sidebar, plus a Favourites section
populated from the user's saved favourites in settings.json.

Each card has:
  • a clickable body that navigates to that tab
  • a star toggle (☆ / ★) on the right that adds/removes the tab from
    the user's Favourites list (persisted to settings.json under
    "favourite_tabs")

The tab itself is registered in HIDDEN so it never appears in the
sidebar - it's reachable as the launch page and via the persistent
"🏠 Home" button on the content header bar (see main.py).
"""

from __future__ import annotations

import contextlib
import logging
import tkinter as tk
from collections.abc import Callable, Sequence

from core import settings as _settings
from core import sidebar_layout, tools
from core.i18n import t, t_or
from core.scaling import px
from core.tools import Category, Key, ToolId
from tabs import custom
from tabs.base_tab import CLR, UI_FONT, BaseTab, make_header
from tabs.kit import labels
from tabs.widgets import scroll_body

logger = logging.getLogger("crossfader.system.home")

#: Shown at the top, one click from the launch screen: (tool, card text).
_QUICK: tuple[tuple[ToolId, str], ...] = (
    (ToolId.TIMELINE_EDITOR, "🎬 "),
    (ToolId.ALL_IN_ONE_BUILDER, "⚡ "),
    (ToolId.SETTINGS, "⚙  "),
)


def _quick() -> list[tuple[ToolId, str]]:
    """The quick tools with their names in the language in force."""
    return [(tid, icon + labels.tool(tid)) for tid, icon in _QUICK]


Card = Key | tuple[Key, str]
#: the card that makes a new custom tab (not a tool)
NEW_TAB = "+new-custom-tab"


class HomeTab(BaseTab):
    """Launch / overview screen with category grids and favourites."""

    # Card layout constants
    _CARD_WIDTH = 200
    _CARD_HEIGHT = 56
    _GRID_PAD_X = 8
    _GRID_PAD_Y = 8
    _MIN_COLS = 2
    _MAX_COLS = 6

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._navigate: Callable[[Key], object] | None = None
        self._sections_frame: tk.Frame | None = None
        self._fav_section_frame = None
        self._shown_favourites: list[Key] = []
        self._build_ui()
        # Re-render when window is resized so the grid reflows.
        self.bind("<Configure>", self._on_resize, add=True)

    # ── Public hook used by main.py ──────────────────────────────────────────
    def set_navigator(self, navigate: Callable[[Key], object]) -> None:
        """*navigate(tool)* opens a tool (set by the window)."""
        self._navigate = navigate

    def _go(self, tool: Key) -> None:
        if self._navigate is not None:
            self._navigate(tool)

    # ── Favourites (stored as tool ids; names from older versions still read) ─
    def _favourites(self) -> list[Key]:
        return custom.keys_of(_settings.FAVOURITE_TABS.get())

    def _is_fav(self, tool: Key) -> bool:
        return tool in self._favourites()

    def _toggle_fav(self, tool: Key) -> None:
        """The star: the same favourites as the sidebar's (which shows them at once)."""
        sidebar_layout.set_favourite(str(tool), not self._is_fav(tool))
        self._refresh()

    def on_show(self) -> None:
        """Back on Home: stars given or taken in the sidebar meanwhile are shown."""
        if self._favourites() != self._shown_favourites:
            self._refresh()

    def _new_tab(self) -> None:
        tab_id = custom.new_tab(self)
        if tab_id:
            self._go(tab_id)

    # ── UI build ─────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        # Header
        column = make_header(
            self,
            t("home.home"),
            t("home.pick_a_tool_to_get_started_star"),
            icon="🏠",
        )
        back = tk.Label(
            column,
            text=t("home.not_sure_which_tool_start_what_do"),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["panel"],
            fg=CLR["accent"],
            anchor="w",
            cursor="hand2",
        )
        back.pack(side="top", anchor="w", pady=px(8, 0))
        back.bind("<Button-1>", lambda _e: self._go(ToolId.START))

        # Scrollable content
        body = scroll_body(self, on_resize=lambda _w: self._render_sections())
        self._scroll_body = body

        self._sections_frame = body
        self._render_sections()

    # ── Render / refresh ─────────────────────────────────────────────────────
    def _refresh(self) -> None:
        self._render_sections()

    def _on_resize(self, _e: tk.Event[tk.Misc]) -> None:
        # Debounce-ish: re-render on configure events. Cheap to redraw.
        self._render_sections()

    def _render_sections(self) -> None:
        body = self._sections_frame
        if body is None or not body.winfo_exists():
            return
        # Clear existing children
        for w in body.winfo_children():
            with contextlib.suppress(tk.TclError):
                w.destroy()

        # 1. Favourites
        favs = self._favourites()
        self._shown_favourites = favs
        if favs:
            self._render_section_header(
                body, f"⭐  {t('sidebar.favourites')}", accent=CLR["orange"]
            )
            self._render_grid(body, favs)
            tk.Frame(body, bg=CLR["bg"], height=px(10)).pack(fill="x")

        # 2. Quick tools: the All-in-One Builder and Settings
        self._render_section_header(
            body, t_or("home.quick_tools", "⚡  Quick Tools"), accent=CLR["accent"]
        )
        self._render_grid(body, _quick())
        tk.Frame(body, bg=CLR["bg"], height=px(10)).pack(fill="x")

        # 3. Each sidebar section (without what is already shown above)
        quick = {tool for tool, _text in _QUICK}
        for category in Category:
            if category in (Category.PINNED, Category.HIDDEN):
                continue
            visible: list[Card] = [s.id for s in tools.sidebar(category) if s.id not in quick]
            visible += [d.id for d in custom.in_section(category)]
            if category is Category.CUSTOM:
                visible.append((NEW_TAB, t("custom.add_tab")))
            if not visible:
                continue
            icon = category.value.strip().split(" ", 1)[0]
            self._render_section_header(body, f"{icon}  {labels.section(category)}")
            self._render_grid(body, visible)
            tk.Frame(body, bg=CLR["bg"], height=px(10)).pack(fill="x")

    def _render_section_header(
        self, parent: tk.Misc, label: str, accent: str | None = None
    ) -> None:
        if accent is None:
            accent = CLR["accent"]
        row = tk.Frame(parent, bg=CLR["bg"])
        row.pack(fill="x", padx=px(20), pady=px(14, 6))
        tk.Label(
            row,
            text=label,
            font=(UI_FONT, 11, "bold"),
            bg=CLR["bg"],
            fg=accent,
            anchor="w",
        ).pack(side="left", anchor="w")
        # Thin horizontal rule under header
        rule = tk.Frame(parent, bg=CLR["border"], height=px(1))
        rule.pack(fill="x", padx=px(20))

    def _render_grid(self, parent: tk.Misc, items: Sequence[Card]) -> None:
        """Cards for *items*: tools, or (tool, card text) pairs."""
        if not items:
            return
        grid = tk.Frame(parent, bg=CLR["bg"])
        grid.pack(fill="x", padx=px(20), pady=px(8, 0))

        # Column count based on parent width.
        try:
            avail = self._scroll_body.winfo_width() or self.winfo_width() or px(1000)
        except tk.TclError:
            logger.debug("_render_grid: best-effort step failed", exc_info=True)
            avail = 1000
        col_w = px(self._CARD_WIDTH + 2 * self._GRID_PAD_X)
        cols = max(self._MIN_COLS, min(self._MAX_COLS, max(1, avail // col_w)))

        for i, item in enumerate(items):
            tool, display = item if isinstance(item, tuple) else (item, labels.page(item))
            r, c = divmod(i, cols)
            make = self._new_card if tool == NEW_TAB else self._build_card
            make(grid, tool, display).grid(
                row=r,
                column=c,
                padx=px(self._GRID_PAD_X),
                pady=px(self._GRID_PAD_Y),
                sticky="nsew",
            )
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="cards")

    def _build_card(self, parent: tk.Misc, tool: Key, display: str) -> tk.Frame:
        """A single tool card: clickable body + star toggle on the right."""
        is_fav = self._is_fav(tool)
        card = tk.Frame(
            parent,
            bg=CLR["panel"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
            cursor="hand2",
        )
        card.config(width=px(self._CARD_WIDTH), height=px(self._CARD_HEIGHT))
        card.pack_propagate(False)

        # Tab name (left, fills space)
        name_lbl = tk.Label(
            card,
            text=display,
            font=(UI_FONT, 10, "bold"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            anchor="w",
            padx=px(12),
            cursor="hand2",
        )
        name_lbl.pack(side="left", fill="both", expand=True)

        # Star toggle (right)
        star_text = "★" if is_fav else "☆"
        star_colour = CLR["orange"] if is_fav else CLR["fgdim"]
        star_lbl = tk.Label(
            card,
            text=star_text,
            font=(UI_FONT, 14),
            bg=CLR["panel"],
            fg=star_colour,
            padx=px(12),
            cursor="hand2",
        )
        star_lbl.pack(side="right", fill="y")

        # Click handlers - star toggles favourite (no navigation), the rest
        # of the card body navigates.
        def on_navigate(_e: object = None) -> None:
            self._go(tool)

        def on_toggle(_e: object = None) -> str:
            self._toggle_fav(tool)
            return "break"  # prevent the click from also bubbling to body

        for w in (card, name_lbl):
            w.bind("<Button-1>", on_navigate)
        star_lbl.bind("<Button-1>", on_toggle)

        # Hover effect
        hover_bg = CLR.get("hover") or "#2A2A2A"
        normal_bg = CLR["panel"]

        def on_enter(_e: object) -> None:
            try:
                card.config(bg=hover_bg, highlightbackground=CLR["accent"])
                name_lbl.config(bg=hover_bg)
                star_lbl.config(bg=hover_bg)
            except tk.TclError:
                pass

        def on_leave(_e: object) -> None:
            try:
                card.config(bg=normal_bg, highlightbackground=CLR["border"])
                name_lbl.config(bg=normal_bg)
                star_lbl.config(bg=normal_bg)
            except tk.TclError:
                pass

        for w in (card, name_lbl, star_lbl):
            w.bind("<Enter>", on_enter, add=True)
            w.bind("<Leave>", on_leave, add=True)

        return card

    def _new_card(self, parent: tk.Misc, _tool: Key, display: str) -> tk.Frame:
        """ "＋ New custom tab": makes one and opens it."""
        card = tk.Frame(
            parent,
            bg=CLR["bg"],
            highlightthickness=px(1),
            highlightbackground=CLR["accent"],
            cursor="hand2",
        )
        card.config(width=px(self._CARD_WIDTH), height=px(self._CARD_HEIGHT))
        card.pack_propagate(False)
        label = tk.Label(
            card,
            text=display,
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["accent"],
            anchor="w",
            padx=px(12),
            cursor="hand2",
        )
        label.pack(side="left", fill="both", expand=True)
        for w in (card, label):
            w.bind("<Button-1>", lambda _e: self._new_tab())
        return card
