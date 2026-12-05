"""Webcam Studio: recording - an editable take (each layer's feed kept, the look
chosen afterwards, then saved), an instant recording (made as it's seen), and
reacting to a video full screen."""

from __future__ import annotations

import time
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox
from typing import TYPE_CHECKING, NamedTuple

from core import paths, tasks, ui
from core.i18n import t_or
from core.queue_manager import TaskContext
from core.scaling import px
from core.webcam import timer as wt
from tabs import common
from tabs.base_tab import BaseTab
from tabs.kit.reaction_window import ReactionWindow
from tabs.kit.webcam_panels import KINDS, SoundPanel, SourceRow
from tabs.widgets import EncoderPanel, SaveRow

if TYPE_CHECKING:
    from core.webcam.compose import Scene
    from core.webcam.record import Take, TakeRecorder
    from core.webcam.studio import Studio
    from tabs.social.webcam.timer import RecordTimer


class TakeWidgets(NamedTuple):
    """The page's widgets a recording changes."""

    record: tk.Button  # Record / Stop
    save: tk.Button  # Save the video
    take_bar: tk.LabelFrame  # "Your recording", shown while a take waits
    take_lbl: tk.Label
    timer: RecordTimer  # the countdown and the length to stop after


class Output(NamedTuple):
    """Where recordings go and how they're encoded, and the page's log."""

    row: SaveRow
    encoder: EncoderPanel
    console: tk.Text
    suggest: Callable[[], str]


def kinds() -> list[tuple[str, str]]:
    return list(KINDS.items())


class Takes:
    """Recording for *page*: the studio (*studio()*), the sound panel and the two
    layers' sources; *mode()* is "editable" or "instant"; *scene()* the look
    now, *changed()* after a layer's source changes; *restarts* counts each
    layer's restarts (a video reacted to starts from the beginning)."""

    def __init__(
        self,
        page: BaseTab,
        *,
        studio: Callable[[], Studio | None],
        sound: SoundPanel,
        sources: list[SourceRow],
        widgets: TakeWidgets,
        out: Output,
        look: tuple[Callable[[], str], Callable[[], Scene], Callable[[], object]],
        restarts: list[int],
    ) -> None:
        self._page = page
        self._studio = studio
        self._sound = sound
        self._sources = sources
        self._buttons = widgets
        self._out = out
        self._mode, self._scene, self._changed = look
        self._restarts = restarts
        self.take: Take | None = None
        self.recording: TakeRecorder | None = None
        self.instant_out = ""
        self.record_started = 0.0
        self.reaction: ReactionWindow | None = None
        self._before_take: list[tuple[int, str, list[str]]] = []
        self._timer = widgets.timer
        self._plan = wt.Timer()  # the countdown and limit of the recording under way
        self._counting: str | None = None  # the countdown's next tick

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
                messagebox.showwarning(
                    t_or("common.warning", "Warning"), str(exc), parent=self._page
                )
                return
            self._count(self._plan.countdown)

    def _count(self, left: int) -> None:
        """The countdown on the Record button, then the recording."""
        if left > 0:
            self._buttons.record.config(
                text=t_or("webcam.starting_in", "Starting in {n}… (click to call off)").format(
                    n=left
                )
            )
            self._counting = self._page.after(1000, self._count, left - 1)
            return
        self._counting = None
        if self._mode() == "instant":
            self._start_instant()
        else:
            self._start_take()
        self._watch()  # (nothing to watch when it didn't start)

    def _call_off(self) -> None:
        if self._counting is not None:
            self._page.after_cancel(self._counting)
        self._counting = None
        self._buttons.record.config(text=t_or("webcam.record", "● Record"))

    def _watch(self) -> None:
        """Stop the recording when its time is up (looked at 5 times a second)."""
        studio = self._studio()
        going = self.recording is not None or (studio is not None and studio.instant is not None)
        if not going or not self._page.winfo_exists():
            return
        left = wt.time_left(self._plan, self.record_started, time.monotonic())
        if left is None:
            return
        if left <= 0:
            self.toggle_record()
            return
        self._buttons.record.config(
            text=t_or("webcam.stop_left", "■ Stop ({left} left)").format(left=wt.clock(left))
        )
        self._page.after(200, self._watch)

    def _folder(self) -> str:
        return paths.temp_dir("webcam_")

    def _start_take(self) -> None:
        studio = self._studio()
        assert studio is not None
        self.discard_take(quiet=True)
        self.recording = studio.record_take(self._folder(), self._sound.mic_id())
        self.record_started = time.monotonic()
        self._buttons.record.config(text=t_or("webcam.stop", "■ Stop"))

    def _stop_take(self) -> None:
        recording, self.recording = self.recording, None
        self._buttons.record.config(text=t_or("webcam.record", "● Record"))
        if recording is not None:
            tasks.submit(recording.finish, on_done=self._take_ready, name="WebcamTake")

    def _take_ready(self, take: Take) -> None:
        """An editable take: show it, replaying, with every setting still open
        (each camera layer now plays what it recorded)."""
        self.take = take
        self._before_take = [
            (i, row.kind.get(), list(row.paths)) for i, row in enumerate(self._sources)
        ]
        video = next(label for code, label in kinds() if code == "video")
        for i, feed in enumerate(take.feeds):
            if feed and i < len(self._sources) and feed[0].path.startswith(take.folder):
                row = self._sources[i]
                row.kind.set(video)
                row.loop.set(True)
                row.set_paths([feed[0].path])
        minutes, seconds = divmod(int(take.length), 60)
        self._buttons.take_lbl.config(
            text=t_or(
                "webcam.take_ready",
                "{length} recorded.  Change anything you like - look, effects, stickers, layout, voice - "
                "then save it.  The preview replays it.",
            ).format(length=f"{minutes}:{seconds:02d}")
        )
        self._buttons.take_bar.pack(fill="x", pady=px(6))
        self._changed()

    def discard_take(self, quiet: bool = False) -> None:
        if self.take is None:
            return
        if not quiet and not messagebox.askyesno(
            t_or("webcam.take", "Your recording"),
            t_or("webcam.discard_ask", "Throw this recording away?"),
            parent=self._page,
        ):
            return
        self.take = None
        self._buttons.take_bar.pack_forget()
        for i, kind, files in self._before_take:
            row = self._sources[i]
            row.kind.set(kind)
            row.paths = files
            row.set_paths(files)
        self._before_take = []
        self._changed()

    def save_take(self) -> None:
        from core.vision.frames import Output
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
        scene = self._scene()
        sound = record.Sound(
            self._sound.mic_id() and "mic",
            self._sound.voice_filter(),
            float(self._sound.mic_volume.get()),
            float(self._sound.video_volume.get()),
        )
        how = Output.using(self._out.encoder.video_encode(common.container_of(out)))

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
            self._out.console,
            on_done=lambda rc: self._page.show_result(rc, out),
            btn=self._buttons.save,
            output=out,
            name="Webcam Studio",
        )

    def _start_instant(self) -> None:
        from core.vision.frames import Output

        studio = self._studio()
        assert studio is not None
        out = self._page.confirm_output(
            self._out.row.path or self._out.suggest(), [], default_ext=".mp4"
        )
        if not out:
            return
        self._out.row.set(out)
        self.instant_out = out
        how = Output.using(self._out.encoder.video_encode("mkv"))
        studio.record_instant(self._folder(), self._sound.mic_id(), how)
        self.record_started = time.monotonic()
        self._buttons.record.config(text=t_or("webcam.stop", "■ Stop"))

    def _stop_instant(self) -> None:
        from core.webcam import record

        studio = self._studio()
        assert studio is not None
        self._buttons.record.config(text=t_or("webcam.record", "● Record"))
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
            self._out.console,
            on_done=lambda rc: self._page.show_result(rc, out),
            output=out,
            name="Webcam Studio",
        )

    # ── reaction mode ──────────────────────────────────────────────────

    def react(self) -> None:
        if self._studio() is None:
            return
        video = next(
            (i for i, row in enumerate(self._sources) if row.code == "video" and row.paths), None
        )
        if video is None:
            messagebox.showinfo(
                t_or("webcam.react", "🎬 React full screen"),
                t_or(
                    "webcam.react_how",
                    "Choose the video to react to for one layer (Sources), and a camera for the other.",
                ),
                parent=self._page,
            )
            return
        self._restarts[video] += 1  # start it from the beginning
        self._changed()
        self._page.after(300, lambda: self._react_go(video))

    def _react_go(self, video: int) -> None:
        from core.webcam.studio import ppm

        studio = self._studio()
        assert studio is not None
        self.discard_take(quiet=True)
        self.recording = studio.record_take(self._folder(), self._sound.mic_id())
        self.record_started = time.monotonic()
        if not self._sources[video].loop.get():
            studio.on_video_end = lambda: ui.call_soon(self._react_end)

        def frame(size: tuple[int, int]) -> bytes:
            src = studio.source(video)
            return ppm(src.latest()[0] if src is not None else None, size)

        def me(size: tuple[int, int]) -> bytes:
            return ppm(studio.preview_image(), size)

        self.reaction = ReactionWindow(self._page, frame, self._react_closed, me)

    def _react_end(self) -> None:
        if self.reaction is not None:
            self.reaction.close()

    def _react_closed(self) -> None:
        self.reaction = None
        studio = self._studio()
        if studio is not None:
            studio.on_video_end = None
        self._stop_take()
