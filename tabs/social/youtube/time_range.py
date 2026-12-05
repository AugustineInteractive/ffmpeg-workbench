"""Video Downloader: the "Time range" box - download only a section, picked by
its times or from the video's chapters."""

from __future__ import annotations

import tkinter as tk
from typing import Any

from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, MONO_FONT, UI_FONT
from tabs.kit.time_fields import RangePicker
from tabs.kit.tktyped import linked_scrollbar, selected_rows
from tabs.social.youtube.shared import fmt_dur


class TimeRange:
    """Trim on/off with its start and end, and the chapter list beside them."""

    def __init__(self, root: tk.Misc) -> None:
        box = tk.LabelFrame(
            root,
            text=t("youtube.time_range"),
            padx=px(10),
            pady=px(8),
            font=(UI_FONT, 9, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            bd=px(1),
            relief="solid",
        )
        box.pack(fill="x", padx=px(20), pady=px(0, 8))
        left = tk.Frame(box, bg=CLR["bg"])
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(box, bg=CLR["bg"])
        right.pack(side="right", fill="y", padx=px(16, 0))
        self._build_trim(left)
        self._build_chapters(right)

    def _build_trim(self, left: tk.Frame) -> None:
        """Download only a section: on/off and its start and end."""
        row = tk.Frame(left, bg=CLR["bg"])
        row.pack(fill="x")
        self.trim = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row,
            text=t("youtube.trim_section_only"),
            variable=self.trim,
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fg"],
            activebackground=CLR["bg"],
            selectcolor=CLR["panel"],
            command=self.follow_trim,
        ).pack(side="left")
        tk.Label(row, text=t("youtube.from"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left", padx=px(16, 0)
        )
        self.section = RangePicker(row, start="00:00:00", end="00:00:00", joiner=t("youtube.to"))
        self.section.pack(side="left", padx=px(4))
        for entry in (self.section.start.entry, self.section.end.entry):
            entry.config(state="disabled", font=(MONO_FONT, 9), width=10)
        tk.Label(
            row, text=t("youtube.hh_mm_ss"), font=(UI_FONT, 8), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left", padx=px(4, 0))

    def _build_chapters(self, right: tk.Frame) -> None:
        """The video's chapters, to pick a section from."""
        tk.Label(
            right,
            text=t("youtube.chapters_click_to_set_trim_range"),
            font=(UI_FONT, 8),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(anchor="w")
        frame = tk.Frame(right, bg=CLR["bg"])
        frame.pack(fill="both", expand=True)
        self.chapter_list = tk.Listbox(
            frame,
            height=4,
            width=44,
            bg=CLR["input_bg"],
            fg=CLR["input_fg"],
            font=(MONO_FONT, 8),
            selectbackground=CLR["accent"],
            selectforeground="white",
            relief="flat",
            highlightthickness=px(1),
            highlightbackground=CLR["border"],
        )
        sb = linked_scrollbar(frame, self.chapter_list)
        self.chapter_list.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.chapter_list.bind("<<ListboxSelect>>", self._chapter_picked)
        self.chapters: list[dict[str, Any]] = []

    def follow_trim(self) -> None:
        state = "normal" if self.trim.get() else "disabled"
        self.section.start.entry.config(state=state)
        self.section.end.entry.config(state=state)

    def show_chapters(self, chapters: list[dict[str, Any]]) -> None:
        self.chapters = chapters
        self.chapter_list.delete(0, tk.END)
        for ch in chapters:
            self.chapter_list.insert(
                tk.END, f"{fmt_dur(ch.get('start_time', 0))}  {ch.get('title', '')}"
            )

    def set_length(self, seconds: float) -> None:
        """A newly read video ends the range at its end."""
        self.section.end.var.set(fmt_dur(seconds))

    def _chapter_picked(self, _event: object = None) -> None:
        sel = selected_rows(self.chapter_list)
        if not sel:
            return
        idx = sel[0]
        if idx < len(self.chapters):
            chap = self.chapters[idx]
            self.trim.set(True)
            self.follow_trim()
            self.section.start.var.set(fmt_dur(chap.get("start_time", 0)))
            self.section.end.var.set(fmt_dur(chap.get("end_time", 0)))

    def span(self) -> tuple[float, float] | None:
        """The section to download, None for the whole video.  ValueError (its
        message for the person) when a time can't be read or the end is missing."""
        if not self.trim.get():
            return None
        start, end = self.section.span()
        if end is None:
            raise ValueError(t("youtube.say_where_the_section_ends"))
        return start, end
