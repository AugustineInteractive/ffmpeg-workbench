"""gui/pages/cutting/beat_sync.py - Beat Sync Cutter

Build a music montage: pick a song and some clips, and the video cuts land
exactly on the beat.

Beat detection: FFmpeg turns the music into an energy envelope (200 Hz);
onsets are the rises in log-energy.  The tempo comes from the envelope's
autocorrelation (70-180 BPM, biased towards ~120 to avoid double/half
tempo), the phase from the best-aligned grid, and each beat is then nudged
to the nearest strong onset so live, drifting tempos are followed.
"Every hit" mode uses the onsets themselves (sensitivity = threshold).

Rendering: every segment is encoded on its own with frame counts taken
from the cumulative beat times (so there is no drift, however many cuts),
then the segments are joined losslessly and the song is laid underneath.
"""

from __future__ import annotations

import os
from functools import partial
from typing import Any

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks, ui
from core.beats import ENV_RATE, beat_grid, envelope, estimate_tempo, onset_peaks, onset_strength
from core.i18n import Choices, Labels, t
from core.ops import beat_montage as bm
from core.ops.shared import frame_rate
from core.tools import ToolId
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import FileBox, Page, SaveBox
from gui.kit.time_fields import Span
from gui.kit.var import BooleanVar, DoubleVar, StringVar

ORDERS = Labels(
    "beat_sync.orders",
    {
        "sequential": "In order, continuing through each clip",
        "shuffle": "Shuffle clips and positions",
    },
)
ACCENTS = Labels(
    "beat_sync.accents",
    {"none": "Nothing", "flash": "A white flash", "punch": "A zoom punch"},
)
SIZES = Choices(
    "beat_sync.sizes",
    {
        "Same as the first clip": None,
        "1920×1080": (1920, 1080),
        "1080×1920 (vertical)": (1080, 1920),
        "1280×720": (1280, 720),
        "1080×1080 (square)": (1080, 1080),
    },
)
#: how many bars the music's energy is drawn with
STRIP_BARS = 400


class BeatSyncPage(Page):
    TOOL = ToolId.BEAT_SYNC_CUTTER
    beatsChanged = Signal()
    clipsChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.clips: list[tuple[str, float]] = []
        self.beats: list[float] = []
        self._music_dur = 0.0
        self._onset: list[float] | None = None
        self._period: float | None = None
        self._job = ""
        self._chosen = -1
        self._heard = ""
        self._status = t("beat_sync.choose_a_music_file")
        self.music_row = FileBox(kind="media", drops="audio", on_change=self._music_chosen)
        self.src_var = self.music_row.var
        self.mode_var = StringVar("grid")
        self.sens_var = DoubleVar(0.5)
        self.every_var = StringVar("2")
        self.song_part = Span(
            joiner=t("beat_sync.song_to"),
            end_hint=t("beat_sync.song_to_the_end"),
            on_change=self.beatsChanged.emit,
        )
        self.fade_var = BooleanVar(False)
        self.order_var = StringVar(ORDERS["sequential"])
        self.size_var = StringVar(next(iter(SIZES)))
        self.accent_var = StringVar(ACCENTS["none"])
        self.encoder = EncoderBox(codecs=("h264", "hevc", "av1"))
        self.out_row = SaveBox(suggest=self._suggest)
        self.mode_var.trace_add("write", lambda *_: self._analyse())
        self.sens_var.trace_add("write", lambda *_: self._schedule())
        self.every_var.trace_add("write", lambda *_: self.beatsChanged.emit())
        self.main_action = self._render

    def _suggest(self) -> str:
        return self.suggest_output(self.music_row.path, "montage", ".mp4")

    # ── what the QML shows ──────────────────────────────────────────────────
    def _g_status(self) -> str:
        return self._status

    def _g_strip(self) -> dict[str, Any]:
        """The music's energy (0..1 bars), the beats (0..1 across, cut or not) and
        the part of the song in use - for the strip under the music."""
        dur = self._music_dur or 1.0
        bars: list[float] = []
        if self._onset:
            step = max(1, len(self._onset) // STRIP_BARS)
            peak = max(self._onset) or 1.0
            bars = [max(self._onset[i : i + step]) / peak for i in range(0, len(self._onset), step)]
        every = int(self.every_var.get() or 1)
        beats = [{"at": b / dur, "cut": i % every == 0} for i, b in enumerate(self.beats)]
        a, b = self._window()
        return {"bars": bars, "beats": beats, "from": a / dur, "to": b / dur}

    def _g_clips(self) -> list[str]:
        return [f"{os.path.basename(p)}   ({ff.format_time(d)})" for p, d in self.clips]

    def _g_chosen(self) -> int:
        return self._chosen

    status = Property(str, _g_status, notify=beatsChanged)  # type: ignore[assignment]
    strip = Property("QVariantMap", _g_strip, notify=beatsChanged)  # type: ignore[assignment]
    clipRows = Property("QVariantList", _g_clips, notify=clipsChanged)  # type: ignore[assignment]
    chosen = Property(int, _g_chosen, notify=clipsChanged)  # type: ignore[assignment]
    everyChoices = Property("QVariantList", lambda _s: ["1", "2", "4", "8", "16"], constant=True)  # type: ignore[assignment]
    orderChoices = Property("QVariantList", lambda _s: list(ORDERS.values()), constant=True)  # type: ignore[assignment]
    sizeChoices = Property("QVariantList", lambda _s: list(SIZES), constant=True)  # type: ignore[assignment]
    accentChoices = Property("QVariantList", lambda _s: list(ACCENTS.values()), constant=True)  # type: ignore[assignment]

    @Slot(str)
    def act(self, what: str) -> None:
        {"add": self._add, "remove": self._remove, "clear": self._clear, "save": self._save_beats}[
            what
        ]()

    @Slot(int)
    def choose(self, index: int) -> None:
        self._chosen = index if 0 <= index < len(self.clips) else -1
        self.clipsChanged.emit()

    # ── clips ───────────────────────────────────────────────────────────────
    def add_clip(self, path: str) -> bool:
        info = ff.try_probe(path)
        if info is None or not info.has_video or info.duration <= 0.2:
            return False
        self.clips.append((path, info.duration))
        self.clipsChanged.emit()
        return True

    def _add(self) -> None:
        for p in self.pick_sources("video"):
            self.add_clip(p)

    def _remove(self) -> None:
        if 0 <= self._chosen < len(self.clips):
            del self.clips[self._chosen]
            self._chosen = min(self._chosen, len(self.clips) - 1)
            self.clipsChanged.emit()

    def _clear(self) -> None:
        self.clips.clear()
        self._chosen = -1
        self.clipsChanged.emit()

    def load_file(self, path: str) -> bool:
        info = ff.try_probe(path)
        if info is None:
            return False
        if info.has_video and self.music_row.path:
            self.add_clip(path)
        else:
            self.music_row.set(path)
            self.music_row.flush()
        return True

    # ── analysis ────────────────────────────────────────────────────────────
    def _say(self, text: str) -> None:
        self._status = text
        self.beatsChanged.emit()

    def _schedule(self) -> None:
        if self._job:
            ui.after_cancel(self._job)
        self._job = self.after(250, self._pick_beats)

    def _music_chosen(self, path: str) -> None:
        if path == self._heard:
            return  # the same song again (typed, then the box settled)
        self._heard = path
        self._analyse()
        if not self.out_row.path:
            self.out_row.set(self._suggest())

    def _analyse(self) -> None:
        path = self.music_row.path
        info = ff.try_probe(path) if path else None
        if info is None or not info.has_audio:
            self._say(t("beat_sync.the_music_file_needs_an_audio_track"))
            return
        self._music_dur = info.duration
        self.beats, self._onset, self._period = [], None, None  # not the last song's
        self._say(t("beat_sync.listening_for_the_beat"))

        def work() -> tuple[list[float], float]:
            on = onset_strength(envelope(path))
            return on, estimate_tempo(on)

        tasks.submit(
            work, on_done=partial(self._analysed, path), on_error=self._failed, name="BeatDetect"
        )

    def _analysed(self, path: str, res: tuple[list[float], float]) -> None:
        if path != self.music_row.path:
            return  # a song chosen before this one
        self._onset, self._period = res
        self._pick_beats()

    def _failed(self, exc: BaseException) -> None:
        self._say(t("beat_sync.beat_detection_failed_exc", exc=exc))

    def _pick_beats(self) -> None:
        self._job = ""
        if self._onset is None or self._period is None:
            return
        if self.mode_var.get() == "grid":
            self.beats = beat_grid(self._onset, self._period)
            bpm = 60 * ENV_RATE / self._period
            self._say(t("beat_sync.bpm_1f_bpm_beats_beats", bpm=bpm, beats=len(self.beats)))
        else:
            self.beats = onset_peaks(self._onset, float(self.sens_var.get()))
            self._say(t("beat_sync.beats_hits", beats=len(self.beats)))

    def _window(self) -> tuple[float, float]:
        """(start, end) of the part of the song in use - all of it when the times
        can't be read."""
        try:
            a, b = self.song_part.span(self._music_dur or None)
        except ValueError:
            return 0.0, self._music_dur
        return a, self._music_dur if b is None else b

    def _song_part(self, duration: float) -> tuple[float, float] | None:
        """(start, end) of the part of a *duration*-second song to use; None after
        saying why it can't be used."""
        try:
            a, b = self.song_part.span(duration)
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return None
        end = duration if b is None else b
        if end - a < 1.0 or a >= duration:
            dialogs.showwarning(t("common.warning"), t("beat_sync.song_part_too_short"))
            return None
        return a, end

    def _save_beats(self) -> None:
        if not self.beats:
            return
        out = dialogs.ask_save("beats.txt", kind="text", defaultextension=".txt")
        if out:
            with open(out, "w", encoding="utf-8") as fh:
                fh.write("\n".join(f"{b:.3f}" for b in self.beats) + "\n")
            self.log_line(
                t("beat_sync.saved_beats_beat_times_to_out", beats=len(self.beats), out=out),
                "success",
            )

    # ── the render ──────────────────────────────────────────────────────────
    def _ready(self) -> ff.MediaInfo | None:
        """The music's probe, when there's music, beats and clips (else why not is said)."""
        minfo = common.check_source(self, self.music_row.path, need_video=False, what="Music")
        if minfo is None:
            return None
        if not self.beats:
            dialogs.showwarning(
                t("common.warning"), t("beat_sync.no_beats_yet_wait_for_the_analysis")
            )
            return None
        if not self.clips:
            dialogs.showwarning(t("common.warning"), t("beat_sync.add_some_video_clips"))
            return None
        return minfo

    def _render(self) -> None:
        music = self.music_row.path
        minfo = self._ready()
        part = self._song_part(minfo.duration) if minfo is not None else None
        if part is None:
            return
        first = ff.probe(self.clips[0][0])
        size = SIZES.get(self.size_var.get())
        w, h = size if size else common.even_size(first)
        fps_str = frame_rate(first)
        num, _, den = fps_str.partition("/")
        fps = float(num) / float(den or 1)
        cuts = bm.song_window(self.beats, *part)[:: int(self.every_var.get() or 1)]
        total = part[1] - part[0]
        plan = bm.frame_plan(cuts, total, fps)
        order = ORDERS.code_of(self.order_var.get(), "sequential")
        segments = bm.assign_sources(plan, self.clips, order, fps)
        inputs = [music] + [c[0] for c in self.clips]
        out = self.confirm_output(self.out_row.path or self._suggest(), inputs)
        if not out:
            return
        self.out_row.set(out)
        container = common.container_of(out)
        job = bm.MontageJob(
            segments=segments,
            music=music,
            size=(w, h),
            rate=fps_str,
            fps=fps,
            duration=total,
            venc=self.encoder.video_encode(container),
            container=container,
            accent=ACCENTS.code_of(self.accent_var.get(), "none"),
            music_start=part[0],
            fade_out=bm.music_fade(total) if self.fade_var.get() else 0.0,
        )
        self.log_line(
            t(
                "beat_sync.plan_cuts_w_h_fps_str_total",
                plan=len(plan),
                w=w,
                h=h,
                fps_str=fps_str,
                total=ff.format_time(total),
            )
        )
        common.queue_job(
            self,
            common.Job(name="Beat montage", out=out, work=job.run, duration=total, inputs=inputs),
        )
