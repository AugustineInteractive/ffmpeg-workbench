"""Video Downloader: the Quality page - what to save as, the list of the video's
qualities (filtered by height) with what the chosen one means, and the download mode."""

from __future__ import annotations

import re
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from core.i18n import t, t_or
from core.ops import youtube as yto
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.widgets import fit_dropdown
from tabs.social.youtube.shared import (
    CODEC_NAMES,
    FORMAT_FILTERS,
    QUALITY_NOTES,
    SAVE_AS,
    TOP_CHOICES,
    TOP_LABELS,
)


def format_rows(formats: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The Quality list for a video's *formats*: (label, yt-dlp format) - the two
    top choices, then each height / frame rate / codec once, highest first."""
    vfmts = sorted(
        [f for f in formats if (f.get("vcodec") or "none") != "none" and f.get("height")],
        key=lambda f: (f.get("height", 0), f.get("fps") or 0),
        reverse=True,
    )
    rows = [(TOP_LABELS[code], fmt) for code, fmt in TOP_CHOICES]
    seen: set[tuple[int, int, str]] = set()
    for f in vfmts:
        h = f.get("height", 0)
        fps = int(f.get("fps") or 0)
        vc = (f.get("vcodec") or "?").split(".")[0]
        if (h, fps, vc) in seen:
            continue
        seen.add((h, fps, vc))
        fid = f.get("format_id", "?")
        ac = f.get("acodec") or "none"
        fs = f.get("filesize") or f.get("filesize_approx")
        fps_s = f"  {fps}fps" if fps else ""
        size_s = f"  ~{fs / 1_000_000:.0f} MB" if fs else ""
        label = f"{h}p{fps_s}  ·  {CODEC_NAMES.get(vc, vc)}{size_s}"
        rows.append((label, fid if ac and ac != "none" else yto.with_audio(fid, vc)))
    return rows


class QualityPage:
    """The first page.  *on_save_as*, *on_filter* and *on_mode* are the person's
    own clicks (the settings keep the other pages in step); *sound* answers the
    sound format when sound only is chosen, else None."""

    def __init__(
        self,
        page: tk.Misc,
        *,
        sound: Callable[[], str | None],
        on_save_as: Callable[[], object],
        on_filter: Callable[[], object],
        on_mode: Callable[[], object],
    ) -> None:
        self.options: list[tuple[str, str]] = []  # (label, yt-dlp format), once fetched
        self._sound = sound
        self._build_save_as(page, on_save_as)
        self._build_filter(page, on_filter)
        self._build_list(page)
        self._build_mode(page, on_mode)

    def _build_save_as(self, page: tk.Misc, on_save_as: Callable[[], object]) -> None:
        # one choice for video or sound only (mirrored by the Download Mode, the
        # Encode page's container and the Audio page)
        row = tk.Frame(page, bg=CLR["bg"])
        row.pack(fill="x", pady=px(0, 6))
        tk.Label(
            row, text=t("youtube.save_as"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fg"]
        ).pack(side="left")
        self.save_as = tk.StringVar(value=SAVE_AS["mp4"])
        box = ttk.Combobox(
            row,
            textvariable=self.save_as,
            values=list(SAVE_AS.values()),
            state="readonly",
            width=32,
            font=(UI_FONT, 9),
        )
        box.pack(side="left", padx=px(8))
        box.bind("<<ComboboxSelected>>", lambda _e: on_save_as())

    def _build_filter(self, page: tk.Misc, on_filter: Callable[[], object]) -> None:
        row = tk.Frame(page, bg=CLR["bg"])
        row.pack(fill="x", pady=px(0, 6))
        tk.Label(
            row, text=t("youtube.filter"), font=(UI_FONT, 9, "bold"), bg=CLR["bg"], fg=CLR["fgdim"]
        ).pack(side="left")
        self.filter = tk.StringVar(value="all")
        for code, label in FORMAT_FILTERS.items():
            tk.Radiobutton(
                row,
                text=label,
                variable=self.filter,
                value=code,
                font=(UI_FONT, 9),
                bg=CLR["bg"],
                fg=CLR["fg"],
                activebackground=CLR["bg"],
                selectcolor=CLR["panel"],
                command=on_filter,
            ).pack(side="left", padx=px(4))

    def _build_list(self, page: tk.Misc) -> None:
        """The qualities, the chosen one's size estimate, and what it means."""
        row = tk.Frame(page, bg=CLR["bg"])
        row.pack(fill="x")
        tk.Label(row, text=t("common.quality"), font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["fg"]).pack(
            side="left"
        )
        self.size = tk.StringVar(value="")
        tk.Label(
            row, textvariable=self.size, font=(UI_FONT, 9), bg=CLR["bg"], fg=CLR["orange"]
        ).pack(side="right")
        self.box = ttk.Combobox(row, state="readonly", width=40, font=(UI_FONT, 9))
        self.box["values"] = [t_or("youtube.fetch_info_first", "(fetch video info first)")]
        self.box.current(0)
        self.box.pack(side="left", padx=px(8), fill="x", expand=True)
        self.box.bind("<<ComboboxSelected>>", self._picked)
        fit_dropdown(self.box)
        self.note = tk.Label(
            page,
            text="",
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            justify="left",
            anchor="w",
            wraplength=px(640),
        )
        self.note.pack(fill="x", pady=px(2, 6))

    def _build_mode(self, page: tk.Misc, on_mode: Callable[[], object]) -> None:
        box = tk.LabelFrame(
            page,
            text=f"  {t('youtube.download_mode_section')}  ",
            font=(UI_FONT, 8, "bold"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
            bd=px(1),
            relief="solid",
            padx=px(10),
            pady=px(6),
        )
        box.pack(fill="x", pady=px(4, 0))
        self.mode = tk.StringVar(value="copy")
        for value, label in (
            ("copy", t("youtube.direct_copy_remux_to_chosen_container_no_re_enco")),
            ("encode", t("youtube.re_encode_download_best_ffmpeg_with_encode_setti")),
            ("audio", t("youtube.audio_only_yt_dlp_x_with_chosen_audio_format_bit")),
        ):
            tk.Radiobutton(
                box,
                text=label,
                variable=self.mode,
                value=value,
                font=(UI_FONT, 9),
                bg=CLR["bg"],
                fg=CLR["fg"],
                activebackground=CLR["bg"],
                selectcolor=CLR["panel"],
                command=on_mode,
            ).pack(anchor="w", pady=px(1))

    # ── The list ─────────────────────────────────────────────────────
    def chosen_format(self) -> str:
        """The yt-dlp format of the chosen row, found by its label: the list may
        be filtered, so its position says nothing."""
        return dict(self.options).get(self.box.get(), yto.SHARE)

    def _picked(self, _event: object = None) -> None:
        m = re.search(r"~([\d.]+\s*\w+)", self.box.get())
        self.size.set(f"~{m.group(1)}" if m else "")
        self.show_note()

    def show_formats(self, formats: list[dict[str, Any]]) -> None:
        if not formats:
            return
        self.options = format_rows(formats)
        self.box["values"] = [o[0] for o in self.options]
        self.box.current(0)
        self.size.set("")
        self.show_note()

    def apply_filter(self) -> None:
        """Only the rows of the filter's height (the top choices always)."""
        flt = self.filter.get()
        if not self.options:
            return
        shown = [
            label
            for label, _fmt in self.options
            if flt in ("all", "audio") or label.startswith(f"{flt}p")
        ]
        self.box["values"] = shown or [self.options[0][0]]
        self.box.current(0)
        self.size.set("")
        self.show_note()

    def show_sound_only(self, sound_only: bool) -> None:
        """Sound only has no picture to choose: the list says so and waits."""
        if sound_only:
            self.box.config(state="normal")
            self.box.set(t_or("youtube.best_sound", "Best sound the site has"))
            self.box.config(state="disabled")
            return
        self.box.config(state="readonly")
        if not self.options:
            self.box.set(t_or("youtube.fetch_info_first", "(fetch video info first)"))
        elif self.box.get() not in dict(self.options):
            self.apply_filter()

    def show_note(self) -> None:
        """What the chosen row means (or that sound only takes the best sound)."""
        sound = self._sound()
        if sound is not None:
            text = QUALITY_NOTES["audio"].format(fmt=sound.upper())
        elif not self.options:
            text = ""
        else:
            fmt = self.chosen_format()
            code = next((c for c, f in dict(TOP_CHOICES).items() if f == fmt), "stream")
            text = QUALITY_NOTES[code]
        self.note.config(text=text)
