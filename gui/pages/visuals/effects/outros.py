"""Special Effects: the Outros - fade out, freeze and zoom out, iris close."""

from __future__ import annotations

from core.i18n import t
from core.ops import effects as fx
from core.ops.shared import RenderJob
from gui.kit.var import StringVar
from gui.pages.visuals.effects.base import Effect, Field, crf, spin
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.shared import probe_duration


class FadeOut(Effect):
    key = "fade_out"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.fade_out"),
            t("effects.fade_to_black"),
            t("effects.the_last_n_seconds_of_your_video"),
            "_fadeout",
            t("effects.apply_fade_out"),
        )
        self.dur = StringVar("2.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [spin(t("muter.fade_label"), self.dur, 0.3, 10, 0.5), crf(self.crf)]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        try:
            dur = float(self.dur.get())
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        total = probe_duration(src)
        start = max(0, total - dur)
        self.tab.fx_command(fx.fadeout_cmd(self.crf.get(), dur, out, src, start), out)


class FreezeZoom(Effect):
    key = "freeze_zoom"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.freeze_zoom_out"),
            t("effects.freeze_frame_zoom_out"),
            t("effects.the_last_frame_of_the_video_is"),
            "_freezezoom",
            t("effects.apply_freeze_zoom_out"),
        )
        self.hold = StringVar("2.5")
        self.fade = StringVar("1.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.hold_duration_s"), self.hold, 0.5, 10, 0.5),
            spin(t("muter.fade_label"), self.fade, 0.3, 5, 0.5),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "freezezoom")
        if not begun:
            return
        src, out, info = begun
        try:
            hold = self.tab.fx_num(self.hold, t("effects.hold"), 0.1, 60)
            fade = self.tab.fx_num(self.fade, t("muter.fade"), 0, 30)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, dur = fx.geometry(info)
        extra = hold + fade
        audio, graph = fx.freezezoom_graph(dur, extra, fade, fps, h, hold, info, w)
        self.tab.fx_run(
            RenderJob(
                src=src,
                out=out,
                info=info,
                name="Special Effects",
                graph=graph,
                audio=audio,
                duration=dur + extra,
            ),
            self.crf,
        )


class IrisClose(Effect):
    key = "iris_close"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.iris_close"),
            t("effects.iris_vignette_close"),
            t("effects.a_black_oval_vignette_closes_in_from"),
            "_irisclose",
            t("effects.apply_iris_close"),
        )
        self.dur = StringVar("1.5")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [spin(t("effects.iris_duration_s"), self.dur, 0.3, 6, 0.5), crf(self.crf)]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "irisclose")
        if not begun:
            return
        src, out, info = begun
        try:
            d = self.tab.fx_num(self.dur, t("splicer.column_duration"), 0.1, 30)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, dur = fx.geometry(info)
        d = min(d, max(0.1, dur - 0.05))
        start = max(0.0, dur - d)
        audio, graph = fx.irisclose_graph(d, dur, fps, h, info, start, w)
        self.tab.fx_run(
            RenderJob(
                src=src, out=out, info=info, name="Special Effects", graph=graph, audio=audio
            ),
            self.crf,
        )


class Outros:
    """The Outros: fade out, freeze and zoom out, iris close."""

    def __init__(self, tab: EffectsHost) -> None:
        self.fade_out = FadeOut(tab)
        self.freeze_zoom = FreezeZoom(tab)
        self.iris_close = IrisClose(tab)

    def effects(self) -> list[Effect]:
        return [self.fade_out, self.freeze_zoom, self.iris_close]
