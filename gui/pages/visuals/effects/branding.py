"""Special Effects: Branding - meme caption, cinema bars, watermark."""

from __future__ import annotations

from core import filters as fl
from core.i18n import t, t_or
from core.ops import effects as fx
from core.ops.shared import RenderJob
from gui.kit import dialogs
from gui.kit.var import BooleanVar, StringVar
from gui.pages.visuals.effects.base import Effect, Field, check, combo, crf, moment, spin, text
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.shared import probe_duration

RATIOS = ["2.39:1 (Scope)", "2.35:1 (Scope)", "2.20:1", "1.85:1 (Flat)"]
CORNERS = ["Bottom Right", "Bottom Left", "Top Right", "Top Left", "Centre"]


class Meme(Effect):
    key = "meme"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.meme_caption"),
            t("effects.impact_meme_caption"),
            t("effects.burns_large_white_impact_style_text_with"),
            "_meme",
            t("effects.burn_meme_captions"),
        )
        self.top = StringVar(t_or("effects.sample.when_you_realise", "WHEN YOU REALISE"))
        self.bot = StringVar(t_or("effects.sample.it_was_that_easy", "IT WAS THAT EASY"))
        self.size = StringVar("72")
        self._start = self.time_box("0")
        self.start = self._start.var
        self.hold = StringVar("whole video")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            text(t_or("effects.top_text", "Top text:"), self.top),
            text(t_or("effects.bottom_text", "Bottom text:"), self.bot),
            spin(t("intro_maker.font_size_label"), self.size, 24, 180, 4),
            moment(t("pip.show_from_label"), self._start),
            text(t("effects.duration_s_whole_video"), self.hold, wide=False),
            crf(self.crf),
        ]

    def _captions(self, size: int, enable: str) -> list[str]:
        filters: list[str] = []
        for caption, y in ((self.top.get(), "20"), (self.bot.get(), "h-text_h-20")):
            if caption.strip():
                filters.append(
                    fl.DrawText(
                        textfile=fl.drawtext_text_file(caption),
                        font="impact",
                        fontsize=size,
                        fontcolor="white",
                        x="(w-text_w)/2",
                        y=y,
                        borderw=4,
                        bordercolor="black",
                        enable=enable,
                    ).filter()
                )
        return filters

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        try:
            size = int(self.size.get())
            start = float(self.start.get())
        except ValueError:
            size, start = 72, 0.0
        dur_s = self.hold.get().strip()
        total = probe_duration(src)
        try:
            end = total if dur_s.lower() == "whole video" else (start + float(dur_s))
        except ValueError:
            self.tab.warn(t("effects.duration_must_be_seconds_or_whole_video", dur_str=dur_s))
            return
        filters = self._captions(size, f"between(t,{start},{end})")
        if not filters:
            self.tab.warn(t("effects.enter_at_least_one_caption"))
            return
        self.tab.fx_command(fx.meme_cmd(self.crf.get(), filters, out, src), out)


class CineBars(Effect):
    key = "cine_bars"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.cinematic_bars"),
            t("effects.cinematic_black_bars"),
            t("effects.adds_letterbox_bars_to_simulate_a_2"),
            "_cinebars",
            t("effects.apply_cinematic_bars"),
        )
        self.ratio = StringVar("2.39:1 (Scope)")
        self.anim = BooleanVar(True)
        self.adur = StringVar("1.0")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            combo(t("effects.aspect_ratio"), self.ratio, RATIOS),
            check(t("effects.animate_bars_sliding_in"), self.anim),
            spin(t("pip.animation_duration_label"), self.adur, 0.2, 3, 0.2),
            crf(self.crf),
        ]

    def render(self) -> None:
        begun = self.tab.fx_begin(self.src, self.out, "cinebars")
        if not begun:
            return
        src, out, info = begun
        w, h, fps, _dur = fx.geometry(info)
        try:
            ratio = float(self.ratio.get().split(":")[0])
            ad = self.tab.fx_num(self.adur, t("titles.animation"), 0.05, 30)
        except (ValueError, IndexError) as exc:
            self.tab.warn(str(exc))
            return
        bar = max(0, int((h - w / ratio) / 2))
        if bar < 2:
            dialogs.showinfo(t("common.warning"), t("effects.this_video_is_already_as_wide_as"))
            return
        if self.anim.get():
            ytop = f"if(lt(t,{ad:.3f}),-h+h*t/{ad:.3f},0)"
            ybot = f"if(lt(t,{ad:.3f}),H-h*t/{ad:.3f},H-h)"
        else:
            ytop, ybot = "0", "H-h"
        graph = fx.cinebars_graph(bar, fps, h, w, ybot, ytop)
        self.tab.fx_run(
            RenderJob(src=src, out=out, info=info, name="Special Effects", graph=graph), self.crf
        )


class Watermark(Effect):
    key = "watermark"

    def __init__(self, tab: EffectsHost) -> None:
        super().__init__(
            tab,
            t("effects.social_watermark"),
            t("effects.social_media_watermark"),
            t("effects.burns_a_persistent_channel_handle_watermark_onto"),
            "_watermark",
            t("watermark.burn_watermark"),
        )
        self.text = StringVar("@YourChannel")
        self.size = StringVar("38")
        self.pos = StringVar("Bottom Right")
        self.alpha = StringVar("0.70")
        self.crf = StringVar("18")

    def fields(self) -> list[Field]:
        return [
            text(t("effects.watermark_text"), self.text),
            spin(t("intro_maker.font_size_label"), self.size, 12, 100, 2),
            combo(t("side_by_side.label_position_label"), self.pos, CORNERS),
            spin(t("effects.opacity_0_1_1_0"), self.alpha, 0.1, 1.0, 0.05),
            crf(self.crf),
        ]

    def render(self) -> None:
        src, out = self.src.get().strip(), self.out.get().strip()
        if self.tab.no_files(src, out):
            return
        try:
            size = int(self.size.get())
            alpha = float(self.alpha.get())
        except ValueError:
            size, alpha = 38, 0.70
        margin = 24
        pos_map = {
            "Bottom Right": (f"w-text_w-{margin}", f"h-text_h-{margin}"),
            "Bottom Left": (str(margin), f"h-text_h-{margin}"),
            "Top Right": (f"w-text_w-{margin}", str(margin)),
            "Top Left": (str(margin), str(margin)),
            "Centre": ("(w-text_w)/2", "(h-text_h)/2"),
        }
        x_e, y_e = pos_map.get(self.pos.get(), pos_map["Bottom Right"])
        filter_str = fl.DrawText(
            textfile=fl.drawtext_text_file(self.text.get()),
            font="sans bold",
            fontsize=size,
            fontcolor=f"white@{alpha}",
            x=x_e,
            y=y_e,
            shadowx=2,
            shadowy=2,
            shadowcolor=f"black@{min(alpha + 0.2, 1.0)}",
        ).filter()
        self.tab.fx_command(fx.watermark_cmd(self.crf.get(), filter_str, out, src), out)


class Branding:
    """Branding: meme caption, cinema bars, watermark."""

    def __init__(self, tab: EffectsHost) -> None:
        self.meme = Meme(tab)
        self.cine_bars = CineBars(tab)
        self.watermark = Watermark(tab)

    def effects(self) -> list[Effect]:
        return [self.meme, self.cine_bars, self.watermark]
