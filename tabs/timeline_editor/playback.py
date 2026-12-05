"""Timeline Editor: watching - the frame at the playhead, and playing the project
live with the playhead moving along."""

from __future__ import annotations

import base64
import os
import tkinter as tk
from collections.abc import Callable

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks
from core import timeline as tl
from core.i18n import t_or
from core.scaling import px
from tabs.kit.timeline_canvas import TimelineCanvas
from tabs.kit.tktyped import draw_image
from tabs.timeline_editor.shared import PREVIEW


class Playback:
    """The preview screen and its Play button, for *project()* on the *canvas*."""

    def __init__(
        self,
        page: tk.Misc,
        screen: tk.Canvas,
        play_btn: tk.Button,
        project: Callable[[], tl.Project],
    ) -> None:
        self._page = page
        self.screen = screen
        self.play_btn = play_btn
        self._project = project
        self.canvas: TimelineCanvas | None = None  # the tracks, made after the screen
        self.folder = ""
        #: True while starting, then the player's process
        self.player: bool | _proc.Popen[bytes] | None = None
        self._play_gen = 0
        self._frame_job: str | None = None
        self.photo: tk.PhotoImage | None = None

    @property
    def tracks(self) -> TimelineCanvas:
        assert self.canvas is not None, "the tracks are made with the page"
        return self.canvas

    def work_folder(self) -> str:
        if not self.folder or not os.path.isdir(self.folder):
            from core.paths import temp_dir

            self.folder = temp_dir("timeline_")
        return self.folder

    def preview_cmd(self, at: float, seconds: float = 0.05, live: bool = False) -> list[str] | None:
        """FFmpeg showing the project from *at*: one PNG, or raw frames played live."""
        size = (px(PREVIEW[0]), px(PREVIEW[1]))
        return tl.preview_cmd(
            self._project(), at, size, self.work_folder(), seconds=seconds, live=live
        )

    def schedule_frame(self) -> None:
        if self.player is not None:
            return
        if self._frame_job is not None:
            self._page.after_cancel(self._frame_job)
        self._frame_job = self._page.after(150, self._grab_frame)

    def _grab_frame(self) -> None:
        self._frame_job = None
        cmd = self.preview_cmd(self.tracks.playhead)
        if cmd is None:
            self.screen.delete("all")
            return

        def work() -> bytes:
            r = _proc.run(cmd, timeout=60, text=False)
            return r.stdout if r.returncode == 0 else b""

        tasks.submit(work, on_done=self._show_png, pool="preview", name="TimelineFrame")

    def _show_png(self, png: bytes) -> None:
        if not png or not self._page.winfo_exists():
            return
        try:
            photo = tk.PhotoImage(master=self._page, data=base64.b64encode(png).decode("ascii"))
        except tk.TclError:
            return
        self._put(photo)

    def _put(self, photo: tk.PhotoImage) -> None:
        self.photo = photo
        self.screen.delete("all")
        draw_image(self.screen, px(PREVIEW[0]) // 2, px(PREVIEW[1]) // 2, photo)

    def toggle(self) -> None:
        if self.player is not None:
            self.stop()
        else:
            self.play()

    def play(self) -> None:
        """Play from the playhead, live, moving the playhead along."""
        project = self._project()
        start = self.tracks.playhead
        if start >= project.duration - 0.05:
            start = 0.0
        cmd = self.preview_cmd(start, seconds=max(0.1, project.duration - start), live=True)
        if cmd is None:
            return
        w, h = ff.fit_even(project.width, project.height, px(PREVIEW[0]), px(PREVIEW[1]))
        self._play_gen += 1
        gen = self._play_gen
        self.player = True
        self.play_btn.config(text=t_or("preview.stop_live", "⏹ Stop"))
        fps = project.fps
        tasks.start_service(
            lambda: self._stream(gen, cmd, (w, h), (start, fps)), name="TimelinePlay"
        )

    def _stream(
        self, gen: int, cmd: list[str], size: tuple[int, int], timing: tuple[float, float]
    ) -> None:
        """Worker thread: the player's frames onto the screen as they come."""
        from core import ui

        w, h = size
        start, fps = timing
        frame = w * h * 3
        header = f"P6 {w} {h} 255 ".encode("ascii")
        proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
        self.player = proc
        n = 0
        while gen == self._play_gen and proc.stdout is not None:
            buf = proc.stdout.read(frame)
            if len(buf) < frame:
                break
            n += 1
            ui.call_soon(self._live_frame, gen, header + buf, start + n / fps)
        _proc.kill_tree(proc, grace=0.5)
        if gen == self._play_gen:
            ui.call_soon(self._play_ended, gen)

    def _live_frame(self, gen: int, ppm: bytes, at: float) -> None:
        if gen != self._play_gen or not self._page.winfo_exists():
            return
        try:
            self._put(tk.PhotoImage(master=self._page, data=ppm, format="ppm"))
        except tk.TclError:
            return
        tracks = self.tracks
        tracks.playhead = at
        tracks.delete("playhead")
        tracks.set_playhead(at)

    def _play_ended(self, gen: int) -> None:
        if gen == self._play_gen:
            self.player = None
            self.play_btn.config(text=t_or("preview.play_live", "▶ Play"))

    def stop(self) -> None:
        self._play_gen += 1
        player, self.player = self.player, None
        if isinstance(player, _proc.Popen):
            proc: _proc.Popen[bytes] = player
            tasks.submit(lambda: _proc.kill_tree(proc, grace=0.5), name="TimelineStop")
        if self._page.winfo_exists():
            self.play_btn.config(text=t_or("preview.play_live", "▶ Play"))
