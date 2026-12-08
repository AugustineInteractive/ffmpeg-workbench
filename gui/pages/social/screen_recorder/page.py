"""Screen Recorder: the page - Stop at the top, the Simple tab's three buttons,
the Advanced tab's boxes (panels.py), and starting a recording from either
(recording.py runs it).  Areas and windows are picked on screen by the QML
(AreaPicker.qml, WindowPicker.qml), which hands back where."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from functools import partial

from PySide6.QtCore import Property, Signal, Slot

from core import recorder, ui
from core.encoders import VideoEncode
from core.i18n import t
from core.recorder import Region
from core.tools import ToolId
from core.win_desktop import window_at
from gui.kit import dialogs
from gui.kit.page import Page
from gui.pages.social.screen_recorder.panels import (
    AudioPanel,
    AutoStopPanel,
    BeforePanel,
    HotkeyPanel,
    OutputPanel,
    SourcePanel,
    VideoPanel,
)
from gui.pages.social.screen_recorder.recording import (
    ASK_EACH_TIME,
    Recorder,
    WaylandPick,
    Window,
    wayland_tool,
)

SIMPLE, ADVANCED = 0, 1


class ScreenRecorderPage(Page):
    TOOL = ToolId.SCREEN_RECORDER

    #: the QML asks for an area dragged on screen, or a click on a window:
    #: ("area" | "window", for "simple" | "advanced")
    pickWanted = Signal(str, str)
    #: "hide" or "show" the app's window (it hides while recording, if asked)
    windowWanted = Signal(str)
    tabChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._tab = SIMPLE
        self.before = BeforePanel()
        self.sources = SourcePanel(self._say, partial(self._pick, "advanced"))
        self.video = VideoPanel()
        self.audio = AudioPanel()
        self.hotkey = HotkeyPanel(self._say, self.hotkey_pressed)
        self.output = OutputPanel()
        self.autostop = AutoStopPanel()
        self.rec = Recorder(self._say, self.before, Window(self._hide_window, self._show_window))
        self._wayland = recorder.wayland_tool() if recorder.session() == "wayland" else None
        self.main_action = self.start_pro

    def _say(self, msg: str) -> None:
        self.log_line(msg)

    # what the QML shows ────────────────────────────────────────────────────
    def _g_tab(self) -> int:
        return self._tab

    def _s_tab(self, tab: int) -> None:
        if tab != self._tab:
            self._tab = tab
            self.tabChanged.emit()

    def _g_wayland(self) -> str:
        """On Wayland with a recorder there: its note (the desktop's dialog picks
        the screen, window or area; the settings it can't use are greyed out)."""
        if not self._wayland:
            return ""
        return t(
            "screen_recorder.wayland_recording_with_tool_choose_the_screen",
            tool=os.path.basename(self._wayland),
        )

    tab = Property(int, _g_tab, _s_tab, notify=tabChanged)  # type: ignore[assignment]
    waylandNote = Property(str, _g_wayland, constant=True)  # type: ignore[assignment]

    def _pick(self, purpose: str, what: str) -> None:
        self.pickWanted.emit(what, purpose)

    def _hide_window(self) -> None:
        self.windowWanted.emit("hide")

    def _show_window(self) -> None:
        self.windowWanted.emit("show")

    @Slot(str, int, int, int, int)
    def areaPicked(self, purpose: str, x: int, y: int, w: int, h: int) -> None:
        """An area was dragged on screen (in the screen's pixels; even sizes)."""
        w, h = w - w % 2, h - h % 2
        if purpose == "advanced":
            self.sources.set_region(x, y, w, h)
        else:
            self.express_area(x, y, w, h)

    @Slot(str, int, int)
    def windowClicked(self, purpose: str, sx: int, sy: int) -> None:
        """A click at (*sx*, *sy*) on the screen chose a window; the picker is
        gone first, so the window under it is found."""
        ui.after(120, partial(self._resolve_window, purpose, sx, sy))

    def _resolve_window(self, purpose: str, sx: int, sy: int) -> None:
        title, rect = window_at(sx, sy)
        if not title and not rect:
            dialogs.showwarning(
                t("common.warning"), t("screen_recorder.couldn_t_read_a_title_from_that")
            )
        elif purpose == "advanced":
            self.sources.set_window(title, rect)
        else:
            self.express_window(title, rect)

    @Slot()
    def stop(self) -> None:
        self.rec.stop()

    # ── What the app asks of a page ──────────────────────────────────
    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py)."""
        return {"start_stop": self.hotkey_pressed}

    def on_app_closing(self) -> None:
        """The app is quitting: finish the recording's file properly."""
        self.hotkey.stop()
        self.rec.finish()

    def on_hide(self) -> None:
        """Leaving the page must not stop a recording (nothing else to stop)."""

    def hotkey_pressed(self) -> None:
        if self.rec.recording or self.rec.bubble is not None:
            self.stop()
        elif self._tab == ADVANCED:  # the Advanced tab records its own way
            self.start_pro()
        else:
            self.start_express()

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
        tool = wayland_tool()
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

    @Slot()
    def start_express(self) -> None:
        self._capture(
            "Full screen", recorder.screen_input("30"), wayland=WaylandPick(remember=True)
        )

    def _wayland_picks(self) -> bool:
        return recorder.session() == "wayland" and bool(recorder.wayland_tool())

    @Slot()
    def start_express_area(self) -> None:
        if self._wayland_picks():  # the desktop's screen-sharing dialog asks for the area
            self._capture("Area", recorder.screen_input("30"))
            return
        self._pick("simple", "area")

    def express_area(self, x: int, y: int, w: int, h: int) -> None:
        if w < 16 or h < 16:
            dialogs.showwarning(
                t("common.warning"), t("screen_recorder.drag_a_larger_area_to_record")
            )
            return
        region = (x, y, w, h)
        self._capture("Area", recorder.screen_input("30", region=region), region=region)

    @Slot()
    def start_express_window(self) -> None:
        if self._wayland_picks():  # the desktop's screen-sharing dialog asks for the window
            self._capture("Window", recorder.screen_input("30"))
            return
        if sys.platform != "win32":
            dialogs.showinfo(t("msg.os_limitation_title"), t("msg.click_pick_windows_only"))
            return
        self._pick("simple", "window")

    def express_window(self, title: str, rect: Region | None = None) -> None:
        if rect:
            video = recorder.screen_input("30", region=rect)
        else:
            video = recorder.screen_input("30", window_title=title)
        self._say(t("screen_recorder.window_title", title=title))
        self._capture("Window", video)

    @Slot()
    def start_pro(self) -> None:
        """The Advanced tab's recording, as its boxes say."""
        if self.rec.busy:
            return
        ext = self.audio.container.get() or ".mp4"
        try:
            seconds = self.autostop.seconds()
        except ValueError:
            dialogs.showwarning(
                t("common.warning"), t("screen_recorder.the_auto_stop_time_must_be_whole")
            )
            return
        venc = self.video.encode(ext)
        try:
            region, window = self.sources.target()
        except ValueError as exc:
            dialogs.showerror(t("common.error"), str(exc))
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
