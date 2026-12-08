"""Command-line operations that re-encode or repackage: compress, convert, scale,
frame rate, compare, remux, extract track, HDR to SDR."""

from __future__ import annotations

import argparse
import os
from fractions import Fraction
from typing import TYPE_CHECKING

from core import ffmpeg as ff
from core.audio_keep import SoundChoice, Surround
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

if TYPE_CHECKING:
    from core import remux


def _compress_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--size", required=True, help="e.g. 10MB, 25MB, 500KB")
    p.add_argument("--codec", default="h264", choices=["h264", "hevc", "av1"])
    p.add_argument("--fast", action="store_true", help="GPU encoding, less exact")
    p.add_argument("--audio", default="auto", choices=["auto", "copy", "none"])
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--keep-resolution", action="store_true")
    p.add_argument("--keep-framerate", action="store_true")


@operation(
    "compress",
    "Make a video fit a size limit (e.g. --size 10MB for Discord) at the best quality",
    "Convert",
    options=_compress_options,
)
def op_compress(ctx: Ctx) -> Result:
    from core.ops import downsizer as ds

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    text = ctx.args.size.strip().upper().replace(" ", "")
    mult = (
        1_000_000
        if text.endswith("MB")
        else 1_000
        if text.endswith("KB")
        else 1_000_000_000
        if text.endswith("GB")
        else 1_000_000
    )
    try:
        target = int(float(text.rstrip("MKGB")) * mult)
    except ValueError:
        raise CliError("--size like 10MB") from None
    a, b = time_value(ctx.args.start, 0.0), time_value(ctx.args.end, info.duration)
    w, h = info.require_video().display_size
    try:
        goal = ds.Goal(
            target,
            codec=ctx.args.codec,
            audio_mode=ctx.args.audio,
            allow_res=not ctx.args.keep_resolution,
            allow_fps=not ctx.args.keep_framerate,
        )
        plan = ds.plan(
            goal,
            b - a,
            (w // 2 * 2, h // 2 * 2),
            info.require_video().fps,
            has_audio=info.has_audio,
            audio_src_kbps=int((info.require_audio().bit_rate or 0) / 1000)
            if info.has_audio
            else 0,
        )
    except ValueError as exc:
        raise CliError(str(exc)) from None
    for n in plan.notes:
        ctx.log(n)
    out = output_path(ctx, [src], "small", ".mp4")
    part = part_of(out)
    steps = Steps(ctx.run, ctx.log, ctx.tmp())
    ds.encode_to_size(src, part, info, plan, steps, fast=ctx.args.fast, start=a, end=b)
    finish(part, out)
    return result(out, target_bytes=target, resolution=f"{plan.width}x{plan.height}")


def _convert_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument(
        "--to",
        required=True,
        choices=[
            "mp4",
            "mkv",
            "mov",
            "webm",
            "m4v",
            "ts",
            "avi",
            "mp3",
            "m4a",
            "wav",
            "flac",
            "ogg",
            "opus",
        ],
    )
    p.add_argument("--reencode", action="store_true")
    p.add_argument("--surround", default="keep", choices=[s.value for s in Surround])
    p.add_argument("--passthrough", action="store_true")


@operation(
    "convert",
    "Change the format (mp4, mkv, mov, webm, mp3, m4a, wav, flac, ogg, opus) - copies what fits",
    "Convert",
    options=_convert_options,
)
def op_convert(ctx: Ctx) -> Result:
    from core.ops.converter import stream_args

    src = ctx.args.inputs[0]
    info = probe(src)
    out = output_path(ctx, [src], "converted", "." + ctx.args.to)
    part = part_of(out)
    try:
        sound = SoundChoice(Surround(ctx.args.surround), ctx.args.passthrough)
        pre, args, notes, summary = stream_args(
            info, ctx.args.to, not ctx.args.reencode, sound=sound
        )
    except ValueError as exc:
        raise CliError(str(exc)) from None
    ctx.run(
        [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-y", *pre, "-i", src, *args, part],
        info.duration,
    )
    finish(part, out)
    return result(out, what=summary, notes=notes)


def _scale_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--size")
    p.add_argument("--factor", type=float)
    p.add_argument("--height", type=int)
    p.add_argument("--fit", default="fit", choices=["fit", "pad", "blur", "crop", "stretch"])
    p.add_argument(
        "--method",
        default="auto",
        choices=[
            "auto",
            "lanczos",
            "bicubic",
            "area",
            "gpu",
            "fsr",
            "nis",
            "artcnn",
            "artcnn_best",
            "anime4k",
        ],
        help="auto = FSR on a GPU for upscaling, else Lanczos; artcnn/anime4k suit animation",
    )
    p.add_argument("--sharpen", type=float, default=0.3)
    video_opts(p)


@operation(
    "scale",
    "Resize (--size 1280x720 | --factor 2 | --height 720), --fit fit|pad|blur|crop|stretch",
    "Convert",
    options=_scale_options,
)
def op_scale(ctx: Ctx) -> Result:
    from core import filters as fl
    from core.ops import scaler as sc

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    w, h = info.require_video().display_size
    if ctx.args.size:
        bw, bh = (int(v) for v in ctx.args.size.lower().split("x"))
    elif ctx.args.factor:
        bw, bh = w * ctx.args.factor, h * ctx.args.factor
    elif ctx.args.height:
        bw, bh = w * ctx.args.height / h, ctx.args.height
    else:
        raise CliError("Give --size, --factor or --height.")
    from core import upscale

    gpu = fl.vulkan_ok() and ctx.args.gpu != "off"
    if ctx.args.method in sc.GPU_METHODS and not gpu:
        raise CliError(
            f"--method {ctx.args.method} needs a Vulkan graphics driver (and not --gpu off)."
        )
    try:
        chain = sc.scale_chain(
            (w // 2 * 2, h // 2 * 2),
            (bw, bh),
            ctx.args.fit,
            ctx.args.method,
            sharpen=ctx.args.sharpen,
            gpu=gpu,
            tags=upscale.tags_of(info.require_video()),
        )
    except ValueError as exc:
        raise CliError(str(exc)) from None
    out = output_path(ctx, [src], "scaled")
    ctx.render_chain(
        src,
        info,
        out,
        chain,
        pre=list(ff.VULKAN_DEVICE) if "libplacebo" in chain else None,
    )
    return result(out)


def _framerate_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--rate", default="60")
    p.add_argument("--method", default="motion", choices=["motion", "blend", "dup"])
    p.add_argument("--slowmo", type=float, default=1.0)
    video_opts(p)


@operation(
    "framerate",
    "Change the frame rate (--rate 60) by motion interpolation / blending, or --slowmo 2",
    "Convert",
    options=_framerate_options,
)
def op_framerate(ctx: Ctx) -> Result:
    from core.ops import scaler as sc

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    target = sc.rate_fraction(ctx.args.rate)
    factor = max(1.0, ctx.args.slowmo)
    chain = sc.fps_filter(ctx.args.method, target * Fraction(factor).limit_denominator(100))
    if factor > 1:
        chain += f",setpts={factor:.6f}*PTS,fps={target.numerator}/{target.denominator}"
    out = output_path(ctx, [src], "slowmo" if factor > 1 else f"{float(target):g}fps")
    audio = ["-an"]
    if info.has_audio:
        from core.filters import atempo_chain

        audio = (
            keep_audio(info, container_of(out), filters=atempo_chain(1 / factor))
            if factor > 1
            else keep_audio(info, container_of(out))
        )
    ctx.render_chain(src, info, out, chain, audio=audio, duration=info.duration * factor)
    return result(out)


def _compare_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("original")
    p.add_argument("copy")
    p.add_argument("--model", default="hd", choices=["hd", "4k", "neg"])
    p.add_argument("--metrics", default="vmaf,ssim,psnr")
    p.add_argument("--skip-original", type=float, default=0.0)
    p.add_argument("--skip-copy", type=float, default=0.0)
    p.add_argument("--seconds", type=float)
    p.add_argument("--every", type=int, default=1, help="VMAF on every Nth frame (faster)")
    p.add_argument("--csv", help="also save per-frame scores here")


@operation(
    "compare",
    "Measure how much quality a copy lost against its original: VMAF, SSIM, PSNR",
    "Convert",
    options=_compare_options,
)
def op_compare(ctx: Ctx) -> Result:
    from core import quality as qual

    a = ctx.args
    ri, di = probe(a.original, video=True), probe(a.copy, video=True)
    try:
        how = qual.Measure(
            metrics=[m.strip() for m in a.metrics.split(",")],
            model=a.model,
            skip_ref=a.skip_original,
            skip_dist=a.skip_copy,
            seconds=a.seconds,
            subsample=a.every,
        )
        argv, files = qual.build(a.original, a.copy, ri, di, how)
    except ValueError as exc:
        raise CliError(str(exc)) from None
    span = min(ri.duration - a.skip_original, di.duration - a.skip_copy)
    tmp = ctx.tmp()
    res = ff.run(argv, duration=min(span, a.seconds) if a.seconds else span, cwd=tmp)
    if res.returncode != 0:
        raise CliError("Measuring failed:\n" + "\n".join(res.log_tail[-6:]))
    result = qual.read(tmp, files, ri.require_video().fps or 30.0, a.skip_original)
    summary = result.summary()
    out = {
        "ok": True,
        "original": os.path.abspath(a.original),
        "copy": os.path.abspath(a.copy),
        **summary,
    }
    if "vmaf" in summary and isinstance(summary["vmaf"]["mean"], float):
        out["verdict"] = qual.verdict(summary["vmaf"]["mean"])
        out["worst_moments"] = [
            {"time": round(t, 2), "vmaf": round(v, 1)} for t, v in result.worst(5)
        ]
    if a.csv:
        result.to_csv(a.csv)
        out["csv"] = os.path.abspath(a.csv)
    return out


def _remux_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--to", choices=["mkv", "mp4", "mov", "webm"])
    p.add_argument("--keep-languages", help="e.g. eng,spa: keep only audio/subtitles in these")
    p.add_argument("--drop-subtitles", action="store_true")
    p.add_argument(
        "--drop-audio-except", help="keep only this audio track number (0 = first)", type=int
    )
    p.add_argument("--default-audio", help="language code (eng) or track number")
    p.add_argument("--default-subtitles", help="language code, track number, or 'none'")
    p.add_argument(
        "--add",
        action="append",
        default=[],
        help="FILE[:LANG[:DELAY]] - add audio/subtitle tracks from a file (repeatable)",
    )
    p.add_argument("--title")
    p.add_argument("--drop-chapters", action="store_true")


def _remux_select(plan: remux.Plan, a: argparse.Namespace) -> None:
    """Drop the tracks the options leave out; add the files asked for (always kept)."""
    langs = {x.strip() for x in (a.keep_languages or "").split(",") if x.strip()}
    audio_n = 0
    for tr in plan.tracks:
        if tr.kind == "audio":
            if a.drop_audio_except is not None and audio_n != a.drop_audio_except:
                tr.keep = False
            audio_n += 1
        if tr.kind == "subtitle" and a.drop_subtitles:
            tr.keep = False
        if langs and tr.kind in ("audio", "subtitle") and tr.language not in langs:
            tr.keep = False
    for spec in a.add:  # added afterwards: what's asked for explicitly is always kept
        path, lang, delay = _split_add(spec)
        try:
            plan.add_file(path, delay=delay, language=lang)
        except (ValueError, ff.ProbeError) as exc:
            raise CliError(str(exc)) from None


def _remux_default(plan: remux.Plan, kind: str, wanted: str | None) -> None:
    """Make the kept *kind* track in language *wanted* (or number *wanted*) the
    default; "none": no default."""
    if wanted is None:
        return
    same = [i for i, tr in enumerate(plan.tracks) if tr.kind == kind and tr.keep]
    if wanted == "none":
        for i in same:
            plan.tracks[i].default = False
        return
    pick = [i for i in same if plan.tracks[i].language == wanted]
    if not pick and wanted.isdigit() and int(wanted) < len(same):
        pick = [same[int(wanted)]]
    if not pick:
        raise CliError(f"No kept {kind} track matches '{wanted}'.")
    plan.set_default(pick[0])


@operation(
    "remux",
    "Keep only some audio/subtitle tracks, set languages/defaults, change MKV/MP4/MOV - no "
    "re-encoding",
    "Convert",
    options=_remux_options,
)
def op_remux(ctx: Ctx) -> Result:
    from core import remux

    a = ctx.args
    src = a.inputs[0]
    probe(src)
    plan = remux.Plan()
    plan.load(src)
    _remux_select(plan, a)
    _remux_default(plan, "audio", a.default_audio)
    _remux_default(plan, "subtitle", a.default_subtitles)
    container = a.to or (
        os.path.splitext(src)[1].lstrip(".").lower()
        if os.path.splitext(src)[1].lower() in (".mkv", ".mp4", ".mov", ".webm")
        else "mkv"
    )
    out = output_path(ctx, plan.inputs, "remux", "." + container)
    part = part_of(out)
    try:
        argv, notes = remux.remux_command(
            plan.inputs, plan.tracks, part, keep_chapters=not a.drop_chapters, title=a.title
        )
    except ValueError as exc:
        raise CliError(str(exc)) from None
    ctx.run(argv, probe(src).duration)
    finish(part, out)
    kept = [tr.describe() + (" [default]" if tr.default else "") for tr in plan.tracks if tr.keep]
    return result(out, tracks=kept, notes=notes)


def _split_add(spec: str) -> tuple[str, str, float]:
    """FILE[:LANG[:DELAY]] -> (file, lang, delay); FILE may itself contain ':' (C:\\...)."""
    if os.path.isfile(spec):
        return spec, "", 0.0
    head, _sep, last = spec.rpartition(":")
    if os.path.isfile(head):
        return head, last, 0.0
    head2, _sep, mid = head.rpartition(":")
    if os.path.isfile(head2):
        try:
            return head2, mid, float(last or 0)
        except ValueError:
            raise CliError(f"Not a delay in seconds: {last}") from None
    raise CliError(f"File not found: {spec}")


def _extract_track_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--track", type=int, required=True, help="stream index, as listed by info")


@operation(
    "extract-track",
    "Save one track (audio, subtitles, video, attached font) as its own file, as it is",
    "Convert",
    options=_extract_track_options,
)
def op_extract_track(ctx: Ctx) -> Result:
    from core import remux

    src = ctx.args.inputs[0]
    info = probe(src)
    tracks = {tr.index: tr for tr in remux.tracks_of(info, 0, src)}
    tr = tracks.get(ctx.args.track)
    if tr is None:
        raise CliError(f"No track {ctx.args.track} - tracks are {sorted(tracks)} (see info).")
    out = output_path(
        ctx,
        [src],
        f"track{tr.index}" + (f"_{tr.language}" if tr.language else ""),
        remux.extract_ext(tr),
    )
    part = out if tr.kind == "attachment" else part_of(out)
    ctx.run(
        remux.extract_command(src, tr, part),
        info.duration if tr.kind in ("audio", "video") else None,
    )
    if part != out:
        finish(part, out)
    return result(out, track=tr.describe())


def _hdr_to_sdr_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument(
        "--curve",
        default="bt2390",
        choices=["bt2390", "spline", "bt2446a", "hable", "mobius", "reinhard", "clip"],
    )
    p.add_argument(
        "--assume", choices=["pq", "hlg"], help="treat an untagged file as HDR10 (pq) or HLG"
    )
    video_opts(p)


@operation(
    "hdr-to-sdr",
    "Convert HDR video (HDR10, HDR10+, HLG, Dolby Vision) to normal SDR for phones/TVs/web",
    "Convert",
    options=_hdr_to_sdr_options,
)
def op_hdr_to_sdr(ctx: Ctx) -> Result:
    from core import filters as fl
    from core import hdr
    from core.ops.hdr_args import subtitle_args

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    h = hdr.inspect(info, src)
    if not h.is_hdr and not ctx.args.assume:
        raise CliError(
            "This video isn't tagged as HDR, so there is nothing to convert. If you know it is HDR "
            "(the tags were lost), add --assume pq (HDR10) or --assume hlg."
        )
    gpu = ctx.args.gpu != "off" and fl.vulkan_ok()
    if h.needs_gpu and not gpu:
        ctx.notes.append(
            "Dolby Vision without an HDR10 layer converted on the CPU: colours may be off."
        )
    out = output_path(ctx, [src], "sdr")
    ve = venc(ctx, container_of(out))
    ten = bool(ve.pix_fmt) and ve.pix_fmt.endswith(("10le", "p010le", "p010"))
    chain = hdr.sdr_chain(
        gpu=gpu,
        curve=ctx.args.curve,
        out_fmt="yuv420p10le" if ten else "yuv420p",
        assume=ctx.args.assume or "",
    )
    ctx.render_chain(
        src,
        info,
        out,
        chain,
        pre=list(ff.VULKAN_DEVICE) if gpu else None,
        extra=subtitle_args(info, container_of(out)),
    )
    return result(
        out,
        source=h.label() if h.is_hdr else f"assumed {ctx.args.assume}",
        engine="GPU" if gpu else "CPU",
        notes=ctx.notes,
    )
