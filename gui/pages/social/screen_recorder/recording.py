"""Screen Recorder: one recording - a countdown first (a big number in the
middle of the screen, gone before recording begins), started, timed on the
Stop button, stopped (the file finished properly) and what follows."""

from __future__ import annotations

import os
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from PySide6.QtCore import Property, QObject, Signal

from core import recorder, tasks, ui
from core.i18n import t, t_or
from core.recorder import Recording
from gui.kit import dialogs
from gui.kit.part import Part
from gui.pages.social.screen_recorder.panels import Before, BeforePanel, Say


class WaylandPick(NamedTuple):
    """For the Wayland recorder: *remember* lets the desktop reuse the screen
    chosen last time (full screen only: an area or a window is picked each
    time); *cursor* draws the mouse pointer."""

    remember: bool = False
    cursor: bool = True


ASK_EACH_TIME = WaylandPick()


def wayland_tool() -> str | None:
    """On Wayland: the external recorder to use, '' to fall back to X11 capture
    after warning (or off Wayland), None when the person cancelled."""
    if recorder.session() != "wayland":
        return ""
    tool = recorder.wayland_tool()
    if tool:
        return tool
    if dialogs.askyesno(
        t("screen_recorder.wayland_desktop"),
        t("screen_recorder.this_desktop_uses_wayland_which_only_lets"),
    ):
        return ""
    return None


class CountdownBubble(QObject):
    """A big number in the middle of the screen, above every window (the QML
    shows it while ``shown``), counting down to 0; then *done()*.  ``cancel()``
    takes it away without calling it."""

    changed = Signal()

    def __init__(self, seconds: int, done: Callable[[], object]) -> None:
        super().__init__()
        self._done = done
        self._left = seconds
        self._shown = True
        self._job: str | None = None
        self._tick(seconds)

    def _g_left(self) -> int:
        return self._left

    def _g_shown(self) -> bool:
        return self._shown

    left = Property(int, _g_left, notify=changed)  # type: ignore[assignment]
    shown = Property(bool, _g_shown, notify=changed)  # type: ignore[assignment]

    @property
    def remaining(self) -> int:
        """Seconds still to count."""
        return self._left

    @property
    def showing(self) -> bool:
        """The number is on screen."""
        return self._shown

    def _tick(self, left: int) -> None:
        self._left = left
        if left <= 0:
            self._shown = False
            self.changed.emit()
            # a moment for the desktop to redraw where it was: it mustn't be recorded
            self._job = ui.after(150, self._finish)
            return
        self.changed.emit()
        self._job = ui.after(1000, partial(self._tick, left - 1))

    def _finish(self) -> None:
        self._job = None
        self._done()

    def cancel(self) -> None:
        if self._job is not None:
            ui.after_cancel(self._job)
            self._job = None
        self._shown = False
        self.changed.emit()

    @property
    def counting(self) -> bool:
        return self._job is not None


class Window(NamedTuple):
    """Hiding the app's window while it records, and bringing it back."""

    hide: Callable[[], object]
    show: Callable[[], object]


class Recorder(Part):
    """Runs one recording at a time; the page's buttons follow ``busy``,
    ``recording`` and ``stopText``."""

    changed = Signal()

    bubbleChanged = Signal()

    def __init__(self, say: Say, before: BeforePanel, window: Window) -> None:
        super().__init__()
        self._say = say
        self._before = before
        self._window = window
        self.proc: Recording | None = None
        self.recording = False
        self.output_path = ""
        self.bubble: CountdownBubble | None = None  # the countdown on screen
        self._hidden = False  # the window was hidden for the recording
        self._stop_text = t_or("screen_recorder.stop_button", "■  STOP")
        self._can_stop = False
        self._busy = False

    # what the QML shows ────────────────────────────────────────────────────
    def _g_busy(self) -> bool:
        return self._busy

    def _g_can_stop(self) -> bool:
        return self._can_stop

    def _g_stop_text(self) -> str:
        return self._stop_text

    def _g_recording(self) -> bool:
        return self.recording

    def _g_left(self) -> int:
        return self.bubble.remaining if self.bubble is not None else 0

    def _g_counting(self) -> bool:
        return self.bubble is not None and self.bubble.showing

    busy = Property(bool, _g_busy, notify=changed)  # type: ignore[assignment]
    canStop = Property(bool, _g_can_stop, notify=changed)  # type: ignore[assignment]
    stopText = Property(str, _g_stop_text, notify=changed)  # type: ignore[assignment]
    isRecording = Property(bool, _g_recording, notify=changed)  # type: ignore[assignment]
    countLeft = Property(int, _g_left, notify=bubbleChanged)  # type: ignore[assignment]
    counting = Property(bool, _g_counting, notify=bubbleChanged)  # type: ignore[assignment]

    def _set_buttons(self, recording: bool) -> None:
        self._busy = recording
        self._can_stop = recording
        self.changed.emit()

    def _set_bubble(self, bubble: CountdownBubble | None) -> None:
        self.bubble = bubble
        if bubble is not None:
            bubble.changed.connect(self.bubbleChanged)
        self.bubbleChanged.emit()

    # ────────────────────────────────────────────────────────────────────────
    def start(self, cmd: list[str], out: str, mode_name: str, seconds: int | None = None) -> None:
        """Record: after the countdown when one is set (Stop calls it off)."""
        try:
            plan = self._before.value()
        except ValueError as exc:
            dialogs.showwarning(t("common.warning"), str(exc))
            return
        go = partial(self._go, cmd, out, mode_name, seconds, plan.hide)
        if not plan.countdown:
            go()
            return
        self._set_buttons(True)
        self._say(t("screen_recorder.recording_starts_in", n=plan.countdown))
        self._set_bubble(CountdownBubble(plan.countdown, go))

    def _go(
        self, cmd: list[str], out: str, mode_name: str, seconds: int | None, hide: bool
    ) -> None:
        self._set_bubble(None)
        self.output_path = out
        try:
            rec = recorder.Recording(
                cmd,
                out,
                seconds=seconds,
                on_exit=lambda r, rc: ui.call_soon(self._ended, r, rc),
            )
        except OSError as exc:
            self._set_buttons(False)  # (a countdown had turned them)
            dialogs.showerror(
                t("common.error"), t("screen_recorder.the_recorder_could_not_start_exc", exc=exc)
            )
            return
        self.proc = rec
        self.recording = True
        self._set_buttons(True)
        self._say(t("screen_recorder.mode_name_recording_out", mode_name=mode_name, out=out))
        if hide:
            self._window.hide()
            self._hidden = True
        self._tick()

    def _tick(self) -> None:
        rec = self.proc
        if rec is None or not self.recording:
            return
        m, s_ = divmod(int(rec.elapsed), 60)
        self._stop_text = t("screen_recorder.stop_m_02d_s_02d", m=m, s_=s_)
        self.changed.emit()
        ui.after(500, self._tick)

    def _ended(self, rec: Recording, rc: int) -> None:
        """The recorder process finished - on request or by itself."""
        if rec is not self.proc and self.proc is not None:
            return
        self.proc = None
        self.recording = False
        if self._hidden:  # back from hiding, to show how it went
            self._hidden = False
            self._window.show()
        self._stop_text = t_or("screen_recorder.stop_button", "■  STOP")
        self._set_buttons(False)
        ok = os.path.isfile(rec.out) and os.path.getsize(rec.out) > 1024
        if ok and (rec.stopping or rc == 0 or rec.seconds):
            self._say(t("screen_recorder.saved_out", out=rec.out))
            return
        detail = rec.error_text() or f"exit code {rc}"
        self._say(t("screen_recorder.recording_failed_detail", detail=detail))
        dialogs.showerror(
            t("common.error"), t("screen_recorder.recording_failed_detail", detail=detail)
        )

    def stop(self) -> None:
        if self.bubble is not None:  # still counting down: called off
            self.bubble.cancel()
            self._set_bubble(None)
            self._set_buttons(False)
            self._say(t("screen_recorder.recording_called_off"))
            return
        rec = self.proc
        if rec is None:
            return
        self._can_stop = False
        self.changed.emit()
        self._say(t("log.screen_recorder.stopping_flushing_file_headers"))
        tasks.submit(rec.stop, name="RecorderStop")

    def finish(self) -> None:
        """The app is quitting: finish the recording's file properly."""
        rec = self.proc
        if rec is not None and rec.running():
            rec.stop(timeout=8)


__all__ = ["Before"]
