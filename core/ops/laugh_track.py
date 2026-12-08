"""
core/ops/laugh_track.py - the Laugh Track Remover (gui/pages/audio/laugh_track/):
the FFmpeg engine's filter chain and commands, and the AI engine's job
(audio-separator splits the sound; the dialogue stem goes back in).
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from dataclasses import dataclass

from core import ffmpeg as ff
from core.ops import audio_span
from core.queue_manager import TaskContext

#: where canned laughter sits, low and high (Hz): the EQ step's band unless changed
LAUGH_BAND: tuple[float, float] = (300.0, 5000.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Cleanup:
    """The FFmpeg engine's four steps, each on or off."""

    profile: bool = True  # noise reduction (afftdn)
    reduction: float = 12
    noise_floor: float = -40
    #: (start, end) seconds of laughter alone: the noise reduction learns it there
    #: (None: it only tracks the noise as it goes)
    sample: tuple[float, float] | None = None
    centre: bool = True  # keep the dialogue: the centre channel / dialoguenhance
    centre_mix: float = 0.5
    #: "aggressive": keep only the centre, dropping the wide stereo sides laughter sits in
    centre_only: bool = False
    channels: int = 2
    eq: bool = True  # dip the band laughter lives in
    eq_band: tuple[float, float] = LAUGH_BAND
    eq_depth: float = 6
    gate: bool = False  # duck what's below a threshold
    gate_threshold: float = -30
    gate_ratio: float = 4
    #: (start, end or None for the end): clean only there - theme tunes and
    #: credits outside it stay as they are (None: everywhere)
    between: tuple[float, float | None] | None = None
    rate: int = 48000  # the source's sample rate (for *between*)


def filter_chain(c: Cleanup) -> str | None:
    """The -af chain (None: no step is on)."""
    filters = _steps(c)
    if not filters:
        return None
    chain = ",".join(filters)
    if c.between is None:
        return chain
    # the surround mixes come out stereo: the untouched parts are made stereo too
    layout = "stereo" if c.centre and c.channels >= 6 else ""
    start, end = c.between
    return audio_span.only_between(chain, start, end, rate=c.rate, layout=layout, tag="lt")


def _steps(c: Cleanup) -> list[str]:
    """The filters of the steps that are on, in order."""
    filters: list[str] = []
    if c.profile:
        denoise = f"nr={c.reduction:.0f}:nf={c.noise_floor:.0f}:tn=1"
        if c.sample is None:
            filters.append(f"afftdn={denoise}")
        else:  # learn the laughter's spectrum from the sample, then take it out everywhere
            start, end = c.sample
            filters.append(
                f"asendcmd=c='{start:.3f} afftdn@laugh sn start;{end:.3f} afftdn@laugh sn stop'"
            )
            filters.append(f"afftdn@laugh={denoise}")
    if c.centre:
        # 5.1/7.1 mixes carry the dialogue in the centre channel; on stereo,
        # dialoguenhance pulls the centre-panned voice forward
        if c.channels >= 6:
            filters.append(
                "pan=stereo|c0=FC|c1=FC"
                if c.centre_only
                else "pan=stereo|c0=FC+0.2*FL+0.1*SL|c1=FC+0.2*FR+0.1*SR"
            )
        elif c.channels == 2:
            filters.append(
                f"dialoguenhance=original={max(0.0, 1.0 - c.centre_mix):.2f}:enhance=2:voice=4"
            )
            if c.centre_only:  # the middle of the mix only: the sides cancel out
                filters.append("pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1")
    if c.eq:
        low, high = c.eq_band
        filters.append(f"equalizer=f={(low + high) / 2:g}:t=h:w={high - low:g}:g=-{c.eq_depth:.0f}")
    if c.gate:
        filters.append(
            f"acompressor=threshold={c.gate_threshold:.0f}dB:ratio={c.gate_ratio:.1f}:attack=5:release=200:makeup=2"
        )
    return filters


def preview_cmd(src: str, af: str, title: str) -> list[str]:
    """The first 30 s through the chain, in a small player window."""
    return [
        ff.ffplay_path(),
        "-i",
        src,
        "-af",
        af,
        "-t",
        "30",
        "-window_title",
        title,
        "-x",
        "800",
        "-y",
        "450",
    ]


def _sound_out(video: bool, sound: str) -> list[str]:
    if video:
        return ["-map", "0:v:0", "-map", sound, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
    return ["-map", sound, "-c:a", "pcm_s16le"]


def render_cmd(src: str, af: str, out: str, *, video: bool) -> list[str]:
    """The cleaned sound - with the untouched picture (*video*), or as a WAV."""
    tail = _sound_out(True, "0:a:0") if video else ["-map", "0:a:0", "-vn", "-c:a", "pcm_s16le"]
    return [ff.ffmpeg_path(), "-y", "-i", src, "-af", af, *tail, out]


_DIALOGUE_TAGS = ("(other)", "(vocals)", "(no crowd)", "(no_crowd)", "(speech)", "(dialog")
_CROWD_TAGS = ("(crowd)", "(laugh", "(instrumental)")


def dialogue_stem(stems: Sequence[str]) -> str | None:
    """Which of the separated files is the dialogue (by the model's naming), if it can tell."""
    pick = next((f for f in stems if any(tag in f.lower() for tag in _DIALOGUE_TAGS)), None)
    if pick is None and len(stems) == 2:
        pick = next((f for f in stems if not any(tag in f.lower() for tag in _CROWD_TAGS)), None)
    return pick


@dataclass(frozen=True, slots=True, kw_only=True)
class AiSeparation:
    """The AI engine: extract the sound, separate it with *model*, put the dialogue back."""

    src: str
    cli: str  # the audio-separator program
    model: str
    video: bool
    duration: float | None

    def run(self, ctx: TaskContext, out: str) -> int:
        job = ctx.tempdir()  # private: nothing outside it is ever touched
        wav = os.path.join(job, "input.wav")
        ctx.log("Step 1: extracting the audio…")
        extract = [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            self.src,
            "-map",
            "0:a:0",
            "-vn",
            "-c:a",
            "pcm_s16le",
            wav,
        ]
        ctx.span(0.0, 0.1).run(extract, duration=self.duration)
        ctx.log(f"Step 2: separating with {self.model} (this can take a while)…")
        separate = [
            self.cli,
            wav,
            "--model_filename",
            self.model,
            "--output_dir",
            job,
            "--output_format",
            "WAV",
        ]
        res = ff.run(separate, on_line=ctx.log, cancel=ctx.cancelled)
        if res.cancelled:
            raise ff.CancelledError("cancelled")
        if res.returncode != 0:
            raise RuntimeError("The AI separator failed:\n" + "\n".join(res.log_tail[-6:]))
        stems = [f for f in os.listdir(job) if f.lower().endswith(".wav") and f != "input.wav"]
        pick = dialogue_stem(stems)
        if pick is None:
            raise RuntimeError(
                "Could not tell which separated stem is the dialogue: " + ", ".join(stems)
            )
        ctx.log(f"Step 3: building the final file from {pick}…")
        final = [
            ff.ffmpeg_path(),
            "-y",
            "-i",
            self.src,
            "-i",
            os.path.join(job, pick),
            *_sound_out(self.video, "1:a:0"),
        ]
        ctx.span(0.95, 1.0).run([*final, ctx.output(out)], duration=self.duration)
        return 0
