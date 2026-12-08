"""Special Effects: the Intros - fade in, zoom burst, slide in, spin in, split open."""

from __future__ import annotations

from core.i18n import t, t_or
from core.ops import effects as fx
from core.ops.effects import first_visible_time
from core.ops.shared import RenderJob
from gui.kit.var import StringVar
from gui.pages.visuals.effects.base import Effect, Field, combo, crf, radio, spin
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.shared import SPLIT_AXES


class FadeIn(Effect):
    key = "fade_in"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.fade_in"),
            t("effects.fade_in_from_static_frame"),
            t("effects.a_still_frame_from_the_start_of"),
            "_fadein",
            t("effects.apply_fade_in"),
        )
        self.dur = StringVar("2.5")
        self.start = StringVar("auto")
        self.crf = StringVar("18")
        self.custom_t = StringVar("2.0")

    def fields(self) -> list[Field]:
        options = [
            ("auto", t_or("effects.auto_first_non_black", "Auto (first non-black)")),
            ("custom", t_or("effects.custom_timestamp_s", "Custom timestamp (s):")),
        ]
        return [
            spin(t("muter.fade_label"), self.dur, 0.5, 10, 0.5),
            radio(t("effects.still_frame_source"), self.start, options, self.custom_t),
            crf(self.crf, t("effects.crf_quality")),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "fadein")
        if not begun:
            return
        src, out, info = begun
        try:
            fade = self.tab.fx_num(self.dur, t("effects.fade_duration"), 0.1, 60)
            custom = (
                None
                if self.start.get() == "auto"
                else self.tab.fx_num(self.custom_t, t("chapter_markers.timestamp_col"), 0)
            )
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        _w, _h, _fps, dur = fx.geometry(info)
        still_at = custom if custom is not None else first_visible_time(src)
        still_at = max(0.0, min(still_at, max(0.0, dur - 0.1)))
        self.tab.log_line(t("effects.still_frame_at_still_at_2f_s", still_at=still_at))
        graph = fx.fadein_graph(fade, still_at)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class ZoomBurst(Effect):
    key = "zoom_burst"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.zoom_burst"),
            t("effects.zoom_burst_in"),
            t("effects.the_video_starts_massively_zoomed_in_and"),
            "_zoomburst",
            t("effects.apply_zoom_burst"),
        )
        self.dur = StringVar("1.5")
        self.zoom = StringVar("3.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.burst_duration_s"), self.dur, 0.3, 5, 0.1),
            spin(t("effects.starting_zoom_factor"), self.zoom, 1.5, 8, 0.5),
            crf(self.crf, t("effects.crf_quality")),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "zoomburst")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
            z = self.tab.fx_num(self.zoom, t("effects.zoom"), 1.0, 10)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, _dur = fx.geometry(info)
        n = max(1, round(d * (info.require_video().fps or 30)))
        graph = fx.zoomburst_graph(fps, h, n, w, z)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", chain=graph), self.crf
        )


class SlideIn(Effect):
    key = "slide_in"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.slide_in"),
            t("effects.slide_in_2"),
            t("effects.the_video_frame_slides_onto_a_black"),
            "_slidein",
            t("effects.apply_slide_in"),
        )
        self.dir = StringVar("Left")
        self.dur = StringVar("1.2")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            combo(t("effects.slide_from"), self.dir, ["Left", "Right", "Top", "Bottom"]),
            spin(t("effects.slide_duration_s"), self.dur, 0.2, 5, 0.1),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "slidein")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        ease = f"pow(1-t/{d:.3f},2)"
        direction = self.dir.get().lower()
        x, y = "0", "0"
        if "right" in direction:
            x = f"if(lt(t,{d:.3f}),W*{ease},0)"
        elif "top" in direction or "up" in direction:
            y = f"if(lt(t,{d:.3f}),-H*{ease},0)"
        elif "bottom" in direction or "down" in direction:
            y = f"if(lt(t,{d:.3f}),H*{ease},0)"
        else:
            x = f"if(lt(t,{d:.3f}),-W*{ease},0)"
        graph = fx.slidein_graph(x, y)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class SpinIn(Effect):
    key = "spin_in"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.spin_in"),
            t("effects.spin_in_2"),
            t("effects.the_video_rotates_in_from_a_small"),
            "_spinin",
            t("effects.apply_spin_in"),
        )
        self.dur = StringVar("1.5")
        self.turns = StringVar("1")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.spin_duration_s"), self.dur, 0.3, 5, 0.1),
            spin(t("effects.number_of_rotations"), self.turns, 1, 5, 1),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "spinin")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
            turns = self.tab.fx_num(self.turns, t("effects.turns"), 0, 20)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        k = f"if(lte(t,{d:.3f}),0.05+0.95*pow(t/{d:.3f},2),1)"
        graph = fx.spinin_graph(d, k, turns)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class SplitOpen(Effect):
    key = "split_open"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.split_open"),
            t("effects.split_open_2"),
            t("effects.the_screen_is_split_horizontally_top_half"),
            "_splitopen",
            t("effects.apply_split_open"),
        )
        self.dur = StringVar("1.0")
        self.dir = StringVar(SPLIT_AXES["vertical"])
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.open_duration_s"), self.dur, 0.2, 4, 0.1),
            combo(t("effects.split_axis"), self.dir, list(SPLIT_AXES.values())),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "splitopen")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, _dur = fx.geometry(info)
        trans = "vertopen" if SPLIT_AXES.code_of(self.dir.get()) == "vertical" else "horzopen"
        graph = fx.splitopen_graph(d, fps, h, trans, w)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class Intros:
    """The Intros: fade in, zoom burst, slide in, spin in, split open."""

    def __init__(self, tab: EffectsHost) -> None:
        self.fade_in = FadeIn(tab)
        self.zoom_burst = ZoomBurst(tab)
        self.slide_in = SlideIn(tab)
        self.spin_in = SpinIn(tab)
        self.split_open = SplitOpen(tab)

    def effects(self) -> list[Effect]:
        return [self.fade_in, self.zoom_burst, self.slide_in, self.spin_in, self.split_open]
