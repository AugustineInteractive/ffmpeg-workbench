"""gui/pages/visuals/effects/page.py - Special Effects

Every effect in one browser: the page's own (intros, outros, overlays, glitch
& vibe, motion, branding: a class each, in the files named so) and the effect
labs' (lab.py: "Stylize" and "Distort & time", core/ops/fxlab.py), found by
name or by kind; the chosen one's settings below it, with a live before and
after for the labs' effects.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import ClassVar

from PySide6.QtCore import Property, QObject, Signal, Slot

from core import filekinds
from core.i18n import t
from core.ops import fxlab as fl
from core.ops.fxlab_labels import BLURBS, GROUP_TITLES, NAMES, SECTION_TITLES
from core.ops.fxlab_sections import SECTIONS
from core.tools import ToolId
from gui.bridge import tidy
from gui.kit.preview import Preview
from gui.kit.widgets import pick_other
from gui.pages.visuals.effects.base import Effect
from gui.pages.visuals.effects.branding import Branding
from gui.pages.visuals.effects.glitch import Glitch
from gui.pages.visuals.effects.host import EffectsHost
from gui.pages.visuals.effects.intros import Intros
from gui.pages.visuals.effects.lab import Lab
from gui.pages.visuals.effects.motion import Motion
from gui.pages.visuals.effects.outros import Outros
from gui.pages.visuals.effects.overlays import Overlays

LAB = "lab:"  # a lab effect's key in the browser: "lab:<fxlab id>"
#: the page's own groups: (attribute, title key, icon)
GROUPS = (
    ("intros", "effects.intros", "log-in"),
    ("outros", "effects.outros", "log-out"),
    ("overlays", "effects.overlays", "message-square"),
    ("glitch", "effects.glitch_vibe", "zap"),
    ("motion", "effects.motion", "move"),
    ("branding", "effects.branding", "tag"),
)
LAB_ICONS = {
    "colour": "palette",
    "camera": "tv",
    "art": "brush",
    "light": "sun",
    "pattern": "flower",
    "warp": "waves",
    "time": "timer",
    "glitch": "cloud-lightning",
}


class SpecialEffectsPage(EffectsHost):
    """Special Effects (see the module's docstring)."""

    TOOL = ToolId.SPECIAL_EFFECTS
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

    chosenChanged = Signal()

    def __init__(self, shell: object = None) -> None:
        super().__init__(shell)
        self.intros = Intros(self)
        self.outros = Outros(self)
        self.overlays = Overlays(self)
        self.glitch = Glitch(self)
        self.motion = Motion(self)
        self.branding = Branding(self)
        self.labs: dict[str, Lab] = {group: Lab(self, group) for group in fl.GROUPS}
        self.own: dict[str, Effect] = {e.key: e for e in self._own_effects()}
        self.preview = Preview()  # the source, for the page's own effects
        self._chosen = self.intros.fade_in.key
        self.main_action = self.render_chosen

    def _own_effects(self) -> list[Effect]:
        return [e for attr, _k, _i in GROUPS for e in getattr(self, attr).effects()]

    # what the QML shows ────────────────────────────────────────────────────
    def _g_catalog(self) -> list[dict[str, object]]:
        """The browser: sections of cards ({key, name, words})."""
        out: list[dict[str, object]] = []
        for attr, title, icon in GROUPS:
            items = [
                {"key": e.key, "name": e.name, "words": e.words}
                for e in getattr(self, attr).effects()
            ]
            out.append({"title": tidy(t(title).strip()), "icon": icon, "items": items})
        for group, section, ids in SECTIONS:
            items = [
                {"key": LAB + e, "name": NAMES[e], "words": f"{NAMES[e]} {BLURBS[e]}"} for e in ids
            ]
            out.append(
                {
                    "title": SECTION_TITLES[section],
                    "icon": LAB_ICONS.get(section, "sparkles"),
                    "group": tidy(GROUP_TITLES[group]),
                    "items": items,
                }
            )
        return out

    def _g_chosen(self) -> str:
        return self._chosen

    def _g_is_lab(self) -> bool:
        return self._chosen.startswith(LAB)

    def _g_effect(self) -> QObject:
        return self.own.get(self._chosen) or self.intros.fade_in

    def _g_lab(self) -> QObject:
        return self._lab() or self.labs[fl.GROUPS[0]]

    catalog = Property("QVariantList", _g_catalog, constant=True)  # type: ignore[assignment]
    chosen = Property(str, _g_chosen, notify=chosenChanged)  # type: ignore[assignment]
    isLab = Property(bool, _g_is_lab, notify=chosenChanged)  # type: ignore[assignment]
    effect = Property(QObject, _g_effect, notify=chosenChanged)  # type: ignore[assignment]
    lab = Property(QObject, _g_lab, notify=chosenChanged)  # type: ignore[assignment]

    @Slot(str)
    def choose(self, key: str) -> None:
        """Show effect *key* (an own effect's key, or "lab:<fxlab id>")."""
        if key.startswith(LAB):
            effect = fl.BY_ID.get(key.removeprefix(LAB))
            if effect is None:
                return
            self.labs[effect.group].choose(effect.id)
        elif key not in self.own:
            return
        self._chosen = key
        self.chosenChanged.emit()

    @Slot()
    def surprise(self) -> None:
        """🎲 Surprise me: a random effect from anywhere on the page, shown."""
        keys = [*self.own, *(LAB + e.id for e in fl.EFFECTS if e.id in NAMES)]
        self.choose(pick_other(keys, self._chosen))

    def _lab(self) -> Lab | None:
        if not self._chosen.startswith(LAB):
            return None
        return self.labs[fl.BY_ID[self._chosen.removeprefix(LAB)].group]

    def render_chosen(self) -> None:
        lab = self._lab()
        if lab is not None:
            lab.render()
        else:
            self.own[self._chosen].render()

    # what the window asks ──────────────────────────────────────────────────
    def hotkey_actions(self) -> dict[str, Callable[[], object]]:
        """This tool's own hotkeys (core/hotkeys.py)."""
        return {
            "play": lambda: self._lab_do(lambda lab: lab.compare.toggle_play()),
            "next": lambda: self._lab_do(lambda lab: self.choose(LAB + lab.next_effect())),
            "previous": lambda: self._lab_do(lambda lab: self.choose(LAB + lab.next_effect(-1))),
        }

    def _lab_do(self, what: Callable[[Lab], object]) -> None:
        """Run *what* on the effect lab on show (not on the page's own effects)."""
        lab = self._lab()
        if lab is not None:
            what(lab)

    def load_file(self, path: str) -> bool:
        """A dropped video becomes the source of every effect."""
        if filekinds.kind_of(path) != "video":
            return False
        self.source_chosen(path)
        return True

    def source_chosen(self, path: str) -> None:
        """*path* chosen for one effect: every effect gets it."""
        for var in self.sources:
            var.set(path)
        if path != self.preview.path:
            self.preview.load(path)

    def on_hide(self) -> None:
        super().on_hide()
        self.preview.stop()
        for lab in self.labs.values():
            lab.compare.stop()
