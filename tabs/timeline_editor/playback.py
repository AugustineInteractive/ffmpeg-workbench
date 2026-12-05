"""Timeline Editor: watching and rendering - the preview frame, playing, the transport
and the final render."""

from __future__ import annotations

import base64
import os
import tkinter as tk
from tkinter import messagebox
from typing import Self

from core import ffmpeg as ff
from core import proc as _proc
from core import tasks
from core import timeline as tl
from core.i18n import t, t_or
from core.scaling import px
from tabs import common
from tabs.kit.tktyped import draw_image
from tabs.timeline_editor.shared import PREVIEW
from tabs.timeline_editor.state import TimelineState


class PlaybackPart(TimelineState):
    """Timeline Editor: watching and rendering - the preview frame, playing, the transport"""

    def transport(self) -> Self:
        """The playhead, for the tool-wide keys (arrows, Ctrl+Left / Right)."""
        return self

    @property
    def position(self) -> float:
        return self.canvas.playhead

    @property
    def duration(self) -> float:
        return self.project.duration

    def seek(self, seconds: float) -> None:
        self.canvas.set_playhead(min(max(0.0, seconds), max(self.project.duration, 0.0)))

    def _suggest(self) -> str:
        first = next((c.path for tr in self.project.tracks for c in tr.clips if c.path), "")
        return self.suggest_output(first, "timeline", ".mp4") if first else ""

    def _folder(self) -> str:
        if not self.folder or not os.path.isdir(self.folder):
            from core.paths import temp_dir

            self.folder = temp_dir("timeline_")
        return self.folder

    def preview_cmd(self, at: float, seconds: float = 0.05, live: bool = False) -> list[str] | None:
        """FFmpeg showing the project from *at*: one PNG, or raw frames played live."""
        size = (px(PREVIEW[0]), px(PREVIEW[1]))
        return tl.preview_cmd(self.project, at, size, self._folder(), seconds=seconds, live=live)

    def schedule_frame(self) -> None:
        if self._player is not None:
            return
        if self._frame_job is not None:
            self.after_cancel(self._frame_job)
        self._frame_job = self.after(150, self._grab_frame)

    def _grab_frame(self) -> None:
        self._frame_job = None
        cmd = self.preview_cmd(self.canvas.playhead)
        if cmd is None:
            self.screen.delete("all")
            return

        def work() -> bytes:
            r = _proc.run(cmd, timeout=60, text=False)
            return r.stdout if r.returncode == 0 else b""

        tasks.submit(work, on_done=self._show_png, pool="preview", name="TimelineFrame")

    def _show_png(self, png: bytes) -> None:
        if not png or not self.winfo_exists():
            return
        try:
            photo = tk.PhotoImage(master=self, data=base64.b64encode(png).decode("ascii"))
        except tk.TclError:
            return
        self._put(photo)

    def _put(self, photo: tk.PhotoImage) -> None:
        self._photo = photo
        self.screen.delete("all")
        draw_image(self.screen, px(PREVIEW[0]) // 2, px(PREVIEW[1]) // 2, photo)

    def toggle_play(self) -> None:
        if self._player is not None:
            self.stop()
        else:
            self.play()

    def play(self) -> None:
        """Play from the playhead, live, moving the playhead along."""
        start = self.canvas.playhead
        if start >= self.project.duration - 0.05:
            start = 0.0
        cmd = self.preview_cmd(start, seconds=max(0.1, self.project.duration - start), live=True)
        if cmd is None:
            return
        w, h = ff.fit_even(self.project.width, self.project.height, px(PREVIEW[0]), px(PREVIEW[1]))
        self._play_gen += 1
        gen = self._play_gen
        self._player = True
        self.play_btn.config(text=t_or("preview.stop_live", "⏹ Stop"))
        tasks.start_service(lambda: self._stream(gen, cmd, (w, h), start), name="TimelinePlay")

    def _stream(self, gen: int, cmd: list[str], size: tuple[int, int], start: float) -> None:
        from core import ui

        w, h = size
        frame = w * h * 3
        header = f"P6 {w} {h} 255 ".encode("ascii")
        proc = _proc.spawn(cmd, stdout=_proc.PIPE, stderr=_proc.DEVNULL)
        self._player = proc
        n = 0
        while gen == self._play_gen and proc.stdout is not None:
            buf = proc.stdout.read(frame)
            if len(buf) < frame:
                break
            n += 1
            ui.call_soon(self._live_frame, gen, header + buf, start + n / self.project.fps)
        _proc.kill_tree(proc, grace=0.5)
        if gen == self._play_gen:
            ui.call_soon(self._play_ended, gen)

    def _live_frame(self, gen: int, ppm: bytes, at: float) -> None:
        if gen != self._play_gen or not self.winfo_exists():
            return
        try:
            self._put(tk.PhotoImage(master=self, data=ppm, format="ppm"))
        except tk.TclError:
            return
        self.canvas.playhead = at
        self.canvas.delete("playhead")
        self.canvas.set_playhead(at)

    def _play_ended(self, gen: int) -> None:
        if gen == self._play_gen:
            self._player = None
            self.play_btn.config(text=t_or("preview.play_live", "▶ Play"))

    def stop(self) -> None:
        self._play_gen += 1
        player, self._player = self._player, None
        if player is not None and player is not True:
            tasks.submit(lambda: _proc.kill_tree(player, grace=0.5), name="TimelineStop")
        if self.winfo_exists():
            self.play_btn.config(text=t_or("preview.play_live", "▶ Play"))

    def render_cmd(self, out: str) -> tuple[list[str], float]:
        """The export: every track, the whole length, encoded as chosen."""
        container = common.container_of(out)
        venc = self.encoder.video_encode(container)
        return tl.export_cmd(self.project, out, venc, container, self._folder())

    def render(self) -> None:
        if self.project.duration <= 0:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.nothing_yet", "Put some clips on the timeline first."),
                parent=self,
            )
            return
        missing = self.project.missing()
        if missing:
            messagebox.showwarning(
                t("common.warning"),
                t_or("timeline.missing", "These files are missing:\n{files}").format(
                    files="\n".join(missing)
                ),
                parent=self,
            )
            return
        sources = sorted({c.path for tr in self.project.tracks for c in tr.clips if c.path})
        out = self.confirm_output(self.out_row.path or self._suggest(), sources, default_ext=".mp4")
        if not out:
            return
        self.out_row.set(out)
        self.stop()
        cmd, duration = self.render_cmd(out)
        self.run_ffmpeg(
            cmd,
            self.console,
            on_done=lambda rc: self.show_result(rc, out),
            btn=self.btn_render,
            duration=duration,
            output=out,
            inputs=sources,
            name="Timeline Editor",
        )
