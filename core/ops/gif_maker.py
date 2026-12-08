"""
core/ops/gif_maker.py - command builders for gui/pages/social/gif_maker.py (also used by core/cli/).

Pure functions: values in, FFmpeg arguments out - no widgets, no window.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from core import ffmpeg as ff
from core.ops.shared import Steps


def gif_graph(fps: float, width: int, colours: int, dither: str, look: str = "") -> str:
    """One-pass palette graph from [0:v] to [v]; *look* (speed, boomerang,
    caption - see :func:`look_filters`) goes in first."""
    if dither.startswith("bayer"):
        use = f"paletteuse=dither=bayer:bayer_scale={dither[-1]}:diff_mode=rectangle"
    else:
        use = f"paletteuse=dither={dither}:diff_mode=rectangle"
    return (
        f"[0:v]{look}fps={fps:g},scale={width}:-2:flags=lanczos,split[a][b];"
        f"[a]palettegen=max_colors={colours}:stats_mode=diff[p];[b][p]{use}[v]"
    )


@dataclass(frozen=True, slots=True)
class Animation:
    """What the GIF (or animated WebP, *webp*) looks like.  *loops*: 0 forever,
    -1 once, n = n extra times; *cap*: a size limit in bytes (0: none)."""

    fps: float
    width: int
    colours: int = 256
    dither: str = "sierra2_4a"
    loops: int = 0
    cap: int = 0
    webp: bool = False
    speed: float = 1.0  # 2: twice as fast
    boomerang: bool = False  # forwards, then backwards
    caption: str = ""  # meme-style text
    caption_top: bool = False  # at the top (else the bottom)
    seamless: bool = False  # the end blends into the start (no jump when it loops)

    def blend(self, dur: float) -> float:
        """How long the end blends into the start, for *dur* seconds of video (0: it doesn't)."""
        if not self.seamless or self.boomerang:  # a boomerang loops smoothly already
            return 0.0
        return loop_blend(dur / self.speed)

    def length(self, dur: float) -> float:
        """How long the animation of *dur* seconds of video lasts."""
        return dur / self.speed * (2 if self.boomerang else 1) - self.blend(dur)


def loop_blend(length: float) -> float:
    """Seconds of a *length*-second clip spent blending its end into its start: a
    quarter of it, at most half a second; 0 for a clip too short to blend."""
    return 0.0 if length < 0.4 else min(0.5, length / 4)


def seamless_filters(length: float, blend: float, fps: float) -> str:
    """A *length*-second clip whose last *blend* seconds fade into its first, so
    it loops without a jump: it starts *blend* s in and ends on the frame just
    before that ([0:v] to one output, no trailing ",")."""
    return (
        f"fps={fps:g},split[la][lb];"
        f"[la]trim=start={blend:.3f},setpts=PTS-STARTPTS[lm];"
        f"[lb]trim=end={blend:.3f},setpts=PTS-STARTPTS[lh];"
        f"[lm][lh]xfade=transition=fade:duration={blend:.3f}:offset={length - 2 * blend:.3f}"
    )


def look_filters(look: Animation, width: int, dur: float = 0.0) -> str:
    """Speed, boomerang or seamless loop, and caption, as filters ending in ","
    ("" for none); the caption is sized for a *width*-wide animation, the loop
    blend for *dur* seconds of video."""
    parts: list[str] = []
    if abs(look.speed - 1.0) > 1e-3:
        parts.append(f"setpts=PTS/{look.speed:.4f}")
    if look.boomerang:
        parts.append("split[bf][bb];[bb]reverse[br];[bf][br]concat=n=2:v=1:a=0")
    blend = look.blend(dur)
    if blend > 0:
        parts.append(seamless_filters(dur / look.speed, blend, look.fps))
    if look.caption.strip():
        from core.filters import DrawText, drawtext_text_file

        text = DrawText(
            textfile=drawtext_text_file(look.caption.strip()),
            font="Anton",
            fontsize="w/9",
            fontcolor="white",
            borderw=3,
            bordercolor="black",
            x="(w-text_w)/2",
            y="h*0.04" if look.caption_top else "h-text_h-h*0.05",
        ).filter()
        parts.append(text)
    return "".join(p + "," for p in parts)


def make_animation(
    src: str, final: str, look: Animation, steps: Steps, *, start: float, dur: float
) -> int:
    """GIF (or animated WebP) of [start, start+dur]; with a size cap the
    animation is re-made smaller (width, then frame rate) until it fits.
    Shared with the command line."""
    colours, dither, loops, cap, webp = look.colours, look.dither, look.loops, look.cap, look.webp
    run, log = steps.run, steps.log
    w_now, fps_now = look.width, look.fps
    for attempt in range(6):
        inp = [ff.ffmpeg_path(), "-y", "-ss", ff.ts(start), "-t", ff.ts(dur), "-i", src]
        if webp:
            cmd = [
                *inp,
                "-vf",
                f"{look_filters(look, w_now, dur)}fps={fps_now:g},scale={w_now}:-2:flags=lanczos",
                "-an",
                "-c:v",
                "libwebp",
                "-lossless",
                "0",
                "-quality",
                "75",
                "-loop",
                str(max(loops, 0)),
                "-f",
                "webp",
                final,
            ]
        else:
            cmd = [
                *inp,
                "-filter_complex",
                gif_graph(fps_now, w_now, colours, dither, look_filters(look, w_now, dur)),
                "-map",
                "[v]",
                "-an",
                "-loop",
                str(loops),
                "-f",
                "gif",
                final,
            ]
        run(cmd, dur, attempt / 6, (attempt + 1) / 6 if cap else 1.0)
        size = os.path.getsize(final)
        log(f"{w_now}px @ {fps_now:g} fps → {size / 1024 / 1024:.2f} MB")
        if not cap or size <= cap:
            return 0
        shrink = (cap / size) ** 0.5 * 0.95
        w_now = max(64, int(w_now * shrink) // 2 * 2)
        if fps_now > 10:
            fps_now = max(10, round(fps_now * 0.85))
    raise RuntimeError("Could not reach the size limit - shorten the clip or lower the limit.")
