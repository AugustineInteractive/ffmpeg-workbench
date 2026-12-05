"""
shell/pages.py - the tool pages: built when first opened, one on show.

A page is built from tabs/registry.py the first time it is opened, so start-up
stays fast and a tool that fails to load shows an error page instead of
taking the app down (it is retried the next time it is opened).
"""

from __future__ import annotations

import logging
import tkinter as tk
from collections.abc import Callable, Iterator
from tkinter import ttk

from core import custom_tabs
from core.i18n import t
from core.scaling import px
from core.skins import UI_FONT
from core.tools import Key, ToolId, spec
from tabs.kit.contracts import Navigating, Showable
from tabs.kit.theme import ensure_readable
from tabs.registry import PAGES

logger = logging.getLogger("crossfader.shell")


class ErrorPage(ttk.Frame):
    """Stands in for a tool whose module or class failed to load."""

    def __init__(self, parent: tk.Misc, title: str, error: str = "") -> None:
        super().__init__(parent)
        tk.Label(self, text=f"⚠  {title}", font=(UI_FONT, 20, "bold"), fg="#C0392B").pack(
            pady=px(120, 10)
        )
        msg = (
            (
                f"This tool could not be loaded:\n{error}\n\nThe full details were written to the log file "
                "(Help › Open log folder)."
            )
            if error
            else t("app.under_construction")
        )
        tk.Label(
            self, text=msg, font=(UI_FONT, 11), fg="#808080", wraplength=px(700), justify="center"
        ).pack()


class PageHost:
    """Owns the pages inside *area*: builds them on demand and shows one."""

    def __init__(self, area: tk.Frame, navigate: Callable[[Key], object]) -> None:
        self._area = area
        self._navigate = navigate
        self._pages: dict[Key, tk.Widget] = {}
        self.current: Key | None = None

    def __contains__(self, tool: object) -> bool:
        return tool in self._pages

    def get(self, tool: Key) -> tk.Widget | None:
        """The page if it has been built (never builds one)."""
        return self._pages.get(tool)

    def opened(self) -> list[Key]:
        """The pages built so far, by what opened them."""
        return list(self._pages)

    def built(self) -> Iterator[tk.Widget]:
        return iter(list(self._pages.values()))

    def build(self, tool: Key) -> tk.Widget:
        existing = self._pages.get(tool)
        if isinstance(existing, ErrorPage) and tool != self.current:
            existing.destroy()  # try loading the tool again
            existing = None
        if existing is not None:
            return existing
        page: tk.Widget
        try:
            page = self._make(tool)
        except Exception as exc:  # a broken tool must not take the app down
            logger.exception("Could not load tool %r", str(tool))
            page = ErrorPage(self._area, _name(tool), f"{type(exc).__name__}: {exc}")
        if isinstance(page, Navigating):
            page.set_navigator(self._navigate)
        ensure_readable(
            page
        )  # a light or high-contrast skin: fixed text colours that can't be read
        self._pages[tool] = page
        return page

    def _make(self, tool: Key) -> tk.Widget:
        if isinstance(tool, ToolId):
            return PAGES[tool](self._area)
        from tabs import custom

        return custom.open_page(self._area, tool)

    def forget(self, tool: Key) -> None:
        """Drop *tool*'s page (a custom tab deleted, or changed elsewhere): built again when opened."""
        page = self._pages.pop(tool, None)
        if page is not None:
            page.destroy()
        if self.current == tool:
            self.current = None

    def show(self, tool: Key) -> tk.Widget:
        page = self.build(tool)
        previous = self._pages.get(self.current) if self.current is not None else None
        if previous is not None and previous is not page:
            previous.pack_forget()
        page.pack(fill="both", expand=True)
        self.current = tool
        if isinstance(page, Showable):
            try:
                page.on_show()
            except Exception:  # a page's refresh failing is its own bug
                logger.exception("on_show failed in %s", str(tool))
        return page


def _name(tool: Key) -> str:
    if isinstance(tool, ToolId):
        return spec(tool).name
    from tabs import custom

    return custom.name(tool) if custom_tabs.is_custom(tool) else str(tool)
