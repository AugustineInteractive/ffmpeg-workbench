"""gui/pages/builder/quick.py - "Quick adjustments": the All-in-One Builder's own step.

The everyday changes in one place, each switched on when wanted: trim, size,
frame rate, rotate and flip, speed, colour, denoise, sharpen, sound (volume,
loudness), a caption and fades (gui/pages/builder/quick_sections.py).
core/ops/all_in_one.py builds its command; the Builder re-encodes it with the
rest, so its own encoding is a fixed, high-quality one.
"""

from __future__ import annotations

import os
from typing import ClassVar

from PySide6.QtCore import Property, Signal, Slot

from core import ffmpeg as ff
from core import tasks
from core.i18n import t
from core.ops import all_in_one as aio
from gui.kit import dialogs
from gui.kit.page import FileBox, Page
from gui.kit.var import StringVar
from gui.pages.builder.quick_sections import (
    AudioSection,
    ColourSection,
    DenoiseSection,
    FadeSection,
    FpsSection,
    RotateSection,
    ScaleSection,
    SharpenSection,
    SpeedSection,
    TextSection,
    TrimSection,
)


class QuickAdjustPage(Page):
    """The everyday changes as one step of the All-in-One Builder."""

    #: the names Builder recipes saved these settings under (1.4's, and before)
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "_sec_trim.range.start.var": "_trim_range.start.var",
        "_sec_trim.range.end.var": "_trim_range.end.var",
        "_sec_scale.preset": "_scale_preset",
        "_sec_scale.width": "_scale_w",
        "_sec_scale.height": "_scale_h",
        "_sec_scale.algo": "_scale_algo",
        "_sec_scale.pad": "_scale_pad",
        "_sec_fps.fps": "_fps_val",
        "_sec_rotate.rotate": "_rotate_val",
        "_sec_rotate.flip_h": "_flip_h",
        "_sec_rotate.flip_v": "_flip_v",
        "_sec_speed.speed": "_speed_val",
        "_sec_speed.keep_pitch": "_speed_pitch",
        "_sec_colour.brightness": "_bri",
        "_sec_colour.contrast": "_con",
        "_sec_colour.saturation": "_sat",
        "_sec_colour.gamma": "_gam",
        "_sec_colour.hue": "_hue",
        "_sec_denoise.algo": "_denoise_algo",
        "_sec_denoise.strength": "_denoise_str",
        "_sec_sharpen.size": "_sharp_lx",
        "_sec_sharpen.amount": "_sharp_la",
        "_sec_audio.volume_on": "_vol_en",
        "_sec_audio.volume": "_vol_val",
        "_sec_audio.loudness_on": "_norm_en",
        "_sec_audio.loudness_target": "_norm_lufs",
        "_sec_text.text": "_text_val",
        "_sec_text.size": "_text_size",
        "_sec_text.colour": "_text_colour",
        "_sec_text.place": "_text_pos",
        "_sec_text.shown.start.var": "_text_shown.start.var",
        "_sec_text.shown.end.var": "_text_shown.end.var",
        "_sec_fade.fade_in_on": "_fi_en",
        "_sec_fade.fade_in": "_fi_dur",
        "_sec_fade.fade_out_on": "_fo_en",
        "_sec_fade.fade_out": "_fo_dur",
        "_sec_fade.with_sound": "_fade_audio",
    }

    lengthChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self._src_var = StringVar()
        self._out_var = StringVar()
        self.src_row = FileBox(self._src_var, on_change=self._source_chosen)
        self._probed_path: str | None = None
        self._duration = 0.0
        self._sample_rate = 0
        self._last_cmd: list[str] = []
        self._notes: list[str] = []
        self._expected_len: float | None = None
        changed = self._rebuild_cmd
        self._sec_trim = TrimSection(changed, self._source)
        self._sec_scale = ScaleSection(changed)
        self._sec_fps = FpsSection(changed)
        self._sec_rotate = RotateSection(changed)
        self._sec_speed = SpeedSection(changed)
        self._sec_colour = ColourSection(changed)
        self._sec_denoise = DenoiseSection(changed)
        self._sec_sharpen = SharpenSection(changed)
        self._sec_audio = AudioSection(changed)
        self._sec_text = TextSection(changed, self._source)
        self._sec_fade = FadeSection(changed)
        self.main_action = self._render

    def _g_length(self) -> str:
        return f"{self._duration:.2f}s" if self._duration else ""

    length = Property(str, _g_length, notify=lengthChanged)  # type: ignore[assignment]

    @Slot()
    def resetColour(self) -> None:
        self._sec_colour.reset()

    # ── the source ──────────────────────────────────────────────────────────
    def load_file(self, path: str) -> bool:
        """A video to adjust: its output is suggested and its length read at once."""
        self._probed_path = path
        self._src_var.set(path)
        self._out_var.set(self.suggest_output(path, "quick"))
        tasks.submit(lambda: ff.try_probe(path), on_done=self._probed, name="quick probe")
        return True

    def _source_chosen(self, path: str) -> None:
        if path == self._probed_path:
            return
        self._probed_path = path
        if not self._out_var.get():
            self._out_var.set(self.suggest_output(path, "pipeline"))
        tasks.submit(lambda: ff.try_probe(path), on_done=self._probed, name="quick probe")

    def _probed(self, info: ff.MediaInfo | None) -> None:
        self._duration = info.duration if info else 0.0
        self._sample_rate = (
            info.require_audio().sample_rate if info is not None and info.audio else 0
        )
        self.lengthChanged.emit()
        self._rebuild_cmd()

    def _source(self) -> str:
        return self._src_var.get().strip()

    # ── the command ─────────────────────────────────────────────────────────
    def _rebuild_cmd(self) -> None:
        """The command for every switched-on section (core/ops/all_in_one.py)."""
        src = self._src_var.get().strip()
        out = self._out_var.get().strip()
        if not src or not out:
            self._last_cmd = []
            return
        notes: list[str] = []
        built = aio.build(self._recipe(src, out, notes))
        self._notes = notes + built.notes
        self._last_cmd = built.argv
        self._expected_len = built.length or None

    def _recipe(self, src: str, out: str, notes: list[str]) -> aio.Recipe:
        start, end = self._sec_trim.span(notes)
        rotate, flip_h, flip_v = self._sec_rotate.value()
        return aio.Recipe(
            src=src,
            out=out,
            duration=float(self._duration or 0.0),
            sample_rate=int(self._sample_rate or 48000),
            start=start,
            end=end,
            speed=self._sec_speed.factor(notes),
            keep_pitch=bool(self._sec_speed.keep_pitch.get()),
            rotate=rotate,
            flip_h=flip_h,
            flip_v=flip_v,
            scale=self._sec_scale.value(),
            fps=self._sec_fps.value(),
            colour=self._sec_colour.value(),
            denoise=self._sec_denoise.value(),
            sharpen=self._sec_sharpen.value(),
            caption=self._sec_text.caption(notes),
            fades=self._sec_fade.value(),
            volume=self._sec_audio.gain(),
            loudness=self._sec_audio.loudness(),
            encode=aio.Encode(
                True, "libx264", "aac", "18", "fast", "192k"
            ),  # the builder re-encodes
        )

    def _render(self) -> None:
        self._rebuild_cmd()
        cmd = list(self._last_cmd)
        src = self._src_var.get().strip()
        if not src or not os.path.exists(src):
            dialogs.showwarning(t("common.warning"), t("all_in_one.source_file_not_found"))
            return
        if not cmd:
            dialogs.showwarning(t("common.warning"), t("all_in_one.set_an_output_file_path"))
            return
        if self._notes:
            self.log_line("⚠ " + "; ".join(self._notes))
        out = cmd[-1]
        self.run_ffmpeg(
            cmd,
            on_done=lambda rc: self.show_result(rc, out),
            duration=self._expected_len,
            output=out,
            inputs=[src],
            name="Quick adjustments",
        )
