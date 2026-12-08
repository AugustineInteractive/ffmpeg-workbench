"""
tabs/kit/reorder.py - the ⇅ beside a drop-down: put its choices in your own order.

Once a tool page is built (the header's "★ My presets" settles it,
tabs/kit/my_presets.py), every read-only drop-down on it that shows a setting
can be reordered: a small ⇅ beside it opens "Reorder drop-down menu?"
(tabs/kit/reorder_dialog.py).  The entry at the top is the one the tool starts
with: when the page opens it is chosen, as if picked by hand (one of the
person's own ★ presets is put back), unless the page's settings were already
put back by then (a job file, a Builder step).

The ⇅ is always shown beside a tool's own preset drop-down (the one that also
lists the person's ★ presets); beside any other drop-down it appears while the
pointer is on the drop-down or it has the keyboard focus (Shift+F10 opens the
dialog from the keyboard): forty ⇅ on a page would be clutter.  It is placed
over the page (never laid out), just right of the drop-down where that space is
free, else inside the drop-down just left of its arrow, so no page moves.

What the order means, and how it is kept, is core/dropdown_order.py.  A
drop-down whose order carries meaning (a file's tracks, read by position) is
left alone: :func:`keep_order`.
"""

from __future__ import annotations

import contextlib
import logging
import tkinter as tk
from collections.abc import Iterator
from tkinter import ttk

from core import dropdown_order as order
from core import user_presets as up
from core.i18n import t
from core.scaling import px
from core.skins import UI_FONT
from tabs.kit import my_presets as mp
from tabs.kit import settings_capture as sc
from tabs.kit.reorder_dialog import ReorderDialog
from tabs.kit.tktyped import combo_values, raise_above

logger = logging.getLogger("crossfader.reorder")

#: The bind tag every reorderable drop-down carries (its own bindings stay as they were).
TAG = "Reorderable"
#: Every reorderable drop-down, by its path (tests find them here).
SPOTS: dict[str, Reorderable] = {}
#: Drop-downs whose order means something (by path): never reordered.
_FIXED: set[str] = set()
#: How long the ⇅ stays once the pointer has left (ms), so it can be reached.
_LINGER = 900


def keep_order(combo: ttk.Combobox) -> None:
    """Never offer to reorder *combo* (its choices are read by their position)."""
    _FIXED.add(str(combo))


def _colours() -> tuple[str, str]:
    from tabs.base_tab import CLR

    return CLR["fgdim"], CLR["accent"]


class Reorderable:
    """One drop-down that can be reordered: its ⇅, and the order it shows."""

    def __init__(self, page: tk.Misc, combo: ttk.Combobox, name: str, always: bool) -> None:
        self.page, self.combo, self.name, self.always = page, combo, name, always
        self.base: list[str] = combo_values(combo)  # the tool's own order
        self.shown: list[str] = list(self.base)  # what was last put in the drop-down
        self.icon: tk.Label | None = None
        self._hide_job: str | None = None
        SPOTS[str(combo)] = self
        combo.bindtags((TAG, *combo.bindtags()))
        if always:
            self.make_icon()

    # ── the order ────────────────────────────────────────────────────────────

    def refresh(self) -> bool:
        """Show the choices in the person's order (the tool may have changed its
        choices since: they become its own order).  True when there is one."""
        values = combo_values(self.combo)
        if values != self.shown:
            self.base = values
        saved = order.saved(self.name)
        want = order.ordered(self.base, saved, mp.MINE) if saved else list(self.base)
        if want != values:
            self.combo.configure(values=want)
        self.shown = want
        return bool(saved)

    def choose_top(self) -> None:
        """Choose the entry at the top, as if picked by hand."""
        values = combo_values(self.combo)
        if not values or self.combo.get() == values[0]:
            return
        top = values[0]
        if top.startswith(mp.MINE):
            preset = up.find(mp.tool_key(self.page), top[len(mp.MINE) :])
            if preset is not None:
                mp.apply(self.page, preset)
                self.combo.set(top)
            return
        self.combo.set(top)
        self.combo.event_generate("<<ComboboxSelected>>")

    def open_dialog(self) -> ReorderDialog:
        self.refresh()
        return ReorderDialog(self.page, self.shown, self.base, self.save, current=self.combo.get())

    def save(self, items: list[str]) -> None:
        """Keep *items* as this drop-down's order (the tool's own: forgotten)."""
        own = order.identities(self.base, mp.MINE)
        try:
            order.save(self.name, order.identities(items, mp.MINE), own)
        except OSError as exc:
            from tkinter import messagebox

            messagebox.showerror(t("reorder.title"), str(exc), parent=self.combo)
            return
        self.refresh()

    # ── the ⇅ ────────────────────────────────────────────────────────────────

    def make_icon(self) -> tk.Label:
        if self.icon is None:
            from tabs.base_tab import add_tooltip

            dim, _accent = _colours()
            icon = tk.Label(
                self.combo.master, text="⇅", font=(UI_FONT, 11, "bold"), fg=dim,
                cursor="hand2", takefocus=0, padx=px(1), pady=0, bd=0, highlightthickness=0,
            )  # fmt: skip
            icon.bind("<Button-1>", lambda _e: self.open_dialog())
            icon.bind("<Enter>", lambda _e: self._hover(True), add=True)
            icon.bind("<Leave>", lambda _e: self._hover(False), add=True)
            add_tooltip(icon, t("reorder.tip"))
            self.icon = icon
        return self.icon

    def show(self) -> None:
        self._cancel_hide()
        self.place()

    def place(self) -> None:
        """Put the ⇅ beside the drop-down (right of it when there's room, else
        inside it, left of its arrow)."""
        combo = self.combo
        if not combo.winfo_ismapped() or combo.winfo_width() <= 1:
            return
        icon = self.make_icon()
        gap = px(3)
        if _room_right(combo, icon, gap):
            icon.configure(bg=_background(combo.master))
            icon.place(
                in_=combo, relx=1.0, rely=0.5, x=gap, y=0, anchor="w",
                height=icon.winfo_reqheight(),
            )  # fmt: skip
        else:  # inside the field: no taller than it, so the box's border stays whole
            icon.configure(bg=_field(combo))
            inner = max(1, combo.winfo_height() - 2 * px(2))
            icon.place(
                in_=combo, relx=1.0, rely=0.5, x=-_arrow_width(combo) - px(2), y=0,
                anchor="e", height=min(icon.winfo_reqheight(), inner),
            )  # fmt: skip
        raise_above(icon, combo)

    def hide_soon(self) -> None:
        if self.always or self.icon is None:
            return
        self._cancel_hide()
        self._hide_job = self.combo.after(_LINGER, self._hide_if_left)

    def _cancel_hide(self) -> None:
        if self._hide_job is not None:
            with contextlib.suppress(tk.TclError):
                self.combo.after_cancel(self._hide_job)
            self._hide_job = None

    def _hide_if_left(self) -> None:
        self._hide_job = None
        if self.icon is None or self.always:
            return
        with contextlib.suppress(tk.TclError, KeyError):
            under = self.combo.winfo_containing(*self.combo.winfo_pointerxy())
            if str(under) in (str(self.combo), str(self.icon)) or str(
                self.combo.focus_get()
            ) == str(self.combo):
                return
        with contextlib.suppress(tk.TclError):
            self.icon.place_forget()

    def _hover(self, inside: bool) -> None:
        dim, accent = _colours()
        with contextlib.suppress(tk.TclError):
            if self.icon is not None:
                self.icon.configure(fg=accent if inside else dim)
        if inside:
            self._cancel_hide()
        else:
            self.hide_soon()

    def forget(self) -> None:
        self._cancel_hide()
        SPOTS.pop(str(self.combo), None)


# ── where the ⇅ goes ─────────────────────────────────────────────────────────


def _background(widget: tk.Misc) -> str:
    try:
        return str(widget.cget("background"))
    except tk.TclError:  # a ttk box: its style's
        style = ttk.Style(widget)
        name = str(widget.cget("style")) or widget.winfo_class()
        return str(style.lookup(name, "background")) or _field(widget)


def _field(combo: tk.Misc) -> str:
    from tabs.base_tab import CLR

    style = ttk.Style(combo)
    with contextlib.suppress(tk.TclError):
        name = str(combo.cget("style")) or "TCombobox"
        found = str(style.lookup(name, "fieldbackground", ["readonly"]))
        if found:
            return found
    return CLR["input_bg"]


def _arrow_width(combo: ttk.Combobox) -> int:
    """How wide *combo*'s arrow is, on screen."""
    w, h = combo.winfo_width(), combo.winfo_height()
    with contextlib.suppress(tk.TclError):
        for x in range(w - 2, max(0, w - 3 * h), -1):
            if "arrow" not in str(combo.identify(x, h // 2)):
                return w - x
    return h


def _solid(box: tk.Misc, skip: set[str]) -> Iterator[tk.Misc]:
    """What shows inside *box* (into plain frames, which only hold things)."""
    for w in box.winfo_children():
        if str(w) in skip or not w.winfo_ismapped():
            continue
        if isinstance(w, (tk.Frame, ttk.Frame)) and not isinstance(w, tk.Toplevel):
            yield from _solid(w, skip)
        else:
            yield w


def _room_right(combo: ttk.Combobox, icon: tk.Label, gap: int) -> bool:
    """True when the ⇅ fits just right of *combo* without covering anything."""
    box = combo.master
    iw, ih = icon.winfo_reqwidth(), icon.winfo_reqheight()
    x0 = combo.winfo_rootx() + combo.winfo_width() + gap
    y0 = combo.winfo_rooty() + (combo.winfo_height() - ih) // 2
    if x0 + iw > box.winfo_rootx() + box.winfo_width():
        return False
    skip = {str(combo), str(icon), *(str(s.icon) for s in SPOTS.values() if s.icon is not None)}
    for w in _solid(box, skip):
        wx, wy = w.winfo_rootx(), w.winfo_rooty()
        if (
            wx < x0 + iw
            and x0 < wx + w.winfo_width()
            and wy < y0 + ih
            and y0 < wy + w.winfo_height()
        ):
            return False
    return True


# ── finding them on a page ───────────────────────────────────────────────────


def rearrange(combo: ttk.Combobox) -> None:
    """*combo*'s choices were just set anew: put them in the person's order."""
    spot = SPOTS.get(str(combo))
    if spot is not None:
        spot.refresh()


def _combos(page: tk.Misc) -> Iterator[ttk.Combobox]:
    stack: list[tk.Misc] = [page]
    while stack:
        w = stack.pop()
        stack.extend(reversed(w.winfo_children()))
        if isinstance(w, ttk.Combobox):
            yield w


def _reorderable(combo: ttk.Combobox) -> bool:
    """A drop-down of fixed choices (not one to type into, nor one filled later)."""
    if str(combo) in _FIXED or str(combo) in SPOTS:
        return False
    with contextlib.suppress(tk.TclError):
        return str(combo.cget("state")) != "normal" and len(combo_values(combo)) >= 2
    return False


def attach(page: tk.Misc) -> list[Reorderable]:
    """Make every fixed drop-down on the built tool *page* reorderable, and choose
    each one's top entry where the person has put one there."""
    tool = mp.tool_key(page)
    if tool in mp.NOT_TOOLS:
        return []
    _bind_tag(page)
    names = {str(v): k for k, v in sc.variables(page).items()}
    presets = {str(c) for c in mp.preset_dropdowns(page)}
    restored = sc.was_restored(page)
    made: list[Reorderable] = []
    for combo in _combos(page):
        name = names.get(str(combo.cget("textvariable")))
        if not name or not _reorderable(combo):
            continue
        spot = Reorderable(page, combo, order.key(tool, name), str(combo) in presets)
        made.append(spot)
        try:
            if spot.refresh() and not restored:
                spot.choose_top()
        except Exception:  # a page's own handler: logged, the other drop-downs still settle
            logger.exception("%s: choosing the top of %s failed", tool, name)
    return made


def _spot(e: tk.Event[tk.Misc]) -> Reorderable | None:
    return SPOTS.get(str(e.widget))


def _on_show(e: tk.Event[tk.Misc]) -> None:
    if (spot := _spot(e)) is not None:
        spot.show()


def _on_leave(e: tk.Event[tk.Misc]) -> None:
    if (spot := _spot(e)) is not None:
        spot.hide_soon()


def _on_moved(e: tk.Event[tk.Misc]) -> None:
    spot = _spot(e)
    if spot is not None and (spot.always or (spot.icon is not None and spot.icon.winfo_ismapped())):
        spot.combo.after_idle(spot.place)  # once what's beside it has its place too


def _on_open(e: tk.Event[tk.Misc]) -> None:
    """The list is about to show: in the person's order (the tool may have changed it)."""
    if (spot := _spot(e)) is not None:
        spot.refresh()


def _on_key(e: tk.Event[tk.Misc]) -> str | None:
    if (spot := _spot(e)) is not None:
        spot.open_dialog()
        return "break"
    return None


def _on_gone(e: tk.Event[tk.Misc]) -> None:
    if (spot := _spot(e)) is not None:
        spot.forget()


def _bind_tag(widget: tk.Misc) -> None:
    for sequence, fn in (
        ("<Enter>", _on_show),
        ("<FocusIn>", _on_show),
        ("<Leave>", _on_leave),
        ("<FocusOut>", _on_leave),
        ("<Map>", _on_moved),
        ("<Configure>", _on_moved),
        ("<ButtonPress-1>", _on_open),
        ("<KeyPress-Down>", _on_open),
        ("<Shift-F10>", _on_key),
        ("<Destroy>", _on_gone),
    ):
        widget.bind_class(TAG, sequence, fn)
