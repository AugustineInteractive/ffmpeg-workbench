"""Command-line operations on sound and subtitles: extract audio, normalize,
clean voice, subtitles (speech to text), burn and convert subtitles."""

from __future__ import annotations

import argparse
import os
import shutil

from core import ffmpeg as ff
from core.cli.base import (
    CliError,
    Ctx,
    Result,
    add_inputs,
    finish,
    operation,
    output_path,
    part_of,
    probe,
    result,
    video_opts,
)


def _extract_audio_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--format", default="mp3", choices=["mp3", "m4a", "wav", "flac", "opus", "ogg"])
    p.add_argument("--copy", action="store_true")


@operation(
    "extract-audio",
    "Save the sound as mp3 / m4a / wav / flac / opus (or --copy as is)",
    "Audio",
    options=_extract_audio_options,
)
def op_extract_audio(ctx: Ctx) -> Result:
    from core.ops.extractor import copy_extension
    from core.ops.shared import audio_encoder_args

    src = ctx.args.inputs[0]
    info = probe(src)
    if not info.has_audio:
        raise CliError("The file has no sound.")
    ext = copy_extension(info.require_audio().codec) if ctx.args.copy else "." + ctx.args.format
    out = output_path(ctx, [src], "audio", ext)
    part = part_of(out)
    codec = ["-c:a", "copy"] if ctx.args.copy else audio_encoder_args(out)
    ctx.run(
        [ff.ffmpeg_path(), "-y", "-i", src, "-map", "0:a:0", "-vn", *codec, part], info.duration
    )
    finish(part, out)
    return result(out)


def _normalize_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument(
        "--target", default="streaming", choices=["streaming", "youtube", "ebu", "atsc", "film"]
    )


@operation(
    "normalize",
    "Even out loudness to a standard (two-pass): streaming, youtube, ebu, atsc, film",
    "Audio",
    options=_normalize_options,
)
def op_normalize(ctx: Ctx) -> Result:
    from core import loudness as ln
    from core.ops.shared import audio_job_args

    src = ctx.args.inputs[0]
    info = probe(src)
    if not info.has_audio:
        raise CliError("The file has no sound.")
    _label, i, tp, lra = ln.TARGETS[ctx.args.target]
    res = ctx.run(ln.measure_cmd(src, i, tp, lra), info.duration, 0.0, 0.5)
    meas = ln.parse_measurement(res.log_tail)
    af = ln.normalise_filter(i, tp, lra, meas, info.require_audio().sample_rate or 48000)
    out = output_path(ctx, [src], "normalized")
    part = part_of(out)
    ctx.run(
        [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            src,
            "-af",
            af,
            *audio_job_args(part, info),
            "-map_metadata",
            "0",
            part,
        ],
        info.duration,
        0.5,
        1.0,
    )
    finish(part, out)
    return result(out, loudness_target=i)


def _clean_voice_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--method", default="neural", choices=["neural", "fft"])


@operation(
    "clean-voice",
    "Remove background noise from speech (neural or spectral)",
    "Audio",
    options=_clean_voice_options,
)
def op_clean_voice(ctx: Ctx) -> Result:
    from core.ops import voice_isolation as vi
    from core.ops.shared import audio_job_args

    src = ctx.args.inputs[0]
    info = probe(src)
    if not info.has_audio:
        raise CliError("The file has no sound.")
    af = vi.denoise_filter(ctx.args.method, model=os.path.join(vi.models_dir(), "sh.rnnn"))
    out = output_path(ctx, [src], "clean")
    part = part_of(out)
    ctx.run(
        [ff.ffmpeg_path(), "-y", "-i", src, "-af", af, *audio_job_args(part, info), part],
        info.duration,
    )
    finish(part, out)
    return result(out)


def _subtitles_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--model", default="base", choices=["tiny", "base", "small", "turbo"])
    p.add_argument("--language", default="auto")
    p.add_argument("--translate", action="store_true", help="into English")
    p.add_argument("--burn", action="store_true")
    p.add_argument(
        "--words",
        choices=["highlight", "pop", "karaoke", "single"],
        help="animated word-by-word captions (TikTok style), burned in",
    )
    video_opts(p)


@operation(
    "subtitles",
    "Make subtitles from speech, offline (SRT next to the video, or --burn into it)",
    "Social",
    options=_subtitles_options,
)
def op_subtitles(ctx: Ctx) -> Result:
    from core import whisper

    src = ctx.args.inputs[0]
    info = probe(src)
    if not info.has_audio:
        raise CliError("The file has no sound.")
    if not whisper.cli_path():
        raise CliError("The speech engine (whisper-cli) is missing from this copy.")
    if not whisper.is_installed(ctx.args.model):
        ctx.log(f"Downloading the {ctx.args.model} speech model (one time)…")
        whisper.download_model(ctx.args.model)
    wav = os.path.join(ctx.tmp(), "audio.wav")
    ctx.run(whisper.audio_extract_cmd(src, wav), info.duration, 0.0, 0.1)
    base = os.path.join(ctx.tmp(), "subs")
    words = getattr(ctx.args, "words", None)
    res = ff.run(
        whisper.transcribe_cmd(
            wav,
            whisper.model_path(ctx.args.model),
            base,
            language=ctx.args.language,
            translate=ctx.args.translate,
            formats=("srt", "json") if words else ("srt",),
        )
    )
    if words:
        return _word_captions(ctx, src, info, base, words)
    if res.returncode != 0 or not os.path.isfile(base + ".srt"):
        raise CliError("Speech recognition failed:\n" + "\n".join(res.log_tail[-6:]))
    if not ctx.args.burn:
        out = (
            output_path(ctx, [src], "subs", ".srt")
            if ctx.args.output
            else os.path.splitext(src)[0] + ".srt"
        )
        if os.path.exists(out) and not ctx.args.overwrite:
            raise CliError(f"{out} already exists - add --overwrite or -o.")
        shutil.copyfile(base + ".srt", out)
        return result(out)
    if not info.has_video:
        raise CliError("--burn needs a video.")
    out = output_path(ctx, [src], "subtitled")
    from core import filters as fl

    ctx.render_chain(src, info, out, fl.subtitles_filter(base + ".srt"))
    return result(out)


def _word_captions(ctx: Ctx, src: str, info: ff.MediaInfo, base: str, style: str) -> Result:
    """Animated word captions from whisper's word times, burned in (the .ass kept beside it)."""
    from core import ass
    from core.ops import word_captions as wc
    from core.ops.karaoke import segments_from_whispercpp

    if not info.has_video:
        raise CliError("--words needs a video.")
    if not os.path.isfile(base + ".json"):
        raise CliError("Speech recognition failed (no word times).")
    lines = segments_from_whispercpp(base + ".json")
    if not lines:
        raise CliError("No speech was recognised.")
    out = output_path(ctx, [src], "captions")
    w, h = info.require_video().display_size
    script = wc.script(lines, (w // 2 * 2, h // 2 * 2), wc.CaptionStyle(style=style))
    ass_path = script.write(os.path.splitext(out)[0] + ".ass")
    ctx.render_chain(src, info, out, ass.subtitles_filter(ass_path))
    return result(out, captions=ass_path)


def _burn_subs_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--subs", required=True)
    video_opts(p)


@operation(
    "burn-subs",
    "Burn an existing subtitle file (.srt/.ass/.vtt) into the picture",
    "Social",
    options=_burn_subs_options,
)
def op_burn_subs(ctx: Ctx) -> Result:
    from core import filters as fl

    src = ctx.args.inputs[0]
    info = probe(src, video=True)
    if not os.path.isfile(ctx.args.subs):
        raise CliError(f"Subtitle file not found: {ctx.args.subs}")
    out = output_path(ctx, [src], "subtitled")
    ctx.render_chain(src, info, out, fl.subtitles_filter(ctx.args.subs))
    return result(out)


def _convert_subs_options(p: argparse.ArgumentParser) -> None:
    add_inputs(p, 1)
    p.add_argument("--to", choices=("srt", "vtt", "ass", "lrc"), default="srt")
    p.add_argument(
        "--track", type=int, default=0, help="which text subtitle track of a video (0 = first)"
    )
    p.add_argument("--shift", type=float, default=0.0, help="seconds; negative = earlier")
    p.add_argument("--fps-fix", default="none", help="e.g. 23.976_to_25, 25_to_24")


@operation(
    "convert-subs",
    "Subtitles (a file, or a video's text track) to SRT/VTT/ASS/LRC, optionally re-timed",
    "Social",
    options=_convert_subs_options,
)
def op_convert_subs(ctx: Ctx) -> Result:
    from core.ops import subconvert as sc

    src = ctx.args.inputs[0]
    if ctx.args.fps_fix not in sc.FRAME_RATE_FIXES:
        raise CliError("--fps-fix is one of: " + ", ".join(sc.FRAME_RATE_FIXES))
    track: int | None = None
    if os.path.splitext(src)[1].lower() not in sc.SUBTITLE_FILE_EXTS:
        info = probe(src)
        texts = [s for s in info.streams if s.type == "subtitle" and not sc.is_picture(s.codec)]
        n = int(ctx.args.track)
        if not 0 <= n < len(texts):
            raise CliError(f"No text subtitle track {n} (the video has {len(texts)}).")
        track = texts[n].index
    out = output_path(ctx, [src], "converted", sc.FORMATS[ctx.args.to][0])
    part = part_of(out)
    retime = sc.Retime(ctx.args.shift, sc.FRAME_RATE_FIXES[ctx.args.fps_fix])
    job = sc.Conversion(src=src, fmt=ctx.args.to, track=track, retime=retime)
    job.run(ctx.tmp(), ctx.run, part, ctx.log)
    finish(part, out)
    return {"ok": True, "output": out}
