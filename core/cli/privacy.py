"""Command-line operations that hide or clean: blur a region, blur text, the
filter operations (denoise, sharpen, deinterlace, LUT) and metadata cleaning."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from core import ffmpeg as ff
from core.cli.base import (
    CliError,
    Ctx,
    Options,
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
    time_value,
    venc,
    video_opts,
)


def _blur_region_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument(
        "--region",
        action="append",
        required=True,
        help="X,Y,W,H in percent; repeat for more regions",
    )
    p.add_argument("--type", default="blur", choices=["blur", "pixelate", "box"])
    p.add_argument(
        "--shape",
        default="rect",
        choices=["rect", "oval"],
        help="oval: only the oval inside each region, soft-edged (faces)",
    )
    p.add_argument("--from", dest="start", default="0")
    p.add_argument("--to", dest="end")
    video_opts(p)


@operation(
    "blur-region",
    "Blur / pixelate / black-box a region (--region X,Y,W,H as % of the frame)",
    "Visuals",
    options=_blur_region_options,
)
def op_blur_region(ctx: Ctx) -> Result:
    from core.ops.region_blur import Region, blur_graph

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    regions: list[Region] = []
    for r in ctx.args.region:
        x, y, w, h = (float(v) / 100 for v in r.split(","))
        regions.append(
            Region(
                x,
                y,
                w,
                h,
                ctx.args.type,
                0.6,
                time_value(ctx.args.start, 0.0),
                time_value(ctx.args.end) if ctx.args.end else None,
                shape=ctx.args.shape,
            )
        )
    W, H = info.require_video().display_size
    out = output_path(ctx, [src], "blurred")
    ctx.render_graph(
        [src],
        info,
        out,
        blur_graph(regions, W // 2 * 2, H // 2 * 2)
        + (";[0:a:0]anull[a]" if info.has_audio else ""),
        has_audio=info.has_audio,
    )
    return result(out)


def _blur_text_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument(
        "--find",
        action="store_true",
        help="only list the text found (numbered), don't make a video",
    )
    p.add_argument(
        "--pick",
        help="numbers from --find to blur, e.g. 1,3 (default: every sure find)",
    )
    p.add_argument(
        "--include-uncertain",
        action="store_true",
        help="also list (and by default blur) the less certain finds",
    )
    p.add_argument(
        "--type",
        default="blur",
        choices=["blur", "pixelate", "box", "fill", "remove"],
        help="fill / remove: the letters are filled in from the picture around them, so "
        "no box shows (fill is quick and may leave a soft patch; remove is the best "
        "quality, frame by frame, and takes longer)",
    )
    p.add_argument("--strength", type=float, default=0.7, help="0.2-1 (default 0.7)")
    p.add_argument(
        "--margin", type=float, default=0.3, help="extra room around the text, share of its height"
    )
    p.add_argument(
        "--time-margin",
        type=float,
        default=0.0,
        help="seconds each box stays hidden before and after it was found (for fading text)",
    )
    video_opts(p)


@operation(
    "blur-text",
    "Find the text laid over a video (names, handles, captions, logos) and blur it",
    "Visuals",
    options=_blur_text_options,
)
def op_blur_text(ctx: Ctx) -> Result:
    from core.ops import text_find as tf

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    W, H = info.require_video().display_size
    dur = max(info.duration, 0.1)
    found = [
        f
        for f in tf.find(tf.sample(src, W, H, dur), W, H, dur)
        if f.sure or ctx.args.include_uncertain
    ]
    listed = [
        {
            "number": n,
            "what": "text" if f.textlike else "logo",
            "sure": f.sure,
            "start": round(f.start, 2),
            "end": None if f.end is None else round(f.end, 2),
            "box_percent": [round(v * 100, 1) for v in (f.x, f.y, f.w, f.h)],
        }
        for n, f in enumerate(found, 1)
    ]
    if ctx.args.find:
        return {"ok": True, "found": listed}
    if ctx.args.pick:
        try:
            numbers = {int(v) for v in ctx.args.pick.split(",") if v.strip()}
        except ValueError:
            raise CliError("--pick takes numbers from --find, like 1,3") from None
        if not numbers <= set(range(1, len(found) + 1)):
            raise CliError(f"--pick: there are {len(found)} finds (run with --find to see them)")
        chosen = [f for n, f in enumerate(found, 1) if n in numbers]
    else:
        chosen = found
    if not chosen:
        raise CliError("no text found that stays on screen - use blur-region for a box of your own")
    padded = [
        f.padded(ctx.args.margin).lengthened(ctx.args.time_margin, info.duration) for f in chosen
    ]
    blurred = [d for d, f in zip(listed, found, strict=True) if f in chosen]
    removing = ctx.args.type in ("fill", "remove")
    out = output_path(ctx, [src], "cleaned" if removing else "blurred")
    _hide_text(ctx, src, info, padded, out)
    return result(out, blurred=blurred)


def _hide_text(ctx: Ctx, src: str, info: ff.MediaInfo, padded: list[Any], out: str) -> None:
    """blur-text's video: the boxes *padded* (text_find.Found) hidden as --type says."""
    from core.ops.region_blur import Region, blur_graph

    kind = ctx.args.type
    W, H = info.require_video().display_size
    dur = max(info.duration, 0.1)
    if kind == "remove":
        need_vision()
        from core.vision import textfill
        from core.vision.frames import Output

        part = part_of(out)
        how = Output.using(venc(ctx, container_of(out)))
        boxes = [(b.x, b.y, b.w, b.h, b.start, b.end) for b in padded]
        textfill.run(src, part, boxes, how, progress=ctx.report)
        finish(part, out)
        return
    regions: list[Region] = []
    for b in padded:
        strength = min(1.0, max(0.2, ctx.args.strength))
        r = Region(b.x, b.y, b.w, b.h, kind, strength, b.start, b.end)
        if kind == "fill":
            from core.ops import text_remove as trm

            box = trm.clamp_box(
                (round(b.x * W), round(b.y * H), round(b.w * W), round(b.h * H)), (W, H)
            )
            end = b.end if b.end is not None else dur
            letters = trm.letter_mask(src, box, b.start, end, H)
            r.mask = trm.write_mask(letters, box, (W, H), ctx.tmp())
        regions.append(r)
    ctx.render_graph(
        [src],
        info,
        out,
        blur_graph(regions, W // 2 * 2, H // 2 * 2)
        + (";[0:a:0]anull[a]" if info.has_audio else ""),
        has_audio=info.has_audio,
    )


def _chain_op(
    name: str,
    summary: str,
    build: Callable[[argparse.Namespace], str],
    suffix: str,
    add_args: Options | None = None,
) -> None:
    """Register a one-filter-chain visual operation: *build(args)* -> the -vf chain."""

    def options(p: argparse.ArgumentParser) -> None:
        add_inputs(p, 1)
        if add_args:
            add_args(p)
        video_opts(p)

    def run(ctx: Ctx) -> Result:
        src = ctx.args.inputs[0]
        info = probe(src, video=True)
        out = output_path(ctx, [src], suffix)
        ctx.render_chain(src, info, out, build(ctx.args))
        return result(out)

    operation(name, summary, "Visuals", options=options)(run)


def _denoise(a: argparse.Namespace) -> str:
    from core.ops.denoise import denoise_chain

    return denoise_chain(a.method, a.strength)


def _denoise_options(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--method", default="fast", choices=["fast", "nlm", "temporal", "grain", "flicker"]
    )
    p.add_argument("--strength", type=float, default=5)


def _sharpen(a: argparse.Namespace) -> str:
    from core.ops.sharpen import sharpen_chain

    return sharpen_chain(a.method, a.amount)


def _sharpen_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--method", default="cas", choices=["cas", "unsharp", "clarity"])
    p.add_argument("--amount", type=float, default=0.45)


def _deinterlace(a: argparse.Namespace) -> str:
    from core.ops.deinterlace import deinterlace_chain

    return deinterlace_chain(a.mode)


def _deinterlace_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--mode", default="smart", choices=["smart", "all", "double", "ivtc"])


def _lut(a: argparse.Namespace) -> str:
    from core.ops.lut import build_chain

    return build_chain(a.lut, intensity=a.intensity)


def _lut_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--lut", required=True)
    p.add_argument("--intensity", type=float, default=1.0)


_chain_op(
    "denoise",
    "Reduce video noise/grain or flicker (--method fast|nlm|temporal|grain|flicker, --strength 1-10)",
    _denoise,
    "denoised",
    _denoise_options,
)
_chain_op(
    "sharpen",
    "Sharpen (--method cas|unsharp|clarity, --amount 0-1)",
    _sharpen,
    "sharp",
    _sharpen_options,
)
_chain_op(
    "deinterlace",
    "Remove interlacing combs (--mode smart|all|double|ivtc)",
    _deinterlace,
    "progressive",
    _deinterlace_options,
)
_chain_op(
    "lut",
    "Apply a colour look-up table (--lut FILE.cube, --intensity 0-1)",
    _lut,
    "graded",
    _lut_options,
)


def _metadata_clean_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--deep", action="store_true")
    p.add_argument("--keep-chapters", action="store_true")
    p.add_argument("--keep-cover", action="store_true")
    p.add_argument("--drop-languages", action="store_true")


@operation(
    "metadata-clean",
    "Remove location, device, dates, names and telemetry - no re-encode",
    "System",
    options=_metadata_clean_options,
)
def op_metadata_clean(ctx: Ctx) -> Result:
    from core import metaclean as mc
    from core import photo_meta as pm

    src = ctx.args.inputs[0]
    if pm.is_photo(src):
        return _clean_photo(ctx, src)
    info = probe(src)
    before = mc.inspect(info)
    out = output_path(ctx, [src], "clean")
    part = part_of(out)
    argv, notes = mc.clean_command(
        info,
        src,
        part,
        mc.CleanOptions(
            keep_language=not ctx.args.drop_languages,
            keep_chapters=ctx.args.keep_chapters,
            keep_cover=ctx.args.keep_cover,
            deep=ctx.args.deep,
        ),
    )
    ctx.run(argv, info.duration)
    finish(part, out)
    after = mc.inspect(ff.probe(out, use_cache=False))
    left = mc.leftovers(after, keep_chapters=ctx.args.keep_chapters, keep_cover=ctx.args.keep_cover)
    return result(
        out, removed=[f.line() for f in before], still_there=[f.line() for f in left], notes=notes
    )


def _clean_photo(ctx: Ctx, src: str) -> Result:
    """A JPEG, PNG or WebP photo: its metadata blocks left out, the picture as it was."""
    from core import photo_meta as pm

    before = pm.inspect(src)
    out = output_path(ctx, [src], "clean")
    part = part_of(out)
    notes = pm.clean(src, part)
    finish(part, out)
    left = pm.inspect(out)
    return result(
        out, removed=[f.line() for f in before], still_there=[f.line() for f in left], notes=notes
    )
