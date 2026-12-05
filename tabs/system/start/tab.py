"""
tabs/system/start.py  -  Start page: "What do you want to do?"

The page the app opens on (configurable).  Three ways in:

* goals - everyday tasks ("Make a file smaller", "Fix the sound"...), each
  showing the few tools that do it, in plain words;
* search - type anything ("vertical", "too big", "hiss") and matching tools
  appear; paste a video link and the Video
  Downloader opens and starts downloading it;
* a file - drop one in (or choose it) and get suggestions for that file:
  "It's 1.3 GB - shrink it", "It contains a GPS location - remove it"...
  Opening a suggestion opens the tool with the file already loaded.

Plus recently used tools and files, and a link to Home (every tool).

The cards are made by cards.py, the file area drawn by drop.py.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from core import catalog, tools
from core import settings as _settings
from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from core.tools import Key, ToolId
from tabs import custom
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.contracts import AcceptsFiles, TakesLink
from tabs.system.start.cards import Cards
from tabs.system.start.drop import DropArea
from tabs.system.start.recent import show_recent
from tabs.widgets import scroll_body

if TYPE_CHECKING:
    from core import ffmpeg as ff

MAX_WIDTH = 1080
PLACEHOLDER = "Search, or paste a video link - e.g. too big, vertical, subtitles, slow motion"


class StartTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._navigate: Callable[[Key], object] | None = None
        self._file: tuple[str, ff.MediaInfo] | None = None  # (path, MediaInfo) to suggest tools for
        self._goal: str | None = None
        self._cols = 0
        self._search_job: str | None = None
        self.cards = Cards(self.show_goal, self.open_tool)
        self._build_ui()

    # ── Hooks used by main.py ─────────────────────────────────────────────
    def set_navigator(self, navigate: Callable[[Key], object]) -> None:
        self._navigate = navigate

    def on_show(self) -> None:
        """Called each time the page is shown: recent lists may have changed."""
        self._render_recent()

    # ── Layout ────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        # Centre on the visible width (the scroll canvas), not the inner frame:
        # the padding changes the frame's own width, so reacting to that fed
        # back into itself and grew without end when the content was wider
        # than MAX_WIDTH (HiDPI screens), until X refused the window.
        outer = scroll_body(self, on_resize=self._on_width)
        self._col = tk.Frame(outer, bg=CLR["bg"])
        self._col.pack(fill="x", padx=px(32), pady=px(26, 30))

        self._build_intro()
        self._build_search()
        self._build_file_area()
        self._build_footer()
        self._render_recent()
        self._render_results()

    def _build_intro(self) -> None:
        """The page title and what it is for."""
        tk.Label(
            self._col, text="START", font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["accent"]
        ).pack(anchor="w")
        tk.Label(
            self._col,
            text=t("start.what_do_you_want_to_do"),
            font=(UI_FONT, 24, "bold"),
            bg=CLR["bg"],
            fg=CLR["fg"],
        ).pack(anchor="w", pady=px(2, 2))
        tk.Label(
            self._col,
            text=t("start.choose_a_goal_search_or_drop_in"),
            font=(UI_FONT, 11),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            justify="left",
            anchor="w",
        ).pack(anchor="w")

    def _build_search(self) -> None:
        """The search box."""
        # Search
        box = tk.Frame(
            self._col,
            bg=CLR["input_bg"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
            highlightcolor=CLR["accent"],
        )
        box.pack(fill="x", pady=px(18, 12))
        tk.Label(box, text="🔍", font=(UI_FONT, 13), bg=CLR["input_bg"], fg=CLR["fgdim"]).pack(
            side="left", padx=px(12, 4)
        )
        self._search_var = tk.StringVar()
        self._search = tk.Entry(
            box,
            textvariable=self._search_var,
            font=(UI_FONT, 13),
            relief="flat",
            bd=0,
            bg=CLR["input_bg"],
            fg=CLR["fgdim"],
            insertbackground=CLR["fg"],
        )
        self._search.pack(side="left", fill="x", expand=True, ipady=px(9), padx=px(2, 10))
        self._search.insert(0, PLACEHOLDER)
        self._search.bind("<FocusIn>", self._search_focus)
        self._search.bind("<FocusOut>", self._search_blur)
        self._search.bind("<KeyRelease>", self._search_typed)
        self._search.bind("<Return>", self._search_enter)
        self._search.bind("<<Paste>>", lambda _e: self.after_idle(self.take_link_if_any))
        self._search.bind("<<PasteSelection>>", lambda _e: self.after_idle(self.take_link_if_any))
        self._search.bind("<Escape>", lambda _e: self.clear_search())
        self._search.bind("<Down>", lambda _e: self._focus_first_result())

    def _build_file_area(self) -> None:
        """The file drop area, the recent files, and where suggestions and results go."""
        # File drop area + recent
        row = tk.Frame(self._col, bg=CLR["bg"])
        row.pack(fill="x")
        self.drop = DropArea(row, self._choose_file, self.clear_file)
        self.drop.canvas.bind("<Configure>", lambda _e: self._draw_drop())
        self._recent = tk.Frame(row, bg=CLR["bg"], width=px(300))
        self._recent.pack(side="left", fill="y", padx=px(18, 0))

        # Suggestions for the file, then goals / goal tools / search results
        self._suggest_frame = tk.Frame(self._col, bg=CLR["bg"])
        self._suggest_frame.pack(fill="x")
        self._results = tk.Frame(self._col, bg=CLR["bg"])
        self._results.pack(fill="x", pady=px(14, 0))

    def _build_footer(self) -> None:
        """Browse all tools, and a tip."""
        foot = tk.Frame(self._col, bg=CLR["bg"])
        foot.pack(fill="x", pady=px(22, 0))
        total = len(catalog.TOOLS)
        home = tk.Label(
            foot,
            text=t("start.browse_all_total_tools_on_home", total=total),
            font=(UI_FONT, 10, "bold"),
            bg=CLR["bg"],
            fg=CLR["accent"],
            cursor="hand2",
        )
        home.pack(side="left")
        home.bind("<Button-1>", lambda _e: self._go(ToolId.HOME))
        tk.Label(
            foot,
            text=t("start.tip_drop_files_anywhere_in_the_app"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(side="right")

    def _on_width(self, width: int) -> None:
        max_w, margin = px(MAX_WIDTH), px(24)
        pad = max(margin, (width - max_w) // 2)
        self._col.pack_configure(padx=pad)
        avail = min(width, max_w) - 2 * margin
        cols = max(1, min(4, avail // px(250)))
        if cols != self._cols:
            self._cols = cols
            if not self._query() and self._goal is None:
                self._render_results()

    # ── Navigation ────────────────────────────────────────────────────────
    def _go(self, tool: Key) -> object:
        return self._navigate(tool) if self._navigate is not None else None

    def open_tool(self, name: str) -> None:
        """Open tool *name*; with a file chosen, load it there too."""
        spec = tools.by_name(name)
        if spec is None and not custom.exists(name):
            return
        page = self._go(spec.id if spec is not None else name)
        if self._file and isinstance(page, AcceptsFiles):
            page.load_file(self._file[0])

    # ── Search ────────────────────────────────────────────────────────────
    def _query(self) -> str:
        text = self._search_var.get()
        return "" if text == PLACEHOLDER else text.strip()

    def _search_focus(self, _e: object = None) -> None:
        if self._search_var.get() == PLACEHOLDER:
            self._search.delete(0, "end")
            self._search.config(fg=CLR["fg"])

    def _search_blur(self, _e: object = None) -> None:
        if not self._search_var.get():
            self._search.insert(0, PLACEHOLDER)
            self._search.config(fg=CLR["fgdim"])

    def _search_typed(self, event: tk.Event[tk.Misc] | None = None) -> None:
        if event is not None and event.keysym in ("Return", "Escape", "Down", "Up", "Tab"):
            return
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(120, self._render_results)

    def take_link_if_any(self) -> bool:
        """A video link in the search box opens the Video Downloader with it
        (which downloads it straight away when it is one video)."""
        link = yto.site_link(self._query())
        if link is None:
            return False
        self.clear_search()
        page = self._go(ToolId.VIDEO_DOWNLOADER)
        if isinstance(page, TakesLink):
            page.take_link(link)
        return True

    def _search_enter(self, _e: object = None) -> None:
        if self.take_link_if_any():
            return
        hits = _hits(self._query())
        if hits:
            self.open_tool(hits[0])

    def search(self, text: str) -> list[str]:
        """Type *text* into the search box (used by tests); returns the results shown."""
        self._search_focus()
        self._search_var.set(text)
        self._render_results()
        return _hits(text) if text.strip() else []

    def clear_search(self) -> None:
        self._search_var.set("")
        self._search_blur()
        self._render_results()

    def _focus_first_result(self) -> None:
        rows = [w for w in self._results.winfo_children() if getattr(w, "_tool", None)]
        if rows:
            rows[0].focus_set()

    # ── Files ─────────────────────────────────────────────────────────────
    def _choose_file(self) -> None:
        from tabs.kit import dialogs

        path = dialogs.ask_open("media", title=t("start.choose_a_file"), parent=self)
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> bool:
        from core import ffmpeg as ff

        info = ff.try_probe(path)
        if info is None or not (info.has_video or info.has_audio):
            self._file = None
            self._draw_drop(
                error=f"Can't read {os.path.basename(path)} as video, audio or a picture."
            )
            self._render_suggestions()
            return True
        self._file = (path, info)
        self._draw_drop()
        self._render_suggestions()
        self.after_idle(self._render_recent)  # the shell adds it to the recent files
        return True

    def clear_file(self) -> None:
        self._file = None
        self._draw_drop()
        self._render_suggestions()

    def _draw_drop(self, error: str = "") -> None:
        self.drop.draw(self._file, error)

    def _render_suggestions(self) -> None:
        for w in self._suggest_frame.winfo_children():
            w.destroy()
        if not self._file:
            self._suggest_frame.configure(height=1)  # an emptied frame keeps its old size otherwise
            return
        path, info = self._file
        tips = catalog.suggest(info)
        self.cards.section(
            self._suggest_frame, t("start.suggestions_for", name=os.path.basename(path))
        )
        grid = tk.Frame(self._suggest_frame, bg=CLR["bg"])
        grid.pack(fill="x")
        for i, (name, reason) in enumerate(tips):
            self.cards.tool_row(grid, name, reason).grid(
                row=i // 2, column=i % 2, sticky="nsew", padx=px(0, 10), pady=px(4)
            )
        for c in (0, 1):
            grid.grid_columnconfigure(c, weight=1, uniform="s")

    # ── Recent ────────────────────────────────────────────────────────────
    def _render_recent(self) -> None:
        shell = self.shell()
        used = (
            shell.recent_tools()
            if shell is not None
            else tools.parse_all(_settings.RECENT_TOOLS.get())
        )
        show_recent(self._recent, used, self._go, self.load_file)

    # ── Goals / results ───────────────────────────────────────────────────
    def show_goal(self, key: str | None) -> None:
        self._goal = key
        self._render_results()

    def _render_results(self) -> None:
        self._search_job = None
        for w in self._results.winfo_children():
            w.destroy()
        q = self._query()
        if q:
            hits = _hits(q)
            self.cards.section(
                self._results, f"Tools for “{q}”" if hits else f"Nothing matches “{q}”"
            )
            if not hits:
                tk.Label(
                    self._results,
                    text=t("start.try_other_words_or_pick_a_goal"),
                    font=(UI_FONT, 10),
                    bg=CLR["bg"],
                    fg=CLR["fgdim"],
                ).pack(anchor="w", pady=px(0, 6))
                self._goal_grid()
                return
            self._tool_list(hits)
            return
        g = catalog.goal(self._goal) if self._goal else None
        if g is not None:
            back = tk.Label(
                self._results,
                text=t("start.all_goals"),
                font=(UI_FONT, 10, "bold"),
                bg=CLR["bg"],
                fg=CLR["accent"],
                cursor="hand2",
            )
            back.pack(anchor="w")
            back.bind("<Button-1>", lambda _e: self.show_goal(None))
            self.cards.section(
                self._results, f"{g.icon}  {catalog.goal_title(g)}", sub=catalog.goal_blurb(g)
            )
            self._tool_list(g.tools)
            return
        self.cards.section(self._results, t_or("start.goals", "Goals"))
        self._goal_grid()

    def _goal_grid(self) -> None:
        grid = tk.Frame(self._results, bg=CLR["bg"])
        grid.pack(fill="x")
        cols = self._cols or 3
        for i, g in enumerate(catalog.GOALS):
            self.cards.goal_card(grid, g).grid(
                row=i // cols, column=i % cols, sticky="nsew", padx=px(0, 10), pady=px(5)
            )
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="g")

    def _tool_list(self, names: Sequence[str]) -> None:
        grid = tk.Frame(self._results, bg=CLR["bg"])
        grid.pack(fill="x")
        cols = 2 if (self._cols or 3) >= 2 else 1
        for i, name in enumerate(names):
            self.cards.tool_row(grid, name).grid(
                row=i // cols, column=i % cols, sticky="nsew", padx=px(0, 10), pady=px(4)
            )
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="t")


def _hits(text: str) -> list[str]:
    """The tools whose words match *text*, best first, then the custom tabs that do."""
    return catalog.search(text) + [d.id for d in custom.search(text)]
