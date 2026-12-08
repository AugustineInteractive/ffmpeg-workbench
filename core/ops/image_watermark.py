"""
core/ops/image_watermark.py - command builders for gui/pages/social/image_watermark.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

from core import keyframes as kf


class Position(NamedTuple):
    """One row of POSITIONS: how it's named, x and y expressions."""

    label: str
    x: str
    y: str


POSITIONS = {
    "tl": Position("Top left", "M", "M"),
    "tc": Position("Top centre", "(W-w)/2", "M"),
    "tr": Position("Top right", "W-w-M", "M"),
    "ml": Position("Middle left", "M", "(H-h)/2"),
    "c": Position("Centre", "(W-w)/2", "(H-h)/2"),
    "mr": Position("Middle right", "W-w-M", "(H-h)/2"),
    "bl": Position("Bottom left", "M", "H-h-M"),
    "bc": Position("Bottom centre", "(W-w)/2", "H-h-M"),
    "br": Position("Bottom right", "W-w-M", "H-h-M"),
    "custom": Position("Custom spot (%)", "", ""),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Logo:
    """How the logo sits on the video: *pct* of the video's width, *opacity*
    0..1, *place* a key of POSITIONS (*custom* x/y % for "custom"), shown only
    within *window* (seconds) with *fade* seconds in and out."""

    pct: float
    opacity: float = 1.0
    place: str = "br"
    margin_pct: float = 3.0
    custom: tuple[float, float] = (50.0, 50.0)
    window: tuple[float, float] | None = None
    fade: float = 0.0
    keys: Sequence[kf.Key] = ()  # when given, the logo moves by these (place is ignored)
    ease: str = "smooth"
    aspect: float = 1.0  # the logo's height / width
    clear: str = ""  # a key of CLEAR_COLOURS: that plain background is made see-through


#: plain logo backgrounds that can be made see-through (a JPG logo on white...)
CLEAR_COLOURS = {"white": "0xFFFFFF", "black": "0x000000"}


def clear_filter(clear: str) -> str:
    """Filters (after a ",") that make a logo's plain *clear* background
    see-through, softly at the edges ("" for a key not in CLEAR_COLOURS)."""
    colour = CLEAR_COLOURS.get(clear)
    if colour is None:
        return ""
    return f",format=rgba,colorkey={colour}:0.15:0.1"


def centre(video_w: int, video_h: int, logo: Logo) -> tuple[float, float]:
    """Where *logo*'s middle is placed, in % of the video (a first keyframe)."""
    lw = max(2, int(video_w * logo.pct / 100) // 2 * 2)
    lh = lw * logo.aspect
    m = int(min(video_w, video_h) * logo.margin_pct / 100)
    if logo.place == "custom":
        x = (video_w - lw) * logo.custom[0] / 100
        y = (video_h - lh) * logo.custom[1] / 100
    else:
        col = {"l": m, "c": (video_w - lw) / 2, "r": video_w - lw - m}
        row = {"t": m, "m": (video_h - lh) / 2, "b": video_h - lh - m}
        key = {"c": "mc"}.get(logo.place, logo.place)
        x, y = col[key[1]], row[key[0]]
    return round((x + lw / 2) / video_w * 100, 1), round((y + lh / 2) / video_h * 100, 1)


def logo_graph(video_w: int, video_h: int, logo_spec: Logo, logo_input: str = "[1:v]") -> str:
    """filter_complex: [0:v] + logo -> [v]."""
    pct, opacity, place = logo_spec.pct, logo_spec.opacity, logo_spec.place
    margin_pct, custom = logo_spec.margin_pct, logo_spec.custom
    window, fade = logo_spec.window, logo_spec.fade
    lw = max(2, int(video_w * pct / 100) // 2 * 2)
    m = int(min(video_w, video_h) * margin_pct / 100)
    _label, x, y = POSITIONS.get(place, POSITIONS["br"])
    if place == "custom":
        x = f"(W-w)*{custom[0] / 100:.4f}"
        y = f"(H-h)*{custom[1] / 100:.4f}"
    x, y = x.replace("M", str(m)), y.replace("M", str(m))
    clear = clear_filter(logo_spec.clear)
    logo = f"{logo_input}scale={lw}:-1:flags=lanczos{clear or ',format=rgba'}"
    if logo_spec.keys:
        lh = max(2, int(lw * logo_spec.aspect) // 2 * 2)
        layer = kf.layer(logo_spec.keys, (lw, lh), logo_spec.ease)
        logo = f"{logo_input}scale={lw}:{lh}:flags=lanczos{clear},{layer.filters}"
        x, y = layer.x, layer.y
    elif opacity < 0.999:
        logo += f",colorchannelmixer=aa={opacity:.3f}"
    if window and fade > 0:
        a, b = window
        logo += (
            f",fade=t=in:st={a:.3f}:d={fade:.2f}:alpha=1,"
            f"fade=t=out:st={max(a, b - fade):.3f}:d={fade:.2f}:alpha=1"
        )
    enable = f":enable='between(t,{window[0]:.3f},{window[1]:.3f})'" if window else ""
    every = ":eval=frame" if logo_spec.keys else ""
    return (
        f"{logo}[logo];[0:v][logo]overlay=x='{x}':y='{y}':shortest=1:format=auto{every}{enable},"
        f"format=yuv420p[v]"
    )
