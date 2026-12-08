"""
core/ops/pip.py - Picture-in-Picture (gui/pages/visuals/pip.py): the inset's size and
place, its look and entrance, and the sound (either video's, or both mixed).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from core import keyframes as kf
from core.filters import exact_length


@dataclass
class PipSpec:
    """An inset: *pct* of the background's width at *place* (or *custom* %),
    with a border, rounded corners, opacity, a time span and an entrance."""

    bg_size: tuple[int, int]
    fg_size: tuple[int, int]
    pct: float = 30.0
    place: str = "br"
    custom: tuple[float, float] = (50.0, 50.0)
    margin_pct: float = 3.0
    border: int = 0
    border_colour: str = "FFFFFF"
    radius: int = 0
    opacity: float = 1.0
    start: float = 0.0
    end: float | None = None
    anim: str = "none"
    anim_dur: float = 0.5
    shape: str = "rect"  # or "circle" (an ellipse filling the inset)
    feather: float = 0.0  # soft edge, % of the inset's size
    blend: str = "normal"  # how the inset mixes with the background (FFmpeg blend modes)
    keys: Sequence[kf.Key] = field(default_factory=tuple)  # it moves by these (place ignored)
    ease: str = "smooth"
    #: cut off the inset's own edges first: % of its width / height from the
    #: left, top, right and bottom (a webcam's room, black bars, a watermark)
    crop: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    def centre(self) -> tuple[float, float]:
        """Where the inset's middle is placed, in % of the background (a first keyframe)."""
        bw, bh = self.bg_size
        w, h = self.inset_size()
        x, y = self.target_xy()
        b = self.border
        return round((x + w / 2 + b) / bw * 100, 1), round((y + h / 2 + b) / bh * 100, 1)

    def shown_size(self) -> tuple[float, float]:
        """The part of the inset video that is shown (after the crop), in its pixels."""
        fw, fh = self.fg_size
        left, top, right, bottom = self.crop
        return fw * (1 - (left + right) / 100), fh * (1 - (top + bottom) / 100)

    def crop_filter(self) -> str:
        """FFmpeg's crop for :attr:`crop` (relative, so any pixel shape works), or ""."""
        left, top, right, bottom = (max(0.0, c) for c in self.crop)
        if left + top + right + bottom < 0.01:
            return ""
        if left + right >= 95 or top + bottom >= 95:
            raise ValueError("The crop leaves nothing of the inset.")
        return (
            f"crop=w=iw*{1 - (left + right) / 100:.4f}:h=ih*{1 - (top + bottom) / 100:.4f}"
            f":x=iw*{left / 100:.4f}:y=ih*{top / 100:.4f}"
        )

    def inset_size(self) -> tuple[int, int]:
        bw, _bh = self.bg_size
        fw, fh = self.shown_size()
        w = max(16, int(bw * self.pct / 100) // 2 * 2)
        h = max(16, round(w * fh / max(1, fw) / 2) * 2)
        return w, h

    def target_xy(self) -> tuple[int, int]:
        bw, bh = self.bg_size
        w, h = self.inset_size()
        w, h = w + 2 * self.border, h + 2 * self.border
        m = int(min(bw, bh) * self.margin_pct / 100)
        if self.place == "custom":
            return int((bw - w) * self.custom[0] / 100), int((bh - h) * self.custom[1] / 100)
        col = {"l": m, "c": (bw - w) // 2, "r": bw - w - m}
        row = {"t": m, "m": (bh - h) // 2, "b": bh - h - m}
        key = {"c": "mc"}.get(self.place, self.place)
        return col[key[1]], row[key[0]]


def _shape(spec: PipSpec, w: int, h: int) -> list[str]:
    """The inset's outline as its alpha: a soft-edged ellipse, or rounded corners."""
    fgc: list[str] = []
    if spec.shape == "circle":
        f = max(0.01, spec.feather / 100)
        fgc.append(
            "geq=lum='p(X,Y)':cb='p(X,Y)':cr='p(X,Y)':"
            f"a='255*clip((1-hypot(X/W*2-1,Y/H*2-1))/{f:.3f},0,1)'"
        )
    elif spec.radius > 0:
        r = min(spec.radius, w // 2, h // 2)
        fgc.append(
            f"geq=lum='p(X,Y)':cb='p(X,Y)':cr='p(X,Y)':"
            f"a='255*lte(hypot(max(0,abs(X-W/2)-(W/2-{r})),max(0,abs(Y-H/2)-(H/2-{r}))),{r})'"
        )
    return fgc


def _slide(spec: PipSpec, at: tuple[int, int], size: tuple[int, int], d: float) -> tuple[str, str]:
    """The overlay's x / y: still at *at*, or sliding in from an edge (ease-out)."""
    x, y = at
    w, h = size
    bw, bh = spec.bg_size
    xe, ye = str(x), str(y)
    if spec.anim not in ("left", "right", "top", "bottom"):
        return xe, ye
    ow, oh = w + 2 * spec.border, h + 2 * spec.border
    p = f"min(1,max(0,(t-{spec.start:.3f})/{d:.3f}))"
    ease = f"(1-pow(1-{p},3))"  # ease-out cubic
    if spec.anim == "left":
        xe = f"{-ow}+({x}+{ow})*{ease}"
    elif spec.anim == "right":
        xe = f"{bw}-({bw}-{x})*{ease}"
    elif spec.anim == "top":
        ye = f"{-oh}+({y}+{oh})*{ease}"
    else:
        ye = f"{bh}-({bh}-{y})*{ease}"
    return xe, ye


def pip_graph(spec: PipSpec, bg: str = "[0:v]", fg: str = "[1:v]", out: str = "[v]") -> str:
    w, h = spec.inset_size()
    x, y = spec.target_xy()
    fgc = [
        f"setpts=PTS-STARTPTS+{spec.start:.3f}/TB",
        *filter(None, [spec.crop_filter()]),
        f"scale={w}:{h}:flags=lanczos",
        "setsar=1",
        "format=yuva420p",
    ]
    fgc += _shape(spec, w, h)
    if spec.border > 0:
        b = spec.border
        fgc.append(f"pad={w + 2 * b}:{h + 2 * b}:{b}:{b}:color=0x{spec.border_colour}")
    moving = None
    if spec.keys:
        b2 = 2 * spec.border
        moving = kf.layer(spec.keys, (w + b2, h + b2), spec.ease)
        fgc.append(moving.filters)
    elif spec.opacity < 0.999:
        fgc.append(f"colorchannelmixer=aa={spec.opacity:.3f}")
    end = spec.end
    d = max(0.05, spec.anim_dur)
    if spec.anim == "fade":
        fgc.append(f"fade=t=in:st={spec.start:.3f}:d={d:.2f}:alpha=1")
        if end is not None:
            fgc.append(f"fade=t=out:st={max(spec.start, end - d):.3f}:d={d:.2f}:alpha=1")
    xe, ye = _slide(spec, (x, y), (w, h), d)
    if moving is not None:
        xe, ye = moving.x, moving.y
    enable = (
        f"between(t,{spec.start:.3f},{end:.3f})" if end is not None else f"gte(t,{spec.start:.3f})"
    )
    if spec.blend != "normal":
        return _blended(spec, (bg, fg, out), fgc, (xe, ye), enable)
    return (
        f"{fg}{','.join(fgc)}[pipfg];{bg}[pipfg]overlay=x='{xe}':y='{ye}':eof_action=pass:format=auto:"
        f"enable='{enable}',format=yuv420p{out}"
    )


def pip_audio(
    mode: str, start: float, duration: float, *, fg_audio: bool, bg_audio: bool
) -> tuple[str, list[str] | None]:
    """(graph steps to add, audio arguments): *mode* "fg" (the inset's sound from
    when it appears), "mix", "none", or "bg" (None: keep the background's as is)."""
    st = "aresample=48000,aformat=channel_layouts=stereo"
    inset = f"[1:a:0]{st},adelay=delays={round(start * 1000)}:all=1,{exact_length(duration)}"
    mixed = ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    if mode == "fg" and fg_audio:
        return f";{inset}[a]", mixed
    if mode == "mix" and fg_audio and bg_audio:
        both = f";{inset}[fa];[0:a:0]{st}[ba];[ba][fa]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.97[a]"
        return both, mixed
    if mode == "none" or not bg_audio:
        return "", ["-an"]
    return "", None


def _blended(
    spec: PipSpec,
    pads: tuple[str, str, str],
    fgc: list[str],
    pos: tuple[str, str],
    enable: str,
) -> str:
    """The inset mixed with the background in *spec.blend* mode, only where
    the inset is: the background with the inset on top is blended with the
    background, then kept inside the inset's own shape (its alpha, put in
    place - sliding with it - as a mask)."""
    bg, fg, out = pads
    xe, ye = pos
    place = f"x='{xe}':y='{ye}':eof_action=pass:enable='{enable}'"
    return (
        f"{fg}{','.join(fgc)},split[pfa][pfb];"
        "[pfb]format=yuva420p,alphaextract,format=gray[pfm];"
        f"{bg}format=gbrp,split=4[pb1][pb2][pb3][pb4];"
        "[pb4]format=gray,geq=lum=0[pblk];"
        f"[pblk][pfm]overlay={place}:format=auto,format=gbrp[pmask];"
        f"[pb1][pfa]overlay={place}:format=auto,format=gbrp[pcomp];"
        f"[pb2][pcomp]blend=all_mode={spec.blend}[pmix];"
        f"[pb3][pmix][pmask]maskedmerge,format=yuv420p{out}"
    )
