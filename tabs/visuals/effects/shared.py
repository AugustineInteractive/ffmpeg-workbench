"""What every part of the Special Effects page uses: helpers and constants."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from core import ffmpeg as ff
from core.i18n import Choices, Labels, t
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT
from tabs.kit.time_fields import Source, frame_button, seconds_text

# ─────────────────────────────────────────────────────────────────────────────
#  Shared helpers
# ─────────────────────────────────────────────────────────────────────────────

VIDEO_TYPES = [
    (t("silence.video_files"), "*.mp4 *.mov *.mkv *.avi *.webm *.flv *.m4v"),
    (t("youtube.all_files"), t("ducker.item_2")),
]


def probe_duration(path: str) -> float:
    """Duration of *path* in seconds, or 0.0."""
    return ff.duration_of(path)


def probe_wh(path: str) -> tuple[int, int]:
    """Display width/height (rotation applied, even), or (1920, 1080)."""
    info = ff.try_probe(path)
    if info is None or not info.has_video:
        return 1920, 1080
    w, h = info.require_video().display_size
    return max(2, w // 2 * 2), max(2, h // 2 * 2)


def probe_length_and_size(src: str) -> tuple[float, tuple[int, int]]:
    return probe_duration(src), probe_wh(src)


# ─────────────────────────────────────────────────────────────────────────────
#  Reusable sub-widget builders
# ─────────────────────────────────────────────────────────────────────────────


def lf(parent: tk.Misc, title: str, **kw: Any) -> tk.LabelFrame:
    return tk.LabelFrame(
        parent,
        text=f"  {title}  ",
        bg=CLR["bg"],
        fg=CLR["fg"],
        font=(UI_FONT, 9, "bold"),
        padx=px(14),
        pady=px(10),
        **kw,
    )


def spin(
    parent: tk.Misc,
    label: str,
    var: tk.StringVar,
    from_: float,
    to: float,
    resolution: float = 0.5,
    width: int = 6,
    *,
    source: Source | None = None,
) -> tk.Frame:
    """``Label [spinbox]`` - with a 🎞 frame picker when it holds a time in the video *source()*."""
    f = tk.Frame(parent, bg=CLR["bg"])
    tk.Label(f, text=label, bg=CLR["bg"], fg=CLR["fg"], font=(UI_FONT, 10)).pack(side="left")
    tk.Spinbox(
        f,
        from_=from_,
        to=to,
        increment=resolution,
        textvariable=var,
        width=width,
        bg=CLR["panel"],
        fg=CLR["fg"],
        buttonbackground=CLR["panel"],
        insertbackground=CLR["fg"],
    ).pack(side="left", padx=px(6))
    if source is not None:
        frame_button(f, var, source, seconds_text).pack(side="left")
    return f


def combo(
    parent: tk.Misc, label: str, var: tk.StringVar, values: list[str], width: int = 18
) -> tk.Frame:
    f = tk.Frame(parent, bg=CLR["bg"])
    tk.Label(f, text=label, bg=CLR["bg"], fg=CLR["fg"], font=(UI_FONT, 10)).pack(side="left")
    ttk.Combobox(
        f,
        textvariable=var,
        values=values,
        state="readonly",
        width=width,
    ).pack(side="left", padx=px(6))
    return f


def add_hint(parent: tk.Misc, text: str) -> None:
    tk.Label(
        parent,
        text=text,
        bg=CLR["bg"],
        fg=CLR["fgdim"],
        font=(UI_FONT, 8),
        justify="left",
        wraplength=px(640),
    ).pack(anchor="w", padx=px(18), pady=px(0, 6))


# ─────────────────────────────────────────────────────────────────────────────
#  Main tab class
# ─────────────────────────────────────────────────────────────────────────────


#: Ken Burns pan (what the drop-down shows -> where the pan starts)
KB_PANS = Choices(
    "effects.kb_pans",
    {
        "Left → Right": "left",
        "Right → Left": "right",
        "Top → Bottom": "top",
        "Bottom → Top": "bottom",
        "Centre zoom only": "centre",
    },
)


SPLIT_AXES = Labels(
    "effects.split_axes", {"vertical": "Vertical (curtain)", "horizontal": "Horizontal (book)"}
)


def inner_notebook(page: tk.Misc) -> ttk.Notebook | None:
    """The notebook of effects a Special Effects tab holds (None: it has none)."""
    return next((c for c in page.winfo_children() if isinstance(c, ttk.Notebook)), None)
