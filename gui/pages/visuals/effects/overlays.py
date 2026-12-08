"""Special Effects: the Overlays - emoji, lower third, subscribe, countdown, progress bar."""

from __future__ import annotations

from core import filters as fl
from core import tasks
from core.i18n import t, t_or
from core.ops import effects as fx
from core.ops.shared import RenderJob
from gui.kit.var import StringVar
from gui.pages.visuals.effects.base import Effect, Field, colour, combo, crf, moment, spin, text
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.shared import probe_wh


class EmojiBurst(Effect):
    key = "emoji"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.emoji_burst"),
            t("effects.emoji_text_burst"),
            t("effects.slam_a_large_emoji_or_short_text"),
            "_emoji",
            t("effects.burn_emoji_onto_video"),
        )
        self.text = StringVar("😂")
        self.size = StringVar("96")
        self.x = StringVar("50")
        self.y = StringVar("30")
        self._start = self.time_box("3.0")
        self.start = self._start.var
        self.hold = StringVar("2.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            text(t("effects.text_emoji"), self.text, t("effects.supports_emoji_ascii_latin_text")),
            spin(t("effects.font_size_px"), self.size, 24, 256, 8),
            spin(t("effects.position_x_from_left"), self.x, 0, 100, 1),
            spin(t("effects.y_from_top"), self.y, 0, 100, 1),
            moment(t("effects.appear_at_s"), self._start),
            spin(t("effects.hold_for_s"), self.hold, 0.2, 30, 0.5),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            size = int(self.size.get())
            xpct = float(self.x.get()) / 100.0
            ypct = float(self.y.get()) / 100.0
            start = float(self.start.get())
            hold = float(self.hold.get())
        except ValueError:
            size, xpct, ypct, start, hold = 96, 0.5, 0.3, 3.0, 2.0
        pop = fx.Pop(
            text=self.text.get(),
            size=size,
            xpct=xpct,
            ypct=ypct,
            start=start,
            hold=hold,
            crf=self.crf.get(),
        )

        def _start(probed: tuple[int, int]) -> None:
            self.tab.fx_command(fx.emoji_cmd(src, out, probed, pop), out)

        tasks.submit(lambda: probe_wh(src), on_done=_start, name="render_emoji")


class LowerThird(Effect):
    key = "lower_third"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.lower_third"),
            t("effects.lower_third_banner"),
            t("effects.a_professional_name_title_bar_that_slides"),
            "_lt",
            t("effects.burn_lower_third"),
        )
        self.title = StringVar(t_or("effects.sample.john_smith", "John Smith"))
        self.subtitle = StringVar(t_or("effects.sample.content_creator", "Content Creator"))
        self.colour = StringVar("#1565C0")
        self._start = self.time_box("2.0")
        self.start = self._start.var
        self.hold = StringVar("4.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            text(t_or("effects.title", "Title:"), self.title),
            text(t_or("effects.subtitle", "Subtitle:"), self.subtitle),
            colour(t_or("effects.bar_colour_hex", "Bar colour (hex):"), self.colour),
            moment(t("effects.appear_at_s"), self._start),
            spin(t("effects.hold_for_s"), self.hold, 0.5, 60, 0.5),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "lowerthird")
        if not begun:
            return
        src, out, info = begun
        try:
            start = self.tab.fx_num(self.start, t("btn.start"), 0)
            hold = self.tab.fx_num(self.hold, t("effects.hold"), 0.1)
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, _dur = fx.geometry(info)
        bar_h = max(40, int(h * 0.14)) // 2 * 2
        y0 = h - bar_h - int(h * 0.08)
        colour = self.colour.get().strip().lstrip("#") or "1565C0"
        slide = f"if(lt(t-{start:.3f},0.3),{y0}+{bar_h}*(1-(t-{start:.3f})/0.3),{y0})"
        enable = f"between(t,{start:.3f},{start + hold:.3f})"
        from core.paths import temp_dir

        tmp = temp_dir("lowerthird_")
        title = fl.DrawText(
            textfile=fl.drawtext_text_file(self.title.get(), tmp),
            font="sans bold",
            fontsize=int(bar_h * 0.42),
            fontcolor="white",
            x=str(int(w * 0.03)),
            y=f"{slide}+{int(bar_h * 0.1)}",
            enable=enable,
        ).filter()
        sub = fl.DrawText(
            textfile=fl.drawtext_text_file(self.subtitle.get(), tmp),
            font="sans",
            fontsize=int(bar_h * 0.26),
            fontcolor="white@0.85",
            x=str(int(w * 0.03)),
            y=f"{slide}+{int(bar_h * 0.6)}",
            enable=enable,
        ).filter()
        graph = fx.lowerthird_graph(bar_h, colour, enable, fps, slide, sub, title, w)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class Subscribe(Effect):
    key = "subscribe"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.subscribe_bump"),
            t("effects.subscribe_like_reminder"),
            t("effects.burns_a_customisable_call_to_action_reminder"),
            "_subscribe",
            t("effects.burn_subscribe_reminder"),
        )
        self.text = StringVar(t_or("effects.sample.like_subscribe", "👍 Like & Subscribe! 🔔"))
        self.size = StringVar("52")
        self.pos = StringVar("Bottom Centre")
        self._start = self.time_box("5.0")
        self.start = self._start.var
        self.hold = StringVar("4.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            text(t("effects.message"), self.text),
            spin(t("intro_maker.font_size_label"), self.size, 24, 120, 4),
            combo(t("side_by_side.label_position_label"), self.pos, list(fx.BANNER_PLACES)),
            moment(t("effects.appear_at_s"), self._start),
            spin(t("effects.hold_for_s"), self.hold, 0.5, 60, 0.5),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        # read the settings here, on the UI thread; only the probe runs in the background
        try:
            size = int(self.size.get())
            start = float(self.start.get())
            hold = float(self.hold.get())
        except ValueError:
            size, start, hold = 52, 5.0, 4.0
        banner = fx.Banner(
            text=self.text.get(),
            size=size,
            start=start,
            end=start + hold,
            position=self.pos.get(),
            crf=self.crf.get(),
        )

        def _start(_probed: tuple[int, int]) -> None:
            self.tab.fx_command(fx.subscribe_cmd(src, out, banner), out)

        tasks.submit(lambda: probe_wh(src), on_done=_start, name="render_subscribe")


class Countdown(Effect):
    key = "countdown"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.countdown"),
            t("effects.countdown_timer_overlay"),
            t("effects.burns_a_live_countdown_clock_onto_the"),
            "_countdown",
            t("effects.burn_countdown"),
        )
        self.count_from = StringVar("10")
        self._start = self.time_box("2.0")
        self.start = self._start.var
        self.size = StringVar("80")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            spin(t("effects.count_from_s"), self.count_from, 3, 3600, 1),
            moment(t("effects.start_at_s"), self._start),
            spin(t("intro_maker.font_size_label"), self.size, 24, 200, 8),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        try:
            count_from = int(self.count_from.get())
            start = float(self.start.get())
            size = int(self.size.get())
        except ValueError:
            count_from, start, size = 10, 2.0, 80
        end = start + count_from
        # drawtext with a time-based expression that counts down
        cmd = fx.countdown_cmd(count_from, self.crf.get(), end, out, size, src, start)
        self.tab.fx_command(cmd, out)


class ProgressBar(Effect):
    key = "progress_bar"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.progress_bar"),
            t("effects.video_progress_bar"),
            t("effects.adds_a_youtube_style_thin_progress_bar"),
            "_progress",
            t("effects.burn_progress_bar"),
        )
        self.colour = StringVar("FF0000")
        self.height = StringVar("8")
        self.pos = StringVar("Bottom")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            colour(t("effects.bar_colour_hex_no"), self.colour),
            spin(t("effects.bar_height_px"), self.height, 2, 40, 2),
            combo(t("side_by_side.label_position_label"), self.pos, ["Bottom", "Top"]),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "progress")
        if not begun:
            return
        src, out, info = begun
        try:
            bar_h = int(self.tab.fx_num(self.height, t("region_blur.height_col"), 1, 200))
        except ValueError as exc:
            self.tab.warn(str(exc))
            return
        w, h, fps, dur = fx.geometry(info)
        colour = self.colour.get().strip().lstrip("#") or "FF0000"
        y = 0 if self.pos.get() == "Top" else h - bar_h
        graph = fx.progressbar_graph(bar_h, colour, dur, fps, w, y)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class Overlays:
    """The Overlays: emoji, lower third, subscribe, countdown, progress bar."""

    def __init__(self, tab: EffectsHost) -> None:
        self.emoji = EmojiBurst(tab)
        self.lower_third = LowerThird(tab)
        self.subscribe = Subscribe(tab)
        self.countdown = Countdown(tab)
        self.progress_bar = ProgressBar(tab)

    def effects(self) -> list[Effect]:
        return [self.emoji, self.lower_third, self.subscribe, self.countdown, self.progress_bar]
