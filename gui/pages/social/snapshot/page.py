"""
gui/pages/social/snapshot/page.py  -  Snapshot: save any frame of a video as a picture.

Step to the exact frame (slider, the step buttons, or , and . on the keyboard,
Shift for a second), see beside it exactly how the picture will look, and
save it as a PNG at the video's own resolution.

The defaults are the ones that make a still look its best, and each can be
switched off or tuned (picture.py): the video's own colour matrix and
full-range RGB with full-quality chroma; the pixel shape corrected; HDR
tone-mapped; interlacing removed; optionally black bars cropped, sharpening,
noise reduction, brightness / contrast / saturation, half or double size,
16-bit PNG.
"""

from __future__ import annotations

import os
from functools import partial

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import filters as fl
from core import proc as _proc
from core import tasks, ui
from core.hardware import reveal_file
from core.i18n import t
from core.ops.snapshot import (
    NEARBY,
    Box,
    build_chain,
    frame_name,
    out_size,
    parse_blur,
    sar,
    save_command,
    sharpest,
    sharpness_cmd,
)
from core.procenv import child_env
from core.tools import ToolId
from gui.kit import dialogs
from gui.kit.page import FileBox, Page
from gui.kit.preview import Preview
from gui.kit.time_fields import DEFAULT_FPS, fps_of
from gui.kit.timeline import snap
from gui.kit.var import DoubleVar, StringVar
from gui.pages.social.snapshot.picture import PictureBox


class SnapshotPage(Page):
    TOOL = ToolId.SNAPSHOT
    accepted_kinds = ("video",)

    changed = Signal()
    fileLoaded = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.file_path = ""
        self._info: ff.MediaInfo | None = None
        self._fps = DEFAULT_FPS
        self._bars: Box | tuple[()] | None = None  # None: not measured yet; (): no bars
        self._job: str | None = None
        self._last_dir = ""
        self._saved = ""
        self._last = 0.0  # the slider's end
        self._texts = {"info": "", "pos": "", "size": "", "result": ""}
        self._tones = {"info": "", "result": ""}
        self._busy = {"sharp": False, "save": False}
        self.src_row = FileBox(kind="video", on_change=self._loaded_from_row, describe=False)
        self.view_frame = Preview(640, 360)
        self.view_shot = Preview(640, 360)
        self.views = [self.view_frame, self.view_shot]
        self.pos_var = DoubleVar(0.0)
        self.goto_var = StringVar()
        self.picture = PictureBox(self._options_changed)
        self.pos_var.trace_add("write", lambda *_: self._moved())
        self.main_action = self._save_as

    # what the QML shows ────────────────────────────────────────────────────
    def _say(self, what: str, text: str, tone: str = "") -> None:
        self._texts[what] = text
        if what in self._tones:
            self._tones[what] = tone
        self.changed.emit()

    def _g_texts(self) -> dict[str, str]:
        return dict(self._texts)

    def _g_tones(self) -> dict[str, str]:
        return dict(self._tones)

    def _g_busy(self) -> dict[str, bool]:
        return dict(self._busy)

    def _g_last(self) -> float:
        return self._last

    def _g_fps(self) -> float:
        return self._fps

    def _g_loaded(self) -> bool:
        return self._info is not None

    def _g_aspect(self) -> float:
        if self._info is None:
            return 16 / 9
        w, h = self._shot_size()
        return w / max(1, h)

    texts = Property("QVariantMap", _g_texts, notify=changed)  # type: ignore[assignment]
    tones = Property("QVariantMap", _g_tones, notify=changed)  # type: ignore[assignment]
    busy = Property("QVariantMap", _g_busy, notify=changed)  # type: ignore[assignment]
    lastTime = Property(float, _g_last, notify=changed)  # type: ignore[assignment]
    rate = Property(float, _g_fps, notify=changed)  # type: ignore[assignment]
    loaded = Property(bool, _g_loaded, notify=changed)  # type: ignore[assignment]
    shotAspect = Property(float, _g_aspect, notify=changed)  # type: ignore[assignment]

    @Slot(int, int)
    def step(self, frames: int, seconds: int = 0) -> None:
        """, and . (one frame), with Shift (one second); the step buttons."""
        if self._info is None:
            return
        n = frames + round(seconds * self._fps)
        self._go(snap(float(self.pos_var.get()), self._fps, n))

    def _go(self, at: float) -> None:
        self.pos_var.set(min(self._last, max(0.0, at)))

    @Slot()
    def goto(self) -> None:
        self._goto()

    @Slot()
    def findSharpest(self) -> None:
        self._find_sharpest()

    @Slot()
    def quickSave(self) -> None:
        self._quick_save()

    @Slot()
    def resetPicture(self) -> None:
        self.picture.reset()

    @Slot()
    def reveal_saved(self) -> None:
        if self._saved and os.path.isfile(self._saved):
            reveal_file(self._saved)

    # ── Loading ───────────────────────────────────────────────────────
    def _loaded_from_row(self, path: str) -> None:
        # (load_file fills the box itself, which calls back here a moment later:
        # loading the same file again would send the picture back to its start)
        if path != self.file_path:
            self.load_file(path)

    def load_file(self, path: str) -> bool:
        info = ff.try_probe(path) if path else None
        if info is None or not info.has_video or info.is_image:
            if path:
                self._say("info", t("hdr.can_t_read_this_file_as_video"), "bad")
            return False
        if self.src_row.path != path:
            self.src_row.set(path)
        self.file_path = path
        self._info = info
        self._fps = fps_of(path)
        self._bars = None
        v = info.require_video()  # has_video was checked above
        frames = max(1, round(info.duration * self._fps))
        self._texts["info"] = t(
            "snapshot.summary_frames_frames", summary=info.summary(), frames=frames
        )
        self._tones["info"] = ""
        interlaced = v.field_order not in ("", "progressive", "unknown")
        self.picture.set_usable(tonemap=info.is_hdr, deint=interlaced, square=sar(v) != 1.0)
        self.picture.deep_var.set(v.bit_depth > 8 or info.is_hdr)
        if self.picture.crop_var.get():
            self._detect_bars()
        self._last = max(0.0, info.duration - 1.0 / self._fps)
        for view in self.views:
            view.load(path, info.duration, self._seek(0.0))
        self.pos_var.set(0.0)
        self._options_changed()
        self._moved()
        self.fileLoaded.emit()  # the slider takes the keys: , and . step at once
        return True

    # ── Position ──────────────────────────────────────────────────────
    def _frame(self) -> int:
        return round(float(self.pos_var.get()) * self._fps)

    def _seek(self, t_: float) -> float:
        """Where to seek for the frame starting at *t_*: half a frame early, so
        FFmpeg's "first frame at or after" always lands on that frame."""
        return max(0.0, t_ - 0.5 / self._fps)

    def _moved(self) -> None:
        if self._info is None:
            return
        n = self._frame()
        at = n / self._fps
        self._say("pos", t("snapshot.at_frame_n", at=ff.format_time(at), n=n + 1))
        for view in self.views:
            view.show(self._seek(at))

    def _goto(self) -> None:
        text = self.goto_var.get().strip()
        if not text or self._info is None:
            return
        try:
            at = (
                (int(text.lstrip("#")) - 1) / self._fps
                if text.startswith("#")
                else ff.parse_time(text)
            )
        except ValueError:
            self.goto_var.set("")
            return
        self._go(snap(at, self._fps))

    def _find_sharpest(self) -> None:
        """Look half a second either side for the frame with the least blur."""
        if self._info is None:
            self._say("result", t("time_fields.choose_a_video_first"), "warn")
            return
        at = self._frame() / self._fps
        start = self._seek(max(0.0, at - NEARBY))
        cmd = sharpness_cmd(self.file_path, start, 2 * NEARBY + 1.0 / self._fps)
        self._busy["sharp"] = True
        self._say("result", t("snapshot.looking_for_the_sharpest"), "dim")
        tasks.submit(
            partial(_blur_scores, cmd, start),
            on_done=partial(self._sharpest_found, self.file_path, at),
            on_error=self._sharpest_failed,
            name="SnapshotSharpest",
        )

    def _sharpest_found(self, path: str, at: float, scores: list[tuple[float, float]]) -> None:
        self._busy["sharp"] = False
        if path != self.file_path:
            self.changed.emit()
            return
        best = sharpest(scores, at)
        if best is None:
            self._sharpest_failed(None)
            return
        moved = round(snap(best, self._fps) * self._fps) - self._frame()
        self._go(snap(best, self._fps))
        if moved == 0:
            text = t("snapshot.this_frame_is_the_sharpest")
        else:
            key = (
                "snapshot.moved_later_to_sharpest"
                if moved > 0
                else "snapshot.moved_earlier_to_sharpest"
            )
            text = t(key, n=abs(moved))
        self._say("result", text, "dim")

    def _sharpest_failed(self, _exc: BaseException | None) -> None:
        self._busy["sharp"] = False
        self._say("result", t("snapshot.couldn_t_measure_sharpness"), "warn")

    # ── Picture ───────────────────────────────────────────────────────
    def chain(self) -> str:
        info = self._info
        if info is None:
            return ""
        pic = self.picture.value(self._bars, gpu_ok=info.is_hdr and fl.vulkan_ok())
        return build_chain(info, pic)

    def _shot_size(self) -> tuple[int, int]:
        assert self._info is not None
        return out_size(
            self._info,
            self.picture.size(),
            self.picture.square_var.get(),
            self._bars if self.picture.crop_var.get() and self._bars else None,
        )

    def _options_changed(self) -> None:
        if self._info is None:
            return
        if self.picture.crop_var.get() and self._bars is None:
            self._detect_bars()
            return
        if self._job is not None:
            ui.after_cancel(self._job)
        self._job = self.after(200, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        if self._info is None:
            return
        self.view_shot.set_filter(self.chain())
        w, h = self._shot_size()
        bits = "16-bit" if self.picture.deep_var.get() else "8-bit"
        self._say("size", t("snapshot.w_h_png_bits", w=w, h=h, bits=bits))

    def _detect_bars(self) -> None:
        from core.ops.auto_cropper import detect_bars

        path, info = self.file_path, self._info
        if info is None or info.video is None:
            return
        v = info.video

        def done(box: Box | None) -> None:
            if path != self.file_path:
                return
            self._bars = box if box and (box[2], box[3]) != (v.width, v.height) else ()
            self._options_changed()

        self._say("size", t("auto_cropper.looking_for_black_bars"))
        tasks.submit(
            partial(detect_bars, path, info.duration),
            on_done=done,
            on_error=lambda _e: done(None),
            name="SnapshotBars",
        )

    # ── Saving ────────────────────────────────────────────────────────
    def _save_as(self) -> None:
        if self._info is None:
            self._say("result", t("time_fields.choose_a_video_first"), "warn")
            return
        at = self._frame() / self._fps
        start = self._last_dir or os.path.dirname(self.file_path)
        out = dialogs.ask_save(
            os.path.join(start, frame_name(self.file_path, at)),
            kind="image",
            defaultextension=".png",
            title=t("snapshot.save_screenshot"),
        )
        if out:
            self._save(out)

    def _quick_save(self) -> None:
        if self._info is None:
            self._say("result", t("time_fields.choose_a_video_first"), "warn")
            return
        folder = (
            self._last_dir if os.path.isdir(self._last_dir) else os.path.dirname(self.file_path)
        )
        out = os.path.join(folder, frame_name(self.file_path, self._frame() / self._fps))
        base, n = out[:-4], 2
        while os.path.exists(out):
            out = f"{base} ({n}).png"
            n += 1
        self._save(out)

    def _save(self, out: str) -> None:
        if not out.lower().endswith(".png"):
            out += ".png"
        at = self._frame() / self._fps
        cmd = save_command(self.file_path, self._seek(at), self.chain(), out)
        self._busy["save"] = True
        self._say("result", t("snapshot.saving"), "dim")

        def work() -> str:
            r = _proc.run(cmd, timeout=180, env=child_env())
            if r.returncode != 0 or not os.path.isfile(out):
                raise RuntimeError((r.stderr or "FFmpeg failed").strip().splitlines()[-1][:200])
            return out

        tasks.submit(work, on_done=self._done_saving, on_error=self._save_failed, name="Snapshot")

    def _done_saving(self, path: str) -> None:
        self._busy["save"] = False
        self._last_dir = os.path.dirname(path)
        self._saved = path
        mb = os.path.getsize(path) / 1e6
        self._say(
            "result",
            t("snapshot.saved_path_mb_1f_mb_click_to", path=os.path.basename(path), mb=mb),
            "ok",
        )

    def _save_failed(self, exc: BaseException) -> None:
        self._busy["save"] = False
        self._say("result", t("snapshot.couldn_t_save_exc", exc=exc), "bad")

    def last_output(self) -> str:
        return self._saved


def _blur_scores(cmd: list[str], start: float) -> list[tuple[float, float]]:
    """(time, blur) of each frame ``sharpness_cmd`` looked at (run off the UI thread)."""
    return parse_blur(_proc.run(cmd, timeout=120, merge_stderr=True).stdout.splitlines(), start)
