"""Text Blurrer: the list of what was found, beside the preview."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QObject, Signal, Slot

from core.i18n import t
from gui.kit.var import BooleanVar
from gui.pages.visuals.text_blur.items import Item, clock, where


class FoundList(QObject):
    """The "Found" list: a row for each box listed (*items()*), ticked when chosen;
    clicking a row shows it (*go_to(index)*), *find()* looks again, *changed()*
    after any choice, *drawn()* outlines them again."""

    page_part = True
    rowsChanged = Signal()

    def __init__(
        self,
        items: Callable[[], list[Item]],
        *,
        changed: Callable[[], object],
        go_to: Callable[[int], object],
        find: Callable[[], object],
        drawn: Callable[[], object],
    ) -> None:
        super().__init__()
        self._items = items
        self._changed = changed
        self._go_to = go_to
        self._find = find
        self._drawn = drawn  # the preview's outlines
        self.maybe_var = BooleanVar(False)
        self.maybe_var.trace_add("write", lambda *_: self.relist())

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
        self.rowsChanged.emit()
        self._drawn()

    # ── QML ──────────────────────────────────────────────────────────────────
    def _g_rows(self) -> list[dict[str, Any]]:
        items = self._items()
        return [
            {
                "index": i,
                "text": self._describe(n, items[i]),
                "chosen": items[i].chosen,
                "sure": items[i].sure or items[i].by_hand,
            }
            for n, i in enumerate(self.shown(), 1)
        ]

    def _g_maybe_text(self) -> str:
        maybe = sum(1 for it in self._items() if not it.sure and not it.by_hand)
        return t("text_blur.show_less_certain", n=maybe)

    def _g_maybe(self) -> QObject:
        return self.maybe_var

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    maybeText = Property(str, _g_maybe_text, notify=rowsChanged)  # type: ignore[assignment]
    maybe = Property(QObject, _g_maybe, constant=True)  # type: ignore[assignment]

    @Slot(int, bool)
    def tick(self, index: int, on: bool) -> None:
        items = self._items()
        if 0 <= index < len(items):
            items[index].chosen = on
            self._changed()

    @Slot(int)
    def show(self, index: int) -> None:
        if 0 <= index < len(self._items()):
            self._go_to(index)

    @Slot()
    def find_again(self) -> None:
        self._find()

    @Slot(bool)
    def choose_all(self, on: bool) -> None:
        for i in self.shown():
            self._items()[i].chosen = on
        self._changed()
