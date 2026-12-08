"""
core/timeline.py - the Timeline Editor's project and its rendering
(gui/pages/timeline/page.py is the page).

A project is tracks of clips laid out in time:

* the **main** video track at the bottom (its clips fill the picture,
  letterboxed; a clip can crossfade in over the one before it),
* **overlay** tracks above it (videos and pictures placed, sized and moved -
  by keyframes too - over everything below),
* **text** (titles drawn by libass, positioned and animated),
* **audio** tracks (music, voice-overs) mixed with the clips' own sound.

Every clip can be trimmed, sped up or slowed down, faded in and out, and given
any Special Effects effect (core/ops/fxlab.py).

:func:`plan` turns any stretch of the project into one FFmpeg command: the
whole project for the export, a single moment for the preview frame, a few
seconds for live playback - all from the same code, so the preview is the
render.
"""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Any, cast

from core import ass
from core import keyframes as kf
from core.filters import exact_length

FORMAT_VERSION = 1
TRACK_KINDS = ("main", "overlay", "text", "audio")
PICTURE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


def _new_id() -> str:
    return uuid.uuid4().hex[:10]


@dataclass
class Clip:
    """One piece on a track.  *start* is where it begins on the timeline;
    *src_in* / *src_out* the part of the source used (seconds of the source;
    src_out 0 = to the end - stills and text use *length*)."""

    kind: str  # "video", "image", "audio", "text"
    start: float = 0.0
    path: str = ""
    src_in: float = 0.0
    src_out: float = 0.0
    length: float = 5.0  # stills, text and colour clips
    speed: float = 1.0
    volume: float = 1.0  # 0 mutes it
    fade_in: float = 0.0
    fade_out: float = 0.0
    crossfade: float = 0.0  # main track: dissolve in over the clip before it
    effect: str = ""  # a core.ops.fxlab effect id
    effect_values: dict[str, float | str] = field(default_factory=dict[str, float | str])
    # overlays and text: centre (% of the picture), size (% of the picture's width), opacity
    x: float = 50.0
    y: float = 50.0
    size: float = 40.0
    opacity: float = 1.0
    keys: list[dict[str, float]] = field(
        default_factory=list[dict[str, float]]
    )  # keyframes (core.keyframes.Key)
    # text
    text: str = ""
    font: str = "Montserrat"
    font_size: int = 72
    colour: str = "#FFFFFF"
    src_duration: float = 0.0  # the source's own length (when known)
    id: str = field(default_factory=_new_id)

    @property
    def duration(self) -> float:
        """How long it lasts on the timeline."""
        if self.kind in ("image", "text"):
            return max(0.04, self.length)
        end = self.src_out if self.src_out > self.src_in else self.src_duration
        return max(0.04, (end - self.src_in) / max(0.05, self.speed))

    @property
    def end(self) -> float:
        return self.start + self.duration

    def keyframes(self) -> list[kf.Key]:
        return [kf.Key(**k) for k in self.keys]


@dataclass
class Track:
    kind: str  # one of TRACK_KINDS
    name: str = ""
    clips: list[Clip] = field(default_factory=list[Clip])
    muted: bool = False  # no sound from this track
    hidden: bool = False  # no picture from this track
    id: str = field(default_factory=_new_id)


@dataclass
class Project:
    width: int = 1920
    height: int = 1080
    fps: float = 30.0
    tracks: list[Track] = field(default_factory=list[Track])
    background: str = "#000000"

    @classmethod
    def new(cls, width: int = 1920, height: int = 1080, fps: float = 30.0) -> Project:
        return cls(
            width,
            height,
            fps,
            [
                Track("text", "Text"),
                Track("overlay", "Overlay 1"),
                Track("main", "Main video"),
                Track("audio", "Music"),
            ],
        )

    @property
    def duration(self) -> float:
        return max((c.end for t in self.tracks for c in t.clips), default=0.0)

    def track(self, track_id: str) -> Track:
        return next(t for t in self.tracks if t.id == track_id)

    def find(self, clip_id: str) -> tuple[Track, Clip]:
        for t in self.tracks:
            for c in t.clips:
                if c.id == clip_id:
                    return t, c
        raise KeyError(clip_id)

    # ── editing ──────────────────────────────────────────────────────────────

    def split(self, clip_id: str, at: float) -> Clip | None:
        """Cut a clip in two at timeline time *at*; returns the second half."""
        track, clip = self.find(clip_id)
        if not clip.start + 0.04 < at < clip.end - 0.04:
            return None
        cut = at - clip.start
        second = replace(clip, id=_new_id(), start=at, crossfade=0.0, fade_in=0.0)
        if clip.kind in ("image", "text"):
            second.length = clip.length - cut
            clip.length = cut
        else:
            src_at = clip.src_in + cut * clip.speed
            second.src_in = src_at
            second.src_out = clip.src_out  # the same end as before (0: the source's end)
            clip.src_out = src_at
        second.keys = [
            {**k, "t": k["t"] - cut} for k in clip.keys if k.get("t", 0) >= cut
        ] or clip.keys
        clip.fade_out = 0.0
        track.clips.insert(track.clips.index(clip) + 1, second)
        return second

    def remove(self, clip_id: str) -> None:
        track, clip = self.find(clip_id)
        track.clips.remove(clip)

    def _shift_after(self, track: Track, at: float, by: float, skip: str = "") -> None:
        """Move every clip on *track* starting at or after *at* by *by* seconds."""
        for c in track.clips:
            if c.id != skip and c.start >= at - 1e-6:
                c.start = max(0.0, c.start + by)

    def ripple_remove(self, clip_id: str) -> None:
        """Remove a clip and pull the clips after it on its track back into its place."""
        track, clip = self.find(clip_id)
        track.clips.remove(clip)
        self._shift_after(track, clip.end, -(clip.end - clip.start))
        self.sort()

    def close_gaps(self, track_id: str) -> None:
        """Clips on *track_id* one straight after another from where the first
        starts (a clip's crossfade still overlaps the one before it)."""
        track = self.track(track_id)
        self.sort()
        prev: Clip | None = None
        for c in track.clips:
            if prev is not None:
                c.start = max(0.0, prev.end - c.crossfade)
            prev = c

    def insert_copy(self, clip: Clip, track_id: str, at: float) -> Clip:
        """A copy of *clip* on *track_id* starting at *at*.  On the main track
        the clips from there on move later to make room (nothing is covered)."""
        track = self.track(track_id)
        copy = replace(
            clip,
            id=_new_id(),
            start=max(0.0, at),
            keys=[dict(k) for k in clip.keys],
            effect_values=dict(clip.effect_values),
        )
        if track.kind == "main":
            self._shift_after(track, copy.start, copy.duration)
        track.clips.append(copy)
        self.sort()
        return copy

    def duplicate(self, clip_id: str) -> Clip:
        """A copy straight after the clip, on the same track."""
        track, clip = self.find(clip_id)
        return self.insert_copy(clip, track.id, clip.end)

    def detach_audio(self, clip_id: str) -> Clip | None:
        """A video clip's sound as a clip of its own on the first music track
        (lined up with the picture); the video clip itself goes quiet."""
        _track, clip = self.find(clip_id)
        music = next((t for t in self.tracks if t.kind == "audio"), None)
        if clip.kind != "video" or music is None or clip.volume <= 0:
            return None
        sound = replace(
            clip,
            id=_new_id(),
            kind="audio",
            effect="",
            effect_values={},
            keys=[],
            crossfade=0.0,
        )
        clip.volume = 0.0
        music.clips.append(sound)
        self.sort()
        return sound

    def add_track(self, kind: str) -> Track:
        """Another track of *kind*: overlays and text go on top, music at the bottom."""
        if kind not in TRACK_KINDS or kind == "main":
            raise ValueError(f"can't add a {kind} track")
        n = 1 + sum(1 for t in self.tracks if t.kind == kind)
        base = {"overlay": "Overlay", "text": "Text", "audio": "Music"}[kind]
        track = Track(kind, f"{base} {n}")
        if kind == "audio":
            self.tracks.append(track)
        else:
            self.tracks.insert(0, track)
        return track

    def remove_track(self, track_id: str) -> bool:
        """Take away an empty track that isn't the only one of its kind."""
        track = self.track(track_id)
        if track.clips or sum(1 for t in self.tracks if t.kind == track.kind) < 2:
            return False
        self.tracks.remove(track)
        return True

    def sort(self) -> None:
        for t in self.tracks:
            t.clips.sort(key=lambda c: c.start)

    # ── saving ───────────────────────────────────────────────────────────────

    def to_json(self) -> str:
        return json.dumps({"version": FORMAT_VERSION, "project": asdict(self)}, indent=1)

    @classmethod
    def from_json(cls, text: str) -> Project:
        raw: Any = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("That isn't a timeline project this version can read.")
        data = cast("dict[str, Any]", raw)
        if data.get("version") != FORMAT_VERSION:
            raise ValueError("That isn't a timeline project this version can read.")
        p = cast("dict[str, Any]", data["project"])
        tracks: list[Track] = []
        for td in cast("list[dict[str, Any]]", p.get("tracks", [])):
            clips = [Clip(**cd) for cd in cast("list[dict[str, Any]]", td.get("clips", []))]
            tracks.append(
                Track(
                    kind=str(td["kind"]),
                    name=str(td.get("name", "")),
                    clips=clips,
                    muted=bool(td.get("muted", False)),
                    hidden=bool(td.get("hidden", False)),
                    id=str(td.get("id") or _new_id()),
                )
            )
        return cls(
            int(p.get("width", 1920)),
            int(p.get("height", 1080)),
            float(p.get("fps", 30.0)),
            tracks,
            str(p.get("background", "#000000")),
        )

    def save(self, path: str) -> None:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(self.to_json())
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str) -> Project:
        with open(path, encoding="utf-8") as fh:
            return cls.from_json(fh.read())

    def missing(self) -> list[str]:
        """Source files that are no longer there."""
        return sorted(
            {c.path for t in self.tracks for c in t.clips if c.path and not os.path.isfile(c.path)}
        )


# ── rendering ────────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Plan:
    """An FFmpeg command for part of the project (no encoder or output yet):
    *inputs* (arguments), *graph* (``-filter_complex``, video out as [vout],
    sound as [aout]) and how long it lasts."""

    inputs: list[str]
    graph: str
    duration: float
    has_audio: bool


def _fit(w: int, h: int) -> str:
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"
    )


def _visible(clip: Clip, t0: float, t1: float) -> tuple[float, float] | None:
    """The part of *clip* inside [t0, t1) on the timeline, or None."""
    a, b = max(clip.start, t0), min(clip.end, t1)
    return (a, b) if b - a > 1e-3 else None


def _source_args(clip: Clip, a: float, b: float, fps: float) -> list[str]:
    """Input arguments reading the source for the timeline stretch [a, b]."""
    if clip.kind == "image":
        return ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{b - a + 0.1:.3f}", "-i", clip.path]
    src_from = clip.src_in + (a - clip.start) * clip.speed
    length = (b - a) * clip.speed
    return ["-ss", f"{src_from:.3f}", "-t", f"{length + 0.1:.3f}", "-i", clip.path]


def _lead(clip: Clip, a: float) -> float:
    """Where to start reading so every fade starts at or after it: a stretch
    beginning part-way through a fade reads from the fade's start (then trims)."""
    lead = a
    if a < clip.start + max(clip.fade_in, clip.crossfade):
        lead = clip.start
    if clip.fade_out > 0 and a > clip.end - clip.fade_out:
        lead = min(lead, clip.end - clip.fade_out)
    return max(clip.start, lead)


def _probe(path: str) -> Any:
    from core import ffmpeg as ff

    return ff.try_probe(path)


def _effect(clip: Clip, w: int, h: int) -> list[str]:
    if not clip.effect:
        return []
    from core.ops import fxlab

    eff = fxlab.BY_ID.get(clip.effect)
    return [fxlab.chain(eff, clip.effect_values, w, h)] if eff is not None else []


def _fades(clip: Clip, a: float, *, alpha: bool) -> list[str]:
    """Fades in the stretch's own time (its frames start at 0 at timeline time *a*)."""
    al = ":alpha=1" if alpha else ""
    out: list[str] = []
    if clip.fade_in > 0 and clip.start + clip.fade_in > a:  # (a finished fade is left out)
        out.append(f"fade=t=in:st={clip.start - a:.3f}:d={clip.fade_in:.3f}{al}")
    if clip.fade_out > 0:
        out.append(f"fade=t=out:st={clip.end - clip.fade_out - a:.3f}:d={clip.fade_out:.3f}{al}")
    return out


def _tempo_steps(speed: float) -> list[float]:
    """atempo takes 0.5..2 cleanly per step."""
    steps: list[float] = []
    s = max(0.05, speed)
    while s > 2.0:
        steps.append(2.0)
        s /= 2.0
    while s < 0.5:
        steps.append(0.5)
        s /= 0.5
    if abs(s - 1.0) > 1e-4:
        steps.append(s)
    return steps


@dataclass
class _Builder:
    """Collects inputs, graph steps and sound for :func:`plan`."""

    p: Project
    t0: float
    t1: float
    inputs: list[str] = field(default_factory=list[str])
    graph: list[str] = field(default_factory=list[str])
    audio: list[str] = field(default_factory=list[str])
    n: int = 0
    with_sound: bool = True

    def add_input(self, args: list[str]) -> int:
        self.inputs += args
        self.n += 1
        return self.n - 1

    def layer(self, clip: Clip, a: float, b: float, base: str, main: bool) -> str:
        """Clip *clip*'s picture for the timeline stretch [a, b] over *base*;
        returns the new base's label."""
        p = self.p
        w, h = p.width, p.height
        lead = _lead(clip, a)
        src = self.add_input(_source_args(clip, lead, b, p.fps))
        k = len(self.graph)
        lbl, out = f"v{k}", f"b{k}"
        f: list[str] = []
        if clip.kind == "image":
            f.append("setpts=PTS-STARTPTS")
        else:
            f.append(f"setpts=(PTS-STARTPTS)/{clip.speed:.4f}")
            info = _probe(clip.path)
            if self.with_sound and clip.volume > 0 and info is not None and info.has_audio:
                self.sound(clip, a, b, src, lead)
        f.append(f"fps={p.fps:g}")
        offset = a - self.t0
        if main:
            f += [
                _fit(w, h),
                *_effect(clip, w, h),
                "format=yuva420p",
                *_fades(clip, lead, alpha=False),
            ]
            if clip.crossfade > 0 and clip.start + clip.crossfade > lead:  # dissolve in
                f.append(f"fade=t=in:st={clip.start - lead:.3f}:d={clip.crossfade:.3f}:alpha=1")
            pos = "x=(W-w)/2:y=(H-h)/2"
        else:
            extra, pos = self._overlay(clip, lead)
            f += [*extra, *_fades(clip, lead, alpha=True)]
        if a - lead > 1e-3:  # read early for a fade: now drop what's before the stretch
            f.append(f"trim=start={a - lead:.3f},setpts=PTS-STARTPTS")
        f.append(f"setpts=PTS+{offset:.3f}/TB")
        self.graph.append(f"[{src}:v]" + ",".join(f) + f"[{lbl}]")
        enable = f"between(t,{offset:.3f},{b - self.t0:.3f})"
        self.graph.append(
            f"[{base}][{lbl}]overlay={pos}:eof_action=pass:format=auto:enable='{enable}'[{out}]"
        )
        return out

    def _overlay(self, clip: Clip, a: float) -> tuple[list[str], str]:
        """An overlay clip's filters (size, effect, keyframed turn and opacity)
        and the overlay filter's place (its centre following the keyframes)."""
        w = self.p.width
        info = _probe(clip.path)
        sw, sh = (
            info.require_video().display_size if info is not None and info.has_video else (16, 9)
        )
        ow = max(2, int(w * clip.size / 100) // 2 * 2)
        oh = max(2, round(ow * sh / max(1, sw) / 2) * 2)
        keys = clip.keyframes() or [kf.Key(0.0, clip.x, clip.y, 100.0, 0.0, clip.opacity)]
        # in the clip's chain time runs from 0 at *a*; the overlay's x / y see output time
        in_chain = [replace(key, t=key.t - (a - clip.start)) for key in keys]
        on_output = [replace(key, t=key.t + clip.start - self.t0) for key in keys]
        moving = kf.layer(in_chain, (ow, oh))
        pos = f"x='W*({kf.expr(on_output, 'x')})/100-w/2':y='H*({kf.expr(on_output, 'y')})/100-h/2'"
        return [f"scale={ow}:{oh}", *_effect(clip, ow, oh), moving.filters], pos

    def sound(self, clip: Clip, a: float, b: float, src: int, lead: float | None = None) -> None:
        """Clip *clip*'s sound for [a, b], in place on the output's timeline
        (*src* read from timeline time *lead*, for fades)."""
        lead = a if lead is None else lead
        lbl = f"a{len(self.audio)}"
        f = ["asetpts=PTS-STARTPTS", *(f"atempo={s:.5f}" for s in _tempo_steps(clip.speed))]
        f.append(f"volume={clip.volume:.3f}")
        if clip.fade_in > 0 and clip.start + clip.fade_in > lead:
            f.append(f"afade=t=in:st={clip.start - lead:.3f}:d={clip.fade_in:.3f}")
        if clip.fade_out > 0:
            f.append(f"afade=t=out:st={clip.end - clip.fade_out - lead:.3f}:d={clip.fade_out:.3f}")
        f.append(f"atrim=start={a - lead:.3f}:duration={b - a:.3f},asetpts=PTS-STARTPTS")
        f.append(f"adelay=delays={round((a - self.t0) * 1000)}:all=1")
        self.graph.append(f"[{src}:a]" + ",".join(f) + f"[{lbl}]")
        self.audio.append(f"[{lbl}]")


def _text_fade(c: Clip, t0: float) -> str:
    """libass \\fade for a text clip shown from max(start, t0): its fade in and
    out where they fall, starting part-way through when the stretch does."""
    ev = max(c.start, t0)

    def alpha_at(t: float) -> int:  # 0 = solid, 255 = invisible
        a = 1.0
        if c.fade_in > 0:
            a = min(a, (t - c.start) / c.fade_in)
        if c.fade_out > 0:
            a = min(a, (c.end - t) / c.fade_out)
        return round(255 * (1 - max(0.0, min(1.0, a))))

    if c.fade_in <= 0 and c.fade_out <= 0:
        return ""
    t2 = max(ev, min(c.start + c.fade_in, c.end))
    t3 = max(t2, c.end - c.fade_out)
    ms = [round((x - ev) * 1000) for x in (ev, t2, t3, c.end)]
    return f"\\fade({alpha_at(ev)},0,255,{ms[0]},{ms[1]},{ms[2]},{ms[3]})"


def _text_script(p: Project, t0: float, t1: float, folder: str) -> str | None:
    """The text clips inside [t0, t1) as one ASS file (times relative to t0)."""
    sc = ass.Script(p.width, p.height, wrap_style=0)
    scale = p.height / 1080
    n = 0
    for track in p.tracks:
        if track.kind != "text" or track.hidden:
            continue
        for c in track.clips:
            if _visible(c, t0, t1) is None or not c.text.strip():
                continue
            name = f"T{c.id}"
            sc.style(
                ass.Style(
                    name,
                    font=c.font,
                    size=round(c.font_size * scale),
                    colour=c.colour,
                    bold=True,
                    outline=round(4 * scale, 1),
                    shadow=round(2 * scale, 1),
                    alignment=5,
                )
            )
            body = ass.escape(c.text)
            fade = _text_fade(c, t0)
            keys = c.keyframes()
            if keys:
                shifted = [replace(k, t=k.t + c.start - t0) for k in keys]
                kf.ass_events(
                    shifted,
                    (p.width, p.height),
                    body,
                    c.end - t0,
                    lambda a, b, txt, st=name: sc.add(max(0.0, a), b, txt, st),
                )
            else:
                x, y = round(p.width * c.x / 100), round(p.height * c.y / 100)
                tags = f"{{\\an5\\pos({x},{y})\\alpha{ass.alpha_tag(1 - c.opacity)}{fade}}}"
                sc.add(max(0.0, c.start - t0), c.end - t0, tags + body, name)
            n += 1
    if not n:
        return None
    return sc.write(os.path.join(folder, f"text_{t0:.3f}_{t1:.3f}.ass"))


def plan(
    p: Project, t0: float = 0.0, t1: float | None = None, folder: str = "", *, sound: bool = True
) -> Plan:
    """The FFmpeg inputs and graph for the project from *t0* to *t1* seconds
    (default: all of it).  *folder* holds the text file, if there is text;
    *sound* False leaves the sound out (a still frame)."""
    end = p.duration if t1 is None else min(t1, p.duration)
    length = max(0.04, end - t0)
    b = _Builder(p, t0, t0 + length, with_sound=sound)
    bg = p.background.lstrip("#") or "000000"
    canvas = b.add_input(
        ["-f", "lavfi", "-i", f"color=c=0x{bg}:s={p.width}x{p.height}:r={p.fps:g}:d={length:.3f}"]
    )
    b.graph.append(f"[{canvas}:v]format=yuva420p[base]")
    base = "base"
    for track in reversed(p.tracks):  # the main track first, then overlays from the lowest up
        if track.kind not in ("main", "overlay") or track.hidden:
            continue
        for c in sorted(track.clips, key=lambda c: c.start):
            span = _visible(c, b.t0, b.t1)
            if span is not None and c.path:
                base = b.layer(c, span[0], span[1], base, track.kind == "main")
    for track in p.tracks:  # music and voice-overs
        if track.kind != "audio" or track.muted or not sound:
            continue
        for c in track.clips:
            span = _visible(c, b.t0, b.t1)
            if span is not None and c.path and c.volume > 0:
                lead = _lead(c, span[0])
                src = b.add_input(_source_args(c, lead, span[1], p.fps))
                b.sound(c, span[0], span[1], src, lead)
    text = _text_script(p, b.t0, b.t1, folder or tempfile.gettempdir())
    tail = "," + ass.subtitles_filter(text) if text else ""
    b.graph.append(f"[{base}]format=yuv420p{tail}[vout]")
    if b.audio:
        b.graph.append(
            "".join(b.audio) + f"amix=inputs={len(b.audio)}:normalize=0:dropout_transition=0,"
            f"{exact_length(length)}[aout]"
        )
    return Plan(b.inputs, ";".join(b.graph), length, bool(b.audio))


def sound_plan(p: Project, t0: float = 0.0, t1: float | None = None) -> Plan | None:
    """Only the sound of the project from *t0* to *t1* (no picture is decoded):
    for hearing it while it plays.  The graph ends in [aout]; None when nothing
    in that stretch makes a sound."""
    end = p.duration if t1 is None else min(t1, p.duration)
    length = max(0.04, end - t0)
    b = _Builder(p, t0, t0 + length)
    for track in p.tracks:
        if (track.kind == "audio" and track.muted) or (track.kind != "audio" and track.hidden):
            continue
        if track.kind == "text":
            continue
        for c in track.clips:
            span = _visible(c, b.t0, b.t1)
            if span is None or not c.path or c.volume <= 0 or c.kind == "image":
                continue
            if track.kind != "audio":
                info = _probe(c.path)
                if info is None or not info.has_audio:
                    continue
            lead = _lead(c, span[0])
            src = b.add_input(_source_args(c, lead, span[1], p.fps))
            b.sound(c, span[0], span[1], src, lead)
    if not b.audio:
        return None
    b.graph.append(
        "".join(b.audio) + f"amix=inputs={len(b.audio)}:normalize=0:dropout_transition=0,"
        f"{exact_length(length)}[aout]"
    )
    return Plan(b.inputs, ";".join(b.graph), length, True)


#: how live playback's sound comes out of FFmpeg: 16-bit stereo at this rate
LIVE_RATE = 48000


def live_sound_cmd(p: Project, at: float, seconds: float) -> list[str] | None:
    """FFmpeg playing the project's sound from *at* for *seconds*: raw 16-bit
    little-endian stereo PCM at LIVE_RATE on stdout, as fast as it's read (the
    player paces it); None when there's nothing to hear."""
    from core import ffmpeg as ff

    if p.duration <= 0:
        return None
    at = min(max(0.0, at), max(0.0, p.duration - 0.04))
    pl = sound_plan(p, at, at + seconds)
    if pl is None:
        return None
    head = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", *pl.inputs]
    out = ["-map", "[aout]", "-f", "s16le", "-ac", "2", "-ar", str(LIVE_RATE), "-"]
    return [*head, "-filter_complex", pl.graph, *out]


def muted_tracks(p: Project) -> set[str]:
    return {t.id for t in p.tracks if t.muted}


def clip_for(path: str, info: Any, start: float, kind: str = "") -> Clip:
    """A new clip of *path* (probed *info*) placed at *start*."""
    ext = os.path.splitext(path)[1].lower()
    if ext in PICTURE_EXTS and ext != ".gif":
        return Clip("image", start, path, length=5.0)
    dur = float(getattr(info, "duration", 0.0) or 0.0)
    has_video = bool(getattr(info, "has_video", False))
    k = kind or ("video" if has_video else "audio")
    return Clip(k, start, path, src_duration=dur)


def to_dict(keys: Sequence[kf.Key]) -> list[dict[str, float]]:
    return [asdict(k) for k in keys]


def copy_clip(c: Clip, **changes: Any) -> Clip:
    return replace(c, id=_new_id(), **changes)


def describe(c: Clip) -> str:
    """A clip's label on the timeline."""
    if c.kind == "text":
        return c.text.strip().splitlines()[0][:40] if c.text.strip() else "Text"
    return os.path.basename(c.path) or c.kind


Values = Mapping[str, float | str]


# ── commands ─────────────────────────────────────────────────────────────────


def preview_cmd(
    p: Project,
    at: float,
    size: tuple[int, int],
    folder: str,
    *,
    seconds: float = 0.05,
    live: bool = False,
) -> list[str] | None:
    """FFmpeg showing the project from *at*, fitted in *size*: one PNG on
    stdout, or (*live*) raw RGB frames at the pace they play."""
    from core import ffmpeg as ff

    if p.duration <= 0:
        return None
    at = min(max(0.0, at), max(0.0, p.duration - 0.04))
    pl = plan(p, at, at + seconds, folder, sound=False)
    w, h = ff.fit_even(p.width, p.height, *size)
    graph = pl.graph + f";[vout]scale={w}:{h},format=rgb24[pv]"
    inputs = pl.inputs
    if live:  # every input read at the pace it plays
        inputs = [a for x in inputs for a in (("-readrate", "1", x) if x == "-i" else (x,))]
    out = (
        ["-f", "rawvideo", "-"]
        if live
        else ["-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"]
    )
    head = [ff.ffmpeg_path(), "-hide_banner", "-nostdin", "-v", "error", *inputs]
    return [*head, "-filter_complex", graph, "-map", "[pv]", *out]


def still_cmd(p: Project, at: float, out: str, folder: str) -> list[str] | None:
    """FFmpeg saving the project's frame at *at* as a picture *out* at the
    project's full size (.jpg as a JPEG, anything else as a PNG); None when
    the timeline is empty."""
    from core import ffmpeg as ff

    if p.duration <= 0:
        return None
    at = min(max(0.0, at), max(0.0, p.duration - 0.04))
    pl = plan(p, at, at + 0.05, folder, sound=False)
    jpeg = os.path.splitext(out)[1].lower() in (".jpg", ".jpeg")
    codec = ["-c:v", "mjpeg", "-q:v", "2"] if jpeg else ["-c:v", "png"]
    head = [ff.ffmpeg_path(), "-y", "-hide_banner", "-nostdin", "-v", "error", *pl.inputs]
    pick = ["-map", "[vout]", "-frames:v", "1", *codec, "-update", "1"]
    return [*head, "-filter_complex", pl.graph, *pick, out]


def export_cmd(
    p: Project, out: str, venc: Any, container: str, folder: str
) -> tuple[list[str], float]:
    """The export: every track, the whole length, encoded with *venc*
    (a core.encoders.VideoEncode) into *out*."""
    from core import encoders as enc
    from core import ffmpeg as ff

    pl = plan(p, folder=folder)
    graph, vmap = pl.graph, "[vout]"
    if venc.filter_suffix:
        graph += f";[vout]{venc.filter_suffix}[venc]"
        vmap = "[venc]"
    audio = ["-map", "[aout]", *enc.default_audio(container)] if pl.has_audio else ["-an"]
    cmd = [ff.ffmpeg_path(), "-y", *venc.pre_input, *pl.inputs, "-filter_complex", graph]
    return [*cmd, "-map", vmap, *audio, *venc.args, out], pl.duration
