"""Command-line operations that cut and arrange: trim, join, transition, rotate,
crop, speed, reverse, remove silence."""

from __future__ import annotations

import argparse
import os

from core import ffmpeg as ff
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


def _trim_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--start", default="0")
    p.add_argument("--end")
    p.add_argument("--copy", action="store_true", help="no re-encode (starts at a keyframe)")
    video_opts(p)


@operation(
    "trim",
    "Keep only part of a video (exact, or --copy for a fast keyframe cut)",
    "Cut",
    options=_trim_options,
)
def op_trim(ctx: Ctx) -> Result:
    src = ctx.args.inputs[0]
    info = probe(src)
    a, b = time_value(ctx.args.start, 0.0), time_value(ctx.args.end, info.duration)
    if b <= a:
        raise CliError("--end must be after --start.")
    out = output_path(ctx, [src], "trim")
    part = part_of(out)
    if ctx.args.copy:
        ctx.run(
            [
                ff.ffmpeg_path(),
                "-y",
                "-ss",
                f"{a:.3f}",
                "-to",
                f"{b:.3f}",
                "-i",
                src,
                "-map",
                "0",
                "-c",
                "copy",
                "-avoid_negative_ts",
                "make_zero",
                part,
            ],
            b - a,
        )
        finish(part, out)
    else:
        ctx.render_chain(
            src, info, out, "", pre=["-ss", f"{a:.3f}", "-to", f"{b:.3f}"], duration=b - a
        )
    return result(out)


def _join_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p)
    p.add_argument("--copy", action="store_true", help="require a lossless join")
    video_opts(p)


@operation(
    "join",
    "Join clips one after another (lossless when they match, else normalised)",
    "Cut",
    options=_join_options,
)
def op_join(ctx: Ctx) -> Result:
    from core import concat

    paths = ctx.args.inputs
    if len(paths) < 2:
        raise CliError("Give at least two files to join.")
    infos = [probe(x) for x in paths]
    out = output_path(ctx, paths, "joined")
    part = part_of(out)
    problems = concat.copy_compatibility(infos)
    if not problems:
        ctx.run(
            concat.copy_join_command(paths, part, os.path.join(ctx.tmp(), "list.txt")),
            sum(i.duration for i in infos),
        )
        finish(part, out)
        return result(out, method="lossless")
    if ctx.args.copy:
        raise CliError("These clips can't be joined losslessly: " + "; ".join(problems))
    pieces = [concat.Piece(x, i) for x, i in zip(paths, infos, strict=False)]
    argv, secs = concat.filter_join_command(pieces, part, venc=venc(ctx, container_of(out)))
    ctx.run(argv, secs)
    finish(part, out)
    return result(out, method="re-encoded (" + "; ".join(problems) + ")")


def _transition_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p)
    p.add_argument("--type", default="fade")
    p.add_argument("--duration", type=float, default=1.0)
    video_opts(p)


@operation(
    "transition",
    "Join two clips with a transition (fade, wipeleft, circleopen, ...)",
    "Cut",
    options=_transition_options,
)
def op_transition(ctx: Ctx) -> Result:
    from core.ops import crossfader as xf

    paths = ctx.args.inputs
    if len(paths) < 2:
        raise CliError("Give two (or more) clips.")
    clips = [xf.Clip.from_info(probe(x, video=True)) for x in paths]
    problem = xf.validate(clips, ctx.args.duration, False)
    if problem:
        raise CliError(problem)
    out = output_path(ctx, paths, "transition")
    part = part_of(out)
    fade = xf.Crossfade(ctx.args.duration, [ctx.args.type] * (len(clips) - 1))
    argv, secs = xf.build_command(clips, part, fade, venc=venc(ctx, container_of(out)))
    ctx.run(argv, secs)
    finish(part, out)
    return result(out)


def _rotate_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--degrees", type=int, default=90, choices=[0, 90, 180, 270])
    p.add_argument("--flip", choices=["h", "v"])
    p.add_argument("--lossless", action="store_true")
    video_opts(p)


@operation(
    "rotate",
    "Rotate (90/180/270) and/or mirror; --lossless only changes the orientation flag",
    "Cut",
    options=_rotate_options,
)
def op_rotate(ctx: Ctx) -> Result:
    from core.ops import rotate_flip as rf

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    out = output_path(ctx, [src], "rotated")
    h, v = ctx.args.flip == "h", ctx.args.flip == "v"
    if ctx.args.lossless:
        part = part_of(out)
        ctx.run(
            [
                ff.ffmpeg_path(),
                "-y",
                *rf.lossless_args(info.require_video().rotation, ctx.args.degrees, h, v),
                "-i",
                src,
                "-map",
                "0",
                "-c",
                "copy",
                part,
            ],
            info.duration,
        )
        finish(part, out)
    else:
        ctx.render_chain(src, info, out, rf.reencode_chain(ctx.args.degrees, h, v))
    return result(out)


def _crop_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--rect")
    p.add_argument("--aspect")
    p.add_argument("--auto", action="store_true")
    video_opts(p)


@operation(
    "crop",
    "Crop to a rectangle (--rect X:Y:W:H), an aspect (--aspect 9:16) or remove black bars (--auto)",
    "Cut",
    options=_crop_options,
)
def op_crop(ctx: Ctx) -> Result:
    from core.ops import crop as cr

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    w, h = info.require_video().display_size
    if ctx.args.rect:
        x, y, cw, ch = (int(v) for v in ctx.args.rect.replace(",", ":").split(":"))
    elif ctx.args.aspect:
        rw, rh = (int(v) for v in ctx.args.aspect.replace("/", ":").split(":"))
        x, y, cw, ch = cr.fit_aspect(w, h, rw, rh)
    elif ctx.args.auto:
        from core.ops import auto_cropper

        box = auto_cropper.detect_bars(src, info.duration)
        if not box:
            raise CliError("No black bars found.")
        x, y, cw, ch = box
    else:
        raise CliError("Give --rect, --aspect or --auto.")
    out = output_path(ctx, [src], "cropped")
    ctx.render_chain(src, info, out, f"crop={cw // 2 * 2}:{ch // 2 * 2}:{x}:{y},setsar=1")
    return result(out, crop=[x, y, cw, ch])


def _speed_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--factor", type=float, required=True)
    video_opts(p)


@operation(
    "speed",
    "Play faster or slower (--factor 2 = twice as fast), sound kept in pitch",
    "Cut",
    options=_speed_options,
)
def op_speed(ctx: Ctx) -> Result:
    from core.filters import atempo_chain

    src = ctx.args.inputs[0]
    info = probe(src)
    f = ctx.args.factor
    if not 0.1 <= f <= 100:
        raise CliError("--factor must be between 0.1 and 100.")
    out = output_path(ctx, [src], f"x{f:g}")
    container = container_of(out)
    audio = keep_audio(info, container, filters=atempo_chain(f)) if info.has_audio else ["-an"]
    if info.has_video:
        ctx.render_chain(
            src, info, out, f"setpts=PTS/{f:g}", audio=audio, duration=info.duration / f
        )
    else:
        part = part_of(out)
        ctx.run([ff.ffmpeg_path(), "-y", "-i", src, *audio, part], info.duration / f)
        finish(part, out)
    return result(out)


def _reverse_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    video_opts(p)


@operation(
    "reverse",
    "Play backwards (video and sound; clips up to 10 minutes)",
    "Cut",
    options=_reverse_options,
)
def op_reverse(ctx: Ctx) -> Result:
    src = ctx.args.inputs[0]
    info = probe(src)
    if info.duration > 600:
        raise CliError(
            "Use the app's Video Reverser for clips over 10 minutes (it works in memory-safe chunks)."
        )
    out = output_path(ctx, [src], "reversed")
    audio = keep_audio(info, container_of(out), filters="areverse") if info.has_audio else ["-an"]
    ctx.render_chain(src, info, out, "reverse", audio=audio)
    return result(out)


def _remove_silence_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--threshold", type=float, default=-40.0, help="dB")
    p.add_argument("--min-silence", type=float, default=0.6)
    p.add_argument("--padding", type=float, default=0.15)
    video_opts(p)


@operation(
    "remove-silence",
    "Cut out silent parts (talking-head videos, podcasts)",
    "Audio",
    options=_remove_silence_options,
)
def op_remove_silence(ctx: Ctx) -> Result:
    from core.ops import silence as sl

    src = ctx.args.inputs[0]
    info = probe(src)
    if not info.has_audio:
        raise CliError("The file has no sound to look for silence in.")
    lines: list[str] = []
    ctx.run(
        sl.detect_cmd(src, ctx.args.threshold, ctx.args.min_silence),
        info.duration,
        0.0,
        0.3,
        lines=lines,
    )
    silences = sl.parse_silences("\n".join(lines), info.duration)
    zones = sl.keep_zones(
        silences,
        info.duration,
        ctx.args.padding,
        fps=info.require_video().fps if info.has_video else 0,
    )
    if not zones:
        raise CliError("Everything is silent at that threshold.")
    out = output_path(ctx, [src], "nosilence")
    graph = sl.cut_graph(zones, info.has_video, info.has_audio)
    if info.has_video:
        ctx.render_graph(
            [src], info, out, graph, has_audio=True, duration=sum(b - a for a, b in zones)
        )
    else:
        part = part_of(out)
        from core.ops.shared import audio_encoder_args

        ctx.run(
            [
                ff.ffmpeg_path(),
                "-y",
                "-i",
                src,
                "-filter_complex",
                graph,
                "-map",
                "[a]",
                *audio_encoder_args(out),
                part,
            ],
            sum(b - a for a, b in zones),
            0.3,
            1.0,
        )
        finish(part, out)
    return result(out, removed_seconds=round(info.duration - sum(b - a for a, b in zones), 2))
