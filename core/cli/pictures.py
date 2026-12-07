"""Command-line operations that make pictures and short clips: GIF, shorts,
thumbnail, frames, contact sheet, logo, collage."""

from __future__ import annotations

import argparse
import os
import sys

from core import ffmpeg as ff
from core import proc as _proc
from core.cli.base import (
    CliError,
    Ctx,
    Result,
    add_inputs,
    container_of,
    finish,
    keep_audio,
    operation,
    output_path,
    part_of,
    probe,
    result,
    time_value,
    venc,
    video_opts,
)
from core.ops.shared import Steps


def _gif_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--start", default="0")
    p.add_argument("--duration", default="4")
    p.add_argument("--fps", type=float, default=15)
    p.add_argument("--width", type=int, default=480)
    p.add_argument("--max-mb", type=float, default=0)
    p.add_argument("--webp", action="store_true")


@operation(
    "gif",
    "Animated GIF (or --webp) of part of a video, optionally under --max-mb",
    "Social",
    options=_gif_options,
)
def op_gif(ctx: Ctx) -> Result:
    from core.ops.gif_maker import Animation, make_animation

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    start = time_value(ctx.args.start, 0.0)
    dur = min(time_value(ctx.args.duration, 4.0), info.duration - start)
    if dur <= 0:
        raise CliError("--start is past the end.")
    out = output_path(ctx, [src], "anim", ".webp" if ctx.args.webp else ".gif")
    part = part_of(out)
    look = Animation(
        ctx.args.fps,
        ctx.args.width // 2 * 2,
        cap=int(ctx.args.max_mb * 1024 * 1024),
        webp=ctx.args.webp,
    )
    make_animation(src, part, look, Steps(ctx.run, ctx.log), start=start, dur=dur)
    finish(part, out)
    return result(out)


def _shorts_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--platform", default="shorts")
    p.add_argument(
        "--background", default="blur", choices=["blur", "crop", "mirror", "black", "white"]
    )
    p.add_argument(
        "--anchor", default="center", choices=["center", "top", "bottom", "left", "right"]
    )
    video_opts(p)


@operation(
    "shorts",
    "Reformat for Shorts/TikTok/Reels/square... (--platform, --background blur|crop|mirror|black)",
    "Social",
    options=_shorts_options,
)
def op_shorts(ctx: Ctx) -> Result:
    from core.ops import shortifier as sh

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    if ctx.args.platform not in sh.PLATFORMS or ctx.args.platform == "custom":
        raise CliError("--platform one of: " + ", ".join(k for k in sh.PLATFORMS if k != "custom"))
    _n, tw, th, limit = sh.PLATFORMS[ctx.args.platform]
    graph = sh.reframe_graph(tw, th, ctx.args.background, ctx.args.anchor)
    out = output_path(ctx, [src], ctx.args.platform)
    dur = min(info.duration, limit) if limit else info.duration
    ctx.render_graph(
        [src],
        info,
        out,
        graph + (";[0:a:0]anull[a]" if info.has_audio else ""),
        has_audio=info.has_audio,
        duration=dur,
    )
    return result(out)


def _thumbnail_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--at", default="1")
    p.add_argument(
        "--format",
        choices=["jpg", "png", "webp"],
        help="the image type (default: what -o ends in, else jpg)",
    )


@operation(
    "thumbnail", "Save one frame as an image (--at TIME)", "Social", options=_thumbnail_options
)
def op_thumbnail(ctx: Ctx) -> Result:
    from core.ops.frame_extractor import quality_args

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    at = min(time_value(ctx.args.at, 1.0), max(0.0, info.duration - 0.05))
    fmt = ctx.args.format or _image_format(ctx.args.output, "jpg")
    out = output_path(ctx, [src], "frame", "." + fmt)
    part = part_of(out)
    ctx.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-ss",
            f"{at:.3f}",
            "-i",
            src,
            "-frames:v",
            "1",
            "-update",
            "1",
            *quality_args(fmt, 92),
            part,
        ],
        1.0,
    )
    finish(part, out)
    return result(out)


def _image_format(output: str | None, default: str) -> str:
    """The image type a -o name asks for (jpg, png or webp), else *default*."""
    ext = os.path.splitext(output or "")[1].lower().lstrip(".")
    ext = "jpg" if ext == "jpeg" else ext
    return ext if ext in ("jpg", "png", "webp") else default


def _frames_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--every", type=float)
    p.add_argument("--count", type=int)
    p.add_argument("--format", default="jpg", choices=["jpg", "png", "webp"])


@operation(
    "frames",
    "Export frames as images (--every SECONDS or --count N) into a folder",
    "Social",
    options=_frames_options,
)
def op_frames(ctx: Ctx) -> Result:
    from core.ops.frame_extractor import quality_args

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    every = ctx.args.every or (info.duration / max(1, ctx.args.count) if ctx.args.count else 1.0)
    folder: str = ctx.args.output or os.path.splitext(src)[0] + "_frames"
    if os.path.exists(folder) and os.listdir(folder) and not ctx.args.overwrite:
        raise CliError(f"{folder} isn't empty - choose another -o or add --overwrite.")
    os.makedirs(folder, exist_ok=True)
    pattern = os.path.join(folder.replace("%", "%%"), f"frame_%05d.{ctx.args.format}")
    ctx.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            src,
            "-vf",
            f"fps=1/{every:.6f}",
            *quality_args(ctx.args.format, 92),
            pattern,
        ],
        info.duration,
    )
    return {"ok": True, "output": folder, "files": len(os.listdir(folder))}


def _contact_sheet_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--grid", default="4x5", help="COLUMNSxROWS")
    p.add_argument("--width", type=int, default=384, help="tile width in pixels")
    p.add_argument("--set", type=int, default=1, help="which set of frames: 1, 2, 3...")
    p.add_argument("--scenes", action="store_true", help="take the frames at shot changes")
    p.add_argument("--skip", default="0,0", help="START,END: per cent of the video to leave out")
    p.add_argument("--title", default="", help="shown in place of the file name")
    p.add_argument("--times", default="br", choices=["br", "bl", "tr", "tl", "off"])
    p.add_argument("--numbers", action="store_true", help="number the tiles")
    p.add_argument(
        "--skip-dark", action="store_true", help="move moments that are nearly all black"
    )
    p.add_argument("--format", default="png", choices=["png", "jpg", "webp"])


def _sheet_step(cmd: list[str], done: float) -> bool:
    ok = _proc.run(cmd, timeout=120).ok
    print(f"progress {int(done * 100)}%", file=sys.stderr, flush=True)
    return ok


def _sheet_look(cmd: list[str]) -> list[str]:
    return _proc.run(cmd, timeout=60, merge_stderr=True).stdout.splitlines()


@operation(
    "contact-sheet",
    "A grid of frames with the video's details (--grid 4x5, --set N for other frames)",
    "Social",
    options=_contact_sheet_options,
)
def op_contact_sheet(ctx: Ctx) -> Result:
    from core.ops import contact_sheet as cs

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    try:
        cols, rows = (int(n) for n in ctx.args.grid.lower().split("x"))
        head, tail = (float(n) for n in ctx.args.skip.split(","))
    except ValueError:
        raise CliError("--grid is COLUMNSxROWS (4x5) and --skip is START,END (5,10)") from None
    if not (1 <= cols <= 12 and 1 <= rows <= 20 and 64 <= ctx.args.width <= 1920):
        raise CliError("The grid can be up to 12x20 tiles, each 64 to 1920 pixels wide.")
    sampling = cs.Sampling.SCENES if ctx.args.scenes else cs.Sampling.EVEN
    cuts: list[float] = []
    if ctx.args.scenes:
        lines: list[str] = []
        ctx.run(cs.scene_cmd(src), info.duration, 0.0, 0.3, lines=lines)
        cuts = cs.parse_cuts(lines)
    plan = cs.plan(
        info,
        cs.Layout(cols=cols, rows=rows, tile_width=ctx.args.width),
        cs.Labels(
            title=ctx.args.title, timestamps=cs.Corner(ctx.args.times), numbers=ctx.args.numbers
        ),
        cs.Picking(
            sampling=sampling,
            skip_start=head,
            skip_end=tail,
            variant=max(0, ctx.args.set - 1),
            skip_dark=ctx.args.skip_dark,
        ),
        cuts,
    )
    out = output_path(ctx, [src], "contact sheet", "." + ctx.args.format)
    part = part_of(out)
    cs.make(plan, ctx.tmp(), part, _sheet_step, look=_sheet_look)
    finish(part, out)
    return result(out, frames=len(plan.times), width=plan.geo.width, height=plan.geo.height)


def _logo_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--logo", required=True)
    p.add_argument(
        "--position",
        default="br",
        choices=["tl", "tc", "tr", "ml", "c", "mr", "bl", "bc", "br"],
    )
    p.add_argument("--size", type=float, default=15)
    p.add_argument("--opacity", type=float, default=0.85)
    video_opts(p)


@operation(
    "logo",
    "Put a logo/watermark image on a video (--logo FILE --position br --size 15)",
    "Social",
    options=_logo_options,
)
def op_logo(ctx: Ctx) -> Result:
    from core.ops.image_watermark import Logo, logo_graph

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    probe(ctx.args.logo)
    w, h = info.require_video().display_size
    spec = Logo(pct=ctx.args.size, opacity=ctx.args.opacity, place=ctx.args.position)
    graph = logo_graph(w // 2 * 2, h // 2 * 2, spec)
    out = output_path(ctx, [src], "logo")
    container = container_of(out)
    ve = venc(ctx, container)
    part = part_of(out)
    cmd = [
        ff.ffmpeg_path(),
        "-y",
        *ve.pre_input,
        "-i",
        src,
        "-loop",
        "1",
        "-i",
        ctx.args.logo,
        "-filter_complex",
        graph + (f";[v]{ve.filter_suffix}[venc]" if ve.filter_suffix else ""),
        "-map",
        "[venc]" if ve.filter_suffix else "[v]",
        *keep_audio(info, container),
        *ve.args,
        "-t",
        f"{info.duration:.3f}",
        part,
    ]
    ctx.run(cmd, info.duration)
    finish(part, out)
    return result(out)


def _collage_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p)
    p.add_argument("--size", default="1920x1080")
    p.add_argument("--fill", action="store_true")
    p.add_argument("--gap", type=int, default=4)
    p.add_argument("--no-loop", action="store_true")
    p.add_argument("--end", default="hold", choices=["hold", "background", "reflow"])
    p.add_argument("--length", default="longest", help="longest, shortest or seconds")
    p.add_argument("--audio", default="first", choices=["first", "mix", "none"])
    p.add_argument("--background", default="black")
    video_opts(p)


@operation(
    "collage",
    "Put several clips on one screen (auto layout; --size, --fill, --no-loop, --end, --audio)",
    "Social",
    options=_collage_options,
)
def op_collage(ctx: Ctx) -> Result:
    from core import grid
    from core.ops.shared import frame_rate

    paths = ctx.args.inputs
    if len(paths) > grid.MAX_CLIPS:
        raise CliError(f"A collage takes at most {grid.MAX_CLIPS} clips ({len(paths)} given).")
    infos = [probe(x, video=True) for x in paths]
    W, H = (int(v) // 2 * 2 for v in ctx.args.size.lower().split("x"))
    clips: list[grid.Clip] = []
    for i, info in enumerate(infos):
        w, h = info.require_video().display_size
        dur = (
            info.require_video().duration if info.require_video().duration > 0.05 else info.duration
        )
        clips.append(grid.Clip(i, w / max(1, h), dur, info.has_audio))
    durs = [c.duration for c in clips]
    total = (
        max(durs)
        if ctx.args.length == "longest"
        else min(durs)
        if ctx.args.length == "shortest"
        else float(ctx.args.length)
    )
    loop = not ctx.args.no_loop
    canvas = grid.Canvas(
        W,
        H,
        fps=frame_rate(infos[0]),
        gap=ctx.args.gap,
        mode="fill" if ctx.args.fill else "fit",
        background=ctx.args.background,
    )
    timing = grid.Timing(total, loop=loop, end=ctx.args.end, audio=ctx.args.audio)
    graph, has_a = grid.collage_filter(clips, canvas, timing)
    out = output_path(ctx, paths, "collage", ".mp4")
    ctx.render_graph(
        paths,
        infos[0],
        out,
        graph,
        has_audio=has_a,
        duration=total,
        input_opts={i: grid.input_options(len(paths), loop=loop) for i in range(len(paths))},
    )
    lay = grid.best_layout(
        [c.aspect for c in clips], W, H, gap=ctx.args.gap, mode="fill" if ctx.args.fill else "fit"
    )
    return result(out, layout=lay.describe())
