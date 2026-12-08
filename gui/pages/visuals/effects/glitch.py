"""Special Effects: Glitch & Vibe - RGB split, VHS, film grain, vignette, light leak."""

from __future__ import annotations

from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from gui.kit.var import StringVar
from gui.pages.visuals.effects.base import Effect, Field, combo, crf, moment, spin, text
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.shared import probe_duration

LIGHTS = {
    "Warm Orange": "FFA040",
    "Cool White": "E8F0FF",
    "Golden Yellow": "FFD24A",
    "Soft Pink": "FF8FB8",
    "Electric Blue": "40A0FF",
}


class RgbSplit(Effect):
    key = "rgb_split"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.rgb_glitch"),
            t("effects.rgb_chromatic_aberration_glitch"),
            t("effects.splits_the_red_green_and_blue_channels"),
            "_rgb",
            t("effects.apply_rgb_glitch"),
        )
        self.offset = StringVar("6")
        self._start = self.time_box("0")
        self.start = self._start.var
        self.dur = StringVar("whole video")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.channel_offset_px"), self.offset, 1, 40, 1),
            moment(t("effects.apply_from_s"), self._start),
            text(t("effects.duration_s_or_whole_video"), self.dur, wide=False),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        try:
            offset = int(self.offset.get())
            start = float(self.start.get())
        except ValueError:
            offset, start = 6, 0.0
        dur_str = self.dur.get().strip()
        whole = dur_str.lower() == "whole video"
        total = probe_duration(src)
        try:
            end = total if whole else (start + float(dur_str))
        except ValueError:
            self.tab.warn(t("effects.duration_must_be_seconds_or_whole_video", dur_str=dur_str))
            return
        enable = f"between(t,{start},{end})"
        self.tab.fx_command(fx.rgb_cmd(self.crf.get(), enable, offset, out, src), out)


class Vhs(Effect):
    key = "vhs"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.vhs_retro"),
            t("effects.vhs_retro_effect"),
            t("effects.simulates_a_degraded_vhs_tape_colour_bleed"),
            "_vhs",
            t("effects.apply_vhs_effect"),
        )
        self.strength = StringVar("Medium")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            combo(t("lut.intensity_label"), self.strength, ["Subtle", "Medium", "Heavy"]),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        # Noise strength / chroma blur / scanline opacity by level
        params = {
            "Subtle": (15, 1, 1.5, 0.10),
            "Medium": (35, 2, 2.5, 0.18),
            "Heavy": (60, 3, 4.0, 0.28),
        }
        noise, chroma_blur, luma_blur, scan_alpha = params.get(
            self.strength.get(), params["Medium"]
        )
        luma_blur = min(float(luma_blur), 2.0)  # unsharp accepts -2..5
        cmd = fx.vhs_cmd(chroma_blur, self.crf.get(), luma_blur, noise, out, scan_alpha, src)
        self.tab.fx_command(cmd, out)


class Grain(Effect):
    key = "grain"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.film_grain"),
            t("effects.film_grain_cinematic_noise"),
            t("effects.adds_organic_temporal_film_grain_used_by"),
            "_grain",
            t("effects.apply_film_grain"),
        )
        self.amount = StringVar("20")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [spin(t("effects.grain_amount_0_100"), self.amount, 1, 100, 5), crf(self.crf)]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        try:
            amount = int(self.amount.get())
        except ValueError:
            amount = 20
        self.tab.fx_command(fx.grain_cmd(amount, self.crf.get(), out, src), out)


class Vignette(Effect):
    key = "vignette"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.vignette"),
            t("effects.cinematic_vignette"),
            t("effects.darkens_the_edges_of_the_frame_drawing"),
            "_vignette",
            t("effects.apply_vignette"),
        )
        self.angle = StringVar("0.63")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.strength_angle_0_1_1_5"), self.angle, 0.1, 1.5, 0.05),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        self.tab.fx_command(fx.vignette_cmd(self.angle.get(), self.crf.get(), out, src), out)


class LightLeak(Effect):
    key = "light_leak"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.light_leak"),
            t("effects.light_leak_lens_flare"),
            t("effects.simulates_a_burst_of_warm_light_sweeping"),
            "_lightleak",
            t("effects.apply_light_leak"),
        )
        self._start = self.time_box("2.0")
        self.start = self._start.var
        self.dur = StringVar("1.0")
        self.colour = StringVar("Warm Orange")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            moment(t("effects.appear_at_s"), self._start),
            spin(t("gif_maker.duration_label"), self.dur, 0.2, 5, 0.2),
            combo(t("effects.light_colour"), self.colour, list(LIGHTS)),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "lightleak")
        if not begun:
            return
        src, out, info = begun
        try:
            start = self.tab.fx_num(self.start, t("btn.start"), 0)
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, dur = fx.geometry(info)
        colour = LIGHTS.get(self.colour.get(), "FFA040")
        graph = fx.lightleak_graph(colour, dur, fps, h, d / 2, start, w)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class Glitch:
    """Glitch & Vibe: RGB split, VHS, film grain, vignette, light leak."""

    def __init__(self, tab: EffectsHost) -> None:
        self.rgb_split = RgbSplit(tab)
        self.vhs = Vhs(tab)
        self.grain = Grain(tab)
        self.vignette = Vignette(tab)
        self.light_leak = LightLeak(tab)

    def effects(self) -> list[Effect]:
        return [self.rgb_split, self.vhs, self.grain, self.vignette, self.light_leak]
