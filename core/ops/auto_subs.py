"""core/ops/auto_subs.py - the Auto-Subtitles job: speech to subtitles with
whisper.cpp, run on the render queue (both windows' pages queue it).

* :class:`Transcription` - the model (downloaded once), the sound as 16 kHz WAV,
  whisper-cli, then the files (.srt, .vtt, .txt) copied to their places.
* :class:`WordCaptions` - speech to animated word captions burned into the
  video: whisper's word times (JSON), an ASS script in the chosen style (kept
  next to the video, to edit or reuse), then one encode.
* :func:`iso639_2` - the three-letter language code a subtitle track is tagged with.
"""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from core import ass, whisper
from core import ffmpeg as ff
from core.encoders import VideoEncode
from core.i18n import t, t_or
from core.ops import word_captions as wc
from core.queue_manager import TaskContext

NO_SPEECH = "No speech was recognised in this file."


@dataclass(frozen=True)
class Options:
    language: str  # "auto" or a code
    translate: bool
    max_len: int
    prompt: str
    start: float = 0.0  # only from here...
    end: float | None = None  # ...to here (None: the end)


@dataclass
class Transcription:
    """Speech to subtitles (see the module's docstring)."""

    src: str
    model: str
    stream: int
    duration: float | None
    formats: tuple[str, ...]
    outputs: list[str]
    opts: Options
    detected: str = ""
    share: float = 1.0  # how much of the progress bar the speech recognition fills

    def __post_init__(self) -> None:
        self.detected = self.opts.language if self.opts.language != "auto" else ""

    def run(self, _p: object, cancelled: Callable[[], bool], ctx: TaskContext) -> int:
        out_base = self.transcribe(ctx, cancelled)
        for fmt_, final in zip(self.formats, self.outputs, strict=False):
            produced = f"{out_base}.{fmt_}"
            if not os.path.isfile(produced) or os.path.getsize(produced) == 0:
                raise RuntimeError(NO_SPEECH)
            shutil.copyfile(produced, ctx.output(final))
        return 0

    def transcribe(self, ctx: TaskContext, cancelled: Callable[[], bool]) -> str:
        """Run whisper; returns the base path its files (base.srt, base.json...) are at."""
        if not whisper.is_installed(self.model):
            ctx.log(
                t(
                    "auto_subs.downloading_the_label_model_one_time",
                    label=whisper.MODEL_LABELS[self.model],
                )
            )
            whisper.download_model(self.model, lambda f: ctx.progress(0.25 * f), cancelled)
        tmp = ctx.tempdir()
        wav = os.path.join(tmp, "audio.wav")
        o = self.opts
        ctx.span(0.25, 0.3).run(  # up to the end of the part: whisper skips to its start
            whisper.audio_extract_cmd(self.src, wav, duration=o.end, stream=self.stream),
            duration=o.end or self.duration,
        )
        out_base = os.path.join(tmp, "subs")
        cmd = whisper.transcribe_cmd(
            wav,
            whisper.model_path(self.model),
            out_base,
            language=o.language,
            translate=o.translate,
            max_len=o.max_len,
            formats=self.formats,
            prompt=o.prompt,
        )
        cmd += whisper.offset_args(o.start)
        ctx.log("$ " + ff.format_cmd(cmd))
        res = ff.run(cmd, on_line=partial(self._line, ctx), cancel=cancelled)
        if res.cancelled:
            raise ff.CancelledError("cancelled")
        if res.returncode != 0:
            ctx.task.log_tail = res.log_tail[-40:]
            raise RuntimeError("Speech recognition failed:\n" + "\n".join(res.log_tail[-6:]))
        return out_base

    def _line(self, ctx: TaskContext, line: str) -> None:
        m = re.search(r"auto-detected language:\s*([a-z]{2,3})", line)
        if m:
            self.detected = m.group(1)
        frac = whisper.parse_progress(line)
        if frac is not None:
            ctx.progress(0.3 + (self.share - 0.3) * frac)
        elif line.startswith("[") or "auto-detected language" in line:
            ctx.log(line)


def _even_size(info: ff.MediaInfo) -> tuple[int, int]:
    w, h = info.require_video().display_size
    return max(2, w // 2 * 2), max(2, h // 2 * 2)


@dataclass
class WordCaptions(Transcription):
    """Speech to animated word captions burned into the video (see the module's
    docstring)."""

    style: wc.CaptionStyle = field(default_factory=wc.CaptionStyle)
    venc: VideoEncode | None = None
    info: ff.MediaInfo | None = None

    def run(self, _p: object, cancelled: Callable[[], bool], ctx: TaskContext) -> int:
        from core.ops.karaoke import segments_from_whispercpp
        from core.ops.shared import RenderJob

        base = self.transcribe(ctx, cancelled)
        if not os.path.isfile(base + ".json"):
            raise RuntimeError(NO_SPEECH)
        lines = segments_from_whispercpp(base + ".json")
        if not lines:
            raise RuntimeError(NO_SPEECH)
        if self.info is None or self.venc is None:
            raise RuntimeError("Animated captions need a video.")
        final = self.outputs[0]
        script = wc.script(lines, _even_size(self.info), self.style)
        ass_path = script.write(os.path.splitext(final)[0] + ".ass")
        ctx.log(t_or("auto_subs.captions_file", "Captions: {path}").format(path=ass_path))
        job = RenderJob(
            src=self.src,
            info=self.info,
            out=ctx.output(final),
            chain=ass.subtitles_filter(ass_path),
            name="Word captions",
        )
        ctx.span(0.6, 1.0).run(job.command(self.venc), duration=self.duration)
        return 0


#: the file extensions each output format writes (two for SRT + VTT)
FORMAT_EXTS: dict[str, list[str]] = {
    "srt": [".srt"],
    "vtt": [".vtt"],
    "both": [".srt", ".vtt"],
    "txt": [".txt"],
    "words": [".mp4"],
}


def whisper_formats(fmt: str) -> tuple[str, ...]:
    """What whisper-cli is asked to write for output format *fmt*."""
    return {"both": ("srt", "vtt"), "words": ("json",)}.get(fmt, (fmt,))


_ISO2_TO_3 = {
    "en": "eng",
    "es": "spa",
    "fr": "fra",
    "de": "deu",
    "it": "ita",
    "pt": "por",
    "nl": "nld",
    "pl": "pol",
    "ru": "rus",
    "uk": "ukr",
    "tr": "tur",
    "ar": "ara",
    "fa": "fas",
    "hi": "hin",
    "bn": "ben",
    "ur": "urd",
    "ja": "jpn",
    "ko": "kor",
    "zh": "zho",
    "vi": "vie",
    "th": "tha",
    "id": "ind",
    "ms": "msa",
    "tl": "tgl",
    "sw": "swa",
    "ro": "ron",
    "el": "ell",
    "cs": "ces",
    "sv": "swe",
    "da": "dan",
    "no": "nor",
    "fi": "fin",
    "hu": "hun",
    "he": "heb",
}


def iso639_2(code: str) -> str:
    """ "en" -> "eng" ("und" when not known)."""
    return _ISO2_TO_3.get(code, "und")
