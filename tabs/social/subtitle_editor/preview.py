"""Subtitle Editor: the video, with the subtitles as they are now drawn on it -
a frame at any moment (the slider, the , and . keys) or a line played live."""

from __future__ import annotations

import contextlib
import os
import shutil
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from core import subdoc
from core.i18n import t
from core.ops import subedit as se
from core.paths import temp_dir
from core.scaling import px
from core.subdoc import SubDoc
from tabs import framestep
from tabs.base_tab import CLR
from tabs.kit.tktyped import set_scale
from tabs.widgets import FramePreview


class SubPreview:
    """The preview; its Play button calls *on_play()*."""

    def __init__(self, parent: tk.Misc, on_play: Callable[[], object]) -> None:
        self.frame = tk.Frame(parent)
        self.view = FramePreview(self.frame, 480, 270)
        self.view.pack()
        self.view.on_play_end = self._play_ended
        self.duration = 0.0
        self.pos_var = tk.DoubleVar(value=0.0)
        self.slider = ttk.Scale(
            self.frame,
            from_=0,
            to=1,
            variable=self.pos_var,
            length=px(480),
            command=lambda _v: self.view.show(self.position),
        )
        self.slider.pack(fill="x")
        framestep.slider(self.slider, self.view)  # , and . step a frame
        row = tk.Frame(self.frame)
        row.pack(fill="x", pady=px(4, 0))
        self.play_btn = tk.Button(
            row,
            text=t("subtitle_editor.play_line"),
            relief="flat",
            cursor="hand2",
            command=on_play,
        )
        self.play_btn.pack(side="left")
        self.note = tk.Label(row, text=t("subtitle_editor.no_video"), fg=CLR["fgdim"])
        self.note.pack(side="left", padx=px(8))
        self._work: str | None = None
        self._files: list[str] = []  # the copies drawn on the preview, newest last
        self._made = 0

    # ── The video ────────────────────────────────────────────────────
    def load(self, path: str, duration: float, at: float) -> None:
        self.duration = max(duration, 0.01)
        self.slider.configure(to=self.duration)
        self.note.config(text="")
        self.pos_var.set(min(at, self.duration))
        self.view.load(path, duration, at)

    def unusable(self, message: str) -> None:
        self.view.clear()
        self.duration = 0.0
        self.note.config(text=message)

    @property
    def has_video(self) -> bool:
        return self.view.path is not None and self.duration > 0

    @property
    def position(self) -> float:
        return float(self.pos_var.get())

    def seek(self, seconds: float) -> None:
        if self.has_video:
            set_scale(self.slider, min(max(0.0, seconds), self.duration))

    # ── Playing one line ─────────────────────────────────────────────
    def play(self, start: float, end: float) -> None:
        """Play from *start* to a little after *end*, once (again: stop)."""
        if self.view.playing:
            self.view.stop()
            self._play_ended()
            return
        if not self.has_video:
            return
        self.seek(start)
        self.view.play(seconds=max(0.5, end - start + 0.3), loop=False)
        self.play_btn.config(text=t("subtitle_editor.stop_playing"))

    def _play_ended(self) -> None:
        self.play_btn.config(text=t("subtitle_editor.play_line"))

    # ── The subtitles drawn on it ────────────────────────────────────
    def show_doc(self, doc: SubDoc) -> None:
        """Draw *doc* as it is now (a fresh copy each time: a frame still being
        made keeps reading the copy it started with)."""
        if self._work is None:
            self._work = temp_dir("subeditor_")
        self._made += 1
        path = os.path.join(self._work, f"preview_{self._made}.{doc.fmt.value}")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(subdoc.render(doc))
        self._files.append(path)
        for old in self._files[:-3]:
            with contextlib.suppress(OSError):
                os.remove(old)
        self._files = self._files[-3:]
        self.view.set_filter(se.preview_filter(path), keep_time=True)

    def close(self) -> None:
        self.view.stop()
        if self._work:
            shutil.rmtree(self._work, ignore_errors=True)
            self._work = None
            self._files = []
