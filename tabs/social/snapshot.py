"""
tabs/social/snapshot.py  -  Snapshot: save any frame of a video as a picture.

Step to the exact frame (slider, ◀ ▶ buttons, or , and . on the keyboard,
Shift for a second), see on the right exactly how the picture will look, and
save it as a PNG at the video's own resolution.

The defaults are the ones that make a still look its best, and each can be
switched off or tuned:

* colours converted with the video's own colour matrix and full-range RGB, with
  full-quality chroma (FFmpeg's plain conversion assumes the SD matrix, which
  shifts HD colours slightly, and makes blocky colour edges);
* the pixel shape corrected for anamorphic video;
* HDR tone-mapped to normal (SDR) colours, as the HDR to SDR tool does;
* interlacing combs removed when the video is interlaced;
* optional: black bars cropped, a little sharpening or noise reduction,
  brightness / contrast / saturation, half or double size, 16-bit PNG.
"""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable, Mapping
from functools import partial
from tkinter import ttk
from typing import TypeVar

from core import ffmpeg as ff
from core import filters as fl
from core import proc as _proc
from core import tasks
from core.hardware import reveal_file
from core.i18n import Labels, t, t_or
from core.ops.snapshot import (
    NEARBY,
    Box,
    Picture,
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
from core.scaling import px
from tabs import framestep
from tabs.base_tab import CLR, MONO_FONT, UI_FONT, BaseTab, add_tooltip
from tabs.kit.tktyped import set_scale
from tabs.widgets import FileRow, FramePreview, open_folder_button, scroll_body

K = TypeVar("K")

SIZES = Labels(
    "snapshot.sizes",
    {"own": "The video's own size", "half": "Half size", "double": "Double size (upscaled)"},
)
LEVELS = Labels(
    "snapshot.level",
    {"off": "Off", "subtle": "Subtle", "light": "Light", "medium": "Medium", "strong": "Strong"},
)
SHARPEN = {0.0: LEVELS["off"], 0.3: LEVELS["subtle"], 0.6: LEVELS["medium"], 0.9: LEVELS["strong"]}
DENOISE = {0: LEVELS["off"], 2: LEVELS["light"], 4: LEVELS["medium"], 7: LEVELS["strong"]}
LOOK = {"sharpen": 0.0, "denoise": 0, "brightness": 0.0, "contrast": 1.0, "saturation": 1.0}


class PictureBox:
    """The "Picture" box: what's done to the frame (accurate colours, pixel shape,
    HDR, interlacing, black bars, 16-bit), its size, sharpening and noise
    reduction, and brightness, contrast and saturation (*changed* after any)."""

    def __init__(self, body: tk.Misc, changed: Callable[[], object]) -> None:
        self._changed = changed
        pic = tk.LabelFrame(body, text=t("snapshot.picture"), padx=px(12), pady=px(8))
        pic.pack(fill="x", padx=px(20), pady=px(8, 4))
        self._build_checks(pic)
        self._build_adjust(pic)
        self._build_sliders(pic)

    def _build_checks(self, pic: tk.LabelFrame) -> None:
        """What's done to the frame: six checks in two rows, each with a tip."""
        changed = self._changed
        self.accurate_var = tk.BooleanVar(value=True)
        self.square_var = tk.BooleanVar(value=True)
        self.tonemap_var = tk.BooleanVar(value=True)
        self.deint_var = tk.BooleanVar(value=True)
        self.crop_var = tk.BooleanVar(value=False)
        self.deep_var = tk.BooleanVar(value=False)
        checks = (
            (
                self.accurate_var,
                t_or("snapshot.accurate_colours", "Accurate colours"),
                "Converts with the video's own colour standard and full-range "
                "RGB, with full-detail colour edges",
            ),
            (
                self.square_var,
                t_or("snapshot.correct_the_pixel_shape", "Correct the pixel shape"),
                "For anamorphic video, so circles stay round",
            ),
            (
                self.tonemap_var,
                t_or("snapshot.hdr_to_normal_colours", "HDR to normal colours"),
                "Tone-maps HDR video the way the HDR to SDR tool does "
                "(otherwise HDR stills look grey and flat)",
            ),
            (
                self.deint_var,
                t_or("snapshot.remove_interlacing_combs", "Remove interlacing combs"),
                "Only does anything on interlaced video",
            ),
            (
                self.crop_var,
                t_or("snapshot.crop_black_bars", "Crop black bars"),
                "Finds letterbox / pillarbox bars and leaves them out",
            ),
            (
                self.deep_var,
                t_or("snapshot.16_bit_png", "16-bit PNG"),
                "Keeps every shade of 10-bit and HDR video (bigger file)",
            ),
        )
        self.checks: dict[str, tk.Checkbutton] = {}  # by setting: "tonemap", "deint", ...
        grid = tk.Frame(pic)
        grid.pack(fill="x")
        keys = ("accurate", "square", "tonemap", "deint", "crop", "deep")
        for i, (key, (var, text, tip)) in enumerate(zip(keys, checks, strict=True)):
            cb = tk.Checkbutton(grid, text=text, variable=var, command=changed)
            cb.grid(row=i // 3, column=i % 3, sticky="w", padx=px(0, 18))
            add_tooltip(cb, tip)
            self.checks[key] = cb

    def _build_adjust(self, pic: tk.LabelFrame) -> None:
        """The size, sharpening and noise reduction."""
        changed = self._changed
        adj = tk.Frame(pic)
        adj.pack(fill="x", pady=px(8, 0))
        self.size_var = tk.StringVar(value=SIZES["own"])
        self.sharpen_var = tk.StringVar(value=SHARPEN[0.0])
        self.denoise_var = tk.StringVar(value=DENOISE[0])
        for label, var, values, width in (
            (t_or("snapshot.size", "Size:"), self.size_var, list(SIZES.values()), 26),
            (t_or("snapshot.sharpen", "Sharpen:"), self.sharpen_var, list(SHARPEN.values()), 9),
            (
                t_or("snapshot.noise_reduction", "Noise reduction:"),
                self.denoise_var,
                list(DENOISE.values()),
                9,
            ),
        ):
            tk.Label(adj, text=label).pack(side="left", padx=px(0, 4))
            cb = ttk.Combobox(adj, textvariable=var, values=values, state="readonly", width=width)
            cb.pack(side="left", padx=px(0, 16))
            cb.bind("<<ComboboxSelected>>", lambda _e: changed())

    def _build_sliders(self, pic: tk.LabelFrame) -> None:
        """Brightness, contrast and saturation, and putting them back."""
        changed = self._changed
        sliders = tk.Frame(pic)
        sliders.pack(fill="x", pady=px(6, 0))
        self.brightness_var = tk.DoubleVar(value=0.0)
        self.contrast_var = tk.DoubleVar(value=1.0)
        self.saturation_var = tk.DoubleVar(value=1.0)
        for label, var, lo, hi in (
            (t_or("snapshot.brightness", "Brightness"), self.brightness_var, -0.3, 0.3),
            (t_or("snapshot.contrast", "Contrast"), self.contrast_var, 0.5, 1.5),
            (t_or("snapshot.saturation", "Saturation"), self.saturation_var, 0.0, 2.0),
        ):
            tk.Label(sliders, text=label).pack(side="left")
            tk.Scale(
                sliders,
                variable=var,
                from_=lo,
                to=hi,
                resolution=0.01,
                orient="horizontal",
                length=px(130),
                command=lambda _v: changed(),
            ).pack(side="left", padx=px(4, 14))
        tk.Button(sliders, text=t("snapshot.reset"), relief="flat", command=self.reset).pack(
            side="left"
        )

    def reset(self) -> None:
        self.brightness_var.set(0.0)
        self.contrast_var.set(1.0)
        self.saturation_var.set(1.0)
        self.sharpen_var.set(SHARPEN[0.0])
        self.denoise_var.set(DENOISE[0])
        self._changed()

    @staticmethod
    def _key(table: Mapping[K, str], var: tk.StringVar) -> K:
        return next((k for k, v in table.items() if v == var.get()), next(iter(table)))

    def size(self) -> str:
        return self._key(SIZES, self.size_var)

    def value(self, bars: Box | tuple[()] | None, *, gpu_ok: bool) -> Picture:
        """The picture as set (*bars*: the black bars found, cropped when asked;
        *gpu_ok*: HDR can be tone-mapped on the graphics card)."""
        return Picture(
            accurate=self.accurate_var.get(),
            square_pixels=self.square_var.get(),
            tonemap=self.tonemap_var.get(),
            deinterlace=self.deint_var.get(),
            crop=(bars or None) if self.crop_var.get() else None,
            size=self.size(),
            sharpen=self._key(SHARPEN, self.sharpen_var),
            denoise=self._key(DENOISE, self.denoise_var),
            brightness=round(self.brightness_var.get(), 2),
            contrast=round(self.contrast_var.get(), 2),
            saturation=round(self.saturation_var.get(), 2),
            deep=self.deep_var.get(),
            gpu=self.tonemap_var.get() and gpu_ok,
        )


class SnapshotTab(BaseTab):
    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self.file_path = ""
        self._info: ff.MediaInfo | None = None
        self._fps = framestep.DEFAULT_FPS
        self._bars: Box | tuple[()] | None = None  # None: not measured yet; (): no bars
        self._job: str | None = None
        self._last_dir = ""
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        body, row = self._build_header()
        self._build_picture(body, row)
        self._build_buttons(body)

    def _build_header(self) -> tuple[tk.Frame, tk.Frame]:
        self.make_header(
            self,
            t("tab.snapshot"),
            t("toolinfo.snapshot"),
            icon="📷",
        )
        body = scroll_body(self)
        self.src_row = FileRow(
            body, t("common.source_video"), kind="video", on_change=self._loaded_from_row
        )
        self.src_row.pack(fill="x", padx=px(20), pady=px(10, 2))
        self.info_lbl = tk.Label(body, text="", fg=CLR["fgdim"], font=(MONO_FONT, 9))
        self.info_lbl.pack(anchor="w", padx=px(24))

        views = tk.Frame(body)
        views.pack(pady=px(6, 0))
        self.views: list[FramePreview] = []
        for label in (
            t_or("snapshot.in_the_video", "In the video"),
            t_or("snapshot.your_screenshot", "Your screenshot"),
        ):
            col = tk.Frame(views)
            col.pack(side="left", padx=px(6))
            tk.Label(col, text=label, fg=CLR["fgdim"], font=(UI_FONT, 9, "bold")).pack(anchor="w")
            view = FramePreview(col, 460, 259, show_time=False)
            view.pack()
            self.views.append(view)
        self.view_frame, self.view_shot = self.views[0], self.views[1]
        # The picture is drawn on the page colour with an outline, so its real
        # shape shows (a cropped or tall picture on black looked letterboxed)
        self.view_shot.canvas.configure(bg=CLR["bg"])
        self.view_shot.after_draw = self._outline_shot
        for view in self.views:
            view.canvas.bind("<Button-1>", lambda _e: self._focus_slider(), add=True)

        nav = tk.Frame(body)
        nav.pack(fill="x", padx=px(20), pady=px(6, 0))
        self.pos_var = tk.DoubleVar(value=0.0)
        self.slider = ttk.Scale(
            nav, from_=0.0, to=1.0, variable=self.pos_var, command=lambda _v: self._moved()
        )
        self.slider.pack(fill="x")
        framestep.slider(self.slider, lambda: self._fps)
        row = tk.Frame(nav)
        row.pack(fill="x", pady=px(4, 0))
        for label, frames, seconds, tip in (
            ("◀◀", 0, -1, "One second back (Shift+,)"),
            ("◀", -1, 0, "One frame back (,)"),
            ("▶", 1, 0, "One frame forward (.)"),
            ("▶▶", 0, 1, "One second forward (Shift+.)"),
        ):
            b = tk.Button(
                row,
                text=label,
                relief="flat",
                width=4,
                command=lambda f=frames, s=seconds: framestep.step(self.slider, f, s),
            )
            b.pack(side="left", padx=px(0, 2))
            add_tooltip(b, tip)
        self._build_sharpest(row)
        self.pos_lbl = tk.Label(row, text="", fg=CLR["accent"], font=(MONO_FONT, 10, "bold"))
        self.pos_lbl.pack(side="left", padx=px(12, 0))
        tk.Label(row, text=t("snapshot.go_to")).pack(side="left", padx=px(16, 4))
        self.goto_var = tk.StringVar()
        return body, row

    def _build_sharpest(self, row: tk.Frame) -> None:
        self.btn_sharp = tk.Button(
            row, text=t("snapshot.sharpest_nearby"), relief="flat", command=self._find_sharpest
        )
        self.btn_sharp.pack(side="left", padx=px(6, 0))
        add_tooltip(self.btn_sharp, t("snapshot.sharpest_nearby_tip"))

    def _build_picture(self, body: tk.Frame, row: tk.Frame) -> None:
        goto = tk.Entry(row, textvariable=self.goto_var, width=13, relief="flat")
        goto.pack(side="left")
        goto.bind("<Return>", lambda _e: self._goto())
        add_tooltip(goto, t("snapshot.a_time_1_02_5_or_a"))
        tk.Label(
            row,
            text=t("snapshot.keys_and_one_frame_with_shift_one"),
            fg=CLR["fgdim"],
            font=(UI_FONT, 8),
        ).pack(side="right")

        self.picture = PictureBox(body, self._options_changed)

    def _build_buttons(self, body: tk.Frame) -> None:
        out = tk.Frame(body)
        out.pack(fill="x", padx=px(20), pady=px(8, 4))
        self.btn_render = self.make_render_btn(out, t("snapshot.save_screenshot_2"), self._save_as)
        self.btn_render.pack(side="left")
        add_tooltip(self.btn_render, t("snapshot.save_this_frame_as_a_png_ctrl"))
        self.btn_quick = tk.Button(
            out, text=t("snapshot.quick_save"), relief="flat", command=self._quick_save
        )
        self.btn_quick.pack(side="left", padx=px(10))
        add_tooltip(
            self.btn_quick,
            t("snapshot.save_straight_into_the_last_folder_you"),
        )
        open_folder_button(out, lambda: self._saved).pack(side="left")
        self.size_lbl = tk.Label(out, text="", fg=CLR["fgdim"])
        self.size_lbl.pack(side="left", padx=px(10))
        self.result_lbl = tk.Label(body, text="", fg=CLR["green"], cursor="hand2", anchor="w")
        self.result_lbl.pack(fill="x", padx=px(22), pady=px(0, 10))
        self.result_lbl.bind("<Button-1>", lambda _e: self._reveal())
        self._saved = ""

    # ── Loading ───────────────────────────────────────────────────────
    def _loaded_from_row(self, path: str) -> None:
        self.load_file(path)

    def load_file(self, path: str) -> bool:
        info = ff.try_probe(path) if path else None
        if info is None or not info.has_video or info.is_image:
            if path:
                self.info_lbl.config(text=t("hdr.can_t_read_this_file_as_video"), fg=CLR["red"])
            return False
        if self.src_row.path != path:
            self.src_row.set(path)
        self.file_path = path
        self._info = info
        self._fps = framestep.fps_of(path)
        self._bars = None
        v = info.require_video()  # has_video was checked above
        frames = max(1, round(info.duration * self._fps))
        self.info_lbl.config(
            text=t("snapshot.summary_frames_frames", summary=info.summary(), frames=frames),
            fg=CLR["fgdim"],
        )
        self.picture.checks["tonemap"].config(state="normal" if info.is_hdr else "disabled")
        interlaced = v.field_order not in ("", "progressive", "unknown")
        self.picture.checks["deint"].config(state="normal" if interlaced else "disabled")
        self.picture.checks["square"].config(state="normal" if sar(v) != 1.0 else "disabled")
        self.picture.deep_var.set(v.bit_depth > 8 or info.is_hdr)
        if self.picture.crop_var.get():
            self._detect_bars()
        self.slider.configure(to=max(0.0, info.duration - 1.0 / self._fps))
        for view in self.views:
            view.load(path, info.duration, self._seek(0.0))
        self.pos_var.set(0.0)
        self._options_changed()
        self._moved()
        self._focus_slider()
        return True

    def _focus_slider(self) -> None:
        """Keyboard to the slider, so , and . step frames straight away."""
        self.slider.focus_set()
        framestep.touch(self.slider)

    def _outline_shot(self) -> None:
        c = self.view_shot.canvas
        c.delete("edge")
        box = self.view_shot.image_box()
        if box is not None:
            x, y, w, h = box
            c.create_rectangle(x, y, x + w, y + h, outline=CLR["border"], width=px(1), tags="edge")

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
        self.pos_lbl.config(text=t("snapshot.at_frame_n", at=ff.format_time(at), n=n + 1))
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
        set_scale(
            self.slider, min(float(self.slider.cget("to")), max(0.0, framestep.snap(at, self._fps)))
        )
        framestep.touch(self.slider)

    def _find_sharpest(self) -> None:
        """Look half a second either side for the frame with the least blur."""
        if self._info is None:
            self.result_lbl.config(text=t("time_fields.choose_a_video_first"), fg=CLR["orange"])
            return
        at = self._frame() / self._fps
        start = self._seek(max(0.0, at - NEARBY))
        cmd = sharpness_cmd(self.file_path, start, 2 * NEARBY + 1.0 / self._fps)
        self.btn_sharp.config(state="disabled")
        self.result_lbl.config(text=t("snapshot.looking_for_the_sharpest"), fg=CLR["fgdim"])
        tasks.submit(
            partial(_blur_scores, cmd, start),
            on_done=partial(self._sharpest_found, self.file_path, at),
            on_error=self._sharpest_failed,
            name="SnapshotSharpest",
        )

    def _sharpest_found(self, path: str, at: float, scores: list[tuple[float, float]]) -> None:
        self.btn_sharp.config(state="normal")
        if path != self.file_path:
            return
        best = sharpest(scores, at)
        if best is None:
            self._sharpest_failed(None)
            return
        moved = round(framestep.snap(best, self._fps) * self._fps) - self._frame()
        last = float(self.slider.cget("to"))
        set_scale(self.slider, min(last, max(0.0, framestep.snap(best, self._fps))))
        framestep.touch(self.slider)
        if moved == 0:
            text = t("snapshot.this_frame_is_the_sharpest")
        else:
            key = (
                "snapshot.moved_later_to_sharpest"
                if moved > 0
                else "snapshot.moved_earlier_to_sharpest"
            )
            text = t(key, n=abs(moved))
        self.result_lbl.config(text=text, fg=CLR["fgdim"])

    def _sharpest_failed(self, _exc: BaseException | None) -> None:
        self.btn_sharp.config(state="normal")
        self.result_lbl.config(text=t("snapshot.couldn_t_measure_sharpness"), fg=CLR["orange"])

    # ── Picture ───────────────────────────────────────────────────────
    def chain(self) -> str:
        info = self._info
        if info is None:
            return ""
        pic = self.picture.value(self._bars, gpu_ok=info.is_hdr and fl.vulkan_ok())
        return build_chain(info, pic)

    def _options_changed(self) -> None:
        if self._info is None:
            return
        if self.picture.crop_var.get() and self._bars is None:
            self._detect_bars()
            return
        if self._job is not None:
            self.after_cancel(self._job)
        self._job = self.after(200, self._refresh)

    def _refresh(self) -> None:
        self._job = None
        if self._info is None:
            return
        self.view_shot.set_filter(self.chain())
        w, h = out_size(
            self._info,
            self.picture.size(),
            self.picture.square_var.get(),
            self._bars if self.picture.crop_var.get() and self._bars else None,
        )
        bits = "16-bit" if self.picture.deep_var.get() else "8-bit"
        self.size_lbl.config(text=t("snapshot.w_h_png_bits", w=w, h=h, bits=bits))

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

        self.size_lbl.config(text=t("auto_cropper.looking_for_black_bars"))
        tasks.submit(
            partial(detect_bars, path, info.duration),
            on_done=done,
            on_error=lambda _e: done(None),
            name="SnapshotBars",
        )

    # ── Saving ────────────────────────────────────────────────────────
    def _save_as(self) -> None:
        if self._info is None:
            self.result_lbl.config(text=t("time_fields.choose_a_video_first"), fg=CLR["orange"])
            return
        from tabs.kit import dialogs

        at = self._frame() / self._fps
        start = self._last_dir or os.path.dirname(self.file_path)
        out = dialogs.ask_save(
            os.path.join(start, frame_name(self.file_path, at)),
            kind="image",
            defaultextension=".png",
            title=t("snapshot.save_screenshot"),
            parent=self,
        )
        if out:
            self._save(out)

    def _quick_save(self) -> None:
        if self._info is None:
            self.result_lbl.config(text=t("time_fields.choose_a_video_first"), fg=CLR["orange"])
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
        self.result_lbl.config(text=t("snapshot.saving"), fg=CLR["fgdim"])
        self.btn_render.config(state="disabled")

        def work() -> str:
            r = _proc.run(cmd, timeout=180, env=child_env())
            if r.returncode != 0 or not os.path.isfile(out):
                raise RuntimeError((r.stderr or "FFmpeg failed").strip().splitlines()[-1][:200])
            return out

        def done(path: str) -> None:
            self.btn_render.config(state="normal")
            self._last_dir = os.path.dirname(path)
            self._saved = path
            mb = os.path.getsize(path) / 1e6
            self.result_lbl.config(
                text=t("snapshot.saved_path_mb_1f_mb_click_to", path=os.path.basename(path), mb=mb),
                fg=CLR["green"],
            )

        def failed(exc: BaseException) -> None:
            self.btn_render.config(state="normal")
            self.result_lbl.config(text=t("snapshot.couldn_t_save_exc", exc=exc), fg=CLR["red"])

        tasks.submit(work, on_done=done, on_error=failed, name="Snapshot")

    def _reveal(self) -> None:
        if self._saved and os.path.isfile(self._saved):
            reveal_file(self._saved)


def _blur_scores(cmd: list[str], start: float) -> list[tuple[float, float]]:
    """(time, blur) of each frame ``sharpness_cmd`` looked at (run off the UI thread)."""
    return parse_blur(_proc.run(cmd, timeout=120, merge_stderr=True).stdout.splitlines(), start)
