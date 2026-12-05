"""Timeline Editor: the page itself - made from its parts."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable

from core import timeline as tl
from tabs.timeline_editor.layout import LayoutPart


class TimelineEditorTab(LayoutPart):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.project = tl.Project.new()
        self.path = ""  # where the project was last saved
        self.media = []
        self._undo = []
        self._redo = []
        self._frame_job = None
        self._play_gen = 0
        self._player = None
        self._photo = None
        self.folder = ""
        self._clipboard = None
        self._saved = self.project.to_json()  # the project as last saved (or new)
        self._autosave_job = None
        self._build_ui()
        self._show_name()
        self.bind("<Destroy>", self._closing, add="+")

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (tabs/kit/contracts.py HasHotkeys)."""
        return {
            "play": self.toggle_play,
            "split": self.split,
            "delete": self.delete,
            "undo": self.undo,
            "redo": self.redo,
            "add_text": self.add_text,
            "zoom_in": lambda: self.canvas.set_zoom(self.canvas.zoom * 1.4),
            "zoom_out": lambda: self.canvas.set_zoom(self.canvas.zoom / 1.4),
            "new": self.new_project,
            "save": self.save_project,
            "to_main": lambda: self.place_selected("main"),
            "to_overlay": lambda: self.place_selected("overlay"),
            "to_music": lambda: self.place_selected("audio"),
            "frame_back": lambda: self.seek(self.position - 1 / self.project.fps),
            "frame_forward": lambda: self.seek(self.position + 1 / self.project.fps),
            "copy": self.copy,
            "paste": self.paste,
            "duplicate": self.duplicate,
            "ripple_delete": self.ripple_delete,
            "close_gaps": self.close_gaps,
            "detach_audio": self.detach_audio,
            "zoom_fit": self.zoom_fit,
        }

    def load_file(self, path: str) -> bool:
        """A dropped file: into the bin and, the first time, onto the main track."""
        if path.lower().endswith(".ffwtl"):
            self.open_project(path)
            return True
        self.add_to_bin(path)
        if not any(c for tr in self.project.tracks for c in tr.clips):
            self.place_later(path, "main")
        return True
