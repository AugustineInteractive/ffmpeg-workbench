"""Command-line operations on the Vision pack (the AI models): remove the
background, beauty, highlights."""

from __future__ import annotations

import argparse

from core import ffmpeg as ff
from core.cli.base import (
    CliError,
    Ctx,
    Result,
    add_inputs,
    container_of,
    finish,
    need_vision,
    operation,
    output_path,
    part_of,
    probe,
    result,
    venc,
    video_opts,
)


def _cutout_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p)
    p.add_argument("--model", default="people", choices=["people", "anything"])
    p.add_argument(
        "--background",
        default="transparent",
        choices=["transparent", "colour", "blur", "grey", "mask", "image", "video"],
    )
    p.add_argument("--colour", default="#00B140", help="for --background colour")
    p.add_argument(
        "--picture", default="", help="the picture or video for --background image|video"
    )
    p.add_argument(
        "--match", type=float, default=0.0, help="0-1: light the subject like what is behind"
    )
    video_opts(p)


@operation(
    "remove-background",
    "Cut out the person or main subject (AI, no green screen); background see-through or replaced",
    "Visuals",
    options=_cutout_options,
)
def op_remove_background(ctx: Ctx) -> Result:
    need_vision()
    from core.ops import cutout
    from core.vision.frames import Output

    a = ctx.args
    src = a.inputs[0]
    probe(src, video=True)
    cut = cutout.Cutout(
        model=a.model, background=a.background, colour=a.colour, picture=a.picture, match=a.match
    )
    out = output_path(ctx, [src], "cutout", ".webm" if a.background == "transparent" else None)
    problem = cutout.check(cut, out)
    if problem == "no_picture":
        raise CliError("Give the picture or video to put behind with --picture.")
    if problem == "not_alpha":
        raise CliError("A see-through video must be saved as .webm, .mov or .mkv.")
    part = part_of(out)
    how = Output.using(venc(ctx, container_of(out)))
    cutout.run(src, part, cut, how, progress=ctx.report)
    finish(part, out)
    return result(out)


def _beauty_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p)
    for name, default in (
        ("smooth", 0.4),
        ("tone", 0.25),
        ("eyes", 0.2),
        ("teeth", 0.2),
        ("glow", 0.0),
        ("lips", 0.0),
    ):
        p.add_argument(f"--{name}", type=float, default=default, help="0-1")
    p.add_argument("--lip-colour", default="#b8325a", help="for --lips, as #RRGGBB")
    video_opts(p)


@operation(
    "beauty",
    "Retouch faces: smoother skin (texture kept), even tone, brighter eyes and teeth",
    "Visuals",
    options=_beauty_options,
)
def op_beauty(ctx: Ctx) -> Result:
    need_vision()
    from core.ops import beauty
    from core.vision.frames import Output

    a = ctx.args
    src = a.inputs[0]
    probe(src, video=True)
    look = beauty.Look(
        smooth=a.smooth,
        tone=a.tone,
        eyes=a.eyes,
        teeth=a.teeth,
        glow=a.glow,
        lips=a.lips,
        lip_colour=a.lip_colour,
    )
    out = output_path(ctx, [src], "retouched")
    part = part_of(out)
    beauty.run(src, part, look, Output.using(venc(ctx, container_of(out))), progress=ctx.report)
    finish(part, out)
    return result(out)


def _highlights_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p)
    p.add_argument("--length", type=float, default=30.0, help="seconds per clip")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--save", action="store_true", help="also save each highlight as a clip")
    p.add_argument(
        "--reel",
        action="store_true",
        help="also join them into one video, in the order they happen",
    )


@operation(
    "highlights",
    "Find the liveliest moments of a long video (laughs, cheers, action); --save makes clips",
    "Social",
    options=_highlights_options,
)
def op_highlights(ctx: Ctx) -> Result:
    need_vision()
    from core.ops import highlights as hl
    from core.ops import trim

    a = ctx.args
    src = a.inputs[0]
    info = probe(src)
    found = hl.find(src, length=a.length, count=a.count, progress=ctx.report)
    for h in found:
        ctx.log(f"{ff.format_time(h.start)} - {ff.format_time(h.end)}  {', '.join(h.reasons)}")
    listed = [
        {"start": h.start, "end": h.end, "score": round(h.score, 3), "why": list(h.reasons)}
        for h in found
    ]
    clips: list[str] = []
    if a.save:
        for n, h in enumerate(found, start=1):
            out = output_path(ctx, [src], f"highlight{n}", ".mp4")
            part = part_of(out)
            ctx.run(
                trim.encode_cmd(src, h.start, h.end, part, "mp4", "18", has_audio=info.has_audio),
                h.length,
            )
            finish(part, out)
            clips.append(out)
    reel = _reel(ctx, src, [(h.start, h.end) for h in found], info.has_audio) if a.reel else ""
    first = reel or (clips[0] if clips else "")
    return {"ok": True, "highlights": listed, "clips": clips, "reel": reel, "output": first}


def _reel(ctx: Ctx, src: str, spans: list[tuple[float, float]], has_audio: bool) -> str:
    """The highlights joined into one video ("" when none was found)."""
    from core.ops import highlight_reel

    if not spans:
        return ""
    out = output_path(ctx, [src], "highlights", ".mp4")
    part = part_of(out)
    cmd, total = highlight_reel.reel_cmd(src, spans, part, has_audio=has_audio)
    ctx.run(cmd, total)
    finish(part, out)
    return out
