"""Command-line operations that fetch or speak: text to speech, download."""

from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path

from core import ffmpeg as ff
from core import proc as _proc
from core.cli.base import CliError, Ctx, Result, operation, result


def _tts_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--text")
    p.add_argument("--text-file")
    p.add_argument("--voice", default="en-GB-RyanNeural")
    p.add_argument("--offline", action="store_true")


@operation(
    "tts",
    "Speak text into an audio file (--text or --text-file; --offline for the system voice)",
    "Audio",
    options=_tts_options,
)
def op_tts(ctx: Ctx) -> Result:
    from core import tts

    text = ctx.args.text or (
        Path(ctx.args.text_file).read_text(encoding="utf-8") if ctx.args.text_file else ""
    )
    if not text.strip():
        raise CliError("Give --text or --text-file.")
    engine = "system" if ctx.args.offline or not tts.edge_available() else "edge"
    out = ctx.args.output or os.path.abspath("speech" + (".mp3" if engine == "edge" else ".wav"))
    if os.path.exists(out) and not ctx.args.overwrite:
        raise CliError(f"{out} already exists - add --overwrite or -o.")
    tmp = os.path.join(ctx.tmp(), "speech" + (".mp3" if engine == "edge" else ".wav"))
    try:
        tts.synthesize(text, tmp, tts.Voice(engine=engine, name=ctx.args.voice))
    except tts.TTSError as exc:
        raise CliError(str(exc)) from None
    if os.path.splitext(out)[1].lower() == os.path.splitext(tmp)[1].lower():
        shutil.copyfile(tmp, out)
    else:
        from core.ops.shared import audio_encoder_args

        ctx.run([ff.ffmpeg_path(), "-y", "-i", tmp, *audio_encoder_args(out), out])
    return result(out, engine=engine)


def _download_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("url")
    p.add_argument("--audio-only", action="store_true")
    p.add_argument("--max-height", type=int, default=0)
    p.add_argument(
        "--format",
        default="",
        choices=["mp4", "mkv", "webm", "mov", "mp3", "m4a", "opus", "flac", "wav"],
        help="a video container, or a sound format (that means --audio-only); "
        "default mp4, or mp3 with --audio-only",
    )


@operation(
    "download",
    "Download a video you have the right to save (or --audio-only), following the app's "
    "network settings",
    "Social",
    options=_download_options,
)
def op_download(ctx: Ctx) -> Result:
    from core import network
    from core.ytdlp import base_argv, ytdlp_path

    if not ytdlp_path():
        raise CliError("yt-dlp is missing from this copy.")
    folder = ctx.args.output or os.getcwd()
    os.makedirs(folder, exist_ok=True)
    try:
        argv = base_argv(url=ctx.args.url)
    except OSError as exc:
        raise CliError(network.explain_error(exc)) from None
    template = os.path.join(folder, "%(title).150B [%(id)s].%(ext)s")
    sound = ("mp3", "m4a", "opus", "flac", "wav")
    want = ctx.args.format or ("mp3" if ctx.args.audio_only else "mp4")
    if ctx.args.audio_only and want not in sound:
        raise CliError(f"--audio-only saves sound: use --format {'|'.join(sound)}.")
    if want in sound:
        argv += ["-x", "--audio-format", want, "--audio-quality", "0"]
    else:
        from core.ops.youtube import share_format

        fmt = share_format(ctx.args.max_height)
        argv += ["-f", fmt, "--merge-output-format", want, "--remux-video", want]
    argv += [
        "--no-overwrites",
        "--no-playlist",
        "--print",
        "after_move:filepath",
        "-o",
        template,
        ctx.args.url,
    ]
    r = _proc.run(argv, timeout=None, env=network.subprocess_env(url=ctx.args.url))
    if r.returncode != 0:
        raise CliError(
            "Download failed:\n" + "\n".join((r.stderr or r.stdout).strip().splitlines()[-6:])
        )
    path = (r.stdout.strip().splitlines() or [""])[-1]
    return result(path) if path and os.path.isfile(path) else {"ok": True, "output": folder}


# ── Entry point ───────────────────────────────────────────────────────────────
