"""Start page: the cards - a goal (its icon, title and what it's for) or a tool
(its icon, name, why it fits, Open) - clickable, hoverable and keyboard-usable."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

from core import catalog
from core import custom_manage as manage
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit import labels


def mix(a: str, b: str, amount: float) -> str:
    """Blend colour *a* towards *b* (hex colours)."""
    try:
        ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
        cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    except (ValueError, IndexError):
        return a
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(ca, cb, strict=False))


class Card(tk.Frame):
    """A clickable card: a goal or a tool (what it opens is kept on it, for tests and keyboard use)."""

    goal: str | None = None
    tool: str | None = None


class Cards:
    """Makes the page's cards: *show_goal(key)* and *open_tool(name)* are what
    clicking one does."""

    def __init__(
        self, show_goal: Callable[[str | None], object], open_tool: Callable[[str], object]
    ) -> None:
        self.show_goal = show_goal
        self.open_tool = open_tool
        self._hover = mix(CLR["panel"], CLR["accent"], 0.14)

    def section(self, parent: tk.Misc, title: str, sub: str = "") -> None:
        tk.Label(parent, text=title, font=(UI_FONT, 13, "bold"), bg=CLR["bg"], fg=CLR["fg"]).pack(
            anchor="w", pady=px(16, 2 if sub else 8)
        )
        if sub:
            tk.Label(parent, text=sub, font=(UI_FONT, 10), bg=CLR["bg"], fg=CLR["fgdim"]).pack(
                anchor="w", pady=px(0, 8)
            )

    def card(self, parent: tk.Misc) -> Card:
        return Card(
            parent,
            bg=CLR["panel"],
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
            cursor="hand2",
            takefocus=1,
            highlightcolor=CLR["accent"],
        )

    def wire(self, card: Card, on_click: Callable[[], object]) -> Card:
        """Click, hover and keyboard behaviour for a card and everything in it."""
        widgets: list[tk.Misc] = []
        todo: list[tk.Misc] = [card]
        while todo:
            w = todo.pop()
            widgets.append(w)
            todo.extend(w.winfo_children())

        def paint(bg: str, border: str) -> None:
            for w in widgets:
                with contextlib.suppress(tk.TclError):
                    w["bg"] = bg
            card.config(highlightbackground=border)

        for w in widgets:
            w.bind("<Button-1>", lambda _e: on_click())
            w.bind("<Enter>", lambda _e: paint(self._hover, CLR["accent"]))
            w.bind("<Leave>", lambda _e: paint(CLR["panel"], CLR["border"]))
        card.bind("<Return>", lambda _e: on_click())
        card.bind("<space>", lambda _e: on_click())
        card.bind("<FocusIn>", lambda _e: paint(self._hover, CLR["accent"]))
        card.bind("<FocusOut>", lambda _e: paint(CLR["panel"], CLR["border"]))
        return card

    def goal_card(self, parent: tk.Misc, g: catalog.Goal) -> Card:
        card = self.card(parent)
        card.goal = g.key
        tk.Label(card, text=g.icon, font=(UI_FONT, 22), bg=CLR["panel"], fg=CLR["fg"]).pack(
            side="left", padx=px(14, 8), pady=px(12)
        )
        text = tk.Frame(card, bg=CLR["panel"])
        text.pack(side="left", fill="both", expand=True, pady=px(10), padx=px(0, 10))
        title = tk.Label(
            text,
            text=catalog.goal_title(g),
            font=(UI_FONT, 11, "bold"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            anchor="w",
            justify="left",
            wraplength=px(190),
        )
        title.pack(anchor="w", fill="x")
        blurb = tk.Label(
            text,
            text=catalog.goal_blurb(g),
            font=(UI_FONT, 9),
            bg=CLR["panel"],
            fg=CLR["fgdim"],
            anchor="w",
            justify="left",
            wraplength=px(190),
        )
        blurb.pack(anchor="w", fill="x")
        self._wrap(text, title, blurb)
        return self.wire(card, lambda: self.show_goal(g.key))

    def tool_row(self, parent: tk.Misc, name: str, reason: str = "") -> Card:
        info = catalog.TOOLS.get(name)
        mine = manage.find(name) if info is None else None  # a custom tab
        icon, about = (info.icon, catalog.tool_blurb(name)) if info is not None else ("•", "")
        if mine is not None:
            icon, about = mine.icon, mine.blurb
        card = self.card(parent)
        card.tool = name
        tk.Label(card, text=icon, font=(UI_FONT, 17), bg=CLR["panel"], fg=CLR["fg"], width=2).pack(
            side="left", padx=px(12, 6), pady=px(8)
        )
        tk.Label(
            card, text=t("start.open"), font=(UI_FONT, 9, "bold"), bg=CLR["panel"], fg=CLR["accent"]
        ).pack(side="right", padx=px(12))
        text = tk.Frame(card, bg=CLR["panel"])
        text.pack(side="left", fill="both", expand=True, pady=px(8))
        shown = labels.tool(info.id) if info is not None else (mine.name if mine else name)
        tk.Label(
            text, text=shown, font=(UI_FONT, 10, "bold"), bg=CLR["panel"], fg=CLR["fg"], anchor="w"
        ).pack(anchor="w")
        blurb = tk.Label(
            text,
            text=reason or about,
            font=(UI_FONT, 9),
            bg=CLR["panel"],
            fg=CLR["orange"] if reason else CLR["fgdim"],
            anchor="w",
            justify="left",
            wraplength=px(360),
        )
        blurb.pack(anchor="w", fill="x")
        self._wrap(text, blurb)
        return self.wire(card, lambda: self.open_tool(name))

    @staticmethod
    def _wrap(frame: tk.Frame, *labels: tk.Label) -> None:
        """Wrap *labels* to the width their card actually has."""

        def fit(event: tk.Event[tk.Misc]) -> None:
            width = max(px(120), event.width - px(6))
            for label in labels:
                if int(label.cget("wraplength")) != width:
                    label.configure(wraplength=width)

        frame.bind("<Configure>", fit, add=True)
