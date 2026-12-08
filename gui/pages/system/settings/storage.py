"""Settings: the Storage section - what the app keeps on disk (core/storage.py):
sizes, emptying the temporary files, cache and old logs, removing downloaded
models and add-ons one at a time."""

from __future__ import annotations

from PySide6.QtCore import Property, Signal, Slot

from core import storage, tasks
from core.hardware import open_in_explorer
from core.i18n import t_or
from core.settings_labels import PLACE_LABELS
from gui.kit import dialogs
from gui.pages.system.settings.part import Part

Measured = list[tuple[storage.Place, int, list[tuple[str, int]]]]


def _measure(places: list[storage.Place]) -> Measured:
    out: Measured = []
    for place in places:
        extra = storage.items(place) if not place.can_clear else []
        out.append((place, storage.size_of(place.path), extra))
    return out


class StoragePart(Part):
    """Each place, its size and where it is; what's chosen can be opened or emptied."""

    rowsChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.places = {p.key: p for p in storage.places()}
        self._rows: list[dict[str, object]] = []
        self._chosen = ""
        self._measured = False

    def on_show(self) -> None:
        if not self._measured:
            self.refresh()

    @Slot()
    def refresh(self) -> None:
        """Measure every place (in the background: a big models folder takes a moment)."""
        self._measured = True
        self.say(t_or("storage.measuring", "Measuring…"))
        tasks.submit(self._measure_all, on_done=self._show, name="Storage")

    def _measure_all(self) -> Measured:
        return _measure(list(self.places.values()))

    def _show(self, measured: Measured) -> None:
        rows: list[dict[str, object]] = []
        for place, size, extra in measured:
            rows.append(
                {
                    "iid": place.key,
                    "name": PLACE_LABELS[place.key],
                    "size": storage.human(size),
                    "where": place.path,
                    "child": False,
                }
            )
            rows += [
                {
                    "iid": f"{place.key}/{name}",
                    "name": name,
                    "size": storage.human(item_size),
                    "where": "",
                    "child": True,
                }
                for name, item_size in extra
            ]
        self._rows = rows
        self.rowsChanged.emit()
        total = sum(size for _p, size, _e in measured)
        self.say(t_or("storage.total", "In all: {size}").format(size=storage.human(total)))

    def _g_rows(self) -> list[dict[str, object]]:
        return self._rows

    def _g_chosen(self) -> str:
        return self._chosen

    def _s_chosen(self, iid: str) -> None:
        if iid != self._chosen:
            self._chosen = iid
            self.rowsChanged.emit()

    rows = Property("QVariantList", _g_rows, notify=rowsChanged)  # type: ignore[assignment]
    chosen = Property(str, _g_chosen, _s_chosen, notify=rowsChanged)  # type: ignore[assignment]

    def row(self, iid: str) -> dict[str, object] | None:
        return next((r for r in self._rows if r["iid"] == iid), None)

    def _picked(self) -> tuple[storage.Place, str] | None:
        if not self._chosen:
            return None
        key, _sep, name = self._chosen.partition("/")
        place = self.places.get(key)
        return (place, name) if place is not None else None

    @Slot()
    def openChosen(self) -> None:
        chosen = self._picked()
        if chosen is not None:
            open_in_explorer(chosen[0].path)

    @Slot()
    def emptyChosen(self) -> None:
        chosen = self._picked()
        if chosen is None:
            return
        place, name = chosen
        what = PLACE_LABELS[place.key]
        if name:
            question = t_or(
                "storage.remove_ask", "Remove {name}?  It can be downloaded again."
            ).format(name=name)
        elif place.can_clear:
            question = t_or("storage.empty_ask", "Empty {what}?").format(what=what)
        else:
            dialogs.showinfo(
                what, t_or("storage.pick_one", "Choose one of the things inside it to remove it.")
            )
            return
        if not dialogs.askyesno(what, question):
            return
        freed = storage.remove_item(place, name) if name else storage.clear(place)
        self.say(t_or("storage.freed", "Freed {size}.").format(size=storage.human(freed)), "ok")
        tasks.submit(self._measure_all, on_done=self._show, name="Storage")
