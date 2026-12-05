"""Start page: the file area - drop a file in (or click to choose one); once one
is in, its name and what it is, and ✕ to let it go."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from typing import TYPE_CHECKING

from core import catalog
from core.i18n import t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.system.start.cards import mix

if TYPE_CHECKING:
    from core import ffmpeg as ff


class DropArea:
    """*choose* when it's clicked, *clear* when ✕ is."""

    def __init__(
        self, row: tk.Misc, choose: Callable[[], object], clear: Callable[[], object]
    ) -> None:
        self._clear = clear
        self.canvas = tk.Canvas(
            row, height=px(118), bg=CLR["bg"], highlightthickness=0, cursor="hand2"
        )
        self.canvas.pack(side="left", fill="x", expand=True)
        self.canvas.bind("<Button-1>", lambda _e: choose())

    def draw(self, file: tuple[str, ff.MediaInfo] | None, error: str = "") -> None:
        """The file chosen (and what it is), or where to drop one (*error*: why the last didn't work)."""
        c = self.canvas
        c.delete("all")
        w, h = max(c.winfo_width(), px(200)), int(c["height"])
        if file:
            path, info = file
            c.create_rectangle(
                px(1),
                px(1),
                w - px(2),
                h - px(2),
                outline=CLR["accent"],
                fill=CLR["panel"],
                width=px(1),
            )
            kind = "🎞" if info.has_video else "🎵"
            c.create_text(px(26), h / 2, text=kind, font=(UI_FONT, 26), fill=CLR["fg"], anchor="w")
            c.create_text(
                px(82),
                h / 2 - px(16),
                text=os.path.basename(path),
                font=(UI_FONT, 12, "bold"),
                fill=CLR["fg"],
                anchor="w",
                width=w - px(200),
            )
            c.create_text(
                px(82),
                h / 2 + px(10),
                text=catalog.describe(info),
                font=(UI_FONT, 10),
                fill=CLR["fgdim"],
                anchor="w",
                width=w - px(200),
            )
            c.create_text(
                px(82),
                h / 2 + px(32),
                text=t("start.click_to_choose_another_file"),
                font=(UI_FONT, 9),
                fill=CLR["fgdim"],
                anchor="w",
            )
            clear = c.create_text(
                w - px(22), px(20), text="✕", font=(UI_FONT, 12), fill=CLR["fgdim"], anchor="e"
            )
            c.tag_bind(clear, "<Button-1>", lambda _e: (self._clear(), "break")[1])
            return
        c.create_rectangle(
            px(2),
            px(2),
            w - px(3),
            h - px(3),
            outline=mix(CLR["border"], CLR["fg"], 0.25),
            dash=px(6, 4),
            fill=CLR["bg"],
            width=px(2),
        )
        c.create_text(
            w / 2,
            h / 2 - px(14),
            text=t("start.drop_a_video_audio_file_or_photo"),
            font=(UI_FONT, 12, "bold"),
            fill=CLR["fg"],
        )
        c.create_text(
            w / 2,
            h / 2 + px(12),
            text=error or "or click to choose one - you'll get suggestions for it",
            font=(UI_FONT, 10),
            fill=CLR["red"] if error else CLR["fgdim"],
        )
