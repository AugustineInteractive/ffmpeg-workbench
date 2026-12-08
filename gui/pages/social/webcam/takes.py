"""Webcam Studio: recording - an editable take (each layer's feed kept, the look
chosen afterwards, then saved), an instant recording (made as it's seen), and
reacting to a video full screen."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QImage

from core import paths, tasks, ui
from core.i18n import t, t_or
from core.queue_manager import TaskContext
from core.webcam import timer as wt
from gui.bridge import tidy
from gui.kit import common, dialogs
from gui.kit.encoder import EncoderBox
from gui.kit.page import Page, SaveBox
from gui.pages.social.webcam.live import ReactionFeeds, image_of_bgr
from gui.pages.social.webcam.panels import RecordTimer, SoundPanel

if TYPE_CHECKING:
    from core.webcam.compose import Scene
    from core.webcam.record import Take, TakeRecorder
    from core.webcam.stack import SourceChoice, Stack
    from core.webcam.studio import Studio


class Output(NamedTuple):
    """Where recordings go and how they're encoded."""

    row: SaveBox
    encoder: EncoderBox
    suggest: Callable[[], str]


class Look(NamedTuple):
    """The page's: "editable" or "instant"; the scene now; a layer's source changed."""

    mode: Callable[[], str]
    scene: Callable[[], Scene]
    changed: Callable[[], object]


def _record_text() -> str:
    return t_or("webcam.record", "● Record")


class Takes(QObject):
    """Recording for *page*: the studio (*studio()*), the sound panel, the layers
    (*stack*), the countdown and limit (*timer*), where it goes (*out*)."""

    page_part = True
    changed = Signal()

    def __init__(
        self,
        page: Page,
        *,
        studio: Callable[[], Studio | None],
        sound: SoundPanel,
        stack: Stack,
        timer: RecordTimer,
        out: Output,
        look: Look,
    ) -> None:
        super().__init__()
        self._page = page
        self._studio = studio
        self._sound = sound
        self._stack = stack
        self._out = out
        self._look = look
        self.take: Take | None = None
        self.recording: TakeRecorder | None = None
        self.instant_out = ""
        self.record_started = 0.0
        self.reactions = ReactionFeeds()
        self._before_take: dict[int, SourceChoice] = {}  # each layer's source, by key
        self._timer = timer
        self._plan = wt.Timer()  # the countdown and limit of the recording under way
        self._counting: str | None = None  # the countdown's next tick
        self._record_text = _record_text()
        self._take_text = ""

    # what the QML shows ────────────────────────────────────────────────────
    def _g_record(self) -> str:
        return tidy(self._record_text)

    def _g_take(self) -> str:
        return self._take_text

    def _g_has_take(self) -> bool:
        return self.take is not None

    def _g_live(self) -> bool:
        studio = self._studio()
        return self.recording is not None or (studio is not None and studio.instant is not None)

    def _g_reactions(self) -> QObject:
        return self.reactions

    recordText = Property(str, _g_record, notify=changed)  # type: ignore[assignment]
    takeText = Property(str, _g_take, notify=changed)  # type: ignore[assignment]
    hasTake = Property(bool, _g_has_take, notify=changed)  # type: ignore[assignment]
    isRecording = Property(bool, _g_live, notify=changed)  # type: ignore[assignment]
    reactionFeeds = Property(QObject, _g_reactions, constant=True)  # type: ignore[assignment]

    @property
    def reaction(self) -> ReactionFeeds | None:
        """The reaction window's pictures while it's open."""
        return self.reactions if self.reactions.open else None

    def _say_record(self, text: str) -> None:
        self._record_text = text
        self.changed.emit()

    # ── recording ──────────────────────────────────────────────────────

    @Slot()
    def toggle_record(self) -> None:
        """Record or Stop: a countdown first when one is set (pressing again
        during it calls the recording off)."""
        studio = self._studio()
        if studio is None:
            return
        if self._counting is not None:
            self._call_off()
        elif self.recording is not None:
            self._stop_take()
        elif studio.instant is not None:
            self._stop_instant()
        else:
            try:
                self._plan = self._timer.value()
            except ValueError as exc:
                dialogs.showwarning(t_or("common.warning", "Warning"), str(exc))
                return
            self._count(self._plan.countdown)

    def _count(self, left: int) -> None:
        """The countdown on the Record button, then the recording."""
        if left > 0:
            self._say_record(
                t_or("webcam.starting_in", "Starting in {n}… (click to call off)").format(n=left)
            )
            self._counting = ui.after(1000, partial(self._count, left - 1))
            return
        self._counting = None
        if self._look.mode() == "instant":
            self._start_instant()
        else:
            self._start_take()
        self._watch()  # (nothing to watch when it didn't start)

    def _call_off(self) -> None:
        if self._counting is not None:
            ui.after_cancel(self._counting)
        self._counting = None
        self._say_record(_record_text())

    def _watch(self) -> None:
        """Stop the recording when its time is up (looked at 5 times a second)."""
        if not self._g_live():
            return
        left = wt.time_left(self._plan, self.record_started, time.monotonic())
        if left is None:
            return
        if left <= 0:
            self.toggle_record()
            return
        self._say_record(
            t_or("webcam.stop_left", "■ Stop ({left} left)").format(left=wt.clock(left))
        )
        ui.after(200, self._watch)

    def _folder(self) -> str:
        return paths.temp_dir("webcam_")

    def _start_take(self) -> None:
        studio = self._studio()
        assert studio is not None
        self.discard_take(quiet=True)
        self.recording = studio.record_take(self._folder(), self._sound.mic_id())
        self.record_started = time.monotonic()
        self._say_record(t_or("webcam.stop", "■ Stop"))

    def _stop_take(self) -> None:
        recording, self.recording = self.recording, None
        self._say_record(_record_text())
        if recording is not None:
            tasks.submit(recording.finish, on_done=self._take_ready, name="WebcamTake")

    def _take_ready(self, take: Take) -> None:
        """An editable take: show it, replaying, with every setting still open
        (each camera layer now plays what it recorded)."""
        self.take = take
        self._before_take = {layer.key: layer.source for layer in self._stack.layers}
        for i, feed in enumerate(take.feeds):
            key = take.keys[i] if i < len(take.keys) else None
            layer = next((la for la in self._stack.layers if la.key == key), None)
            if feed and layer is not None and feed[0].path.startswith(take.folder):
                layer.source = replace(layer.source, kind="video", loop=True, paths=(feed[0].path,))
        minutes, seconds = divmod(int(take.length), 60)
        self._take_text = t_or(
            "webcam.take_ready",
            "{length} recorded.  Change anything you like - look, effects, stickers, layout, voice - "
            "then save it.  The preview replays it.",
        ).format(length=f"{minutes}:{seconds:02d}")
        self.changed.emit()
        self._look.changed()

    @Slot()
    def discard(self) -> None:
        self.discard_take()

    def discard_take(self, quiet: bool = False) -> None:
        if self.take is None:
            return
        if not quiet and not dialogs.askyesno(
            t_or("webcam.take", "Your recording"),
            t_or("webcam.discard_ask", "Throw this recording away?"),
        ):
            return
        self.take = None
        for layer in self._stack.layers:
            layer.source = self._before_take.get(layer.key, layer.source)
        self._before_take = {}
        self.changed.emit()
        self._look.changed()

    def save_take(self) -> None:
        from core.vision.frames import Output as Encode
        from core.webcam import record

        take = self.take
        if take is None:
            return
        out = self._page.confirm_output(
            self._out.row.path or self._out.suggest(), [], default_ext=".mp4"
        )
        if not out:
            return
        self._out.row.set(out)
        scene = self._look.scene()
        sound = record.Sound(
            self._sound.mic_id() and "mic",
            self._sound.voice_filter(),
            float(self._sound.mic_volume.get()),
            float(self._sound.video_volume.get()),
        )
        how = Encode.using(self._out.encoder.video_encode(common.container_of(out)))

        def work(ctx: TaskContext) -> None:
            ctx.log(t_or("webcam.rendering", "Making the video with your chosen look…"))
            record.render_take(
                take,
                scene,
                sound,
                ctx.output(out),
                how,
                progress=ctx.progress,
                cancelled=ctx.cancelled,
            )

        self._page.run_worker(
            work,
            on_done=lambda rc: self._page.show_result(rc, out),
            output=out,
            name="Webcam Studio",
        )

    def _start_instant(self) -> None:
        from core.vision.frames import Output as Encode

        studio = self._studio()
        assert studio is not None
        out = self._page.confirm_output(
            self._out.row.path or self._out.suggest(), [], default_ext=".mp4"
        )
        if not out:
            return
        self._out.row.set(out)
        self.instant_out = out
        how = Encode.using(self._out.encoder.video_encode("mkv"))
        studio.record_instant(self._folder(), self._sound.mic_id(), how)
        self.record_started = time.monotonic()
        self._say_record(t_or("webcam.stop", "■ Stop"))

    def _stop_instant(self) -> None:
        from core.webcam import record

        studio = self._studio()
        assert studio is not None
        self._say_record(_record_text())
        started = self.record_started
        result = studio.stop_instant()
        if result is None:
            return
        video, mic, length = result
        videos = studio.video_segments(started, started + length)
        sound = record.Sound(
            self._sound.mic_id(),
            self._sound.voice_filter(),
            float(self._sound.mic_volume.get()),
            float(self._sound.video_volume.get()),
        )
        out = self.instant_out
        cmd = record.finish_instant(video, mic, sound, videos, length, out)
        self._page.run_ffmpeg(
            cmd,
            on_done=lambda rc: self._page.show_result(rc, out),
            output=out,
            name="Webcam Studio",
        )

    # ── reaction mode ──────────────────────────────────────────────────

    @Slot()
    def react(self) -> None:
        if self._studio() is None:
            return
        video = next(
            (la for la in self._stack.layers if la.source.kind == "video" and la.source.paths),
            None,
        )
        if video is None:
            dialogs.showinfo(
                t_or("webcam.react", "🎬 React full screen"), t("webcam.react_how_layers")
            )
            return
        video.restart += 1  # start it from the beginning
        self._look.changed()
        ui.after(300, partial(self._react_go, video.key, video.source.loop))

    def _react_go(self, video: int, loop: bool) -> None:
        """Record while *video* (the layer's key) plays full screen."""
        studio = self._studio()
        assert studio is not None
        self.discard_take(quiet=True)
        self.recording = studio.record_take(self._folder(), self._sound.mic_id())
        self.record_started = time.monotonic()
        if not loop:
            studio.on_video_end = lambda: ui.call_soon(self._react_end)
        seen = {"video": -1, "me": -1}

        def frame() -> QImage | None:
            src = studio.source_of(video)
            if src is None:
                return None
            picture, n = src.latest()
            if n == seen["video"]:
                return None
            seen["video"] = n
            return image_of_bgr(picture)

        def me() -> QImage | None:
            n = studio.preview()[1]
            if n == seen["me"]:
                return None
            seen["me"] = n
            return image_of_bgr(studio.preview_image())

        self.reactions.begin(frame, me, self._react_closed)
        self.changed.emit()

    def _react_end(self) -> None:
        self.reactions.close()

    def _react_closed(self) -> None:
        self.changed.emit()
        studio = self._studio()
        if studio is not None:
            studio.on_video_end = None
        self._stop_take()
