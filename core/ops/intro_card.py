"""
core/ops/intro_card.py - title cards (intros and outros), for gui/pages/social/intro_maker/.

Pure functions: values in, a subtitle script and FFmpeg arguments out - no
widgets, no window code.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from core import ass, concat
from core import encoders as enc
from core import ffmpeg as ff
from core.queue_manager import TaskContext


@dataclass(frozen=True, slots=True, kw_only=True)
class Card:
    """A title card's text and how it moves.  *scale* sizes the text (1.0 =
    medium); *animation*: "fade", "slide", "zoom", "typewriter" or "static";
    *position*: "centre", "lower" (third) or "top"."""

    title: str
    subtitle: str = ""
    font: str = "Montserrat"
    scale: float = 1.0
    colour: str = "#FFFFFF"
    accent: str = "#FFB300"
    animation: str = "fade"
    position: str = "centre"


def _sizes(card: Card, width: int, height: int) -> tuple[int, int]:
    """The title's and the subtitle's text size."""
    u = min(width, height) / 1080 * card.scale
    return round(96 * u), round(44 * u)


def _spots(card: Card, width: int, height: int) -> tuple[int, float, float, float]:
    """(ASS alignment, x, the title's y, the subtitle's y) for the card's position."""
    s1, s2 = _sizes(card, width, height)
    if card.position == "lower":
        an, x, y1 = 4, width * 0.07, height * 0.70
    elif card.position == "top":
        an, x, y1 = 8, width / 2, height * 0.12
    else:
        an, x, y1 = 5, width / 2, height / 2 - (s2 * 0.75 if card.subtitle else 0)
    y2 = y1 + s1 * (0.85 if an in (4, 5) else 1.15)
    return an, x, y1, y2


@dataclass(frozen=True, slots=True)
class Logo:
    """A picture on the card (a channel logo): *x* and *y* are FFmpeg overlay
    expressions for its top-left corner, *height* its height in pixels."""

    path: str
    x: str
    y: str
    height: int


#: where a logo can go: with the text (above it, or under it when the text is
#: at the top) or in a corner
LOGO_PLACES = ("text", "top_left", "top_right", "bottom_right")


def logo_spot(card: Card, width: int, height: int, path: str, place: str = "text") -> Logo:
    """Where the logo goes on a *width* x *height* card and how big it is: next
    to the text it is a fifth of the card's height (grown with the text size),
    in a corner an eighth, a small margin from the edges."""
    short = min(width, height)
    margin = round(short * 0.05)
    if place != "text":
        lh = max(2, round(short * 0.125) // 2 * 2)
        x = {"top_left": str(margin)}.get(place, f"W-w-{margin}")
        y = f"H-h-{margin}" if place == "bottom_right" else str(margin)
        return Logo(path, x, y, lh)
    s1, s2 = _sizes(card, width, height)
    lh = max(2, round(short * 0.2 * min(card.scale, 1.3)) // 2 * 2)
    an, x, y1, y2 = _spots(card, width, height)
    gap = round(short * 0.03)
    across = f"{x:.0f}" if an == 4 else "(W-w)/2"
    if an == 8:  # the text is at the top: the logo goes under it
        below = (y2 + s2 * 1.2) if card.subtitle.strip() else (y1 + s1 * 1.1)
        return Logo(path, across, f"{below + gap:.0f}", lh)
    return Logo(path, across, f"{max(0.0, y1 - s1 * 0.6 - gap - lh):.0f}", lh)


def card_script(card: Card, width: int, height: int, duration: float) -> ass.Script:
    """The card's text as a subtitle script for a *width* x *height* card of *duration* s."""
    title, subtitle, font, scale = card.title, card.subtitle, card.font, card.scale
    colour, accent, animation = card.colour, card.accent, card.animation
    sc = ass.Script(width, height)
    u = min(width, height) / 1080 * scale
    s1, s2 = round(96 * u), round(44 * u)
    sc.style(
        ass.Style(
            "Title",
            font=font,
            size=s1,
            bold=True,
            colour=colour,
            shadow=3 * u,
            back_colour="#000000",
            back_alpha=0.45,
        )
    )
    sc.style(
        ass.Style(
            "Sub",
            font=font,
            size=s2,
            colour=colour,
            shadow=2 * u,
            back_colour="#000000",
            back_alpha=0.5,
        )
    )
    an, x, y1, y2 = _spots(card, width, height)
    end = max(0.2, duration)
    out_ms = min(600, int(duration * 250))

    def anim(y: float, delay: int) -> str:
        if animation == "slide":
            return (
                f"\\move({x:.0f},{y + 70 * u:.0f},{x:.0f},{y:.0f},{delay},{delay + 600})"
                f"\\fad({300 + delay},{out_ms})"
            )
        if animation == "zoom":
            return (
                f"\\pos({x:.0f},{y:.0f})\\fscx70\\fscy70\\t({delay},{delay + 900},"
                f"\\fscx100\\fscy100)\\fad({250 + delay},{out_ms})"
            )
        if animation == "static":
            return f"\\pos({x:.0f},{y:.0f})"
        if animation == "typewriter":
            return f"\\pos({x:.0f},{y:.0f})\\fad(0,{out_ms})"
        return f"\\pos({x:.0f},{y:.0f})\\fad({500 + delay},{out_ms})"

    def body(text: str, start_ms: int) -> str:
        if animation != "typewriter":
            return ass.escape(text)
        step = max(25, min(90, int(duration * 450 / max(1, len(text)))))
        return "".join(
            f"{{\\alpha&HFF&\\t({start_ms + i * step},{start_ms + i * step + 1},"
            f"\\alpha&H00&)}}{ass.escape(ch)}"
            for i, ch in enumerate(text)
        )

    if title.strip():
        sc.add(0, end, f"{{\\an{an}{anim(y1, 0)}}}{body(title, 0)}", "Title", 2)
    if subtitle.strip():
        delay = 250 if animation != "typewriter" else int(duration * 450)
        sc.add(
            0,
            end,
            f"{{\\an{an}{anim(y2, 250)}\\3c{ass.colour(accent)}}}{body(subtitle, delay)}",
            "Sub",
            2,
        )
    return sc


@dataclass(frozen=True, slots=True)
class Background:
    """Behind the card: *kind* "colour", "black", "gradient" (*colour* to
    *colour2* in *direction*) or "file" (a picture or video at *path*)."""

    kind: str = "colour"
    colour: str = "#202020"
    colour2: str = "#7C3AED"
    direction: str = "horizontal"
    path: str = ""


def background_input(bg: Background, w: int, h: int, fps: str, dur: float) -> tuple[list[str], str]:
    """(input args, filter applied to input 0) for the card background."""
    kind, colour, colour2, direction, path = bg.kind, bg.colour, bg.colour2, bg.direction, bg.path
    size = f"size={w}x{h}:rate={fps}:duration={dur:.3f}"
    c1, c2 = colour.lstrip("#"), colour2.lstrip("#")
    if kind == "gradient":
        coords = {
            "horizontal": f"x0=0:y0=0:x1={w}:y1=0",
            "vertical": f"x0=0:y0=0:x1=0:y1={h}",
            "diagonal": f"x0=0:y0=0:x1={w}:y1={h}",
            "radial": f"x0={w // 2}:y0={h // 2}:x1={w}:y1={h}",
        }[direction]
        typ = ":type=radial" if direction == "radial" else ""
        return (
            [
                "-f",
                "lavfi",
                "-i",
                f"gradients={size}:c0=0x{c1}:c1=0x{c2}:nb_colors=2:speed=0:{coords}{typ}",
            ],
            "format=yuv420p",
        )
    if kind == "file" and path:
        info = ff.try_probe(path)
        fit = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,"
            f"fps={fps},format=yuv420p"
        )
        if info is not None and info.is_image:
            return ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", path], fit
        return ["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", path], fit
    col = "000000" if kind == "black" else c1
    return ["-f", "lavfi", "-i", f"color=c=0x{col}:{size}"], "format=yuv420p"


@dataclass(frozen=True, slots=True, kw_only=True)
class CardLook:
    background: Background
    fade: bool = True  # fade the card in and out
    music: str = ""  # sound under the card (silence without)
    logo: Logo | None = None  # a picture on the card, fading in with the text


def logo_input(logo: Logo, fps: str, dur: float) -> tuple[list[str], str]:
    """(input args, filter for that input): the picture held for the card's
    length at *logo*'s height, fading in (its own transparency kept)."""
    args = ["-loop", "1", "-framerate", str(fps), "-t", f"{dur:.3f}", "-i", logo.path]
    fade_in = min(0.6, dur / 4)
    vf = f"scale=-2:{logo.height}:flags=lanczos,format=rgba,fade=t=in:st=0:d={fade_in:.2f}:alpha=1"
    return args, vf


def _picture(
    look: CardLook, w: int, h: int, fps: str, dur: float, subs: str
) -> tuple[list[str], str]:
    """(inputs, graph so far): the background with the logo on it and the text
    burnt in, faded.  The next input is number 2 with a logo, else 1."""
    args, base = background_input(look.background, w, h, fps, dur)
    chain = f"[0:v]{base}"
    if look.logo is not None and look.logo.path:
        more, logo_vf = logo_input(look.logo, fps, dur)
        args += more
        at = f"x={look.logo.x}:y={look.logo.y}"
        chain += f"[bg];[1:v]{logo_vf}[logo];[bg][logo]overlay={at}:format=auto,format=yuv420p"
    chain += f",{ass.subtitles_filter(subs)}"
    if look.fade:
        f = min(0.6, dur / 4)
        chain += f",fade=t=in:st=0:d={f:.2f},fade=t=out:st={dur - f:.3f}:d={f:.2f}"
    return [ff.ffmpeg_path(), "-y", *args], chain


def preview_cmd(
    look: CardLook, w: int, h: int, fps: str, dur: float, subs: str, at: float, box: tuple[int, int]
) -> list[str]:
    """One PNG of the card at *at* seconds, fitted into *box*, to stdout."""
    cmd, chain = _picture(look, w, h, fps, dur, subs)
    fit = f",scale={box[0]}:{box[1]}:force_original_aspect_ratio=decrease[v]"
    return [
        *cmd,
        "-filter_complex",
        chain + fit,
        "-map",
        "[v]",
        "-ss",
        f"{at:.3f}",
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-c:v",
        "png",
        "-",
    ]


def card_cmd(
    look: CardLook,
    w: int,
    h: int,
    fps: str,
    dur: float,
    subs: str,
    out: str,
    venc: enc.VideoEncode | None = None,
) -> list[str]:
    """The card as a video with sound (the music, faded out, or silence)."""
    cmd, chain = _picture(look, w, h, fps, dur, subs)
    sound = 2 if look.logo is not None and look.logo.path else 1  # the input after the picture's
    if look.music and os.path.isfile(look.music):
        fo = min(1.5, dur / 3)
        cmd += ["-i", look.music]
        chain += f"[v];[{sound}:a:0]atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={dur - fo:.3f}:d={fo:.2f},aresample=48000[a]"
        amap = ["-map", "[a]"]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        chain += "[v]"
        amap = ["-map", f"{sound}:a"]
    venc = venc or enc.video("h264", "very_high", hw="off", container="mp4")
    return [
        *cmd,
        "-filter_complex",
        chain,
        "-map",
        "[v]",
        *amap,
        *venc.args,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-t",
        f"{dur:.3f}",
        out,
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class IntroJob:
    """The card alone (*attach* "none"), or joined before, after or around *main*."""

    look: CardLook
    script: ass.Script
    attach: str  # "none", "before", "after", "both"
    main: str
    size: tuple[int, int]
    fps: str
    duration: float
    venc: enc.VideoEncode
    audio_codec: str

    def run(self, _p: object, _c: object, ctx: TaskContext) -> int:
        tmp = ctx.tempdir()
        w, h = self.size
        subs = self.script.write(os.path.join(tmp, "card.ass"))
        if self.attach == "none":
            ctx.run(
                card_cmd(self.look, w, h, self.fps, self.duration, subs, ctx.output(), self.venc),
                duration=self.duration,
            )
            return 0
        card = os.path.join(tmp, "card.mp4")
        ctx.span(0.0, 0.15).run(
            card_cmd(self.look, w, h, self.fps, self.duration, subs, card), duration=self.duration
        )
        pieces = [concat.Piece.of(self.main)]
        if self.attach in ("before", "both"):
            pieces.insert(0, concat.Piece.of(card))
        if self.attach in ("after", "both"):
            pieces.append(concat.Piece.of(card))
        argv, seconds = concat.filter_join_command(
            pieces,
            ctx.output(),
            size=(w, h),
            fps=self.fps,
            venc=self.venc,
            audio_codec=self.audio_codec,
        )
        ctx.span(0.15, 1.0).run(argv, duration=seconds)
        return 0
