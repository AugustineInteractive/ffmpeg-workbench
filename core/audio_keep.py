"""
core/audio_keep.py - what happens to a film's sound when a tool re-encodes it.

Surround sound (5.1, 7.1) is either kept - when the output codec can hold that
many channels - or mixed down to stereo, the person's choice (:class:`Surround`):

* **stereo, clear dialogue** (:data:`DIALOGUE_DOWNMIX`): FFmpeg's own ``-ac 2``
  puts the centre channel - where films keep the voices - 3 dB *under* the
  front left and right, and the surrounds as loud as the centre, so speech
  gets lost under music and effects.  This mix keeps the centre 3 dB *over*
  the fronts and the surrounds 6 dB under the centre, scaled so it never
  clips.  It works on any layout (5.1, 5.1(side), 7.1, quad...).
* **stereo, Pro Logic II** (:data:`PROLOGIC_DOWNMIX`): the surrounds are folded
  into the stereo out of phase (FFmpeg's ``dplii`` matrix encoding), so a
  Pro Logic II receiver can spread them back out, and plain stereo players
  still play ordinary stereo.

When the output codec holds fewer channels than the source (MP3: two; AC-3
and E-AC-3: 5.1) the sound is fitted - mixed down with clear dialogue rather
than by FFmpeg's automatic mix.  Opus takes 5.1 only in the Vorbis channel
order, so a film's 5.1(side) is relabelled for it (:data:`OPUS_LAYOUTS`)
instead of the encoder refusing it; :func:`opus_layouts` does that for every
command the app runs.

**Passthrough**: AC-3, E-AC-3, DTS and Dolby TrueHD are copied untouched when the
output container holds them (:func:`can_pass`) - MKV holds all four, MP4 and
MOV the Dolby Digital ones (DTS and TrueHD in MP4 play on few players), WebM
none - and encoded otherwise.

:func:`plan` decides one sound track; :func:`track_args` turns the plan into
FFmpeg arguments for output track *n*.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from core import encoders as enc
from core import ffmpeg as ff
from core.i18n import Labels, t


class Surround(StrEnum):
    """What becomes of 5.1 / 7.1 sound."""

    KEEP = "keep"
    STEREO = "stereo"
    PROLOGIC = "prologic"


SURROUND_LABELS = Labels(
    "audio_keep.surround",
    {
        Surround.KEEP: "Keep it (5.1 / 7.1) when the format can",
        Surround.STEREO: "Stereo, dialogue kept clear",
        Surround.PROLOGIC: "Stereo, Pro Logic II (surround in the stereo)",
    },
)

#: stereo with the centre (dialogue) 3 dB over the fronts and the surrounds 6 dB
#: under it; LFE left out (as in ITU-R BS.775); scaled so no channel can clip
DIALOGUE_DOWNMIX = "aresample=ochl=stereo:clev=1.414:slev=0.7:lfe_mix_level=0:rematrix_maxval=1"
#: stereo with the surrounds matrix-encoded out of phase (Dolby Pro Logic II style)
PROLOGIC_DOWNMIX = "aresample=ochl=stereo:matrix_encoding=dplii"
#: the layouts libopus takes (Vorbis channel order): 5.1(side) becomes 5.1, and so on
OPUS_LAYOUTS = "aformat=channel_layouts=mono|stereo|3.0|quad|5.0|5.1|6.1|7.1"

#: the most channels each codec holds (by encoders' audio key); others hold 7.1
MAX_CHANNELS = {"mp3": 2, "ac3": 6, "eac3": 6, "alac": 6}
#: the layout a source with more channels than a codec holds is fitted into
_FIT_LAYOUT = {6: "5.1(side)", 8: "7.1"}

#: the formats passed through untouched (ffprobe's names) and how they are called
PASSTHROUGH = {"ac3": "AC-3", "eac3": "E-AC-3", "dts": "DTS", "truehd": "Dolby TrueHD"}
_DOLBY = frozenset(("ac3", "eac3"))
#: which of them each container holds (one not listed holds none)
_PASS_INTO: dict[str, frozenset[str]] = {
    "mkv": frozenset(PASSTHROUGH),
    "mka": frozenset(PASSTHROUGH),
    "ts": frozenset(PASSTHROUGH),
    "m2ts": frozenset(PASSTHROUGH),
    "mp4": _DOLBY,
    "mov": _DOLBY,
    "m4v": frozenset(("ac3",)),
}


def can_pass(container: str, codec: str) -> bool:
    """Can sound in *codec* (ffprobe's name) be copied as it is into *container*?"""
    return codec in _PASS_INTO.get(container.lower().lstrip("."), frozenset())


def is_surround(stream: ff.Stream) -> bool:
    """More than two channels (5.1, 7.1, quad...)."""
    return stream.channels > 2


def layout_name(stream: ff.Stream) -> str:
    """How the sound's channels are called: "5.1", "7.1", "stereo", "6 channels"."""
    layout = stream.channel_layout.split("(")[0]
    return layout or t("audio_keep.n_channels", n=stream.channels)


def describe(info: ff.MediaInfo) -> str:
    """The sound tracks these choices concern - surround, or in a passthrough format -
    as "5.1 DTS, 7.1 Dolby TrueHD" ("" when there are none)."""
    found = [
        f"{layout_name(a)} {PASSTHROUGH.get(a.codec, a.codec.upper())}"
        for a in info.audio_streams
        if is_surround(a) or a.codec in PASSTHROUGH
    ]
    return ", ".join(dict.fromkeys(found))


def max_channels(key: str) -> int:
    """The most channels the codec *key* (an encoders audio key) holds."""
    return MAX_CHANNELS.get(key, 8)


def downmix(surround: Surround) -> str:
    """The filter that mixes any sound down to stereo the *surround* way ("" for KEEP)."""
    return {Surround.STEREO: DIALOGUE_DOWNMIX, Surround.PROLOGIC: PROLOGIC_DOWNMIX}.get(
        surround, ""
    )


@dataclass(frozen=True, slots=True)
class SoundChoice:
    """The person's choice: what becomes of surround sound, and whether AC-3 / E-AC-3 /
    DTS / TrueHD pass through untouched."""

    surround: Surround = Surround.KEEP
    passthrough: bool = False


@dataclass(frozen=True, slots=True)
class TrackPlan:
    """What is done with one sound track: *codec* (an encoders audio key, or "copy"),
    the *filters* it goes through ("" none), and *notes* for the person."""

    codec: str
    filters: str = ""
    notes: tuple[str, ...] = ()

    @property
    def copied(self) -> bool:
        return self.codec == "copy"


def _codec_for(stream: ff.Stream, want: str, container: str) -> tuple[str, list[str]]:
    """(the codec key to encode with, notes): *want* when *container* takes it."""
    box = container.upper()
    if want == "copy":
        key = enc.audio_key_from_probe(stream.codec)
        if key and enc.audio_ok_for(container, key):
            return "copy", []
        fallback = enc.default_audio_for(container)
        return fallback, [t("audio_keep.cant_copy", codec=stream.codec, container=box, to=fallback)]
    if not enc.audio_ok_for(container, want):
        fallback = enc.default_audio_for(container)
        return fallback, [t("audio_keep.doesnt_fit", codec=want, container=box, to=fallback)]
    return want, []


def _fitted(stream: ff.Stream, key: str) -> tuple[list[str], list[str]]:
    """(filters, notes) for surround *stream* encoded as *key*: kept, or fitted into
    the channels the codec holds."""
    most = max_channels(key)
    if stream.channels <= most:
        return ([OPUS_LAYOUTS] if key == "opus" else []), []
    if most == 2:
        note = t("audio_keep.fitted_stereo", codec=key.upper(), layout=layout_name(stream))
        return [DIALOGUE_DOWNMIX], [note]
    layout = _FIT_LAYOUT.get(most, "7.1")
    note = t("audio_keep.fitted", codec=key.upper(), layout=layout_name(stream), to=layout)
    return [f"aresample=ochl={layout}"], [note]


def plan(
    stream: ff.Stream,
    want: str,
    container: str,
    *,
    surround: Surround = Surround.KEEP,
    passthrough: bool = False,
) -> TrackPlan:
    """What to do with sound *stream* asked to become *want* (an encoders audio key,
    or "copy") in *container*: passed through, copied, encoded - and mixed down
    or fitted when it is surround (see the module notes)."""
    notes: list[str] = []
    mixdown = is_surround(stream) and surround is not Surround.KEEP
    name = PASSTHROUGH.get(stream.codec)
    if passthrough and name and not mixdown:
        if can_pass(container, stream.codec):
            return TrackPlan("copy", notes=(t("audio_keep.passed", codec=name),))
        notes.append(t("audio_keep.cant_pass", codec=name, container=container.upper()))
        want = enc.default_audio_for(container) if want == "copy" else want
    if mixdown:  # mixing down means encoding, even when "copy" was asked for
        key = want if want != "copy" else enc.default_audio_for(container)
        key, more = _codec_for(stream, key, container)
        label = SURROUND_LABELS[surround]
        notes += [*more, t("audio_keep.mixed_down", layout=layout_name(stream), how=label)]
        return TrackPlan(key, downmix(surround), tuple(notes))
    key, more = _codec_for(stream, want, container)
    notes += more
    if key == "copy" or not is_surround(stream):
        return TrackPlan(key, notes=tuple(notes))
    filters, more = _fitted(stream, key)
    return TrackPlan(key, ",".join(filters), (*notes, *more))


#: audio options given a stream specifier for one track
_PER_TRACK = ("-c:a", "-b:a", "-q:a")


def track_args(p: TrackPlan, n: int, container: str, bitrate: str | None = None) -> list[str]:
    """FFmpeg arguments that make output sound track *n* what *p* says (its ``-map``
    is the caller's); *bitrate* for the encoders that take one (None: their own)."""
    if p.copied:
        return [f"-c:a:{n}", "copy"]
    spec = enc.audio(p.codec, bitrate, container=container)
    args = [f"{x}:{n}" if x in _PER_TRACK else x for x in spec]
    return [*args, f"-filter:a:{n}", p.filters] if p.filters else args


# ── Opus and 5.1(side), for every command ────────────────────────────────────

_CODEC_OPT = re.compile(r"^-(?:c|codec):a((?::\d+)?)$|^-acodec()$")
_GRAPHS = ("-filter_complex", "-lavfi", "-filter_complex_script", "-/filter_complex")


def opus_layouts(args: list[str]) -> list[str]:
    """*args* (an FFmpeg command) with Opus given a channel layout it takes: libopus
    refuses 5.1(side) - the usual layout of a film's AC-3 or DTS - and the
    encode fails.  :data:`OPUS_LAYOUTS` is added to the sound's filters (it
    changes nothing for mono, stereo, 5.1 or 7.1).  Commands it can't be sure
    of - several Opus outputs, a filter graph, several audio filter options -
    are left as they are, as is a command that already sets the layout."""
    last_input = max((i for i, a in enumerate(args[:-1]) if a == "-i"), default=-1)
    spots = [
        (i, m.group(1) or "")
        for i, a in enumerate(args[:-1])
        if i > last_input and (m := _CODEC_OPT.match(a)) and args[i + 1] == "libopus"
    ]
    if len(spots) != 1 or any(a in _GRAPHS for a in args) or "channel_layouts=" in " ".join(args):
        return args
    at, spec = spots[0]
    chains = [i for i, a in enumerate(args[:-1]) if a == "-af" or a.startswith("-filter:a")]
    out = list(args)
    if not chains:
        out[at + 2 : at + 2] = [f"-filter:a{spec}" if spec else "-af", OPUS_LAYOUTS]
    elif len(chains) == 1 and out[chains[0]] in ("-af", "-filter:a", f"-filter:a{spec}"):
        out[chains[0] + 1] = f"{out[chains[0] + 1]},{OPUS_LAYOUTS}"
    else:
        return args
    return out
