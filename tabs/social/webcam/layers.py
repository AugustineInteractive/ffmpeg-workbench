"""Webcam Studio: the layer stack beside the preview - one row a layer, in the
order they are seen (the top row is in front), each saying what it shows,
with 👁 to hide or show it and ▲ ▼ to move it to the front or the back.
Clicking a row chooses the layer every settings tab below edits."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from typing import Any, NamedTuple

from core.i18n import t
from core.scaling import px
from core.webcam import stack as st
from tabs.base_tab import CLR, UI_FONT, add_tooltip

ICONS = {"camera": "📷", "video": "🎞", "videos": "🎞", "picture": "🖼", "off": ""}


class LayerActions(NamedTuple):
    """What the rows' buttons do (each given the layer's key)."""

    select: Callable[[int], object]
    move: Callable[[int, int], object]  # key, +1 towards the front / -1 the back
    toggle: Callable[[int], object]
    remove: Callable[[int], object]
    add: Callable[[], object]


def what(source: st.SourceChoice, cameras: Sequence[Any] = ()) -> str:
    """A layer's row text: what it shows, plainly ("📷 Camera: HD Webcam")."""
    kind, detail = st.describe(source)
    if kind == "camera":
        found = st.camera_named(cameras, detail) if cameras else None
        name = found.label if found is not None else detail
        return t("webcam.row_camera", name=st.short(name)) if name else t("webcam.what_camera")
    if kind == "videos":
        return t("webcam.row_videos", n=detail)
    if kind == "off":
        return t("webcam.row_off")
    name = st.short(detail) if detail else t("webcam.no_file")
    return t(f"webcam.row_{kind}", name=name)


def kind_name(source: st.SourceChoice) -> str:
    """Just what kind of layer it is ("📷 Camera", "🎞 Video", "Nothing (empty)")."""
    kind, _detail = st.describe(source)
    return t(f"webcam.what_{kind}")


def where(stack: st.Stack, key: int) -> str:
    """Where a layer is, in words ("in front", "at the back, hidden")."""
    place = t(f"webcam.where_{stack.where(key)}")
    if not stack.get(key).look.get("visible", True):
        return t("webcam.where_hidden", where=place)
    return place


def editing(stack: st.Stack, whole_video: bool = False) -> str:
    """The line over the settings tabs: which layer they edit ("Editing: 📷
    Camera (in front)"), or - on a tab for the whole video - that it is."""
    if whole_video:
        return t("webcam.editing_all")
    layer = stack.selected
    return t("webcam.editing", what=kind_name(layer.source), where=where(stack, layer.key))


class _Row:
    """One layer's row."""

    def __init__(self, parent: tk.Misc, key: int, actions: LayerActions) -> None:
        self.key = key
        self.frame = tk.Frame(parent, highlightthickness=px(2), bd=0, cursor="hand2")
        self.eye = tk.Button(
            self.frame, text="👁", relief="flat", width=2, command=lambda: actions.toggle(key)
        )
        self.eye.pack(side="left")
        self.name = tk.Label(self.frame, text="", anchor="w", padx=px(4), font=(UI_FONT, 10))
        self.name.pack(side="left", fill="x", expand=True)
        self.remove = tk.Button(
            self.frame, text="✕", relief="flat", width=2, command=lambda: actions.remove(key)
        )
        self.down = tk.Button(
            self.frame, text="▼", relief="flat", width=2, command=lambda: actions.move(key, -1)
        )
        self.up = tk.Button(
            self.frame, text="▲", relief="flat", width=2, command=lambda: actions.move(key, 1)
        )
        for button in (self.remove, self.down, self.up):
            button.pack(side="right")
        for w in (self.frame, self.name):
            w.bind("<Button-1>", lambda _e: actions.select(key))
        add_tooltip(self.eye, t("webcam.tip_eye"))
        add_tooltip(self.up, t("webcam.tip_up"))
        add_tooltip(self.down, t("webcam.tip_down"))
        add_tooltip(self.remove, t("webcam.tip_remove"))

    def show(self, stack: st.Stack, cameras: Sequence[Any]) -> None:
        layer = stack.get(self.key)
        chosen = stack.chosen == self.key
        visible = bool(layer.look.get("visible", True))
        bg = CLR["panel"] if chosen else CLR["bg"]
        self.frame.configure(
            bg=bg,
            highlightbackground=CLR["accent"] if chosen else CLR["border"],
            highlightcolor=CLR["accent"] if chosen else CLR["border"],
        )
        text = what(layer.source, cameras)
        self.name.configure(
            text=text if visible else t("webcam.row_hidden", what=text),
            bg=bg,
            fg=CLR["fg"] if visible else CLR["fgdim"],
            font=(UI_FONT, 10, "bold") if chosen else (UI_FONT, 10),
        )
        self.eye.configure(text="👁" if visible else "◌", fg=CLR["fg"] if visible else CLR["fgdim"])
        for button in (self.eye, self.up, self.down, self.remove):
            button.configure(bg=bg)
        self.up.configure(state="normal" if stack.can_move(self.key, 1) else "disabled")
        self.down.configure(state="normal" if stack.can_move(self.key, -1) else "disabled")
        if len(stack.layers) > 2:
            self.remove.pack(side="right", before=self.down)
        else:
            self.remove.pack_forget()


class LayerList(tk.LabelFrame):
    """The stack of layers (a box beside the preview)."""

    def __init__(self, parent: tk.Misc, stack: st.Stack, actions: LayerActions) -> None:
        super().__init__(parent, text=f" {t('webcam.layers')} ", padx=px(6), pady=px(4))
        self._stack = stack
        self._actions = actions
        self.cameras: list[Any] = []
        head = tk.Frame(self)
        head.pack(fill="x")
        tk.Label(head, text=t("webcam.stack_hint"), fg=CLR["fgdim"], font=(UI_FONT, 8)).pack(
            side="right"
        )
        self.add_button = tk.Button(
            head, text=t("webcam.add_layer"), relief="flat", command=actions.add
        )
        self.add_button.pack(side="left")
        self._box = tk.Frame(self)
        self._box.pack(fill="x", pady=px(2, 0))
        self.rows: list[_Row] = []
        self.under = tk.Frame(self)  # for what goes under the rows (the layout)
        self.under.pack(fill="x", pady=px(4, 0))
        self.refresh()

    def refresh(self) -> None:
        """Show the stack as it is now (rows made or let go as layers come and go)."""
        keys = [layer.key for layer in self._stack.front_first()]
        if [row.key for row in self.rows] != keys:
            by_key = {row.key: row for row in self.rows}
            for row in self.rows:
                row.frame.pack_forget()
                if row.key not in keys:
                    row.frame.destroy()
            self.rows = [by_key.get(k) or _Row(self._box, k, self._actions) for k in keys]
            for row in self.rows:
                row.frame.pack(fill="x", pady=px(1))
        for row in self.rows:
            row.show(self._stack, self.cameras)
        full = len(self._stack.layers) >= st.MOST_LAYERS
        self.add_button.configure(state="disabled" if full else "normal")

    def key_at(self, widget: tk.Misc | None) -> int | None:
        """The layer whose row *widget* is in (None: not in a row)."""
        frames = {str(row.frame): row.key for row in self.rows}
        while widget is not None:
            if str(widget) in frames:
                return frames[str(widget)]
            widget = widget.master
        return None
