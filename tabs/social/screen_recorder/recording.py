"""Screen Recorder: one recording - started, timed on the Stop button, stopped
(the file finished properly) and what follows."""

from __future__ import annotations

import contextlib
import os
import tkinter as tk
from tkinter import messagebox
from typing import NamedTuple

from core import recorder, tasks
from core.i18n import t, t_or
from core.recorder import Recording
from tabs.base_tab import CLR
from tabs.social.screen_recorder.panels import Say


class WaylandPick(NamedTuple):
    """For the Wayland recorder: *remember* lets the desktop reuse the screen
    chosen last time (full screen only: an area or a window is picked each
    time); *cursor* draws the mouse pointer."""

    remember: bool = False
    cursor: bool = True


ASK_EACH_TIME = WaylandPick()


def wayland_tool(parent: tk.Misc) -> str | None:
    """On Wayland: the external recorder to use, '' to fall back to X11 capture
    after warning (or off Wayland), None when the person cancelled."""
    if recorder.session() != "wayland":
        return ""
    tool = recorder.wayland_tool()
    if tool:
        return tool
    if messagebox.askyesno(
        t("screen_recorder.wayland_desktop"),
        t("screen_recorder.this_desktop_uses_wayland_which_only_lets"),
        parent=parent,
    ):
        return ""
    return None


class Buttons(NamedTuple):
    """The buttons a recording turns off (the Simple tab's three, the Advanced
    tab's Start) and the Stop button it turns on."""

    simple: tuple[tk.Button, ...]
    studio: tk.Button
    stop: tk.Button


class Recorder:
    """Runs one recording at a time for *page*, its buttons following."""

    def __init__(self, page: tk.Misc, say: Say, buttons: Buttons) -> None:
        self._page = page
        self._say = say
        self._buttons = buttons
        self.proc: Recording | None = None
        self.recording = False
        self.output_path = ""

    def _set_buttons(self, recording: bool) -> None:
        state = "disabled" if recording else "normal"
        for b in self._buttons.simple:
            b.config(state=state)
        self._buttons.studio.config(
            state=state,
            text=t("screen_recorder.recording")
            if recording
            else t("screen_recorder.start_studio_recording"),
        )
        self._buttons.stop.config(
            state="normal" if recording else "disabled",
            bg=CLR["red"] if recording else CLR["panel"],
            fg="white" if recording else CLR["fg"],
        )

    def start(self, cmd: list[str], out: str, mode_name: str, seconds: int | None = None) -> None:
        self.output_path = out
        try:
            rec = recorder.Recording(
                cmd,
                out,
                seconds=seconds,
                on_exit=lambda r, rc: self._page.after(0, lambda: self._ended(r, rc)),
            )
        except OSError as exc:
            messagebox.showerror(
                t("common.error"),
                t("screen_recorder.the_recorder_could_not_start_exc", exc=exc),
                parent=self._page,
            )
            return
        self.proc = rec
        self.recording = True
        self._set_buttons(True)
        self._say(t("screen_recorder.mode_name_recording_out", mode_name=mode_name, out=out))
        self._tick()

    def _tick(self) -> None:
        rec = self.proc
        if rec is None or not self.recording:
            return
        m, s_ = divmod(int(rec.elapsed), 60)
        try:
            self._buttons.stop.config(text=t("screen_recorder.stop_m_02d_s_02d", m=m, s_=s_))
        except tk.TclError:
            return
        self._page.after(500, self._tick)

    def _ended(self, rec: Recording, rc: int) -> None:
        """The recorder process finished - on request or by itself."""
        if rec is not self.proc and self.proc is not None:
            return
        self.proc = None
        self.recording = False
        self._set_buttons(False)
        with contextlib.suppress(tk.TclError):
            self._buttons.stop.config(text=t_or("screen_recorder.stop_button", "■  STOP"))
        ok = os.path.isfile(rec.out) and os.path.getsize(rec.out) > 1024
        if ok and (rec.stopping or rc == 0 or rec.seconds):
            self._say(t("screen_recorder.saved_out", out=rec.out))
            return
        detail = rec.error_text() or f"exit code {rc}"
        self._say(t("screen_recorder.recording_failed_detail", detail=detail))
        messagebox.showerror(
            t("common.error"),
            t("screen_recorder.recording_failed_detail", detail=detail),
            parent=self._page,
        )

    def stop(self) -> None:
        rec = self.proc
        if rec is None:
            return
        self._buttons.stop.config(state="disabled")
        self._say(t("log.screen_recorder.stopping_flushing_file_headers"))
        tasks.submit(rec.stop, name="RecorderStop")

    def finish(self) -> None:
        """The app is quitting: finish the recording's file properly."""
        rec = self.proc
        if rec is not None and rec.running():
            rec.stop(timeout=8)
