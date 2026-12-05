"""Text Blurrer: the list of what was found, beside the preview."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from functools import partial

from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.visuals.text_blur.items import Item, clock, where
from tabs.widgets import FlowBar, scroll_body


class FoundList:
    """The "Found" list beside the preview: a row for each box listed (*items()*),
    ticked when chosen; clicking a row shows it (*go_to(index)*), *find()*
    looks again, *changed()* after any choice, *drawn()* outlines them again."""

    def __init__(
        self,
        top: tk.Frame,
        items: Callable[[], list[Item]],
        *,
        changed: Callable[[], object],
        go_to: Callable[[int], object],
        find: Callable[[], object],
        drawn: Callable[[], object],
    ) -> None:
        self._items = items
        self._changed = changed
        self._go_to = go_to
        self._drawn = drawn  # the preview's outlines
        right = tk.Frame(top)
        right.pack(side="left", fill="both", expand=True, padx=px(12, 0))
        tk.Label(right, text=t("text_blur.found"), font=(UI_FONT, 10, "bold")).pack(anchor="w")
        holder = tk.Frame(right, relief="sunken", bd=1)
        holder.pack(fill="x")
        self.rows = scroll_body(holder, height=230)
        self.maybe_var = tk.BooleanVar(value=False)
        self.maybe_box = tk.Checkbutton(
            right, text=t("text_blur.show_less_certain", n=0), variable=self.maybe_var,
            command=self.relist,
        )  # fmt: skip
        self.maybe_box.pack(anchor="w")
        buttons = FlowBar(right, gap=4)  # wraps when the names run long
        buttons.pack(fill="x", pady=px(2))
        for label, cmd in (
            (t("text_blur.choose_all"), partial(self.choose_all, True)),
            (t("text_blur.choose_none"), partial(self.choose_all, False)),
            (t("text_blur.find_again"), find),
        ):
            buttons.add(tk.Button(buttons, text=label, relief="flat", command=cmd))

    def shown(self) -> list[int]:
        """Items listed and outlined: the sure ones (and the rest when asked)."""
        show_all = self.maybe_var.get()
        return [i for i, it in enumerate(self._items()) if it.sure or it.by_hand or show_all]

    def _describe(self, n: int, it: Item) -> str:
        what = t("text_blur.what.text") if it.textlike else t("text_blur.what.logo")
        if it.by_hand:
            what = t("text_blur.what.by_hand")
        end = clock(it.end) if it.end is not None else t("text_blur.to_the_end")
        return t(
            "text_blur.row",
            n=n,
            what=what,
            start=clock(it.start),
            end=end,
            where=where(it.x, it.y, it.w, it.h),
        )

    def relist(self) -> None:
        for child in self.rows.winfo_children():
            child.destroy()
        maybe = sum(1 for it in self._items() if not it.sure and not it.by_hand)
        self.maybe_box.config(text=t("text_blur.show_less_certain", n=maybe))
        for n, i in enumerate(self.shown(), 1):
            it = self._items()[i]
            row = tk.Frame(self.rows)
            row.pack(fill="x", anchor="w")
            tk.Checkbutton(row, variable=it.chosen, command=self._changed).pack(side="left")
            label = tk.Label(
                row,
                text=self._describe(n, it),
                anchor="w",
                cursor="hand2",
                font=(UI_FONT, 9, "bold" if it.chosen.get() else "normal"),
                fg=CLR["fg"] if it.sure or it.by_hand else CLR["fgdim"],
            )
            label.pack(side="left", fill="x")
            label.bind("<Button-1>", lambda _e, i=i: self._go_to(i))
        self._drawn()

    def choose_all(self, on: bool) -> None:
        for i in self.shown():
            self._items()[i].chosen.set(on)
        self._changed()
