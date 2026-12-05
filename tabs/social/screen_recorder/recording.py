"""Screen Recorder: recording - the start/stop hotkey, starting the recorder (Express and Studio), the timer,
stopping and what follows."""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.wintypes
import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox
from typing import NamedTuple

from core import tasks
from core.encoders import VideoEncode
from core.i18n import t, t_or
from core.recorder import Recording, Region
from tabs.base_tab import CLR
from tabs.kit.tktyped import current_tab
from tabs.social.screen_recorder.capture import CapturePart
from tabs.social.screen_recorder.shared import RECORD_CODECS, AreaSelector, Chroma, WindowPicker


class WaylandPick(NamedTuple):
    """For the Wayland recorder: *remember* lets the desktop reuse the screen
    chosen last time (full screen only: an area or a window is picked each
    time); *cursor* draws the mouse pointer."""

    remember: bool = False
    cursor: bool = True


ASK_EACH_TIME = WaylandPick()


class RecordingPart(CapturePart):
    """Screen Recorder: recording - the start/stop hotkey, starting the recorder (Express and Studio), the timer,"""

    def _on_hotkey_toggle(self) -> None:
        if self.hotkey_enabled_var.get():
            self._start_hotkey_listener()
        else:
            self._stop_hotkey_listener()

    def _start_hotkey_listener(self) -> None:
        if sys.platform != "win32":
            messagebox.showinfo(
                t("msg.unsupported_title"), t("msg.hotkeys_windows_only"), parent=self
            )
            self.hotkey_enabled_var.set(False)
            return
        import ctypes.wintypes

        key_name = self.hotkey_var.get()
        mod, vk = self._HOTKEY_MAP.get(key_name, (0x0001, 0x78))
        self._hotkey_active = True
        result = {}
        ready = threading.Event()

        def _listen() -> None:
            # The hotkey message is posted to the thread that registered it.
            user32 = ctypes.windll.user32
            result["ok"] = bool(user32.RegisterHotKey(None, 9901, mod | 0x4000, vk))  # MOD_NOREPEAT
            result["tid"] = ctypes.windll.kernel32.GetCurrentThreadId()
            ready.set()
            if not result["ok"]:
                return
            msg = ctypes.wintypes.MSG()
            while self._hotkey_active and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312 and msg.wParam == 9901:  # WM_HOTKEY
                    self.after(0, self._hotkey_triggered)
            user32.UnregisterHotKey(None, 9901)

        tasks.start_service(_listen, name="Hotkey")
        ready.wait(2)
        if not result.get("ok"):
            self._hotkey_active = False
            messagebox.showerror(
                t("common.error"),
                t(
                    "screen_recorder.could_not_register_key_name_another_application",
                    key_name=key_name,
                ),
                parent=self,
            )
            self.hotkey_enabled_var.set(False)
            return
        self._hotkey_tid = result["tid"]
        self.lbl_hotkey_status.config(
            text=t("screen_recorder.key_name_active", key_name=key_name), fg=CLR["green"]
        )
        self.log(
            self.console, t("screen_recorder.global_hotkey_key_name_registered", key_name=key_name)
        )

    def _stop_hotkey_listener(self) -> None:
        was_active = getattr(self, "_hotkey_active", False)
        self._hotkey_active = False
        tid = getattr(self, "_hotkey_tid", None)
        if sys.platform == "win32" and tid:
            ctypes.windll.user32.PostThreadMessageW(tid, 0x0012, 0, 0)  # WM_QUIT ends GetMessage
            self._hotkey_tid = None
        with contextlib.suppress(tk.TclError):
            self.lbl_hotkey_status.config(text=t("screen_recorder.inactive"), fg=CLR["fgdim"])
        if was_active:
            self.log(self.console, t("log.screen_recorder.global_hotkey_unregistered"))

    def _hotkey_triggered(self) -> None:
        if self._recording:
            self._stop()
        else:
            # Hotkey only toggles Advanced mode when on that tab
            if current_tab(self.notebook) == 1:
                self._start_pro()
            else:
                self._start_express()

    # ─────────────────────────────────────────────────────────────────────────
    #  Express Mode logic
    # ─────────────────────────────────────────────────────────────────────────
    def _wayland_check(self) -> str | None:
        """On Wayland: the external recorder to use, '' to fall back to X11
        capture after warning, or None when the user cancelled."""
        from core import recorder

        if recorder.session() != "wayland":
            return ""
        tool = recorder.wayland_tool()
        if tool:
            return tool
        if messagebox.askyesno(
            t("screen_recorder.wayland_desktop"),
            t("screen_recorder.this_desktop_uses_wayland_which_only_lets"),
            parent=self,
        ):
            return ""
        return None

    def _express_encode(self, ext: str = ".mp4") -> VideoEncode:
        from core import encoders as enc

        return enc.video("h264", "high", speed="fastest", hw="auto", container=ext.lstrip("."))

    def _start_capture(
        self,
        mode_name: str,
        video_in: list[str],
        *,
        out_ext: str = ".mp4",
        venc: VideoEncode | None = None,
        region: Region | None = None,
        seconds: int | None = None,
        audio: list[str] | None = None,
        wayland: WaylandPick = ASK_EACH_TIME,
    ) -> None:
        """*wayland*: what the Wayland recorder is told (see :class:`WaylandPick`)."""
        from core import recorder

        tool = self._wayland_check()
        if tool is None:
            return
        out = self._resolve_output_path(out_ext)
        sources = (
            audio
            if audio is not None
            else [x for x in (self._audio_choice(self.audio_src1_var),) if x]
        )
        if tool:
            want = (
                tuple(
                    ("output" if src.endswith(".monitor") or "monitor" in src else "input")
                    for src in sources
                )
                or ()
            )
            cmd = recorder.wayland_command(
                tool,
                out,
                fps=self.fps_var.get() or "60",
                audio=want,
                seconds=seconds,
                remember=wayland.remember,
                cursor=wayland.cursor,
            )
            self.log(
                self.console,
                t(
                    "screen_recorder.wayland_recording_with_tool_choose_the_screen",
                    tool=os.path.basename(tool),
                ),
            )
        else:
            venc = venc or self._express_encode(out_ext)
            cmd = recorder.ffmpeg_command(
                video_in,
                sources,
                out,
                venc,
                audio_codec=self.acodec_var.get() or "aac",
                region_crop=region,
                seconds=seconds,
            )
        self._execute(cmd, out, mode_name, seconds)

    def _start_express(self) -> None:
        from core import recorder

        self._start_capture(
            "Full screen", recorder.screen_input("30"), wayland=WaylandPick(remember=True)
        )

    def _start_express_area(self) -> None:
        from core import recorder

        if recorder.session() == "wayland" and recorder.wayland_tool():
            # the desktop's screen-sharing dialog asks for the area
            self._start_capture("Area", recorder.screen_input("30"))
            return
        AreaSelector(self, self._execute_express_area)

    def _execute_express_area(self, x: int, y: int, w: int, h: int) -> None:
        from core import recorder

        if w < 16 or h < 16:
            messagebox.showwarning(
                t("common.warning"), t("screen_recorder.drag_a_larger_area_to_record"), parent=self
            )
            return
        self._start_capture(
            "Area", recorder.screen_input("30", region=(x, y, w, h)), region=(x, y, w, h)
        )

    def _start_express_window(self) -> None:
        from core import recorder

        if recorder.session() == "wayland" and recorder.wayland_tool():
            # the desktop's screen-sharing dialog asks for the window
            self._start_capture("Window", recorder.screen_input("30"))
            return
        if sys.platform != "win32":
            messagebox.showinfo(
                t("msg.os_limitation_title"), t("msg.click_pick_windows_only"), parent=self
            )
            return
        WindowPicker(self, self._execute_express_window)

    def _execute_express_window(self, title: str, rect: Region | None = None) -> None:
        from core import recorder

        if rect:
            video = recorder.screen_input("30", region=rect)
        else:
            video = recorder.screen_input("30", window_title=title)
        self.log(self.console, t("screen_recorder.window_title", title=title))
        self._start_capture("Window", video)

    def _pro_encode(self, ext: str) -> VideoEncode:
        """The Advanced tab's codec, quality and speed as an encoder setting."""
        from core import encoders as enc

        _label, codec, hw = RECORD_CODECS[self.vcodec.value]
        crf = int(self.crf_var.get())
        quality = (
            "very_high"
            if crf <= 18
            else "high"
            if crf <= 22
            else "good"
            if crf <= 26
            else "low"
            if crf <= 30
            else "lowest"
        )
        speed = {
            "ultrafast": "fastest",
            "superfast": "fastest",
            "veryfast": "fast",
            "faster": "fast",
            "fast": "balanced",
            "medium": "balanced",
            "slow": "slow",
        }.get(self.preset_var.get(), "fastest")
        ve = enc.video(codec, quality, speed=speed, hw=hw, container=ext.lstrip("."))
        if self.chroma.value is Chroma.FULL:
            enc.full_chroma(ve)
        return ve

    def _start_pro(self) -> None:
        from core import recorder

        ext = self.container_var.get() or ".mp4"
        fps = self.fps_var.get() or "30"
        seconds = None
        if self.autostop_var.get():
            try:
                seconds = (
                    int(self.autostop_hh_var.get() or 0) * 3600
                    + int(self.autostop_mm_var.get() or 0) * 60
                    + int(self.autostop_ss_var.get() or 0)
                ) or None
            except ValueError:
                messagebox.showwarning(
                    t("common.warning"),
                    t("screen_recorder.the_auto_stop_time_must_be_whole"),
                    parent=self,
                )
                return
        ve = self._pro_encode(ext)
        region = window = None
        if self.capture_mode_var.get() == "window":
            window = self.window_title_var.get().strip()
            if self._window_rect:
                region = self._window_rect
            elif not window:
                messagebox.showerror(
                    t("common.error"),
                    t("screen_recorder.pick_a_window_or_type_its_title"),
                    parent=self,
                )
                return
        elif self.selected_region:
            region = self.selected_region
        video = recorder.screen_input(
            fps,
            region=region,
            cursor=self.cursor_var.get(),
            window_title=window if window and not region else "",
        )
        sources = [
            x
            for x in (
                self._audio_choice(self.audio_src1_var),
                self._audio_choice(self.audio_src2_var),
            )
            if x
        ]
        self._start_capture(
            "Advanced",
            video,
            out_ext=ext,
            venc=ve,
            region=region,
            seconds=seconds,
            audio=sources,
            wayland=WaylandPick(remember=not window and not region, cursor=self.cursor_var.get()),
        )

    # ─────────────────────────────────────────────────────────────────────────
    #  Execution & teardown
    # ─────────────────────────────────────────────────────────────────────────
    def _set_buttons(self, recording: bool) -> None:
        state = "disabled" if recording else "normal"
        for b in (
            self.btn_start_express,
            self.btn_start_express_area,
            self.btn_start_express_window,
        ):
            b.config(state=state)
        self.btn_start_pro.config(
            state=state,
            text=t("screen_recorder.recording")
            if recording
            else t("screen_recorder.start_studio_recording"),
        )
        self.btn_stop.config(
            state="normal" if recording else "disabled",
            bg=CLR["red"] if recording else CLR["panel"],
            fg="white" if recording else CLR["fg"],
        )

    def _execute(
        self, cmd: list[str], out: str, mode_name: str, seconds: int | None = None
    ) -> None:
        from core import recorder

        self.output_path = out
        try:
            rec = recorder.Recording(
                cmd,
                out,
                seconds=seconds,
                on_exit=lambda r, rc: self.after(0, lambda: self._ended(r, rc)),
            )
        except OSError as exc:
            messagebox.showerror(
                t("common.error"),
                t("screen_recorder.the_recorder_could_not_start_exc", exc=exc),
                parent=self,
            )
            return
        self.record_proc = rec
        self._recording = True
        self._set_buttons(True)
        self.log(
            self.console, t("screen_recorder.mode_name_recording_out", mode_name=mode_name, out=out)
        )
        self._tick()

    def _tick(self) -> None:
        rec = self.record_proc
        if rec is None or not self._recording:
            return
        m, s_ = divmod(int(rec.elapsed), 60)
        try:
            self.btn_stop.config(text=t("screen_recorder.stop_m_02d_s_02d", m=m, s_=s_))
        except tk.TclError:
            return
        self.after(500, self._tick)

    def _ended(self, rec: Recording, rc: int) -> None:
        """The recorder process finished - on request or by itself."""
        if rec is not self.record_proc and self.record_proc is not None:
            return
        self.record_proc = None
        self._recording = False
        self._set_buttons(False)
        with contextlib.suppress(tk.TclError):
            self.btn_stop.config(text=t_or("screen_recorder.stop_button", "■  STOP"))
        ok = os.path.isfile(rec.out) and os.path.getsize(rec.out) > 1024
        if ok and (rec.stopping or rc == 0 or rec.seconds):
            self.log(self.console, t("screen_recorder.saved_out", out=rec.out))
            return
        detail = rec.error_text() or f"exit code {rc}"
        self.log(self.console, t("screen_recorder.recording_failed_detail", detail=detail))
        messagebox.showerror(
            t("common.error"),
            t("screen_recorder.recording_failed_detail", detail=detail),
            parent=self,
        )

    def _stop(self) -> None:
        rec = self.record_proc
        if rec is None:
            return
        self.btn_stop.config(state="disabled")
        self.log(self.console, t("log.screen_recorder.stopping_flushing_file_headers"))
        tasks.submit(rec.stop, name="RecorderStop")
