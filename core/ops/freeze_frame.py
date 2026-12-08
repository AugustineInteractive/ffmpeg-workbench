"""
core/ops/freeze_frame.py - pausing the picture on a moment, for gui/pages/cutting/freeze_frame.py.

Pure functions: values in, a filter graph out - no widgets, no window.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from core import ass


@dataclass(frozen=True, slots=True, kw_only=True)
class Freeze:
    """A freeze: *mode* "insert" (pause at *at* s), "end" (hold the last frame)
    or "only" (just the frozen moment), for *hold* s.  *audio_mode*: "pause",
    "continue" or "mute"; *flash* fades in from white; *mono* greys the frozen
    picture; *caption_ass* is a subtitle file burned over it; *zoom* pushes in
    slowly while the picture is held (0.15: 15% closer by the end of the hold);
    *more* are further moments (s) to freeze at in the same way ("insert" only)."""

    mode: str
    at: float
    hold: float
    audio_mode: str = "pause"
    flash: bool = False
    mono: bool = False
    caption_ass: str | None = None
    zoom: float = 0.0
    more: tuple[float, ...] = ()

    def moments(self) -> list[float]:
        """Where the picture stops, in the source's time, in order."""
        if self.mode != "insert":
            return [self.at]
        return sorted({round(m, 4) for m in (self.at, *self.more)})

    def windows(self, dur: float) -> list[tuple[float, float]]:
        """(start, end) of each hold in the output's time (*dur*: the source's length)."""
        if self.mode == "only":
            return [(0.0, self.hold)]
        if self.mode == "end":
            return [(dur, dur + self.hold)]
        return [(m + k * self.hold, m + (k + 1) * self.hold) for k, m in enumerate(self.moments())]


def parse_moments(text: str) -> list[float]:
    """The moments kept in a page's list ("1.5, 3"), in seconds; anything else is skipped."""
    out: list[float] = []
    for part in text.replace(";", ",").split(","):
        try:
            out.append(float(part))
        except ValueError:
            continue
    return out


def join_moments(moments: Sequence[float]) -> str:
    """The list as a page keeps it: "1.5, 3" (in order, each once)."""
    return ", ".join(f"{m:g}" for m in sorted({round(m, 3) for m in moments}))


def _during(windows: Sequence[tuple[float, float]]) -> str:
    """A timeline `enable` for the *windows* (commas escaped for a filter graph)."""
    return "+".join("between(t\\," + f"{a:.4f}" + "\\," + f"{b:.4f})" for a, b in windows)


def _labels(prefix: str, n: int) -> list[str]:
    return [f"[{prefix}{chr(ord('a') + i)}]" for i in range(n)]


def _span(a: float | None, b: float | None) -> str:
    """trim / atrim's options for the stretch from *a* to *b* (None: the start / the end)."""
    return ":".join(
        ([f"start={a:.4f}"] if a is not None else []) + ([f"end={b:.4f}"] if b is not None else [])
    )


def _held_frame(freeze: Freeze, look: list[str]) -> tuple[list[str], float]:
    """ "only": just the frame at *at*, held; (graph steps, output length)."""
    v = (
        f"[0:v]trim=start={freeze.at:.4f},setpts=PTS-STARTPTS,trim=end_frame=1,"
        f"tpad=stop_mode=clone:stop_duration={freeze.hold:.4f}"
    )
    return [v + ("," + ",".join(look) if look else "") + "[fz]"], freeze.hold


def _held_end(freeze: Freeze, dur: float, look: list[str]) -> tuple[list[str], str]:
    """ "end": the last frame held after the video; (graph steps, last label)."""
    parts = [f"[0:v]setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration={freeze.hold:.4f}[fz]"]
    if not look:
        return parts, "[fz]"
    when = ":enable=gte(t\\," + f"{dur:.4f})"
    return [*parts, "[fz]" + ",".join(f + when for f in look) + "[fl]"], "[fl]"


def _held_inside(freeze: Freeze, look: list[str]) -> tuple[list[str], str]:
    """ "insert": the video stops at each moment for *hold* seconds, then carries on."""
    hold, moments = freeze.hold, freeze.moments()
    cuts = _labels("v", len(moments) + 1)
    split = "split" if len(cuts) == 2 else f"split={len(cuts)}"
    parts = ["[0:v]setpts=PTS-STARTPTS," + split + "".join(cuts)]
    bounds = [None, *moments, None]
    for i, label in enumerate(cuts):
        a, b = bounds[i], bounds[i + 1]
        pad = f",tpad=start_mode=clone:start_duration={hold:.4f}" if a is not None else ""
        parts.append(f"{label}trim={_span(a, b)},setpts=PTS-STARTPTS{pad}[v{i}]")
    parts.append("".join(f"[v{i}]" for i in range(len(cuts))) + f"concat=n={len(cuts)}:v=1:a=0[fz]")
    if not look:
        return parts, "[fz]"
    when = ":enable=" + _during(freeze.windows(0.0))
    return [*parts, "[fz]" + ",".join(f + when for f in look) + "[fl]"], "[fl]"


def _freeze_audio(freeze: Freeze) -> list[str]:
    """The sound carrying on under the holds ("continue", or the end) or pausing with them."""
    hold, moments = freeze.hold, freeze.moments()
    if freeze.mode == "end" or freeze.audio_mode == "continue":
        return [f"[0:a:0]asetpts=PTS-STARTPTS,apad=pad_dur={hold * len(moments):.4f}[a]"]
    ms = round(hold * 1000)
    cuts = _labels("x", len(moments) + 1)
    split = "asplit" if len(cuts) == 2 else f"asplit={len(cuts)}"
    parts = ["[0:a:0]asetpts=PTS-STARTPTS," + split + "".join(cuts)]
    bounds = [None, *moments, None]
    for i, label in enumerate(cuts):
        a, b = bounds[i], bounds[i + 1]
        pause = f",adelay=delays={ms}:all=1" if a is not None else ""
        parts.append(f"{label}atrim={_span(a, b)},asetpts=PTS-STARTPTS{pause}[a{i}]")
    parts.append("".join(f"[a{i}]" for i in range(len(cuts))) + f"concat=n={len(cuts)}:v=0:a=1[a]")
    return parts


def push_in(zoom: float, start: float | Sequence[float], hold: float, size: tuple[int, int]) -> str:
    """A slow zoom towards the middle from *start* (or from each of several
    starts) for *hold* seconds (the size stays *size*); the picture is back to
    normal afterwards."""
    w, h = size
    k = "1"
    for s0 in reversed([start] if isinstance(start, (int, float)) else list(start)):
        k = f"if(between(t,{s0:.4f},{s0 + hold:.4f}),1+{zoom:.4f}*(t-{s0:.4f})/{hold:.4f},{k})"
    return (
        f"scale=w='trunc(iw*{k}/2)*2':h='trunc(ih*{k}/2)*2':eval=frame:flags=bicubic,crop={w}:{h}"
    )


def flashes(starts: Sequence[float], length: float = 0.35) -> str:
    """A white flash fading away at each start - and only then: a fade in left
    on for the whole video turns everything before its start white."""
    return ",".join(
        f"fade=t=in:st={s0:.4f}:d={length}:color=white:enable=" + _during([(s0, s0 + length)])
        for s0 in starts
    )


def freeze_graph(
    freeze: Freeze, dur: float, *, has_audio: bool, size: tuple[int, int] = (0, 0)
) -> tuple[str, float, bool]:
    """(filter_complex, output seconds, audio_out) for a *dur* s video."""
    look = ["hue=s=0"] if freeze.mono else []
    if freeze.mode == "only":
        parts, total = _held_frame(freeze, look)
        vlast = "[fz]"
    elif freeze.mode == "end":
        parts, vlast = _held_end(freeze, dur, look)
        total = dur + freeze.hold
    else:
        parts, vlast = _held_inside(freeze, look)
        total = dur + freeze.hold * len(freeze.moments())
    starts = [a for a, _b in freeze.windows(dur)]
    if freeze.zoom > 0 and size[0] > 0:
        parts.append(f"{vlast}{push_in(freeze.zoom, starts, freeze.hold, size)}[fzz]")
        vlast = "[fzz]"
    if freeze.flash:
        parts.append(f"{vlast}{flashes(starts)}[fx]")
        vlast = "[fx]"
    if freeze.caption_ass:
        parts.append(f"{vlast}{ass.subtitles_filter(freeze.caption_ass)}[cap]")
        vlast = "[cap]"
    parts.append(f"{vlast}null[v]")
    audio_out = has_audio and freeze.audio_mode != "mute" and freeze.mode != "only"
    if audio_out:
        parts += _freeze_audio(freeze)
    return ";".join(parts), total, audio_out


def caption_script(
    text: str, size: tuple[int, int], start: float | Sequence[float], hold: float
) -> ass.Script:
    """*text* low in the frame while the picture is held (from *start*, or from
    each of several starts), fading in and out."""
    w, h = size
    u = min(w, h) / 1080
    sc = ass.Script(w, h)
    style = ass.Style(
        "Cap",
        font="Montserrat",
        size=round(64 * u),
        bold=True,
        outline=4 * u,
        shadow=2 * u,
        alignment=2,
        margin_v=round(80 * u),
    )
    sc.style(style)
    for s0 in [start] if isinstance(start, (int, float)) else start:
        sc.add(s0, s0 + hold, f"{{\\fad(150,150)}}{ass.escape(text)}", "Cap")
    return sc
