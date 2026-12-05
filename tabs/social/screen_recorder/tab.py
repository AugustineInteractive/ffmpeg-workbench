"""Screen Recorder: the page - Stop at the top, the Simple tab's three buttons,
the Advanced tab's boxes (panels.py, hotkey.py), and starting a recording from
either (recording.py runs it)."""

from __future__ import annotations

import os
import sys
import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from core import recorder
from core.encoders import VideoEncode
from core.i18n import t
from core.recorder import Region
from core.scaling import px
from tabs.base_tab import CLR, UI_FONT, BaseTab
from tabs.kit.tktyped import current_tab, set_enabled
from tabs.social.screen_recorder.before import BeforePanel
from tabs.social.screen_recorder.hotkey import HotkeyPanel
from tabs.social.screen_recorder.panels import (
    AudioPanel,
    AutoStopPanel,
    OutputPanel,
    SourcePanel,
    VideoPanel,
)
from tabs.social.screen_recorder.recording import (
    ASK_EACH_TIME,
    Buttons,
    Recorder,
    WaylandPick,
    wayland_tool,
)
from tabs.social.screen_recorder.shared import AreaSelector, WindowPicker
from tabs.widgets import scroll_body


class ScreenRecorderTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._build_ui()

    def _say(self, msg: str) -> None:
        self.log(self.console, msg)

    def _build_ui(self) -> None:
        self.make_header(self, t("tab.screen_recorder"), t("screen_recorder.subtitle"), icon="🖥️")
        # Stop, at the top where it can always be seen: below the tabs (as tall as
        # the Advanced one) it was off the bottom of the window while recording
        ctl_f = tk.Frame(self, bg=CLR["bg"])
        ctl_f.pack(fill="x", padx=px(20), pady=px(8, 0))
        self.btn_stop = tk.Button(
            ctl_f,
            text=t("screen_recorder.stop_recording"),
            font=(UI_FONT, 12, "bold"),
            bg=CLR["panel"],
            fg=CLR["fg"],
            state="disabled",
            width=25,
            command=self.stop,
        )
        self.btn_stop.pack()
        self.before = BeforePanel(ctl_f)
        body = scroll_body(self)
        nb_frame = tk.Frame(body, bg=CLR["bg"])
        nb_frame.pack(fill="x", padx=px(20), pady=px(10))
        self.notebook = ttk.Notebook(nb_frame)
        self.notebook.pack(fill="x", expand=True)
        self.tab_express = tk.Frame(self.notebook, bg=CLR["bg"], padx=px(20), pady=px(30))
        self.notebook.add(self.tab_express, text=t("screen_recorder.simple"))
        simple = self._build_express_tab()
        self.tab_studio = tk.Frame(self.notebook, bg=CLR["bg"], padx=px(20), pady=px(15))
        self.notebook.add(self.tab_studio, text=t("screen_recorder.advanced"))
        studio = self._build_studio_tab()
        self.console = self.make_console_block(
            body, height=8, bg=CLR["bg"], padx=px(20), pady=px(5, 20)
        )
        self.rec = Recorder(self, self._say, Buttons(simple, studio, self.btn_stop), self.before)

    def _build_express_tab(self) -> tuple[tk.Button, ...]:
        tk.Label(
            self.tab_express,
            text=t("screen_recorder.instant_screen_capture_with_sensible_defaults"),
            font=(UI_FONT, 14, "italic"),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(pady=px(0, 20))
        buttons = tuple(
            self._express_button(key, command, size, fg)
            for key, command, size, fg in (
                ("quick_record_full_screen", self.start_express, (12, 40, CLR["red"]), "white"),
                ("record_a_specific_area", self.start_express_area, (10, 45, CLR["panel"]), CLR["accent"]),
                ("record_a_specific_window", self.start_express_window, (10, 45, CLR["panel"]), CLR["accent"]),
            )
        )  # fmt: skip
        tk.Label(
            self.tab_express,
            text=t("screen_recorder.30fps_x264_ultrafast_output_saved_to_desktop"),
            font=(UI_FONT, 9),
            bg=CLR["bg"],
            fg=CLR["fgdim"],
        ).pack(pady=px(15, 0))
        return buttons

    def _express_button(
        self, key: str, command: Callable[[], object], size: tuple[int, int, str], fg: str
    ) -> tk.Button:
        font_size, width, bg = size
        b = tk.Button(
            self.tab_express,
            text=t(f"screen_recorder.{key}"),
            font=(UI_FONT, font_size, "bold"),
            bg=bg,
            fg=fg,
            height=2,
            width=width,
            cursor="hand2",
            command=command,
        )
        b.pack(pady=px(5))
        return b

    def _build_studio_tab(self) -> tk.Button:
        tab = self.tab_studio
        self.sources = SourcePanel(tab, self, self._say)
        self.video = VideoPanel(tab)
        self.audio = AudioPanel(tab)
        self.hotkey = HotkeyPanel(tab, self, self._say, self.hotkey_pressed)
        self.output = OutputPanel(tab, self.last_output)
        self.autostop = AutoStopPanel(tab)
        start = tk.Button(
            tab,
            text=t("screen_recorder.start_studio_recording"),
            font=(UI_FONT, 12, "bold"),
            bg=CLR["red"],
            fg="white",
            cursor="hand2",
            command=self.start_pro,
        )
        start.pack(pady=px(10, 0))
        self.grey_for_wayland()
        return start

    def grey_for_wayland(self) -> None:
        """On Wayland the desktop's screen-sharing dialog picks the screen, window
        or area, and the recorder there always makes H.264 with AAC sound: the
        settings it can't use are greyed out."""
        tool = recorder.wayland_tool() if recorder.session() == "wayland" else None
        v = self.video
        set_enabled(
            not tool,
            self.sources.region_row,
            self.sources.window_row,
            v.vcodec,
            v.crf_row,
            v.chroma,
            v.preset_cb,
            self.audio.acodec_cb,
        )
        if tool and self.sources.wayland_note is None:
            note = tk.Label(
                self.sources.frame,
                text=t(
                    "screen_recorder.wayland_recording_with_tool_choose_the_screen",
                    tool=os.path.basename(tool),
                ),
                font=(UI_FONT, 8),
                bg=CLR["bg"],
                fg=CLR["fgdim"],
                justify="left",
                anchor="w",
                wraplength=px(560),
            )
            note.pack(fill="x", pady=px(6, 0))
            self.sources.wayland_note = note

    # ── What the app asks of a page ──────────────────────────────────
    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {"start_stop": self.hotkey_pressed}

    def on_app_closing(self) -> None:
        """The app is quitting: finish the recording's file properly."""
        self.hotkey.stop()
        self.rec.finish()

    def hotkey_pressed(self) -> None:
        if self.rec.recording or self.rec.bubble is not None:
            self.stop()
        elif current_tab(self.notebook) == 1:  # the Advanced tab records its own way
            self.start_pro()
        else:
            self.start_express()

    def stop(self) -> None:
        self.rec.stop()

    # ── Starting ─────────────────────────────────────────────────────
    def _capture(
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
        """Record *video_in* (on Wayland: what the desktop's dialog picks, as
        *wayland* says) with the chosen sound (Simple mode: the first source)."""
        tool = wayland_tool(self)
        if tool is None:
            return
        out = self.output.path(out_ext)
        sources = audio if audio is not None else self.audio.sources(both=False)
        if tool:
            cmd = recorder.wayland_command(
                tool,
                out,
                fps=self.video.fps.get() or "60",
                audio=recorder.wayland_audio(sources),
                seconds=seconds,
                remember=wayland.remember,
                cursor=wayland.cursor,
            )
            self._say(
                t(
                    "screen_recorder.wayland_recording_with_tool_choose_the_screen",
                    tool=os.path.basename(tool),
                )
            )
        else:
            cmd = recorder.ffmpeg_command(
                video_in,
                sources,
                out,
                venc or _simple_encode(out_ext),
                audio_codec=self.audio.acodec.get() or "aac",
                region_crop=region,
                seconds=seconds,
            )
        self.rec.start(cmd, out, mode_name, seconds)

    def start_express(self) -> None:
        self._capture(
            "Full screen", recorder.screen_input("30"), wayland=WaylandPick(remember=True)
        )

    def _wayland_picks(self) -> bool:
        return recorder.session() == "wayland" and bool(recorder.wayland_tool())

    def start_express_area(self) -> None:
        if self._wayland_picks():  # the desktop's screen-sharing dialog asks for the area
            self._capture("Area", recorder.screen_input("30"))
            return
        AreaSelector(self, self.express_area)

    def express_area(self, x: int, y: int, w: int, h: int) -> None:
        if w < 16 or h < 16:
            messagebox.showwarning(
                t("common.warning"), t("screen_recorder.drag_a_larger_area_to_record"), parent=self
            )
            return
        region = (x, y, w, h)
        self._capture("Area", recorder.screen_input("30", region=region), region=region)

    def start_express_window(self) -> None:
        if self._wayland_picks():  # the desktop's screen-sharing dialog asks for the window
            self._capture("Window", recorder.screen_input("30"))
            return
        if sys.platform != "win32":
            messagebox.showinfo(
                t("msg.os_limitation_title"), t("msg.click_pick_windows_only"), parent=self
            )
            return
        WindowPicker(self, self.express_window)

    def express_window(self, title: str, rect: Region | None = None) -> None:
        if rect:
            video = recorder.screen_input("30", region=rect)
        else:
            video = recorder.screen_input("30", window_title=title)
        self._say(t("screen_recorder.window_title", title=title))
        self._capture("Window", video)

    def start_pro(self) -> None:
        """The Advanced tab's recording, as its boxes say."""
        ext = self.audio.container.get() or ".mp4"
        try:
            seconds = self.autostop.seconds()
        except ValueError:
            messagebox.showwarning(
                t("common.warning"),
                t("screen_recorder.the_auto_stop_time_must_be_whole"),
                parent=self,
            )
            return
        venc = self.video.encode(ext)
        try:
            region, window = self.sources.target()
        except ValueError as exc:
            messagebox.showerror(t("common.error"), str(exc), parent=self)
            return
        cursor = self.audio.cursor.get()
        video = recorder.screen_input(
            self.video.fps.get() or "30",
            region=region,
            cursor=cursor,
            window_title=window if window and not region else "",
        )
        self._capture(
            "Advanced",
            video,
            out_ext=ext,
            venc=venc,
            region=region,
            seconds=seconds,
            audio=self.audio.sources(),
            wayland=WaylandPick(remember=not window and not region, cursor=cursor),
        )


def _simple_encode(ext: str = ".mp4") -> VideoEncode:
    """Simple mode's encoder: H.264, high quality, as fast as it goes."""
    from core import encoders as enc

    return enc.video("h264", "high", speed="fastest", hw="auto", container=ext.lstrip("."))
