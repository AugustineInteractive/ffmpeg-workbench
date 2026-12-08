"""
core/ops/region_blur.py - command builders for gui/pages/visuals/region_blur/ (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from core import ffmpeg as ff

KINDS = {"blur": "Blur", "pixelate": "Pixelate", "box": "Solid black box"}


class Shape(StrEnum):
    """The outline of a hidden region: its whole box, or the oval inside it (a face)."""

    RECT = "rect"
    OVAL = "oval"


#: an oval's soft edge, as a share of its half-width
OVAL_SOFT = 0.12
#: the Text Blurrer's quick removal (FFmpeg's removelogo); not offered by
#: Privacy Blur - it needs a letter mask (core/ops/text_remove.py)
FILL = "fill"


@dataclass
class Region:
    x: float
    y: float
    w: float
    h: float
    kind: str = "blur"
    strength: float = 0.6
    start: float = 0.0
    end: float | None = None
    #: followed by motion tracking: [seconds, centre x, centre y, width, height]
    #: (shares of the frame), in time order; empty = it stays put
    track: list[list[float]] = field(default_factory=list[list[float]])
    #: FILL: the frame-sized mask image (non-zero = fill in)
    mask: str = ""
    #: "rect", or "oval": only the oval inside the box is hidden (soft-edged)
    shape: str = "rect"

    def pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        """The box in pixels; for a followed region its size is the biggest
        it gets (so it always covers), and its place is :meth:`moving`."""
        if self.track:
            bw = max(p[3] for p in self.track)
            bh = max(p[4] for p in self.track)
            w = max(4, min(width, round(bw * width / 2) * 2))
            h = max(4, min(height, round(bh * height / 2) * 2))
            return 0, 0, w, h
        x = min(max(0, int(self.x * width) // 2 * 2), width - 4)
        y = min(max(0, int(self.y * height) // 2 * 2), height - 4)
        w = max(4, min(width - x, round(self.w * width / 2) * 2))
        h = max(4, min(height - y, round(self.h * height / 2) * 2))
        return x, y, w, h

    def place(self, width: int, height: int) -> tuple[str, str, int, int]:
        """The box's left and top as FFmpeg expressions of time ``t`` (plain
        numbers when it stays put), and its size."""
        x, y, w, h = self.pixels(width, height)
        if not self.track:
            return str(x), str(y), w, h
        cx = _path([(p[0], p[1] * width - w / 2) for p in self.track])
        cy = _path([(p[0], p[2] * height - h / 2) for p in self.track])
        return f"clip({cx},0,{width - w})", f"clip({cy},0,{height - h})", w, h

    def at(self, t: float) -> tuple[float, float, float, float]:
        """Where the box is at *t* seconds (x, y, w, h as shares), for drawing."""
        if not self.track:
            return self.x, self.y, self.w, self.h
        pts = self.track
        if t <= pts[0][0]:
            p = pts[0]
        elif t >= pts[-1][0]:
            p = pts[-1]
        else:
            k = next(i for i in range(1, len(pts)) if pts[i][0] >= t)
            a, b = pts[k - 1], pts[k]
            f = (t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0.0
            p = [a[i] + (b[i] - a[i]) * f for i in range(5)]
        return p[1] - p[3] / 2, p[2] - p[4] / 2, p[3], p[4]

    def enable(self) -> str:
        return (
            f"between(t,{self.start:.3f},{self.end:.3f})"
            if self.end is not None
            else f"gte(t,{self.start:.3f})"
        )

    def label(self) -> str:
        span = f"{ff.format_time(self.start)} → {ff.format_time(self.end) if self.end is not None else 'end'}"
        return (
            f"{KINDS.get(self.kind, self.kind):<16} {span}   at {self.x * 100:.0f}%,{self.y * 100:.0f}%  "
            f"{self.w * 100:.0f}×{self.h * 100:.0f}%"
            + ("  ⬭" if self.shape == "oval" else "")
            + ("  🎯" if self.track else "")
        )


def blur_graph(
    regions: Sequence[Region], width: int, height: int, src: str = "[0:v]", out: str = "[v]"
) -> str:
    """filter_complex applying every region in order (quick fills first: they
    fill in from the untouched picture around them)."""
    from core.filters import filter_path

    soft = [r for r in regions if r.kind in ("blur", "pixelate") or _oval_box(r)]
    parts: list[str] = []
    cur = src
    for k, r in enumerate(x for x in regions if x.kind == FILL and x.mask):
        parts.append(f"{cur}removelogo=filename={filter_path(r.mask)}:enable='{r.enable()}'[f{k}]")
        cur = f"[f{k}]"
    if soft:
        parts.append(
            f"{cur}split={len(soft) + 1}[base]" + "".join(f"[c{i}]" for i in range(len(soft)))
        )
        cur = "[base]"
    for i, r in enumerate(soft):
        x, y, w, h = r.place(width, height)
        if r.kind == "pixelate":
            block = max(4, int(min(w, h) * (0.04 + r.strength * 0.16)))
            fx = f"scale={max(1, w // block)}:{max(1, h // block)}:flags=area,scale={w}:{h}:flags=neighbor"
        elif r.kind == "box":
            fx = "drawbox=x=0:y=0:w=iw:h=ih:color=black@1:t=fill"
        else:
            fx = f"gblur=sigma={max(2.0, r.strength * min(w, h) / 5):.1f}:steps=3"
        if r.shape == "oval":
            fx += f",{oval_alpha()}"
        parts.append(f"[c{i}]crop={w}:{h}:x='{x}':y='{y}',{fx}[e{i}]")
        parts.append(f"{cur}[e{i}]overlay=x='{x}':y='{y}':enable='{r.enable()}'[o{i}]")
        cur = f"[o{i}]"
    for j, r in enumerate(x for x in regions if x.kind == "box" and not _oval_box(x)):
        x, y, w, h = r.place(width, height)
        parts.append(
            f"{cur}drawbox=x='{x}':y='{y}':w={w}:h={h}:color=black@1:t=fill:enable='{r.enable()}'[d{j}]"
        )
        cur = f"[d{j}]"
    parts.append(f"{cur}null{out}")
    return ";".join(parts)


def _oval_box(r: Region) -> bool:
    """A solid box shaped as an oval: made like a blur (cut out, shaped, laid back)."""
    return r.kind == "box" and r.shape == "oval"


def oval_alpha(soft: float = OVAL_SOFT) -> str:
    """Make a picture transparent outside the oval that fills it, fading over *soft*
    of its half-size at the rim (the picture itself untouched)."""
    return (
        "format=yuva420p,geq=lum='p(X,Y)':cb='p(X,Y)':cr='p(X,Y)':"
        f"a='255*clip((1-hypot(X/W*2-1,Y/H*2-1))/{max(0.01, soft):.3f},0,1)'"
    )


@dataclass(frozen=True)
class Cover:
    """Something of the person's own laid over every hidden box: an *image*
    (a logo) or a line of *text*, at most *fill* of the box, at *opacity*."""

    image: str = ""
    text: str = ""
    fill: float = 0.85
    opacity: float = 1.0

    @property
    def wanted(self) -> bool:
        return bool(self.image or self.text.strip())


def cover_graph(
    regions: Sequence[Region], width: int, height: int, cover: Cover, src: str, out: str
) -> str:
    """filter_complex laying *cover* centred over each region while it shows
    (after :func:`blur_graph`, so it sits on top of the blur)."""
    from core import filters as fl

    if not regions or not cover.wanted:
        return f"{src}null{out}"
    parts: list[str] = []
    cur = src
    fill = min(max(cover.fill, 0.2), 1.0)
    if cover.image:
        fade = f"colorchannelmixer=aa={cover.opacity:.2f}," if cover.opacity < 1 else ""
        labels = "".join(f"[k{i}]" for i in range(len(regions)))
        parts.append(
            f"{fl.preview_movie(cover.image)}format=rgba,{fade}split={len(regions)}{labels}"
        )
    for i, r in enumerate(regions):
        px_, py_, w, h = r.place(width, height)
        x, y = f"({px_})", f"({py_})"
        if cover.image:
            bw, bh = max(2, int(w * fill)), max(2, int(h * fill))
            parts.append(f"[k{i}]scale={bw}:{bh}:force_original_aspect_ratio=decrease[s{i}]")
            parts.append(
                f"{cur}[s{i}]overlay=x='{x}+({w}-overlay_w)/2':y='{y}+({h}-overlay_h)/2'"
                f":shortest=1:enable='{r.enable()}'[w{i}]"
            )
        else:
            text = cover.text.strip()
            size = max(8, int(min(h * 0.7, w / (0.6 * max(1, len(text)))) * fill))
            draw = fl.DrawText(
                text=text, font="sans", fontsize=size, x=f"{x}+({w}-text_w)/2",
                y=f"{y}+({h}-text_h)/2", alpha=f"{cover.opacity:.2f}", enable=r.enable(),
                shadowx=max(1, size // 16), shadowy=max(1, size // 16),
            )  # fmt: skip
            parts.append(f"{cur}{draw.filter()}[w{i}]")
        cur = f"[w{i}]"
    parts.append(f"{cur}null{out}")
    return ";".join(parts)


def hidden_graph(
    regions: Sequence[Region], width: int, height: int, cover: Cover, src: str, out: str
) -> str:
    """filter_complex hiding *regions* (:func:`blur_graph`), then laying *cover*
    over them when one is wanted (:func:`cover_graph`)."""
    if not cover.wanted:
        return blur_graph(regions, width, height, src, out)
    return (
        blur_graph(regions, width, height, src, "[hidden]")
        + ";"
        + cover_graph(regions, width, height, cover, "[hidden]", out)
    )


def _path(points: Sequence[tuple[float, float]]) -> str:
    """An FFmpeg expression of ``t``: straight lines between (seconds, value)
    points, holding the first and last values outside them."""
    if not points:
        return "0"
    expr = f"{points[-1][1]:.2f}"
    for (t0, v0), (t1, v1) in reversed(list(itertools.pairwise(points))):
        if t1 - t0 < 1e-6:
            continue
        slope = (v1 - v0) / (t1 - t0)
        expr = f"if(lt(t,{t1:.3f}),{v0:.2f}+{slope:.4f}*(t-{t0:.3f}),{expr})"
    return f"if(lt(t,{points[0][0]:.3f}),{points[0][1]:.2f},{expr})"
