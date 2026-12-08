"""Special Effects: Motion - camera shake, zoom punch, Ken Burns, whip pan."""

from __future__ import annotations

from functools import partial

from core import tasks
from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from gui.kit.var import StringVar
from gui.pages.visuals.effects.base import Effect, Field, combo, crf, moment, spin, text
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.shared import KB_PANS, probe_length_and_size

SHAKE_SPEEDS = {"Slow": (7, 13), "Normal": (19, 31), "Fast": (37, 53), "Violent": (61, 79)}


class Shake(Effect):
    key = "shake"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.camera_shake"),
            t("effects.camera_shake_2"),
            t("effects.simulates_an_unstabilised_handheld_camera_apply"),
            "_shake",
            t("effects.apply_camera_shake"),
        )
        self.amp = StringVar("10")
        self.speed = StringVar("Normal")
        self._start = self.time_box("0")
        self.start = self._start.var
        self.dur = StringVar("whole video")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.amplitude_px"), self.amp, 2, 60, 2),
            combo(t("effects.shake_speed"), self.speed, list(SHAKE_SPEEDS)),
            moment(t("common.start_s"), self._start),
            text(t("effects.duration_s_whole_video"), self.dur, wide=False),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            amp = int(self.amp.get())
            start = float(self.start.get())
        except ValueError:
            amp, start = 10, 0.0
        freq1, freq2 = SHAKE_SPEEDS.get(self.speed.get(), (19, 31))
        dur_str = self.dur.get().strip()
        try:
            span = None if dur_str.lower() == "whole video" else float(dur_str)
        except ValueError:
            self.tab.warn(t("effects.duration_must_be_seconds_or_whole_video", dur_str=dur_str))
            return
        shake = fx.Shake(
            amp=amp, start=start, span=span, freq1=freq1, freq2=freq2, crf=self.crf.get()
        )

        def _start(probed: tuple[float, tuple[int, int]]) -> None:
            total, size = probed
            self.tab.fx_command(fx.shake_cmd(src, out, size, total, shake), out)

        tasks.submit(partial(probe_length_and_size, src), on_done=_start, name="render_shake")


class ZoomPunch(Effect):
    key = "zoom_punch"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.zoom_punch"),
            t("effects.zoom_punch_impact_zoom"),
            t("effects.a_sudden_very_fast_zoom_in_at"),
            "_zoompunch",
            t("effects.apply_zoom_punch"),
        )
        self._at = self.time_box("5.0")
        self.at = self._at.var
        self.zoom = StringVar("1.40")
        self.attack = StringVar("0.10")
        self.hold = StringVar("0.30")
        self.release = StringVar("0.5")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            moment(t("effects.punch_at_s"), self._at),
            spin(t("effects.zoom_factor"), self.zoom, 1.1, 4, 0.05),
            spin(t("effects.attack_s"), self.attack, 0.03, 0.5, 0.02),
            spin(t("effects.hold_at_peak_s"), self.hold, 0.05, 2, 0.05),
            spin(t("effects.release_ease_s"), self.release, 0.1, 3, 0.1),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "zoompunch")
        if not begun:
            return
        src, out, info = begun
        try:
            at = self.tab.fx_num(self.at, "At", 0)
            z = self.tab.fx_num(self.zoom, t("effects.zoom"), 1.0, 5)
            a = self.tab.fx_num(self.attack, t("effects.attack"), 0.01, 10)
            hold = self.tab.fx_num(self.hold, t("effects.hold"), 0, 10)
            rel = self.tab.fx_num(self.release, t("effects.release"), 0.01, 10)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, _dur = fx.geometry(info)
        t1, t2, t3 = at + a, at + a + hold, at + a + hold + rel
        zexpr = (
            f"if(lt(it,{at:.3f}),1,if(lt(it,{t1:.3f}),1+({z}-1)*(it-{at:.3f})/{a:.3f},"
            f"if(lt(it,{t2:.3f}),{z},if(lt(it,{t3:.3f}),{z}-({z}-1)*(it-{t2:.3f})/{rel:.3f},1))))"
        )
        graph = fx.zoompunch_graph(fps, h, w, zexpr)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph), self.crf
        )


class KenBurns(Effect):
    key = "ken_burns"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.ken_burns"),
            t("effects.ken_burns_pan_zoom"),
            t("effects.a_slow_cinematic_pan_and_zoom_across"),
            "_kenburns",
            t("effects.apply_ken_burns"),
        )
        self.zoom_start = StringVar("1.00")
        self.zoom_end = StringVar("1.15")
        self.dir = StringVar(next(iter(KB_PANS)))
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.zoom_start"), self.zoom_start, 1.0, 2.0, 0.05),
            spin(t("effects.zoom_end"), self.zoom_end, 1.0, 2.0, 0.05),
            combo(t("effects.pan_direction"), self.dir, list(KB_PANS)),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "kenburns")
        if not begun:
            return
        src, out, info = begun
        try:
            z0 = self.tab.fx_num(self.zoom_start, t("effects.start_zoom"), 1.0, 5)
            z1 = self.tab.fx_num(self.zoom_end, t("effects.end_zoom"), 1.0, 5)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, dur = fx.geometry(info)
        p = f"it/{max(dur, 0.1):.3f}"
        d = KB_PANS.get(self.dir.get(), "centre")
        x, y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
        if d == "left":
            x = f"(iw-iw/zoom)*{p}"
        elif d == "right":
            x = f"(iw-iw/zoom)*(1-{p})"
        elif d == "top":
            y = f"(ih-ih/zoom)*{p}"
        elif d == "bottom":
            y = f"(ih-ih/zoom)*(1-{p})"
        graph = fx.kenburns_graph(fps, h, p, w, x, y, z0, z1)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph), self.crf
        )


class WhipPan(Effect):
    key = "whip_pan"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.whip_pan_blur"),
            t("effects.whip_pan_motion_blur"),
            t("effects.adds_an_extreme_horizontal_or_vertical_motion"),
            "_whippan",
            t("effects.apply_whip_pan_blur"),
        )
        self._at = self.time_box("5.0")
        self.at = self._at.var
        self.dur = StringVar("0.30")
        self.dir = StringVar("Horizontal")
        self.str = StringVar("40")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            moment(t("effects.apply_at_s"), self._at),
            spin(t("gif_maker.duration_label"), self.dur, 0.1, 2, 0.05),
            combo(t("zoom.direction"), self.dir, ["Horizontal", "Vertical"]),
            spin(t("effects.blur_strength"), self.str, 5, 120, 5),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "whippan")
        if not begun:
            return
        src, out, info = begun
        try:
            at = self.tab.fx_num(self.at, "At", 0)
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.01, 10)
            strength = int(self.tab.fx_num(self.str, t("region_blur.strength_col"), 1, 500))
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, _fps, _dur = fx.geometry(info)
        horizontal = self.dir.get() != "Vertical"
        size = max(1, min(strength, (w if horizontal else h) // 2 - 1))
        sx, sy = (size, 1) if horizontal else (1, size)
        graph = fx.whippan_graph(at, d, sx, sy)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph), self.crf
        )


class Motion:
    """Motion: camera shake, zoom punch, Ken Burns, whip pan."""

    def __init__(self, tab: EffectsHost) -> None:
        self.shake = Shake(tab)
        self.zoom_punch = ZoomPunch(tab)
        self.ken_burns = KenBurns(tab)
        self.whip_pan = WhipPan(tab)

    def effects(self) -> list[Effect]:
        return [self.shake, self.zoom_punch, self.ken_burns, self.whip_pan]
