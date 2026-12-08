"""Special Effects: the page - six tabs of effects (intros.py, outros.py,
overlays.py, glitch.py, motion.py, branding.py: a class each), then the effect
labs, and Surprise me."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import ClassVar

from core.i18n import t
from core.ops.fxlab import GROUPS as fl_groups
from core.ops.fxlab_labels import GROUP_TITLES
from core.scaling import px
from tabs.base_tab import make_header
from tabs.kit import dialogs
from tabs.kit.effect_lab import EffectLab
from tabs.kit.tktyped import show_tab, shown_name, shown_tab, tab_names
from tabs.visuals.effects.branding import Branding
from tabs.visuals.effects.glitch import Glitch
from tabs.visuals.effects.intros import Intros
from tabs.visuals.effects.motion import Motion
from tabs.visuals.effects.outros import Outros
from tabs.visuals.effects.overlays import Overlays
from tabs.visuals.effects.page import EffectsHost
from tabs.visuals.effects.shared import inner_notebook
from tabs.widgets import pick_other, surprise_button


class SpecialEffectsTab(EffectsHost):
    """Special Effects Studio - six categories of popular video effects,
    each in its own sub-tab, then the effect labs."""

    #: the names Builder recipes saved these settings under before each effect was its own class
    RECIPE_KEYS: ClassVar[dict[str, str]] = {
        "branding.cine_bars.adur": "_cb_adur",
        "branding.cine_bars.anim": "_cb_anim",
        "branding.cine_bars.crf": "_cb_crf",
        "branding.cine_bars.out": "_cb_out",
        "branding.cine_bars.ratio": "_cb_ratio",
        "branding.cine_bars.src": "_cb_src",
        "branding.meme.bot": "_mc_bot",
        "branding.meme.crf": "_mc_crf",
        "branding.meme.hold": "_mc_hold",
        "branding.meme.out": "_mc_out",
        "branding.meme.size": "_mc_size",
        "branding.meme.src": "_mc_src",
        "branding.meme.start": "_mc_start",
        "branding.meme.top": "_mc_top",
        "branding.watermark.alpha": "_wm_alpha",
        "branding.watermark.crf": "_wm_crf",
        "branding.watermark.out": "_wm_out",
        "branding.watermark.pos": "_wm_pos",
        "branding.watermark.size": "_wm_size",
        "branding.watermark.src": "_wm_src",
        "branding.watermark.text": "_wm_text",
        "glitch.grain.amount": "_gr_amount",
        "glitch.grain.crf": "_gr_crf",
        "glitch.grain.out": "_gr_out",
        "glitch.grain.src": "_gr_src",
        "glitch.light_leak.colour": "_ll_colour",
        "glitch.light_leak.crf": "_ll_crf",
        "glitch.light_leak.dur": "_ll_dur",
        "glitch.light_leak.out": "_ll_out",
        "glitch.light_leak.src": "_ll_src",
        "glitch.light_leak.start": "_ll_start",
        "glitch.rgb_split.crf": "_rgb_crf",
        "glitch.rgb_split.dur": "_rgb_dur",
        "glitch.rgb_split.offset": "_rgb_offset",
        "glitch.rgb_split.out": "_rgb_out",
        "glitch.rgb_split.src": "_rgb_src",
        "glitch.rgb_split.start": "_rgb_start",
        "glitch.vhs.crf": "_vhs_crf",
        "glitch.vhs.out": "_vhs_out",
        "glitch.vhs.src": "_vhs_src",
        "glitch.vhs.strength": "_vhs_strength",
        "glitch.vignette.angle": "_vi_angle",
        "glitch.vignette.crf": "_vi_crf",
        "glitch.vignette.out": "_vi_out",
        "glitch.vignette.src": "_vi_src",
        "intros.fade_in.crf": "_fi_crf",
        "intros.fade_in.custom_t": "_fi_custom_t",
        "intros.fade_in.dur": "_fi_dur",
        "intros.fade_in.out": "_fi_out",
        "intros.fade_in.src": "_fi_src",
        "intros.fade_in.start": "_fi_start",
        "intros.slide_in.crf": "_sl_crf",
        "intros.slide_in.dir": "_sl_dir",
        "intros.slide_in.dur": "_sl_dur",
        "intros.slide_in.out": "_sl_out",
        "intros.slide_in.src": "_sl_src",
        "intros.spin_in.crf": "_sp_crf",
        "intros.spin_in.dur": "_sp_dur",
        "intros.spin_in.out": "_sp_out",
        "intros.spin_in.src": "_sp_src",
        "intros.spin_in.turns": "_sp_turns",
        "intros.split_open.crf": "_spo_crf",
        "intros.split_open.dir": "_spo_dir",
        "intros.split_open.dur": "_spo_dur",
        "intros.split_open.out": "_spo_out",
        "intros.split_open.src": "_spo_src",
        "intros.zoom_burst.crf": "_zb_crf",
        "intros.zoom_burst.dur": "_zb_dur",
        "intros.zoom_burst.out": "_zb_out",
        "intros.zoom_burst.src": "_zb_src",
        "intros.zoom_burst.zoom": "_zb_zoom",
        "motion.ken_burns.crf": "_kb_crf",
        "motion.ken_burns.dir": "_kb_dir",
        "motion.ken_burns.out": "_kb_out",
        "motion.ken_burns.src": "_kb_src",
        "motion.ken_burns.zoom_end": "_kb_zoom_end",
        "motion.ken_burns.zoom_start": "_kb_zoom_start",
        "motion.shake.amp": "_sh_amp",
        "motion.shake.crf": "_sh_crf",
        "motion.shake.dur": "_sh_dur",
        "motion.shake.out": "_sh_out",
        "motion.shake.speed": "_sh_speed",
        "motion.shake.src": "_sh_src",
        "motion.shake.start": "_sh_start",
        "motion.whip_pan.at": "_wp_at",
        "motion.whip_pan.crf": "_wp_crf",
        "motion.whip_pan.dir": "_wp_dir",
        "motion.whip_pan.dur": "_wp_dur",
        "motion.whip_pan.out": "_wp_out",
        "motion.whip_pan.src": "_wp_src",
        "motion.whip_pan.str": "_wp_str",
        "motion.zoom_punch.at": "_zp_at",
        "motion.zoom_punch.attack": "_zp_attack",
        "motion.zoom_punch.crf": "_zp_crf",
        "motion.zoom_punch.hold": "_zp_hold",
        "motion.zoom_punch.out": "_zp_out",
        "motion.zoom_punch.release": "_zp_release",
        "motion.zoom_punch.src": "_zp_src",
        "motion.zoom_punch.zoom": "_zp_zoom",
        "outros.fade_out.crf": "_fo_crf",
        "outros.fade_out.dur": "_fo_dur",
        "outros.fade_out.out": "_fo_out",
        "outros.fade_out.src": "_fo_src",
        "outros.freeze_zoom.crf": "_fz_crf",
        "outros.freeze_zoom.fade": "_fz_fade",
        "outros.freeze_zoom.hold": "_fz_hold",
        "outros.freeze_zoom.out": "_fz_out",
        "outros.freeze_zoom.src": "_fz_src",
        "outros.iris_close.crf": "_ir_crf",
        "outros.iris_close.dur": "_ir_dur",
        "outros.iris_close.out": "_ir_out",
        "outros.iris_close.src": "_ir_src",
        "overlays.countdown.crf": "_cd_crf",
        "overlays.countdown.count_from": "_cd_from",
        "overlays.countdown.out": "_cd_out",
        "overlays.countdown.size": "_cd_size",
        "overlays.countdown.src": "_cd_src",
        "overlays.countdown.start": "_cd_start",
        "overlays.emoji.crf": "_em_crf",
        "overlays.emoji.hold": "_em_hold",
        "overlays.emoji.out": "_em_out",
        "overlays.emoji.size": "_em_size",
        "overlays.emoji.src": "_em_src",
        "overlays.emoji.start": "_em_start",
        "overlays.emoji.text": "_em_text",
        "overlays.emoji.x": "_em_x",
        "overlays.emoji.y": "_em_y",
        "overlays.lower_third.colour": "_lt_colour",
        "overlays.lower_third.crf": "_lt_crf",
        "overlays.lower_third.hold": "_lt_hold",
        "overlays.lower_third.out": "_lt_out",
        "overlays.lower_third.src": "_lt_src",
        "overlays.lower_third.start": "_lt_start",
        "overlays.lower_third.subtitle": "_lt_subtitle",
        "overlays.lower_third.title": "_lt_title",
        "overlays.progress_bar.colour": "_pb_colour",
        "overlays.progress_bar.crf": "_pb_crf",
        "overlays.progress_bar.height": "_pb_height",
        "overlays.progress_bar.out": "_pb_out",
        "overlays.progress_bar.pos": "_pb_pos",
        "overlays.progress_bar.src": "_pb_src",
        "overlays.subscribe.crf": "_sub_crf",
        "overlays.subscribe.hold": "_sub_hold",
        "overlays.subscribe.out": "_sub_out",
        "overlays.subscribe.pos": "_sub_pos",
        "overlays.subscribe.size": "_sub_size",
        "overlays.subscribe.src": "_sub_src",
        "overlays.subscribe.start": "_sub_start",
        "overlays.subscribe.text": "_sub_text",
        # every effect page's source, also kept in one list
        **{f"sources[{i}]": f"_sources[{i}]" for i in range(64)},
    }

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        header = make_header(
            self, t("tab.special_effects"), t("effects.top_youtube_social_media_effects"), icon="✨"
        )
        surprise_button(header, self.surprise)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=px(12), pady=px(8))
        self.notebook = nb
        self.intros = Intros(self, nb)
        self.outros = Outros(self, nb)
        self.overlays = Overlays(self, nb)
        self.glitch = Glitch(self, nb)
        self.motion = Motion(self, nb)
        self.branding = Branding(self, nb)
        self.labs: dict[str, EffectLab] = {}
        for group in fl_groups:
            lab = EffectLab(nb, self, group)
            nb.add(lab, text=GROUP_TITLES[group])
            self.labs[group] = lab
            self.sources.append(lab.src_var)

    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py; tabs/kit/contracts.py HasHotkeys)."""
        return {
            "play": lambda: self._lab_do(EffectLab.toggle_play),
            "next": lambda: self._lab_do(EffectLab.next_effect),
            "previous": lambda: self._lab_do(EffectLab.previous_effect),
        }

    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source on every effect's page."""
        if dialogs.kind_of(path) != "video":
            return False
        for var in self.sources:
            var.set(path)
        return True

    def _effect_pages(self) -> list[tuple[tk.Misc, ttk.Notebook | None, str]]:
        """Every effect on the page: (its tab, the tab's own notebook, the page
        in it) - or (an effect lab, None, an effect id)."""
        out: list[tuple[tk.Misc, ttk.Notebook | None, str]] = []
        for name in tab_names(self.notebook):
            page = self.nametowidget(name)
            if isinstance(page, EffectLab):
                out += [(page, None, e.id) for e in page.effects]
                continue
            inner = inner_notebook(page)
            if inner is not None:
                out += [(page, inner, sub) for sub in tab_names(inner)]
        return out

    def surprise(self) -> None:
        """🎲 Surprise me: a random effect from anywhere on the page, shown."""
        here = shown_tab(self.notebook)
        current: tuple[tk.Misc, ttk.Notebook | None, str] | None = None
        if isinstance(here, EffectLab):
            current = (here, None, here.effect.id)
        elif here is not None:
            inner = inner_notebook(here)
            if inner is not None and shown_name(inner):
                current = (here, inner, shown_name(inner))
        page, inner, which = pick_other(self._effect_pages(), current)
        show_tab(self.notebook, str(page))
        if isinstance(page, EffectLab):
            page.choose(which)
        elif inner is not None:
            show_tab(inner, which)

    def _lab_do(self, what: Callable[[EffectLab], object]) -> None:
        """Run *what* on the effects page on show (not on the older tabs)."""
        page = shown_tab(self.notebook)
        if isinstance(page, EffectLab):
            what(page)
