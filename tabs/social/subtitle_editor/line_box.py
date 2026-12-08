"""Subtitle Editor: the chosen line's start, end and words, changed as they are typed."""

from __future__ import annotations

import contextlib
import tkinter as tk
from collections.abc import Callable

from core.i18n import t
from core.scaling import px
from core.subdoc import Cue
from tabs.base_tab import CLR, UI_FONT, form_row
from tabs.kit.time_fields import MomentPicker, Source

TYPING_PAUSE = 500  # ms after the last key before a typed change is made


class LineBox:
    """Shows one line (:meth:`show`); *on_times()* / *on_text()* are told when
    its times or words were changed by typing (after a pause, or at once on
    Enter, leaving the box, or :meth:`flush`) - they read :attr:`row`,
    :meth:`times` and :meth:`text`."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        source: Source,
        here: Callable[[], float | None],
        on_times: Callable[[], object],
        on_text: Callable[[], object],
    ) -> None:
        self.box = tk.LabelFrame(
            parent, text=t("subtitle_editor.this_line"), padx=px(10), pady=px(6)
        )
        self.row: int | None = None
        self._on = {"times": on_times, "text": on_text}
        self._jobs: dict[str, str] = {}
        self._filling = False
        self._here = here
        self.start = MomentPicker(
            self.box,
            width=12,
            source=source,
            here=lambda: self._here_or("start"),
            on_change=lambda: self._typed("times"),
            tip=t("subtitle_editor.start_here_tip"),
        )
        self.end = MomentPicker(
            self.box,
            width=12,
            source=source,
            here=lambda: self._here_or("end"),
            on_change=lambda: self._typed("times"),
            tip=t("subtitle_editor.end_here_tip"),
        )
        self.length = tk.Label(self.box, text="", fg=CLR["fgdim"])
        to = tk.Label(self.box, text=t("subtitle_editor.to"))
        form_row(
            self.box, 0, t("subtitle_editor.shown_from"), self.start, to, self.end, self.length
        )
        self.words = tk.Text(
            self.box, height=3, width=46, wrap="word", undo=False, font=(UI_FONT, 11)
        )
        form_row(self.box, 1, t("subtitle_editor.words"), self.words)
        self.problem = tk.Label(self.box, text="", fg=CLR["red"], anchor="w", justify="left")
        self.problem.grid(row=2, column=1, sticky="w")
        hint = tk.Label(
            self.box,
            text=t("subtitle_editor.line_hint"),
            fg=CLR["fgdim"],
            justify="left",
            wraplength=px(500),
        )
        hint.grid(row=3, column=0, columnspan=2, sticky="w")
        for entry in (self.start.entry, self.end.entry):
            entry.bind("<Return>", lambda _e: self.flush())
            entry.bind("<FocusOut>", lambda _e: self.flush())
        self.words.bind("<<Modified>>", lambda _e: self._words_modified())
        self.words.bind("<FocusOut>", lambda _e: self.flush())
        self.set_enabled(False)

    # ── Showing a line ───────────────────────────────────────────────
    def show(self, row: int | None, c: Cue | None) -> None:
        """Show line *row* (None: no line chosen); changes still waiting are made first."""
        self.flush()
        self.row = row if c is not None else None
        self.set_enabled(True)  # a disabled box can't be filled
        self._filling = True
        try:
            self.start.set(c.start / 1000 if c else None)
            self.end.set(c.end / 1000 if c else None)
            self.words.delete("1.0", "end")
            if c is not None:
                self.words.insert("1.0", c.text)
            self.words.edit_modified(False)
        finally:
            self._filling = False
        self.say("")
        self.show_length(c)
        self.set_enabled(c is not None)

    def show_length(self, c: Cue | None) -> None:
        text = t("subtitle_editor.length_s", seconds=f"{c.duration / 1000:.2f}") if c else ""
        self.length.config(text=text)

    def set_enabled(self, on: bool) -> None:
        state = "normal" if on else "disabled"
        for w in (self.start.entry, self.end.entry, self.words):
            w.configure(state=state)

    def say(self, problem: str) -> None:
        """Show why a typed change can't be made ("" when it can)."""
        self.problem.config(text=problem)

    def _here_or(self, which: str) -> float:
        """The preview's moment for ◉ - or, with no video, the time as it is."""
        at = self._here()
        if at is not None:
            return at
        picker = self.start if which == "start" else self.end
        try:
            return picker.seconds(0.0) or 0.0
        except ValueError:
            return 0.0

    # ── What was typed ───────────────────────────────────────────────
    def times(self) -> tuple[int, int]:
        """(start, end) in ms - ValueError with a sentence when one isn't a time."""
        start = self.start.seconds(None, t("subtitle_editor.start"))
        end = self.end.seconds(None, t("subtitle_editor.end"))
        if start is None or end is None:
            raise ValueError(t("subtitle_editor.end_after_start"))
        return round(start * 1000), round(end * 1000)

    def text(self) -> str:
        return self.words.get("1.0", "end-1c")

    def _words_modified(self) -> None:
        if self.words.edit_modified():
            self.words.edit_modified(False)
            self._typed("text")

    def _typed(self, what: str) -> None:
        if self._filling or self.row is None:
            return
        job = self._jobs.pop(what, None)
        if job is not None:
            with contextlib.suppress(tk.TclError):
                self.box.after_cancel(job)
        self._jobs[what] = self.box.after(TYPING_PAUSE, self._fire, what)

    def _fire(self, what: str) -> None:
        self._jobs.pop(what, None)
        self._on[what]()

    def flush(self) -> None:
        """Make the changes still waiting for a pause in the typing, now."""
        self._words_modified()  # typed, but Tk hasn't said so yet
        for what in list(self._jobs):
            job = self._jobs.pop(what)
            with contextlib.suppress(tk.TclError):
                self.box.after_cancel(job)
            self._on[what]()
